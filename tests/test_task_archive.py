"""
End-to-end CLI test suite for task_archive.py.

Exercises initialization, localization, session takeover, changelog updates,
evidence collection, link health checks, indexing, and search through the
real command-line entrypoint in isolated temporary directories.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest


# Absolute path to the CLI script under test
SCRIPT_PATH = Path(__file__).resolve().parent.parent / "skills" / "task-archive" / "scripts" / "task_archive.py"


class TaskArchiveCliTestCase(unittest.TestCase):
    """
    Verifies end-to-end CLI behavior and boundary conditions for task_archive.py.
    """

    def setUp(self) -> None:
        """
        Creates an isolated temporary workspace for each test method.
        """

        self._temp_dir = tempfile.TemporaryDirectory(prefix="task-archive-test-")
        self.workspace = Path(self._temp_dir.name)
        self.archive_root = self.workspace / ".agent-archive"

    def tearDown(self) -> None:
        """
        Removes the temporary workspace after each test method finishes.
        """

        self._temp_dir.cleanup()

    def run_cli(
        self,
        *args: str,
        expect_ok: bool = True,
        env_overrides: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """
        Executes task_archive.py as a subprocess and asserts the expected exit status.

        Strips host session environment variables by default so tests remain deterministic
        regardless of which AI coding client executes unittest.

        :param args: CLI arguments passed after the script path
        :param expect_ok: Whether the command is expected to exit with code 0
        :param env_overrides: Optional environment variable overrides for host-env tests
        :returns: CompletedProcess containing captured stdout and stderr
        """

        env = os.environ.copy()
        for key in ("ANTIGRAVITY_CONVERSATION_ID", "CLAUDE_SESSION_ID", "CODEX_THREAD_ID"):
            env.pop(key, None)

        if env_overrides:
            env.update(env_overrides)

        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT_PATH), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        if expect_ok:
            self.assertEqual(
                proc.returncode,
                0,
                f"Expected exit 0, got {proc.returncode}.\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
            )
        else:
            self.assertNotEqual(
                proc.returncode,
                0,
                f"Expected non-zero exit code, got 0.\nSTDOUT:\n{proc.stdout}",
            )

        return proc

    def test_init_english_defaults_and_duplicate_guard(self) -> None:
        """
        Verifies compact YYYYMMDD task IDs, English default templates, and duplicate rejection.
        """

        proc = self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "auth / token fix",
            "--title",
            "Fix OAuth refresh race",
            "--module",
            "Auth",
            "--status",
            "draft",
            "--ref",
            "PR#42,JIRA-123",
            "--agent",
            "Codex",
            "--session-id",
            "codex-001",
            "--date",
            "2026-12-01",
        )
        self.assertIn("TASK_ID=20261201_auth-token-fix", proc.stdout)
        self.assertIn("LANG=en", proc.stdout)

        task_dir = self.archive_root / "tasks" / "20261201_auth-token-fix"
        self.assertTrue((task_dir / "meta.json").is_file())
        self.assertIn("## 1. Goals and Constraints", (task_dir / "TASK.md").read_text(encoding="utf-8"))
        self.assertIn("# Task Archive Index", (self.archive_root / "INDEX.md").read_text(encoding="utf-8"))

        # Duplicate initialization for the same date and slug must be rejected
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "auth / token fix",
            "--title",
            "Duplicate",
            "--date",
            "2026-12-01",
            expect_ok=False,
        )

    def test_session_upsert_takeover_and_footer_preservation(self) -> None:
        """
        Verifies Antigravity UUID links, idempotent session updates, takeover, and footer preservation.
        """

        agy_uuid = "11111111-2222-3333-4444-555555555555"
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "session-flow",
            "--title",
            "Session handoff test",
            "--agent",
            "Antigravity",
            "--session-id",
            agy_uuid,
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_session-flow"
        task_dir = self.archive_root / "tasks" / task_id
        sessions_path = task_dir / "SESSIONS.md"

        self.assertIn(f"[`11111111`](conversation://{agy_uuid})", sessions_path.read_text(encoding="utf-8"))

        # Append manual footer notes and confirm upsert preserves them
        sessions_path.write_text(
            sessions_path.read_text(encoding="utf-8") + "\n## Manual Notes\n\nPreserve this note.\n",
            encoding="utf-8",
        )
        update_proc = self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "Antigravity",
            "--session-id",
            agy_uuid,
            "--status",
            "active",
            "--summary",
            "Updated milestone summary",
            "--date",
            "2026-12-02",
        )
        self.assertIn("SESSION_ACTION=updated", update_proc.stdout)
        updated_text = sessions_path.read_text(encoding="utf-8")
        self.assertIn("Preserve this note.", updated_text)
        self.assertIn("Updated milestone summary", updated_text)

        # Fresh session takeover marks prior active session superseded
        takeover_proc = self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "ClaudeCode",
            "--session-id",
            "claude-002",
            "--status",
            "active",
            "--supersede-active",
            "--summary",
            "Took over stage 2",
            "--date",
            "2026-12-03",
        )
        self.assertIn("SESSION_ACTION=added", takeover_proc.stdout)
        meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sessions"][0]["status"], "superseded")
        self.assertEqual(meta["sessions"][1]["status"], "active")

        # Reject path traversal in --task
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            "../escape",
            "--session-id",
            "x",
            "--summary",
            "bad",
            expect_ok=False,
        )

    def test_log_change_and_legacy_refs_compatibility(self) -> None:
        """
        Verifies changelog appending, reference deduplication, and legacy dict refs normalization.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "refs-check",
            "--title",
            "Reference merge test",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_refs-check"
        meta_path = self.archive_root / "tasks" / task_id / "meta.json"

        # Simulate a legacy dictionary refs structure to confirm smooth normalization
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["refs"] = {"cl": ["12345"]}
        meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "Review fix",
            "--summary",
            "Resolved merge conflict check",
            "--reason",
            "Found during code review",
            "--ref",
            "CL:12345,PR#99",
            "--verification",
            "All tests passed",
            "--date",
            "2026-12-02",
        )
        updated_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(updated_meta["refs"], ["CL:12345", "PR#99"])
        changelog = (self.archive_root / "tasks" / task_id / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("## 2026-12-02 - Review fix", changelog)
        self.assertIn("PR#99", changelog)

    def test_collect_routing_idempotency_and_overwrite_guard(self) -> None:
        """
        Verifies auto routing to reports/ and screenshots/, idempotency, and overwrite protection.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "evidence-test",
            "--title",
            "Evidence collection test",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_evidence-test"
        sources_dir = self.workspace / "sources"
        sources_dir.mkdir()
        report_file = sources_dir / "suite.json"
        report_file.write_text('{"passed": 10}\n', encoding="utf-8")
        shot_file = sources_dir / "capture.png"
        shot_file.write_bytes(b"\x89PNG\r\n\x1a\ncontent")

        proc = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(report_file),
            "--from",
            str(shot_file),
            "--date",
            "2026-12-01",
        )
        self.assertIn("EVIDENCE_LINK=[suite.json](evidence/reports/suite.json)", proc.stdout)
        self.assertIn("EVIDENCE_LINK=![capture.png](evidence/screenshots/capture.png)", proc.stdout)

        # Identical content re-collection succeeds idempotently
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(report_file),
            "--date",
            "2026-12-01",
        )

        # Modified content with same name fails unless --overwrite is passed
        report_file.write_text('{"passed": 11}\n', encoding="utf-8")
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(report_file),
            "--date",
            "2026-12-01",
            expect_ok=False,
        )
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(report_file),
            "--overwrite",
            "--date",
            "2026-12-01",
        )
        dest_report = self.archive_root / "tasks" / task_id / "evidence" / "reports" / "suite.json"
        self.assertEqual(dest_report.read_text(encoding="utf-8"), '{"passed": 11}\n')

    def test_set_status_link_health_and_close_sessions(self) -> None:
        """
        Verifies detection of temp paths, file:// URIs, broken relative links, and session closing.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "links-test",
            "--title",
            "Link health check test",
            "--agent",
            "Codex",
            "--session-id",
            "s-1",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_links-test"
        task_md = self.archive_root / "tasks" / task_id / "TASK.md"
        original_text = task_md.read_text(encoding="utf-8")

        task_md.write_text(
            original_text
            + "\n- Temp: /tmp/transient.log\n"
            + "- [Missing](evidence/reports/missing.json)\n"
            + "- [Abs](file:///C:/example/report.json)\n",
            encoding="utf-8",
        )
        warn_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=3", warn_proc.stdout)
        self.assertIn("[temp_path]", warn_proc.stdout)
        self.assertIn("[broken_relative]", warn_proc.stdout)
        self.assertIn("[external_absolute]", warn_proc.stdout)

        # Clean up problematic links and close the task as abandoned
        task_md.write_text(original_text, encoding="utf-8")
        close_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "abandoned",
            "--close-sessions",
            "--summary",
            "Replaced by another approach",
            "--date",
            "2026-12-03",
        )
        self.assertIn("LINK_ISSUES=0", close_proc.stdout)
        meta = json.loads((self.archive_root / "tasks" / task_id / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sessions"][0]["status"], "abandoned")

    def test_chinese_config_persistence_and_custom_locale_override(self) -> None:
        """
        Verifies automatic zh config persistence, stale markers, and custom config.json overrides.
        """

        zh_root = self.workspace / "zh-archive"
        self.run_cli(
            "init",
            "--root",
            str(zh_root),
            "--lang",
            "zh-CN",
            "--slug",
            "cache-fix",
            "--title",
            "修复缓存击穿",
            "--status",
            "in_progress",
            "--date",
            "2026-12-01",
        )
        cfg = json.loads((zh_root / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["lang"], "zh")
        self.assertIn("## 1. 目标与约束", (zh_root / "tasks" / "20261201_cache-fix" / "TASK.md").read_text(encoding="utf-8"))

        # Subsequent index without --lang inherits zh from config.json
        self.run_cli("index", "--root", str(zh_root), "--today", "2026-12-11", "--stale-days", "7")
        zh_idx = (zh_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("# 任务归档总索引", zh_idx)
        self.assertIn("（停滞 10 天）", zh_idx)

        # Custom locale override via config.json
        ja_root = self.workspace / "ja-archive"
        ja_root.mkdir(parents=True)
        (ja_root / "config.json").write_text(
            json.dumps(
                {
                    "lang": "ja",
                    "overrides": {
                        "ja": {
                            "index_title": "タスクアーカイブ索引",
                        }
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.run_cli("index", "--root", str(ja_root))
        self.assertIn("# タスクアーカイブ索引", (ja_root / "INDEX.md").read_text(encoding="utf-8"))

    def test_search_ranking_filters_and_malformed_index_tolerance(self) -> None:
        """
        Verifies keyword ranking across metadata/core/legacy docs, filters, and malformed dir tolerance.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "meta-hit",
            "--title",
            "Widget focus refactor",
            "--module",
            "UI",
            "--status",
            "done",
            "--ref",
            "PR#100",
            "--date",
            "2026-12-01",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "legacy-hit",
            "--title",
            "Input routing overhaul",
            "--module",
            "Input",
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        legacy_dir = self.archive_root / "tasks" / "20261202_legacy-hit" / "legacy"
        legacy_dir.mkdir(parents=True)
        (legacy_dir / "notes.md").write_text("Legacy mention of Widget focus edge case.\n", encoding="utf-8")

        # Metadata match should outrank legacy-only match
        res = self.run_cli("search", "Widget", "focus", "--root", str(self.archive_root))
        self.assertIn("MATCHES=2", res.stdout)
        self.assertLess(res.stdout.index("20261201_meta-hit"), res.stdout.index("20261202_legacy-hit"))

        # --no-legacy excludes legacy-only match
        res_no_legacy = self.run_cli("search", "Widget", "focus", "--no-legacy", "--root", str(self.archive_root))
        self.assertIn("MATCHES=1", res_no_legacy.stdout)
        self.assertNotIn("20261202_legacy-hit", res_no_legacy.stdout)

        # Reference filter
        res_ref = self.run_cli("search", "--ref", "PR#100", "--root", str(self.archive_root))
        self.assertIn("MATCHES=1", res_ref.stdout)
        self.assertIn("20261201_meta-hit", res_ref.stdout)

        # Malformed directory and standalone root file appear gracefully in INDEX.md
        (self.archive_root / "tasks" / "broken-task").mkdir()
        (self.archive_root / "report.html").write_text("<html></html>", encoding="utf-8")
        self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-04")
        idx_text = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("tasks/broken-task", idx_text)
        self.assertIn("[report.html](report.html)", idx_text)

    def test_task_header_auto_sync_preserves_body(self) -> None:
        """
        Verifies TASK.md header stays synchronized with meta.json without altering body prose.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "header-sync",
            "--title",
            "Header sync check",
            "--module",
            "Core",
            "--status",
            "draft",
            "--ref",
            "PR#10",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_header-sync"
        task_md = self.archive_root / "tasks" / task_id / "TASK.md"

        # Inject custom body content that must remain untouched across header refreshes
        body_marker = "Custom architectural decision recorded by human."
        task_md.write_text(
            task_md.read_text(encoding="utf-8") + f"\n{body_marker}\n",
            encoding="utf-8",
        )

        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "Add follow-up PR",
            "--summary",
            "Linked second PR",
            "--ref",
            "PR#11",
            "--date",
            "2026-12-02",
        )
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--date",
            "2026-12-03",
        )

        content = task_md.read_text(encoding="utf-8")
        self.assertIn("- **Status**: Done (`done`)", content)
        self.assertIn("- **References**: PR#10, PR#11", content)
        self.assertIn("- **Last Updated**: 2026-12-03", content)
        self.assertIn(body_marker, content)

    def test_auto_generated_session_id_fallback(self) -> None:
        """
        Verifies fallback session ID generation and subsequent idempotent reuse.
        """

        init_proc = self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "auto-sess",
            "--title",
            "Auto session ID test",
            "--agent",
            "Codex",
            "--date",
            "2026-12-01",
        )
        session_lines = [line for line in init_proc.stdout.splitlines() if line.startswith("SESSION_ID=")]
        self.assertEqual(len(session_lines), 1)
        generated_id = session_lines[0].split("=", 1)[1]
        self.assertTrue(generated_id.startswith("20261201-codex-"))

        # Reusing the generated ID updates the same session row idempotently
        upd_proc = self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            "20261201_auto-sess",
            "--agent",
            "Codex",
            "--session-id",
            generated_id,
            "--status",
            "active",
            "--summary",
            "Stage 1 done",
            "--date",
            "2026-12-02",
        )
        self.assertIn("SESSION_ACTION=updated", upd_proc.stdout)

        # Omitting --session-id during takeover creates a new ID and supersedes the prior session
        takeover_proc = self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            "20261201_auto-sess",
            "--agent",
            "Cursor",
            "--status",
            "active",
            "--supersede-active",
            "--summary",
            "Cursor resumed work",
            "--date",
            "2026-12-03",
        )
        self.assertIn("SESSION_ACTION=added", takeover_proc.stdout)
        meta = json.loads(
            (self.archive_root / "tasks" / "20261201_auto-sess" / "meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(meta["sessions"]), 2)
        self.assertEqual(meta["sessions"][0]["status"], "superseded")
        self.assertTrue(meta["sessions"][1]["session_id"].startswith("20261203-cursor-"))

    def test_checkpoint_atomic_milestone_and_validation(self) -> None:
        """
        Verifies checkpoint applies all milestone updates in one call with upfront validation.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "cp-flow",
            "--title",
            "Checkpoint compound test",
            "--status",
            "draft",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_cp-flow"
        task_dir = self.archive_root / "tasks" / task_id
        sources_dir = self.workspace / "cp-sources"
        sources_dir.mkdir()
        report_file = sources_dir / "verify.log"
        report_file.write_text("PASS\n", encoding="utf-8")

        # Invalid --from must abort before mutating status or changelog
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--change-title",
            "Should not commit",
            "--change-summary",
            "Aborted update",
            "--from",
            str(sources_dir / "missing.log"),
            expect_ok=False,
        )
        aborted_meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(aborted_meta["status"], "draft")
        self.assertNotIn("Should not commit", (task_dir / "CHANGELOG.md").read_text(encoding="utf-8"))

        # Valid compound checkpoint applies everything in one call
        cp_proc = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--summary",
            "Implemented and verified",
            "--ref",
            "PR#77",
            "--change-title",
            "Final verification",
            "--change-summary",
            "All checks passed",
            "--reason",
            "Ready to merge",
            "--verification",
            "CI green",
            "--agent",
            "Codex",
            "--session-summary",
            "Completed and closed task",
            "--close-sessions",
            "--from",
            str(report_file),
            "--date",
            "2026-12-02",
        )
        self.assertIn("STATUS=done", cp_proc.stdout)
        self.assertIn("HEADER_SYNCED=True", cp_proc.stdout)
        self.assertIn("EVIDENCE_LINK=[verify.log](evidence/reports/verify.log)", cp_proc.stdout)
        self.assertIn("LINK_ISSUES=0", cp_proc.stdout)

        final_meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(final_meta["status"], "done")
        self.assertEqual(final_meta["refs"], ["PR#77"])
        self.assertEqual(final_meta["sessions"][0]["status"], "done")
        self.assertIn("- **Status**: Done (`done`)", (task_dir / "TASK.md").read_text(encoding="utf-8"))

    def test_link_scanner_skips_code_fences_and_checks_unix_home(self) -> None:
        """
        Verifies fenced code blocks do not trigger false warnings while Unix home paths are caught.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "fence-check",
            "--title",
            "Code fence and Unix path test",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_fence-check"
        task_md = self.archive_root / "tasks" / task_id / "TASK.md"
        base_text = task_md.read_text(encoding="utf-8")

        # Paths inside fenced code blocks must be ignored; prose Unix home paths must be flagged
        task_md.write_text(
            base_text
            + "\n```sh\npython /tmp/demo.py C:/tools/run.py /Users/alice/ignored.txt\n```\n"
            + "\n- macOS leak: /Users/alice/Desktop/report.json\n"
            + "- Linux leak: /home/bob/output.log\n",
            encoding="utf-8",
        )
        proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=2", proc.stdout)
        self.assertIn("/Users/alice/Desktop/report.json", proc.stdout)
        self.assertIn("/home/bob/output.log", proc.stdout)
        self.assertNotIn("/tmp/demo.py", proc.stdout)
        self.assertNotIn("C:/tools/run.py", proc.stdout)

    def test_doctor_audits_all_categories_and_strict_exit(self) -> None:
        """
        Verifies doctor detects malformed dirs, stale tasks, lingering sessions, and link issues.
        """

        # 1. Stale active task with a broken link
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "stale-one",
            "--title",
            "Stale active task",
            "--status",
            "in_progress",
            "--date",
            "2026-11-20",
        )
        stale_md = self.archive_root / "tasks" / "20261120_stale-one" / "TASK.md"
        stale_md.write_text(
            stale_md.read_text(encoding="utf-8") + "\n- [Missing](evidence/reports/none.json)\n",
            encoding="utf-8",
        )

        # 2. Closed task with a lingering active session (closed without --close-sessions)
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "closed-lingering",
            "--title",
            "Closed with active session",
            "--status",
            "in_progress",
            "--agent",
            "Codex",
            "--session-id",
            "still-open",
            "--date",
            "2026-12-01",
        )
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261201_closed-lingering",
            "--status",
            "done",
            "--date",
            "2026-12-01",
        )

        # 3. Malformed task directory missing meta.json
        (self.archive_root / "tasks" / "20261201_broken").mkdir()

        doc_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-04",
            "--stale-days",
            "7",
        )
        self.assertIn("SCANNED_TASKS=2", doc_proc.stdout)
        self.assertIn("FINDINGS=4", doc_proc.stdout)
        self.assertIn("[malformed_meta]", doc_proc.stdout)
        self.assertIn("[stale_task]", doc_proc.stdout)
        self.assertIn("[lingering_session]", doc_proc.stdout)
        self.assertIn("[link_issue]", doc_proc.stdout)

        # --strict returns non-zero when findings exist
        self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-04",
            "--stale-days",
            "7",
            "--strict",
            expect_ok=False,
        )

    def test_setup_rules_create_update_gitignore_and_remove(self) -> None:
        """
        Verifies setup-rules dry-run, creation, idempotent update, Cursor .mdc frontmatter, gitignore, and removal.
        """

        agents_md = self.workspace / "AGENTS.md"
        agents_md.write_text("# Project Rules\n\n- Keep commits small.\n", encoding="utf-8")
        gitignore = self.workspace / ".gitignore"

        # Dry-run previews without modifying files
        dry_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(agents_md),
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--gitignore",
            "--gitignore-path",
            str(gitignore),
            "--dry-run",
        )
        self.assertIn("RULES_ACTION=would_append", dry_proc.stdout)
        self.assertIn("GITIGNORE_ACTION=would_add", dry_proc.stdout)
        self.assertNotIn("task-archive:rules:start", agents_md.read_text(encoding="utf-8"))
        self.assertFalse(gitignore.exists())

        # Apply rules + gitignore
        apply_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(agents_md),
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--gitignore",
            "--gitignore-path",
            str(gitignore),
        )
        self.assertIn("RULES_ACTION=appended", apply_proc.stdout)
        self.assertIn("GITIGNORE_ACTION=added", apply_proc.stdout)
        text = agents_md.read_text(encoding="utf-8")
        self.assertIn("# Project Rules", text)
        self.assertIn("<!-- task-archive:rules:start -->", text)
        self.assertIn(".agent-archive/", gitignore.read_text(encoding="utf-8"))

        # Re-running with same language is a clean no-op
        noop_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(agents_md),
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--gitignore",
            "--gitignore-path",
            str(gitignore),
        )
        self.assertIn("RULES_ACTION=unchanged", noop_proc.stdout)
        self.assertIn("GITIGNORE_ACTION=unchanged", noop_proc.stdout)

        # Switching language updates only the anchored block while preserving existing rules
        zh_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(agents_md),
            "--root",
            str(self.archive_root),
            "--lang",
            "zh",
        )
        self.assertIn("RULES_ACTION=updated", zh_proc.stdout)
        zh_text = agents_md.read_text(encoding="utf-8")
        self.assertIn("- Keep commits small.", zh_text)
        self.assertIn("开始排查、重构、设计方案或评审某个模块前", zh_text)
        self.assertNotIn("task_archive.py search", zh_text)

        # Removing strips only the anchored block
        rem_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(agents_md),
            "--root",
            str(self.archive_root),
            "--remove",
        )
        self.assertIn("RULES_ACTION=removed", rem_proc.stdout)
        rem_text = agents_md.read_text(encoding="utf-8")
        self.assertIn("- Keep commits small.", rem_text)
        self.assertNotIn("task-archive:rules:start", rem_text)

        # Creating a new Cursor .mdc rule adds alwaysApply frontmatter automatically
        cursor_mdc = self.workspace / ".cursor" / "rules" / "task-archive.mdc"
        mdc_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(cursor_mdc),
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
        )
        self.assertIn("RULES_ACTION=created", mdc_proc.stdout)
        self.assertIn("alwaysApply: true", cursor_mdc.read_text(encoding="utf-8"))

        # Removing from a generated .mdc deletes the empty orphan file cleanly
        rm_mdc = self.run_cli(
            "setup-rules",
            "--target",
            str(cursor_mdc),
            "--root",
            str(self.archive_root),
            "--remove",
        )
        self.assertIn("RULES_ACTION=removed_file", rm_mdc.stdout)
        self.assertFalse(cursor_mdc.exists())

        # Nested relative --root is preserved in rules and .gitignore, and empty AGENTS.md is removed cleanly
        nested_agents = self.workspace / "NESTED_AGENTS.md"
        nested_gi = self.workspace / "nested.gitignore"
        nested_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(nested_agents),
            "--root",
            "docs/.agent-archive",
            "--lang",
            "en",
            "--gitignore",
            "--gitignore-path",
            str(nested_gi),
        )
        self.assertIn("RULES_ACTION=created", nested_proc.stdout)
        self.assertIn("docs/.agent-archive/INDEX.md", nested_agents.read_text(encoding="utf-8"))
        self.assertIn("docs/.agent-archive/", nested_gi.read_text(encoding="utf-8"))

        rm_nested = self.run_cli(
            "setup-rules",
            "--target",
            str(nested_agents),
            "--root",
            "docs/.agent-archive",
            "--remove",
        )
        self.assertIn("RULES_ACTION=removed_file", rm_nested.stdout)
        self.assertFalse(nested_agents.exists())

    def test_cli_edge_regressions_from_audit(self) -> None:
        """
        Verifies fixes for intra-batch collect collisions, checkpoint option guards,
        cross-doc search, titled/encoded links, stale_days validation, and save-config.
        """

        # 1. Negative stale_days rejected; index --stale-days --save-config works without --lang
        self.run_cli(
            "index",
            "--root",
            str(self.archive_root),
            "--stale-days",
            "-3",
            expect_ok=False,
        )
        self.run_cli(
            "index",
            "--root",
            str(self.archive_root),
            "--stale-days",
            "14",
            "--save-config",
        )
        cfg = json.loads((self.archive_root / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["stale_days"], 14)

        # 2. init --status done --agent creates a closed session (no lingering_session warning)
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "closed-init",
            "--title",
            "Already done task",
            "--status",
            "done",
            "--agent",
            "Codex",
            "--date",
            "2026-12-01",
        )
        closed_meta = json.loads(
            (self.archive_root / "tasks" / "20261201_closed-init" / "meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(closed_meta["sessions"][0]["status"], "done")

        # 3. Cross-doc multi-term search (term 1 in TASK.md, term 2 in CHANGELOG.md)
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "cross-doc",
            "--title",
            "Cross document search target",
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        task_id = "20261202_cross-doc"
        task_dir = self.archive_root / "tasks" / task_id
        task_md = task_dir / "TASK.md"
        task_md.write_text(
            task_md.read_text(encoding="utf-8") + "\nAlphaToken lives in TASK.\n",
            encoding="utf-8",
        )
        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "Second term",
            "--summary",
            "BetaToken lives in CHANGELOG.",
            "--date",
            "2026-12-02",
        )
        cross_res = self.run_cli(
            "search",
            "AlphaToken",
            "BetaToken",
            "--root",
            str(self.archive_root),
        )
        self.assertIn("MATCHES=1", cross_res.stdout)
        self.assertIn(task_id, cross_res.stdout)

        # 4. Intra-batch collect collision rejected without --overwrite
        d1 = self.workspace / "d1"
        d2 = self.workspace / "d2"
        d1.mkdir()
        d2.mkdir()
        f1 = d1 / "same.txt"
        f2 = d2 / "same.txt"
        f1.write_text("first\n", encoding="utf-8")
        f2.write_text("second\n", encoding="utf-8")
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(f1),
            "--from",
            str(f2),
            expect_ok=False,
        )

        # 5. checkpoint rejects orphaned session/changelog options instead of ignoring them
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--supersede-active",
            "--agent",
            "Cursor",
            expect_ok=False,
        )
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--reason",
            "Missing title",
            expect_ok=False,
        )

        # 6. Link scanner accepts titled and percent-encoded valid links, handles nested fences, and catches both temp+abs on one line
        spaced_src = d1 / "my report.txt"
        spaced_src.write_text("ok\n", encoding="utf-8")
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(f1),
            "--from",
            str(spaced_src),
        )
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + '\n- [Titled](evidence/reports/same.txt "My Title")\n'
            + "- [Encoded](evidence/reports/my%20report.txt)\n"
            + "````markdown\n```sh\n/tmp/inside-fence.log\n```\n````\n"
            + "- Mixed: /tmp/a.log and /Users/alice/real.log\n",
            encoding="utf-8",
        )
        scan_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-03",
        )
        self.assertIn("LINK_ISSUES=2", scan_proc.stdout)
        self.assertIn("[temp_path]", scan_proc.stdout)
        self.assertIn("/Users/alice/real.log", scan_proc.stdout)
        self.assertNotIn("same.txt", scan_proc.stdout)
        self.assertNotIn("my report.txt", scan_proc.stdout)
        self.assertNotIn("inside-fence.log", scan_proc.stdout)

    def test_clean_room_second_round_regressions(self) -> None:
        """
        Verifies URL-encoded evidence links, blank --name guard, safe slugs, CJK/URI link scanning,
        strict meta.json validation, cross-directory setup-rules CRLF preservation, and CLI edge guards.
        """

        # 1. Slug strips Markdown/URI-breaking characters (#, %, parentheses, brackets)
        init_proc = self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "fix-#123-100%-(auth)-[v2]",
            "--title",
            "Fix #123 auth",
            "--lang",
            "zh",
            "--status",
            "in_progress",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_fix-123-100-auth-v2"
        self.assertIn(f"TASK_ID={task_id}", init_proc.stdout)

        # Standalone file with spaces under archive root is URL-encoded in INDEX.md
        (self.archive_root / "standalone note (1).md").write_text("# Note\n", encoding="utf-8")
        self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-01")
        index_text = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("## 进行中、待确认与阻塞", index_text)
        self.assertIn(f"(tasks/{task_id}/TASK.md)", index_text)
        self.assertIn("[standalone note (1).md](standalone%20note%20%281%29.md)", index_text)

        # 2. Blank --name is rejected before touching evidence/reports (both before and after dir creation)
        src_dir = self.workspace / "edge_sources"
        src_dir.mkdir()
        spaced_report = src_dir / "my report (v1).txt"
        spaced_shot = src_dir / "screen shot (2).png"
        spaced_report.write_text("report body\n", encoding="utf-8")
        spaced_shot.write_bytes(b"\x89PNG\r\n\x1a\nshot")

        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(spaced_report),
            "--name",
            "   ",
            expect_ok=False,
        )
        task_dir = self.archive_root / "tasks" / task_id
        self.assertFalse((task_dir / "evidence" / "reports").exists())

        # 3. collect emits percent-encoded EVIDENCE_LINKs that pass doctor --strict when pasted into TASK.md
        collect_proc = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(spaced_report),
            "--from",
            str(spaced_shot),
            "--date",
            "2026-12-01",
        )
        link_lines = [
            line.split("EVIDENCE_LINK=", 1)[1]
            for line in collect_proc.stdout.splitlines()
            if line.startswith("EVIDENCE_LINK=")
        ]
        self.assertEqual(len(link_lines), 2)
        self.assertIn("evidence/reports/my%20report%20%28v1%29.txt", link_lines[0])
        self.assertIn("evidence/screenshots/screen%20shot%20%282%29.png", link_lines[1])

        # Reject blank --name even when evidence/reports/ already exists (no PermissionError traceback)
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(spaced_report),
            "--name",
            "   ",
            expect_ok=False,
        )

        task_md = task_dir / "TASK.md"
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + "\n- " + link_lines[0] + "\n"
            + "- " + link_lines[1] + "\n"
            + "- [VS Code](vscode://file/src/app.ts)\n",
            encoding="utf-8",
        )
        clean_doc_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-02",
            "--strict",
        )
        self.assertIn("FINDINGS=0", clean_doc_proc.stdout)

        # 4. Link scanner: inline triple backticks at line start, CJK-adjacent absolute paths, and absolute MD links
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + "\n```inline``` /tmp/inline-leak.log\n"
            + "- 报告路径：C:\\Users\\alice\\Desktop\\report.json\n"
            + "- mac路径：/Users/alice/Desktop/out.log\n"
            + "- 括号（/home/bob/test.log）\n"
            + "- [local](C:/nonexistent/file.txt)\n",
            encoding="utf-8",
        )
        scan_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=5", scan_proc.stdout)
        self.assertIn("/tmp/", scan_proc.stdout)
        self.assertIn("C:\\Users\\alice\\Desktop\\report.json", scan_proc.stdout)
        self.assertIn("/Users/alice/Desktop/out.log", scan_proc.stdout)
        self.assertIn("/home/bob/test.log", scan_proc.stdout)
        self.assertIn("C:/nonexistent/file.txt", scan_proc.stdout)
        self.assertNotIn("[broken_relative]", scan_proc.stdout)

        # 5. Empty {} meta.json is flagged by doctor, shown as malformed in INDEX.md, and rejected cleanly by set-status
        empty_meta_dir = self.archive_root / "tasks" / "20261202_empty-meta"
        empty_meta_dir.mkdir(parents=True)
        (empty_meta_dir / "meta.json").write_text("{}\n", encoding="utf-8")

        malformed_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-02",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("[malformed_meta] 20261202_empty-meta", malformed_doc.stdout)
        self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-02")
        bad_index = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertNotIn("(tasks//TASK.md)", bad_index)
        self.assertIn("20261202_empty-meta", bad_index)
        set_bad = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261202_empty-meta",
            "--status",
            "done",
            expect_ok=False,
        )
        self.assertNotIn("Traceback", set_bad.stderr)

        # 6. search --max-hits 0 emits 0 snippet lines, and checkpoint rejects whitespace-only options
        zero_hits = self.run_cli(
            "search",
            "auth",
            "--root",
            str(self.archive_root),
            "--max-hits",
            "0",
        )
        self.assertIn("MATCHES=1", zero_hits.stdout)
        self.assertNotIn("    * ", zero_hits.stdout)

        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--change-title",
            "   ",
            "--change-summary",
            "Real summary",
            expect_ok=False,
        )
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--session-summary",
            "   ",
            expect_ok=False,
        )

        # 7. Cross-directory setup-rules computes root relative to target repo, places .gitignore beside it, and preserves CRLF
        repo2 = self.workspace / "repo2"
        repo2.mkdir()
        repo2_agents = repo2 / "AGENTS.md"
        repo2_gitignore = repo2 / ".gitignore"
        repo2_agents.write_bytes(b"# Repo 2\r\n\r\nKeep CRLF.\r\n")
        repo2_gitignore.write_bytes(b"dist/\r\n")
        nested_root = repo2 / "docs" / ".agent-archive"

        setup_proc = self.run_cli(
            "setup-rules",
            "--target",
            str(repo2_agents),
            "--root",
            str(nested_root),
            "--gitignore",
        )
        self.assertIn("RULES_ACTION=appended", setup_proc.stdout)
        self.assertIn(f"GITIGNORE_PATH={repo2_gitignore.resolve()}", setup_proc.stdout)
        self.assertFalse((self.workspace / ".gitignore").exists())
        agents_raw = repo2_agents.read_bytes()
        gitignore_raw = repo2_gitignore.read_bytes()
        self.assertIn(b"\r\n", agents_raw)
        self.assertNotIn(b"\n", agents_raw.replace(b"\r\n", b""))
        self.assertIn(b"docs/.agent-archive/INDEX.md", agents_raw)
        self.assertIn(b"\r\n", gitignore_raw)
        self.assertNotIn(b"\n", gitignore_raw.replace(b"\r\n", b""))
        self.assertIn(b"docs/.agent-archive/\r\n", gitignore_raw)

        # Combining --remove with --gitignore fails explicitly instead of silently ignoring --gitignore
        self.run_cli(
            "setup-rules",
            "--target",
            str(repo2_agents),
            "--remove",
            "--gitignore",
            expect_ok=False,
        )

    def test_standalone_skill_isolation(self) -> None:
        """
        Verifies skills/task-archive/ works completely standalone with zero outer plugin files.
        """

        isolated_skill_dir = self.workspace / "isolated-skill"
        shutil.copytree(SCRIPT_PATH.parent.parent, isolated_skill_dir)
        isolated_script = isolated_skill_dir / "scripts" / "task_archive.py"
        isolated_root = self.workspace / "isolated-project" / ".agent-archive"

        init_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(isolated_script),
                "init",
                "--root",
                str(isolated_root),
                "--slug",
                "solo-check",
                "--title",
                "Standalone skill check",
                "--status",
                "in_progress",
                "--date",
                "2026-12-01",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("TASK_ID=20261201_solo-check", init_proc.stdout)

        doctor_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(isolated_script),
                "doctor",
                "--root",
                str(isolated_root),
                "--today",
                "2026-12-02",
                "--strict",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("SCANNED_TASKS=1", doctor_proc.stdout)
        self.assertIn("FINDINGS=0", doctor_proc.stdout)

        # Standalone skill folder also bundles locales/ and supports non-English built-in locales
        ja_root = self.workspace / "isolated-ja" / ".agent-archive"
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(isolated_script),
                "init",
                "--root",
                str(ja_root),
                "--lang",
                "ja-JP",
                "--slug",
                "ja-solo",
                "--title",
                "単体テスト",
                "--status",
                "in_progress",
                "--date",
                "2026-12-01",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        ja_index = (ja_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("# タスクアーカイブ索引", ja_index)

    def test_all_builtin_locales_parity_and_end_to_end(self) -> None:
        """
        Verifies all 10 built-in locale catalogs match the English schema, placeholder keys,
        alias normalization, and render cleanly across init, index, setup-rules, and doctor.
        """

        import importlib.util
        import string

        spec = importlib.util.spec_from_file_location("task_archive_mod", SCRIPT_PATH)
        assert spec is not None and spec.loader is not None
        ta = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = ta
        try:
            spec.loader.exec_module(ta)
        finally:
            sys.modules.pop(spec.name, None)

        base = ta.LOCALES["en"]
        formatter = string.Formatter()
        baseline_langs = {"en", "zh", "zh-tw", "ja", "ko", "es", "fr", "de", "pt", "ru"}
        self.assertTrue(
            baseline_langs.issubset(set(ta.BUILTIN_LANGS)),
            f"Missing baseline languages in BUILTIN_LANGS: {ta.BUILTIN_LANGS}",
        )
        disk_locale_stems = {path.stem for path in ta.LOCALES_DIR.glob("*.json")}
        self.assertEqual(
            disk_locale_stems,
            set(ta.BUILTIN_LANGS) - {"en"},
            "External locales/*.json files must match BUILTIN_LANGS minus en",
        )

        # Verify regional and alias language tag normalization
        alias_cases = {
            "zh-CN": "zh",
            "zh_Hans": "zh",
            "zh-TW": "zh-tw",
            "zh-HK": "zh-tw",
            "zh-Hant-TW": "zh-tw",
            "ja-JP": "ja",
            "jp": "ja",
            "ko-KR": "ko",
            "kr": "ko",
            "es-MX": "es",
            "fr-CA": "fr",
            "de-AT": "de",
            "pt-BR": "pt",
            "ru-RU": "ru",
        }
        for raw_tag, expected_code in alias_cases.items():
            self.assertEqual(ta.normalize_lang_code(raw_tag), expected_code, raw_tag)

        # Reject path-traversal or punctuation-polluted language codes cleanly
        for bad_lang in ("../../evil", "../zh", "en/zh", "ja;rm"):
            self.assertEqual(ta.normalize_lang_code(bad_lang), "", bad_lang)

        # Verify regional/case-variant overrides keys (for example zh-TW) merge on top of built-in locales
        override_root = self.workspace / "override_alias_arch" / ".agent-archive"
        override_root.mkdir(parents=True)
        (override_root / "config.json").write_text(
            json.dumps(
                {
                    "lang": "zh-TW",
                    "overrides": {
                        "zh-TW": {
                            "index_title": "自訂繁中索引",
                        }
                    },
                },
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        self.run_cli(
            "init",
            "--root",
            str(override_root),
            "--slug",
            "tw-override",
            "--title",
            "繁中覆寫測試",
            "--status",
            "in_progress",
            "--date",
            "2026-12-01",
        )
        tw_index = (override_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("# 自訂繁中索引", tw_index)
        self.assertIn("## 進行中、待確認與阻塞", tw_index)

        # Validate exact schema and placeholder parity for every external locale JSON file
        for lang in ta.BUILTIN_LANGS:
            if lang == "en":
                continue

            locale_file = ta.LOCALES_DIR / f"{lang}.json"
            self.assertTrue(locale_file.is_file(), f"Missing locale file: {locale_file}")
            raw_pack = json.loads(locale_file.read_text(encoding="utf-8"))
            self.assertEqual(set(raw_pack.keys()), set(base.keys()), f"Key mismatch in {lang}.json")
            self.assertEqual(set(raw_pack["task_status"].keys()), set(base["task_status"].keys()), lang)
            self.assertEqual(set(raw_pack["task_type"].keys()), set(base["task_type"].keys()), lang)
            self.assertEqual(set(raw_pack["record_kind"].keys()), set(base["record_kind"].keys()), lang)
            self.assertEqual(set(raw_pack["session_status"].keys()), set(base["session_status"].keys()), lang)
            self.assertEqual(len(raw_pack["index_headers"]), 6, lang)
            self.assertEqual(len(raw_pack["index_goal_headers"]), 6, lang)
            self.assertEqual(len(raw_pack["sessions_headers"]), 6, lang)

            for key, base_val in base.items():
                if isinstance(base_val, str):
                    self.assertIsInstance(raw_pack[key], str, f"{lang}.{key}")
                    self.assertTrue(raw_pack[key].strip(), f"Empty string {lang}.{key}")
                    base_fields = {f for _, f, _, _ in formatter.parse(base_val) if f is not None}
                    pack_fields = {f for _, f, _, _ in formatter.parse(raw_pack[key]) if f is not None}
                    self.assertEqual(pack_fields, base_fields, f"Placeholder mismatch in {lang}.{key}")

            # End-to-end CLI smoke test for every built-in language
            lang_root = self.workspace / f"arch_{lang}" / ".agent-archive"
            self.run_cli(
                "init",
                "--root",
                str(lang_root),
                "--lang",
                lang,
                "--slug",
                f"smoke-{lang}",
                "--title",
                f"Smoke test {lang}",
                "--status",
                "in_progress",
                "--agent",
                "Codex",
                "--date",
                "2026-12-01",
            )
            index_text = (lang_root / "INDEX.md").read_text(encoding="utf-8")
            self.assertIn(f"# {raw_pack['index_title']}", index_text)

            rules_file = self.workspace / f"arch_{lang}" / "AGENTS.md"
            self.run_cli("setup-rules", "--target", str(rules_file), "--root", str(lang_root))
            self.assertIn(raw_pack["rules_line_1"].format(root=".agent-archive"), rules_file.read_text(encoding="utf-8"))

            doc_proc = self.run_cli("doctor", "--root", str(lang_root), "--today", "2026-12-02", "--strict")
            self.assertIn("FINDINGS=0", doc_proc.stdout)

    def test_multilingual_readme_links_and_switcher_integrity(self) -> None:
        """
        Verifies all 10 README translations exist and every relative Markdown link resolves.
        """

        import re

        plugin_root = SCRIPT_PATH.parent.parent.parent.parent
        readme_lang_map = [
            (plugin_root / "README.md", "en"),
            (plugin_root / "docs" / "README.zh-CN.md", "zh"),
            (plugin_root / "docs" / "README.zh-TW.md", "zh-tw"),
            (plugin_root / "docs" / "README.ja.md", "ja"),
            (plugin_root / "docs" / "README.ko.md", "ko"),
            (plugin_root / "docs" / "README.es.md", "es"),
            (plugin_root / "docs" / "README.fr.md", "fr"),
            (plugin_root / "docs" / "README.de.md", "de"),
            (plugin_root / "docs" / "README.pt.md", "pt"),
            (plugin_root / "docs" / "README.ru.md", "ru"),
        ]
        self.assertFalse((plugin_root / "README.zh-CN.md").exists())

        import importlib.util

        spec = importlib.util.spec_from_file_location("task_archive_readme_check", SCRIPT_PATH)
        assert spec is not None and spec.loader is not None
        ta = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = ta
        try:
            spec.loader.exec_module(ta)
        finally:
            sys.modules.pop(spec.name, None)

        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        img_re = re.compile(r'<img\s+[^>]*src="([^"]+)"')
        for md_file, lang_code in readme_lang_map:
            self.assertTrue(md_file.is_file(), f"Missing README: {md_file}")
            text = md_file.read_text(encoding="utf-8")
            self.assertIn("English", text)
            self.assertIn("简体中文", text)
            self.assertIn("Русский", text)
            expected_footer = ta.load_builtin_locale(lang_code)["hook_footer"].format(root_name=".agent-archive")
            self.assertIn(expected_footer, text, f"Stale hook_footer preview in {md_file}")
            img_matches = list(img_re.finditer(text))
            self.assertGreaterEqual(len(img_matches), 1, f"Missing logo img in {md_file}")
            for img_match in img_matches:
                img_target = img_match.group(1).strip()
                resolved_img = (md_file.parent / img_target).resolve()
                self.assertTrue(resolved_img.is_file(), f"Broken logo '{img_target}' in {md_file}")

            for match in link_re.finditer(text):
                target = match.group(1).strip()
                if target.startswith(("http://", "https://", "#")):
                    continue

                resolved = (md_file.parent / target).resolve()
                self.assertTrue(resolved.exists(), f"Broken link '{target}' in {md_file}")

        # Verify plugin manifests reference existing logo assets and share the same release version
        root_manifest = json.loads((plugin_root / "plugin.json").read_text(encoding="utf-8"))
        claude_manifest = json.loads((plugin_root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        marketplace_manifest = json.loads(
            (plugin_root / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
        )
        codex_manifest = json.loads((plugin_root / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
        cursor_manifest = json.loads((plugin_root / ".cursor-plugin" / "plugin.json").read_text(encoding="utf-8"))
        skill_text = (plugin_root / "skills" / "task-archive" / "SKILL.md").read_text(encoding="utf-8")

        expected_version = root_manifest["version"]
        self.assertEqual(claude_manifest["version"], expected_version)
        self.assertEqual(marketplace_manifest["metadata"]["version"], expected_version)
        self.assertEqual(marketplace_manifest["plugins"][0]["version"], expected_version)
        self.assertEqual(codex_manifest["version"], expected_version)
        self.assertEqual(cursor_manifest["version"], expected_version)
        self.assertIn(f'version: "{expected_version}"', skill_text)

        self.assertTrue((plugin_root / root_manifest["logo"]).is_file())
        self.assertTrue((plugin_root / codex_manifest["interface"]["logo"]).is_file())
        self.assertTrue((plugin_root / codex_manifest["interface"]["composerIcon"]).is_file())
        self.assertTrue((plugin_root / cursor_manifest["logo"]).is_file())
        self.assertTrue((plugin_root / cursor_manifest["hooks"]).is_file())
        self.assertTrue(set(cursor_manifest["author"].keys()).issubset({"name", "email"}))
        self.assertTrue((plugin_root / "CHANGELOG.md").is_file())
        self.assertTrue((plugin_root / "CONTRIBUTING.md").is_file())

    def test_security_and_resilience_regressions(self) -> None:
        """
        Verifies path-traversal/ADS/reserved-name guards, config override type safety,
        non-dict sessions validation, .mdc removal safety, bracket/angle/paren link scanning,
        unreadable-doc doctor resilience, anchor offset handling, and subdirectory setup-rules.
        """

        # 1. init rejects blank title and ignores whitespace-only --lang
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "blank-title",
            "--title",
            "   ",
            "--date",
            "2026-12-01",
            expect_ok=False,
        )
        self.assertFalse((self.archive_root / "tasks" / "20261201_blank-title").exists())

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "base-sec",
            "--title",
            "Security baseline",
            "--lang",
            "   ",
            "--status",
            "in_progress",
            "--date",
            "2026-12-01",
        )
        self.assertFalse((self.archive_root / "config.json").exists())
        task_id = "20261201_base-sec"
        task_dir = self.archive_root / "tasks" / task_id

        # 2. Path traversal, drive-relative paths, NTFS ADS, trailing dots, and reserved names rejected
        src_dir = self.workspace / "sec_src"
        src_dir.mkdir()
        sample = src_dir / "sample.txt"
        sample.write_text("payload\n", encoding="utf-8")

        for bad_task in ("", "   ", "Z:escape", "C:escape", "bad:ads", "CON", "NUL"):
            res = self.run_cli(
                "set-status",
                "--root",
                str(self.archive_root),
                "--task",
                bad_task,
                "--status",
                "done",
                expect_ok=False,
            )
            self.assertNotIn("Traceback", res.stderr)

        for bad_name in ("Z:pwned.txt", "C:pwned.txt", "safe.txt:ads", "trail_dot.", "CON.txt", "NUL", "bad*?.txt"):
            res = self.run_cli(
                "collect",
                "--root",
                str(self.archive_root),
                "--task",
                task_id,
                "--from",
                str(sample),
                "--name",
                bad_name,
                expect_ok=False,
            )
            self.assertNotIn("Traceback", res.stderr)

        # Existing directory collision at destination is rejected cleanly without Traceback
        collide_dir = task_dir / "evidence" / "reports" / "collide_dir"
        collide_dir.mkdir(parents=True)
        src_collide = src_dir / "collide_dir"
        src_collide.write_text("file\n", encoding="utf-8")
        collide_res = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(src_collide),
            "--overwrite",
            expect_ok=False,
        )
        self.assertNotIn("Traceback", collide_res.stderr)

        # 3. Malformed config.json overrides and non-string lang never crash CLI
        (self.archive_root / "config.json").write_text(
            json.dumps(
                {
                    "lang": None,
                    "overrides": {
                        "en": {
                            "task_status": "bad",
                            "index_headers": "bad",
                            "index_subtitle": "Bad {unknown_placeholder}",
                        }
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )
        idx_res = self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-01")
        self.assertNotIn("Traceback", idx_res.stderr)

        # 4. Brackets in filenames are escaped by collect and parsed accurately by link scanner
        bracket_src = src_dir / "report[1].txt"
        paren_src = src_dir / "a(1).txt"
        angle_src = src_dir / "a (1).txt"
        for p in (bracket_src, paren_src, angle_src):
            p.write_text("ok\n", encoding="utf-8")

        col_bracket = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(bracket_src),
            "--from",
            str(paren_src),
            "--from",
            str(angle_src),
        )
        self.assertIn(r"EVIDENCE_LINK=[report\[1\].txt](evidence/reports/report%5B1%5D.txt)", col_bracket.stdout)

        task_md = task_dir / "TASK.md"
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + "\n- [report\\[1\\].txt](evidence/reports/report%5B1%5D.txt)\n"
            + "- [p](<evidence/reports/a (1).txt>)\n"
            + "- [n](evidence/reports/a(1).txt)\n"
            + "- See https://example.com/tmp/docs\n"
            + "- [report[1].txt](evidence/reports/missing-bracket.txt)\n",
            encoding="utf-8",
        )
        scan_res = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=1", scan_res.stdout)
        self.assertIn("missing-bracket.txt", scan_res.stdout)
        self.assertNotIn("https://example.com/tmp/docs", scan_res.stdout)
        self.assertNotIn("[temp_path]", scan_res.stdout)

        # 5. Leading orphan end marker does not break sync_task_header or duplicate setup-rules block
        task_md.write_text("<!-- task-archive:header:end -->\n" + task_md.read_text(encoding="utf-8"), encoding="utf-8")
        sync_res = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "blocked",
            "--date",
            "2026-12-03",
        )
        self.assertIn("HEADER_SYNCED=True", sync_res.stdout)
        self.assertIn("`blocked`", task_md.read_text(encoding="utf-8"))

        # Conflicting --session-status active + --close-sessions and blank log-session/log-change rejected
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--session-summary",
            "Finishing up",
            "--session-status",
            "active",
            "--close-sessions",
            expect_ok=False,
        )
        self.run_cli("log-session", "--root", str(self.archive_root), "--task", task_id, "--summary", "   ", expect_ok=False)
        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "   ",
            "--summary",
            "ok",
            expect_ok=False,
        )

        # 6. Non-dict sessions, mismatched id, invalid ISO date, null module/summary, and non-UTF8 doc handled gracefully
        bad_sessions_dir = self.archive_root / "tasks" / "20261202_bad-sess"
        bad_sessions_dir.mkdir(parents=True)
        (bad_sessions_dir / "meta.json").write_text(
            json.dumps(
                {
                    "id": "20261202_bad-sess",
                    "title": "Bad sessions",
                    "status": "in_progress",
                    "created_at": "2026-12-02",
                    "updated_at": "2026-12-02",
                    "sessions": ["not-a-dict"],
                }
            )
            + "\n",
            encoding="utf-8",
        )

        mismatch_dir = self.archive_root / "tasks" / "20261202_real-folder"
        mismatch_dir.mkdir(parents=True)
        (mismatch_dir / "meta.json").write_text(
            json.dumps(
                {
                    "id": "20261202_wrong-id",
                    "title": "Mismatch Folder",
                    "status": "in_progress",
                    "module": None,
                    "summary": None,
                    "created_at": "not-a-date",
                    "updated_at": "2026-12-02",
                    "sessions": [],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (mismatch_dir / "TASK.md").write_bytes(b"\xff\xfe invalid utf8")

        # search outputs actual folder name and does not match JSON null as "None"
        search_real = self.run_cli("search", "Mismatch", "--root", str(self.archive_root))
        self.assertIn("tasks/20261202_real-folder/TASK.md", search_real.stdout)
        search_none = self.run_cli("search", "--module", "none", "--root", str(self.archive_root))
        self.assertIn("MATCHES=0", search_none.stdout)

        # doctor reports all issues without aborting on non-UTF8 TASK.md
        doc_res = self.run_cli("doctor", "--root", str(self.archive_root), "--today", "2026-12-03", "--strict", expect_ok=False)
        self.assertIn("SCANNED_TASKS=2", doc_res.stdout)
        self.assertIn("20261202_bad-sess", doc_res.stdout)
        self.assertIn("20261202_real-folder", doc_res.stdout)
        self.assertIn("unreadable_doc", doc_res.stdout)
        self.assertIn("not-a-date", doc_res.stdout)

        # 7. setup-rules preserves horizontal-rule / custom-frontmatter .mdc files, handles orphan end marker,
        #    and resolves default --root relative to target repo when invoked from a subdirectory
        subrepo = self.workspace / "subrepo"
        subapp = subrepo / "packages" / "app"
        subapp.mkdir(parents=True)
        (subrepo / ".agent-archive").mkdir(parents=True)
        (subrepo / ".agent-archive" / "config.json").write_text('{"lang": "zh"}\n', encoding="utf-8")

        sub_agents = subrepo / "AGENTS.md"
        sub_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPT_PATH),
                "setup-rules",
                "--target",
                str(sub_agents),
            ],
            cwd=str(subapp),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("RULES_ACTION=created", sub_proc.stdout)
        sub_agents_text = sub_agents.read_text(encoding="utf-8")
        self.assertIn("`.agent-archive/INDEX.md`", sub_agents_text)
        self.assertNotIn("packages/app", sub_agents_text)
        self.assertIn("开始排查", sub_agents_text)

        # Orphan end marker before valid block updates in place instead of appending a second block
        sub_agents.write_text("<!-- task-archive:rules:end -->\n" + sub_agents_text, encoding="utf-8")
        sub_update = self.run_cli("setup-rules", "--target", str(sub_agents), "--lang", "en")
        self.assertIn("RULES_ACTION=updated", sub_update.stdout)
        self.assertEqual(sub_agents.read_text(encoding="utf-8").count("<!-- task-archive:rules:start -->"), 1)

        # .mdc with horizontal rule (----) or custom frontmatter is NOT deleted on --remove
        hr_mdc = subrepo / ".cursor" / "rules" / "hr.mdc"
        custom_mdc = subrepo / ".cursor" / "rules" / "custom.mdc"
        hr_mdc.parent.mkdir(parents=True, exist_ok=True)
        hr_mdc.write_text("----\nImportant user rule!\n---\n", encoding="utf-8")
        custom_mdc.write_text("---\ndescription: Custom rule\nglobs: [\"src/**/*.ts\"]\nalwaysApply: false\n---\n", encoding="utf-8")
        self.run_cli("setup-rules", "--target", str(hr_mdc))
        self.run_cli("setup-rules", "--target", str(custom_mdc))
        hr_rm = self.run_cli("setup-rules", "--target", str(hr_mdc), "--remove")
        custom_rm = self.run_cli("setup-rules", "--target", str(custom_mdc), "--remove")
        self.assertIn("RULES_ACTION=removed\n", hr_rm.stdout)
        self.assertIn("RULES_ACTION=removed\n", custom_rm.stdout)
        self.assertTrue(hr_mdc.is_file())
        self.assertIn("Important user rule!", hr_mdc.read_text(encoding="utf-8"))
        self.assertTrue(custom_mdc.is_file())
        self.assertIn("Custom rule", custom_mdc.read_text(encoding="utf-8"))

    def test_bom_multiline_escaping_and_doctor_edge_cases(self) -> None:
        """
        Verifies UTF-8 BOM handling, orphan SESSIONS end marker safety, multi-line Markdown sanitization,
        upfront validation before side effects, Markdown link/cell/backtick escaping, 0-byte CHANGELOG
        recovery, CRLF preservation, and expanded doctor schema checks.
        """

        # 1. Upfront validation aborts before writing config.json
        bad_idx_root = self.workspace / "bad_idx_arch"
        self.run_cli(
            "index",
            "--root",
            str(bad_idx_root),
            "--lang",
            "zh",
            "--save-config",
            "--today",
            "not-a-date",
            expect_ok=False,
        )
        self.assertFalse((bad_idx_root / "config.json").exists())

        self.run_cli(
            "index",
            "--root",
            str(bad_idx_root),
            "--lang",
            "../../evil",
            "--save-config",
            "--today",
            "2026-12-01",
            expect_ok=False,
        )
        self.assertFalse((bad_idx_root / "config.json").exists())

        self.run_cli(
            "init",
            "--root",
            str(bad_idx_root),
            "--slug",
            "bad-lang",
            "--title",
            "Bad lang init",
            "--lang",
            "../../evil",
            "--date",
            "2026-12-01",
            expect_ok=False,
        )
        self.assertFalse((bad_idx_root / "config.json").exists())

        # 2. UTF-8 BOM config.json is respected and preserved on --save-config
        self.archive_root.mkdir(parents=True, exist_ok=True)
        (self.archive_root / "config.json").write_bytes(
            b"\xef\xbb\xbf"
            + json.dumps({"lang": "ja", "stale_days": 14, "overrides": {"ja": {"index_title": "カスタム索引"}}}).encode("utf-8")
        )
        self.run_cli(
            "index",
            "--root",
            str(self.archive_root),
            "--stale-days",
            "10",
            "--save-config",
            "--today",
            "2026-12-01",
        )
        saved_cfg = json.loads((self.archive_root / "config.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(saved_cfg["lang"], "ja")
        self.assertEqual(saved_cfg["stale_days"], 10)
        self.assertEqual(saved_cfg["overrides"]["ja"]["index_title"], "カスタム索引")
        self.assertIn("# カスタム索引", (self.archive_root / "INDEX.md").read_text(encoding="utf-8"))

        # Reset config.json to English for the remaining assertions
        (self.archive_root / "config.json").write_text('{"lang": "en", "stale_days": 7}\n', encoding="utf-8")

        # 3. Multi-line fields & Markdown escaping (brackets, pipes, backslashes, backticks)
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "escape-demo",
            "--title",
            "Fix [Auth] | A\\B\n## Injected Heading",
            "--module",
            "Core\nSubMod",
            "--summary",
            "Line1\n## Injected",
            "--agent",
            "Codex",
            "--session-id",
            "sess`with`ticks",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_escape-demo"
        task_dir = self.archive_root / "tasks" / task_id

        # Rewrite meta.json with UTF-8 BOM to verify BOM meta.json loading
        meta_bytes = (task_dir / "meta.json").read_bytes()
        (task_dir / "meta.json").write_bytes(b"\xef\xbb\xbf" + meta_bytes)

        # Add standalone root file containing square brackets
        (self.archive_root / "notes[1].md").write_text("hi\n", encoding="utf-8")

        self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-02")
        index_text = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn(r"[Fix \[Auth\] \| A\\B ## Injected Heading](tasks/20261201_escape-demo/TASK.md)", index_text)
        self.assertIn(r"- [notes\[1\].md](notes%5B1%5D.md) (file)", index_text)

        # Backtick session_id uses double-backtick fence in SESSIONS.md
        sessions_text = (task_dir / "SESSIONS.md").read_text(encoding="utf-8")
        self.assertIn("``sess`with`ticks``", sessions_text)
        self.assertNotIn("\n## Injected Heading", sessions_text)

        # 4. Orphan SESSIONS.md end marker before start does not duplicate table across updates
        sessions_path = task_dir / "SESSIONS.md"
        sessions_path.write_bytes(
            (
                "<!-- task-archive:sessions:end -->\r\n"
                + sessions_text.replace("\n", "\r\n")
                + "\r\n## Manual Notes\r\n\r\nKeep me.\r\n"
            ).encode("utf-8")
        )
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "Cursor",
            "--session-id",
            "`edge`",
            "--summary",
            "Second pass",
            "--date",
            "2026-12-02",
        )
        sessions_raw = sessions_path.read_bytes()
        self.assertIn(b"\r\n", sessions_raw)
        updated_sessions = sessions_raw.decode("utf-8")
        self.assertEqual(updated_sessions.count("<!-- task-archive:sessions:start -->"), 1)
        self.assertEqual(updated_sessions.count("<!-- task-archive:sessions:end -->"), 1)
        self.assertIn("## Manual Notes", updated_sessions)
        self.assertIn("`` `edge` ``", updated_sessions)

        # 5. 0-byte CHANGELOG.md re-initializes cleanly, multi-line log-change stays single-line, CRLF preserved
        changelog_path = task_dir / "CHANGELOG.md"
        changelog_path.write_bytes(b"")
        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "Rev 2\n## Sneaky",
            "--summary",
            "Part 1\nPart 2",
            "--reason",
            "Why 1\nWhy 2",
            "--verification",
            "Check 1\nCheck 2",
            "--date",
            "2026-12-02",
        )
        changelog_text = changelog_path.read_text(encoding="utf-8")
        self.assertTrue(changelog_text.startswith("# "))
        self.assertIn("## 2026-12-02 - Rev 2 ## Sneaky\n", changelog_text)
        self.assertIn("- **Changes**: Part 1 Part 2\n", changelog_text)
        self.assertIn("- **Reason and Decision**: Why 1 Why 2\n", changelog_text)
        self.assertIn("- **Verification**: Check 1 Check 2\n", changelog_text)

        # CRLF preservation on TASK.md header sync
        task_md = task_dir / "TASK.md"
        task_md.write_bytes(task_md.read_text(encoding="utf-8").replace("\n", "\r\n").encode("utf-8"))
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "blocked",
            "--date",
            "2026-12-03",
        )
        self.assertIn(b"\r\n", task_md.read_bytes())

        # 6. setup-rules & .gitignore with UTF-8 BOM and duplicated managed blocks
        bom_repo = self.workspace / "bom_repo"
        bom_repo.mkdir()
        bom_agents = bom_repo / "AGENTS.md"
        self.run_cli("setup-rules", "--target", str(bom_agents))
        block_content = bom_agents.read_text(encoding="utf-8")
        bom_agents.write_bytes(b"\xef\xbb\xbf" + (block_content + "\n" + block_content).encode("utf-8"))
        rm_agents = self.run_cli("setup-rules", "--target", str(bom_agents), "--remove")
        self.assertIn("RULES_ACTION=removed_file", rm_agents.stdout)
        self.assertFalse(bom_agents.exists())

        bom_mdc = bom_repo / ".cursor" / "rules" / "task-archive.mdc"
        self.run_cli("setup-rules", "--target", str(bom_mdc))
        bom_mdc.write_bytes(b"\xef\xbb\xbf" + bom_mdc.read_bytes())
        rm_mdc = self.run_cli("setup-rules", "--target", str(bom_mdc), "--remove")
        self.assertIn("RULES_ACTION=removed_file", rm_mdc.stdout)
        self.assertFalse(bom_mdc.exists())

        bom_gi = bom_repo / ".gitignore"
        bom_gi.write_bytes(b"\xef\xbb\xbf.agent-archive/\r\nnode_modules/\r\n")
        gi_proc = self.run_cli("setup-rules", "--target", str(bom_agents), "--gitignore")
        self.assertIn("GITIGNORE_ACTION=unchanged", gi_proc.stdout)
        self.assertEqual(bom_gi.read_text(encoding="utf-8-sig").count(".agent-archive/"), 1)

        # 7. doctor detects corrupt config.json, created_at > updated_at, invalid tags/refs, bad session
        bad_doc_root = self.workspace / "doctor_edge_arch"
        bad_task = bad_doc_root / "tasks" / "20261205_schema-bad"
        bad_task.mkdir(parents=True)
        (bad_doc_root / "config.json").write_bytes(b"\xff\xfe invalid utf8")
        (bad_task / "meta.json").write_text(
            json.dumps(
                {
                    "id": "20261205_schema-bad",
                    "title": "Schema edge",
                    "status": "in_progress",
                    "created_at": "2026-12-10",
                    "updated_at": "2026-12-05",
                    "tags": "not-a-list",
                    "refs": 12345,
                    "sessions": [{"session_id": "", "status": "bogus"}],
                }
            )
            + "\n",
            encoding="utf-8",
        )
        # Non-UTF-8 config.json must not crash index or doctor
        self.run_cli("index", "--root", str(bad_doc_root), "--today", "2026-12-05")
        doc_edge = self.run_cli(
            "doctor",
            "--root",
            str(bad_doc_root),
            "--today",
            "2026-12-05",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("[invalid_config] config.json", doc_edge.stdout)
        self.assertIn("created_at (2026-12-10) is later than updated_at (2026-12-05)", doc_edge.stdout)
        self.assertIn("`tags`", doc_edge.stdout)
        self.assertIn("`refs`", doc_edge.stdout)
        self.assertIn("unsupported status `bogus`", doc_edge.stdout)

    def test_link_scanner_bom_inline_code_backslash_and_quoted_title(self) -> None:
        """
        Verifies UTF-8 BOM first-line fence handling, inline code skipping, file:///tmp dedup,
        backslash relative link detection, and quoted link titles with unbalanced parentheses.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "scanner-edges",
            "--title",
            "Link scanner edge cases",
            "--status",
            "in_progress",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_scanner-edges"
        task_dir = self.archive_root / "tasks" / task_id
        reports_dir = task_dir / "evidence" / "reports"
        reports_dir.mkdir(parents=True)
        (reports_dir / "a.txt").write_text("ok\n", encoding="utf-8")
        (reports_dir / "user's_log.txt").write_text("ok\n", encoding="utf-8")

        # 1. UTF-8 BOM + code fence on line 1 must not invert fence state
        task_md = task_dir / "TASK.md"
        task_md.write_bytes(
            b"\xef\xbb\xbf"
            + (
                "```sh\n"
                "python /tmp/inside-fence.py\n"
                "```\n"
                "Real leak: /tmp/outside-fence.py\n"
            ).encode("utf-8")
        )
        bom_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=1", bom_proc.stdout)
        self.assertIn("TASK.md:4", bom_proc.stdout)
        self.assertNotIn("TASK.md:2", bom_proc.stdout)

        # 2. Inline code spans, apostrophe filenames, file:///tmp dedup, backslash links, and quoted titles
        task_md.write_text(
            "# Scanner Checks\n\n"
            "- Code: `handlers[event](payload)` and `[label](evidence/reports/demo.json)`\n"
            "- Apostrophe link: [log](evidence/reports/user's_log.txt)\n"
            "- Temp file URI: [temp](file:///tmp/report.json)\n"
            "- Backslash link: [win](evidence\\reports\\a.txt)\n"
            "- Quoted title: [ok](evidence/reports/a.txt \"see (note\") and [bad](evidence/reports/missing.txt)\n",
            encoding="utf-8",
        )
        edge_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=3", edge_proc.stdout)
        self.assertIn("[temp_path] TASK.md:5", edge_proc.stdout)
        self.assertNotIn("[external_absolute] TASK.md:5", edge_proc.stdout)
        self.assertIn("[backslash_relative] TASK.md:6", edge_proc.stdout)
        self.assertIn("[broken_relative] TASK.md:7 (evidence/reports/missing.txt)", edge_proc.stdout)
        self.assertNotIn("payload", edge_proc.stdout)
        self.assertNotIn("demo.json", edge_proc.stdout)
        self.assertNotIn("user's_log.txt", edge_proc.stdout)

    def test_date_monotonicity_lang_validation_multiline_and_relative_setup_rules(self) -> None:
        """
        Verifies monotonic --date rules, consistent --lang validation across subcommands,
        UUID trailing-newline and multiline sanitization, cross-cwd relative setup-rules,
        and Antigravity root plugin.json schema hygiene.
        """

        # 1. Monotonic --date: reject earlier than created_at; keep updated_at & INDEX date on backfill
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "date-guard",
            "--title",
            "Date monotonicity test",
            "--status",
            "in_progress",
            "--date",
            "2026-12-05",
        )
        task_id = "20261205_date-guard"
        task_dir = self.archive_root / "tasks" / task_id

        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "Too early",
            "--summary",
            "Before creation",
            "--date",
            "2026-12-01",
            expect_ok=False,
        )

        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-08",
        )
        self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--title",
            "Backfilled middle change",
            "--summary",
            "Added retroactive note",
            "--date",
            "2026-12-06",
        )
        meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["updated_at"], "2026-12-08")
        self.assertIn("Reference date: 2026-12-08", (self.archive_root / "INDEX.md").read_text(encoding="utf-8"))

        # Backfilling an older new task must not rewind INDEX.md reference date earlier than 2026-12-08
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "older-task",
            "--title",
            "Older historical task",
            "--status",
            "done",
            "--date",
            "2026-12-02",
        )
        self.assertIn("Reference date: 2026-12-08", (self.archive_root / "INDEX.md").read_text(encoding="utf-8"))

        # 2. Invalid --lang is rejected consistently across subcommands
        for sub_args in (
            ("search", "--root", str(self.archive_root), "--lang", "../../evil"),
            ("doctor", "--root", str(self.archive_root), "--lang", "../../evil"),
            ("set-status", "--root", str(self.archive_root), "--task", task_id, "--status", "in_progress", "--lang", "../../evil"),
            ("setup-rules", "--target", str(self.workspace / "BAD_LANG_AGENTS.md"), "--lang", "../../evil"),
        ):
            bad_lang_proc = self.run_cli(*sub_args, expect_ok=False)
            self.assertNotIn("Traceback", bad_lang_proc.stderr)

        # 3. Multiline --summary / --ref and UUID trailing newline stay single-line
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "multiline-clean",
            "--title",
            "Multiline guard",
            "--ref",
            "PR#10\nINJECTED",
            "--summary",
            "First line\n## Injected Heading",
            "--agent",
            "Antigravity",
            "--session-id",
            "11111111-2222-3333-4444-555555555555\n",
            "--date",
            "2026-12-08",
        )
        ml_dir = self.archive_root / "tasks" / "20261208_multiline-clean"
        self.assertNotIn("\n## Injected Heading", (ml_dir / "TASK.md").read_text(encoding="utf-8"))
        sessions_text = (ml_dir / "SESSIONS.md").read_text(encoding="utf-8")
        self.assertIn("[`11111111`](conversation://11111111-2222-3333-4444-555555555555)", sessions_text)
        self.assertNotIn("555555555555\n)", sessions_text)

        search_proc = self.run_cli("search", "INJECTED", "--root", str(self.archive_root))
        self.assertIn("meta.json:refs -> PR#10 INJECTED", search_proc.stdout)

        # 4. Cross-cwd setup-rules with relative --root reads target repo config.json
        repo_x = self.workspace / "repo_x"
        other_cwd = self.workspace / "other_cwd"
        (repo_x / "docs" / ".agent-archive").mkdir(parents=True)
        other_cwd.mkdir()
        (repo_x / "docs" / ".agent-archive" / "config.json").write_text('{"lang": "zh"}\n', encoding="utf-8")
        sr_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(SCRIPT_PATH),
                "setup-rules",
                "--target",
                str(repo_x / "AGENTS.md"),
                "--root",
                "docs/.agent-archive",
                "--dry-run",
            ],
            cwd=str(other_cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("docs/.agent-archive/INDEX.md", sr_proc.stdout)
        self.assertIn("开始排查", sr_proc.stdout)

        # 5. Root Antigravity plugin.json stays within documented top-level keys
        plugin_root = SCRIPT_PATH.parent.parent.parent.parent
        root_manifest = json.loads((plugin_root / "plugin.json").read_text(encoding="utf-8"))
        allowed_keys = {
            "name",
            "description",
            "logo",
            "suggestedPrompts",
            "displayName",
            "version",
            "author",
            "homepage",
            "repository",
            "disabled",
        }
        self.assertTrue(set(root_manifest.keys()).issubset(allowed_keys), f"Unexpected keys: {root_manifest.keys()}")

    def test_round1_cli_contract_session_dates_and_config_resilience(self) -> None:
        """
        Verifies init --session-status, collect --lang, checkpoint session-status derivation and
        summary fallback, negative stale_days write resilience, session date monotonicity + doctor
        validation, renamed-dir reporting, lingering session warning, and hidden-dir setup-rules.
        """

        # 1. init supports --session-status, handles blank --session-summary, and rejects active on closed task
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "bad-init-sess",
            "--title",
            "Bad closed active session",
            "--status",
            "done",
            "--agent",
            "Codex",
            "--session-status",
            "active",
            "--date",
            "2026-12-01",
            expect_ok=False,
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "r1-contract",
            "--title",
            "Round 1 CLI contract",
            "--status",
            "in_progress",
            "--summary",
            "Initial goal summary",
            "--agent",
            "Codex",
            "--session-id",
            "s-init",
            "--session-status",
            "superseded",
            "--session-summary",
            "   ",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_r1-contract"
        task_dir = self.archive_root / "tasks" / task_id
        meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sessions"][0]["status"], "superseded")
        self.assertEqual(meta["sessions"][0]["summary"], "Initial goal summary")

        # 2. Negative stale_days in config.json must not crash write commands after mutating disk
        (self.archive_root / "config.json").write_text(
            json.dumps({"lang": "en", "stale_days": -5}) + "\n",
            encoding="utf-8",
        )
        src_file = self.workspace / "raw_123.txt"
        src_file.write_text("log payload\n", encoding="utf-8")
        col_proc = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--lang",
            "zh",
            "--from",
            str(src_file),
            "--date",
            "2026-12-02",
        )
        self.assertIn("EVIDENCE_LINK=[raw_123.txt](evidence/reports/raw_123.txt)", col_proc.stdout)
        # Restore valid config.json
        (self.archive_root / "config.json").write_text(
            json.dumps({"lang": "en", "stale_days": 7}) + "\n",
            encoding="utf-8",
        )

        # 3. Session timestamp monotonicity: backfilled middle --date must not rewind session updated_at < started_at
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "Antigravity",
            "--session-id",
            "s-later",
            "--status",
            "active",
            "--summary",
            "Started on Dec 5",
            "--date",
            "2026-12-05",
        )
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "Antigravity",
            "--session-id",
            "s-later",
            "--status",
            "active",
            "--summary",
            "Backfill note on Dec 3",
            "--date",
            "2026-12-03",
        )
        meta_after_backfill = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        later_sess = [s for s in meta_after_backfill["sessions"] if s["session_id"] == "s-later"][0]
        self.assertEqual(later_sess["started_at"], "2026-12-05")
        self.assertEqual(later_sess["updated_at"], "2026-12-05")

        # 4. checkpoint supports --name / --module / --tags, derives closed session status, and falls back summary
        src_file2 = self.workspace / "tmp_capture.png"
        src_file2.write_bytes(b"\x89PNG\r\n\x1a\nimg")
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--session-id",
            "s-later",
            "--session-status",
            "active",
            "--session-summary",
            "Cannot stay active on done task",
            "--date",
            "2026-12-06",
            expect_ok=False,
        )
        cp_proc = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--module",
            "Core/CLI",
            "--tags",
            "hardening,v1",
            "--summary",
            "Closed with derived session status",
            "--agent",
            "Antigravity",
            "--session-id",
            "s-later",
            "--from",
            str(src_file2),
            "--name",
            "final-shot.png",
            "--date",
            "2026-12-06",
        )
        self.assertIn("EVIDENCE_LINK=![final-shot.png](evidence/screenshots/final-shot.png)", cp_proc.stdout)
        meta_closed = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta_closed["module"], "Core/CLI")
        self.assertEqual(meta_closed["tags"], ["hardening", "v1"])
        closed_sess = [s for s in meta_closed["sessions"] if s["session_id"] == "s-later"][0]
        self.assertEqual(closed_sess["status"], "done")
        self.assertEqual(closed_sess["summary"], "Closed with derived session status")

        # 5. set-status closing task without --close-sessions prints lingering_session warning
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "warn-linger",
            "--title",
            "Linger warning test",
            "--status",
            "in_progress",
            "--agent",
            "Codex",
            "--session-id",
            "s-open",
            "--date",
            "2026-12-06",
        )
        linger_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261206_warn-linger",
            "--status",
            "done",
            "--date",
            "2026-12-06",
        )
        self.assertIn("WARNING [lingering_session]", linger_proc.stdout)

        # 6. doctor flags reversed session dates and reports actual folder name for renamed tasks
        renamed_dir = self.archive_root / "tasks" / "20261206_warn-linger-renamed"
        (self.archive_root / "tasks" / "20261206_warn-linger").rename(renamed_dir)
        renamed_meta_path = renamed_dir / "meta.json"
        renamed_meta = json.loads(renamed_meta_path.read_text(encoding="utf-8"))
        renamed_meta["sessions"][0]["started_at"] = "2026-12-10"
        renamed_meta["sessions"][0]["updated_at"] = "2026-12-06"
        renamed_meta_path.write_text(json.dumps(renamed_meta, indent=2) + "\n", encoding="utf-8")

        search_renamed = self.run_cli("search", "Linger", "--root", str(self.archive_root))
        self.assertIn("] 20261206_warn-linger-renamed |", search_renamed.stdout)

        doc_renamed = self.run_cli("doctor", "--root", str(self.archive_root), "--today", "2026-12-07", "--strict", expect_ok=False)
        self.assertIn("[lingering_session] 20261206_warn-linger-renamed:", doc_renamed.stdout)
        self.assertIn("started_at=2026-12-10, updated_at=2026-12-06", doc_renamed.stdout)

        # 7. setup-rules resolves .claude/CLAUDE.md to repo root and formats {root} in rules_line_2
        claude_repo = self.workspace / "claude_repo"
        (claude_repo / "docs" / ".agent-archive").mkdir(parents=True)
        (claude_repo / "docs" / ".agent-archive" / "config.json").write_text('{"lang": "zh"}\n', encoding="utf-8")
        claude_rules = claude_repo / ".claude" / "CLAUDE.md"
        sr_claude = self.run_cli(
            "setup-rules",
            "--target",
            str(claude_rules),
            "--root",
            "docs/.agent-archive",
            "--gitignore",
        )
        self.assertIn(f"GITIGNORE_PATH={(claude_repo / '.gitignore').resolve()}", sr_claude.stdout)
        claude_text = claude_rules.read_text(encoding="utf-8")
        self.assertIn("`docs/.agent-archive/`", claude_text)
        self.assertIn("`/plan`", claude_text)

    def test_round2_adversarial_security_markdown_and_schema_hardening(self) -> None:
        """
        Verifies template-injection blocking, corrupt config.json save-config protection,
        UNC/nested-image/escaped-paren link checks, standalone-line anchor protection,
        malformed tags/refs resilience, GFM pipe-backslash escaping, strict YYYY-MM-DD dates,
        case-insensitive collect collision checks, and closed-task log-session derivation.
        """

        # 1. Malicious format_spec/conversion in config.json overrides is rejected cleanly
        self.archive_root.mkdir(parents=True, exist_ok=True)
        (self.archive_root / "tasks" / "20261209_broken-json").mkdir(parents=True)
        (self.archive_root / "tasks" / "20261209_broken-json" / "meta.json").write_text("{bad", encoding="utf-8")
        (self.archive_root / "config.json").write_text(
            json.dumps(
                {
                    "lang": "en",
                    "overrides": {
                        "en": {
                            "err_invalid_meta": "{error!s:{error.__traceback__.tb_frame.f_globals[os].environ}}",
                            "index_subtitle": "{today:9999999999}",
                            "index_headers": ["T|1", "S", "M", "R", "U", "Sum"],
                        }
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )
        idx_safe = self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-09")
        self.assertNotIn("environ(", idx_safe.stderr)
        idx_text = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("T\\|1", idx_text)
        self.assertIn("failed to parse meta.json:", idx_text)

        # Remove broken task and reset clean config.json
        shutil.rmtree(self.archive_root / "tasks" / "20261209_broken-json")
        (self.archive_root / "config.json").write_text('{"lang": "en", "stale_days": 7}\n', encoding="utf-8")

        # 2. index --save-config refuses to overwrite an existing syntactically broken config.json
        corrupt_root = self.workspace / "corrupt_cfg_root"
        corrupt_root.mkdir(parents=True)
        corrupt_payload = '{"lang": "zh", "overrides": {"zh": {"index_title": "Keep"}},}\n'
        (corrupt_root / "config.json").write_text(corrupt_payload, encoding="utf-8")
        self.run_cli(
            "index",
            "--root",
            str(corrupt_root),
            "--stale-days",
            "10",
            "--save-config",
            expect_ok=False,
        )
        self.assertEqual((corrupt_root / "config.json").read_text(encoding="utf-8"), corrupt_payload)

        # 3. Link scanner: UNC path -> external_absolute, nested image link detected, escaped parens accepted
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "r2-adv",
            "--title",
            "Round 2 adversarial",
            "--status",
            "in_progress",
            "--summary",
            r"Regex a\|b test",
            "--date",
            "2026-12-01",
        )
        task_id = "20261201_r2-adv"
        task_dir = self.archive_root / "tasks" / task_id
        reports_dir = task_dir / "evidence" / "reports"
        reports_dir.mkdir(parents=True)
        (reports_dir / "a(1).txt").write_text("ok\n", encoding="utf-8")

        # Verify GFM table cell escaping preserves literal backslash before pipe (a\\\|b)
        self.assertIn(r"Regex a\\\|b test", (self.archive_root / "INDEX.md").read_text(encoding="utf-8"))

        task_md = task_dir / "TASK.md"
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + "\n- [unc](<\\\\attacker.example\\share\\file.txt>)\n"
            + "- [nested](evidence/reports/a\\(1\\).txt)\n"
            + "- [![shot](evidence/screenshots/missing.png)](https://example.com)\n",
            encoding="utf-8",
        )
        scan_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-02",
        )
        self.assertIn("LINK_ISSUES=2", scan_proc.stdout)
        self.assertIn("[external_absolute]", scan_proc.stdout)
        self.assertIn("attacker.example", scan_proc.stdout)
        self.assertIn("[broken_relative]", scan_proc.stdout)
        self.assertIn("missing.png", scan_proc.stdout)
        self.assertNotIn("a(1).txt", scan_proc.stdout)

        # 4. Inline anchor comment text inside session summary does not duplicate SESSIONS.md across updates
        for idx_pass in range(2):
            self.run_cli(
                "log-session",
                "--root",
                str(self.archive_root),
                "--task",
                task_id,
                "--agent",
                "Codex",
                "--session-id",
                f"sess-anchor-{idx_pass}",
                "--summary",
                "Handle <!-- task-archive:sessions:end --> safely",
                "--date",
                "2026-12-02",
            )
        sessions_text = (task_dir / "SESSIONS.md").read_text(encoding="utf-8")
        standalone_ends = [line for line in sessions_text.splitlines() if line.strip() == "<!-- task-archive:sessions:end -->"]
        self.assertEqual(len(standalone_ends), 1)

        # Code-fenced rules markers inside AGENTS.md must not be hijacked by setup-rules
        fenced_agents = self.workspace / "FENCED_AGENTS.md"
        fenced_agents.write_text(
            "# Docs\n\n```markdown\n<!-- task-archive:rules:start -->\nexample\n<!-- task-archive:rules:end -->\n```\n",
            encoding="utf-8",
        )
        sr_fenced = self.run_cli("setup-rules", "--target", str(fenced_agents), "--lang", "en")
        self.assertIn("RULES_ACTION=appended", sr_fenced.stdout)
        fenced_after = fenced_agents.read_text(encoding="utf-8")
        self.assertIn("example", fenced_after)
        self.assertEqual(fenced_after.count("<!-- task-archive:rules:start -->"), 2)

        # 5. Case-only intra-batch collision is rejected across all OSes without --overwrite
        c1 = self.workspace / "case1"
        c2 = self.workspace / "case2"
        c1.mkdir()
        c2.mkdir()
        (c1 / "Report.txt").write_text("one\n", encoding="utf-8")
        (c2 / "report.txt").write_text("two\n", encoding="utf-8")
        self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(c1 / "Report.txt"),
            "--from",
            str(c2 / "report.txt"),
            expect_ok=False,
        )

        # 6. Malformed tags/refs elements and compact YYYYMMDD dates handled safely and flagged by doctor
        meta_path = task_dir / "meta.json"
        raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        raw_meta["tags"] = [{"nested": 1}, "ok-tag"]
        raw_meta["refs"] = [None, {"a": 1}, "PR#88"]
        raw_meta["updated_at"] = "20261203"
        meta_path.write_text(json.dumps(raw_meta, indent=2) + "\n", encoding="utf-8")

        doc_bad = self.run_cli("doctor", "--root", str(self.archive_root), "--today", "2026-12-09", "--strict", expect_ok=False)
        self.assertIn("`tags`", doc_bad.stdout)
        self.assertIn("`refs`", doc_bad.stdout)
        self.assertIn("20261203", doc_bad.stdout)

        # checkpoint --tags must not crash with TypeError even on dirty tags/refs in meta.json
        cp_clean = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--close-sessions",
            "--tags",
            "new-tag",
            "--date",
            "2026-12-03",
        )
        self.assertNotIn("Traceback", cp_clean.stderr)
        repaired_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(repaired_meta["tags"], ["ok-tag", "new-tag"])
        self.assertEqual(repaired_meta["refs"], ["PR#88"])

        # 7. log-session on closed task defaults to done and rejects explicit --status active
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "Codex",
            "--session-id",
            "s-closed-active",
            "--status",
            "active",
            "--summary",
            "Should fail",
            "--date",
            "2026-12-04",
            expect_ok=False,
        )
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--agent",
            "Codex",
            "--session-id",
            "s-closed-default",
            "--summary",
            "Post-close note",
            "--date",
            "2026-12-04",
        )
        closed_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        added_sess = [s for s in closed_meta["sessions"] if s["session_id"] == "s-closed-default"][0]
        self.assertEqual(added_sess["status"], "done")

    def test_round3_self_collect_case_rename_batch_overwrite_and_win_users_dedup(self) -> None:
        """
        Verifies in-place case rename on self-collect does not lose files, intra-batch case
        collision with --overwrite leaves one final file and matching link, Windows C:/Users/...
        paths are not double-flagged by UNIX_HOME_PATH_PATTERN, and setup-rules --remove
        preserves leading indentation below the removed block.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "r3-final",
            "--title",
            "Round 3 convergence",
            "--status",
            "in_progress",
            "--date",
            "2026-12-09",
        )
        task_id = "20261209_r3-final"
        task_dir = self.archive_root / "tasks" / task_id
        reports_dir = task_dir / "evidence" / "reports"
        reports_dir.mkdir(parents=True)

        # 1. Self-collect renaming only letter case with --overwrite must preserve content in place
        self_file = reports_dir / "Report.txt"
        self_file.write_text("precious evidence\n", encoding="utf-8")
        self_proc = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(self_file),
            "--name",
            "report.txt",
            "--overwrite",
            "--date",
            "2026-12-09",
        )
        self.assertIn("EVIDENCE_LINK=[report.txt](evidence/reports/report.txt)", self_proc.stdout)
        disk_names = [entry.name for entry in reports_dir.iterdir()]
        self.assertEqual(disk_names, ["report.txt"])
        self.assertEqual((reports_dir / "report.txt").read_text(encoding="utf-8"), "precious evidence\n")

        # 2. Intra-batch case collision with --overwrite keeps only last writer on disk and in links
        b1 = self.workspace / "batch1"
        b2 = self.workspace / "batch2"
        b1.mkdir()
        b2.mkdir()
        (b1 / "Alpha.txt").write_text("first\n", encoding="utf-8")
        (b2 / "alpha.txt").write_text("second\n", encoding="utf-8")
        batch_proc = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--from",
            str(b1 / "Alpha.txt"),
            "--from",
            str(b2 / "alpha.txt"),
            "--overwrite",
            "--date",
            "2026-12-09",
        )
        link_lines = [line for line in batch_proc.stdout.splitlines() if line.startswith("EVIDENCE_LINK=")]
        self.assertEqual(link_lines, ["EVIDENCE_LINK=[alpha.txt](evidence/reports/alpha.txt)"])
        alpha_names = [entry.name for entry in reports_dir.iterdir() if entry.name.casefold() == "alpha.txt"]
        self.assertEqual(alpha_names, ["alpha.txt"])
        self.assertEqual((reports_dir / "alpha.txt").read_text(encoding="utf-8"), "second\n")

        # 3. Windows forward-slash C:/Users/... paths must not be double-flagged as Unix /Users/...
        task_md = task_dir / "TASK.md"
        task_md.write_text(
            "# Windows Path Dedup\n\n"
            "- Bare: C:/Users/alice/Desktop/report.json\n"
            "- File URI: [r](file:///C:/Users/alice/report.json)\n"
            "- Angle link: [r](<C:/Users/alice/my report.json>)\n"
            "- Real unix after colon: path:/Users/alice/out.log\n",
            encoding="utf-8",
        )
        dedup_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-09",
        )
        self.assertIn("LINK_ISSUES=4", dedup_proc.stdout)
        self.assertIn("(/Users/alice/out.log)", dedup_proc.stdout)
        self.assertNotIn("(/Users/alice/Desktop/report.json)", dedup_proc.stdout)
        self.assertNotIn("(/Users/alice/my)", dedup_proc.stdout)

        # 4. setup-rules --remove preserves leading indentation on the line after the removed block
        indented_agents = self.workspace / "INDENTED_AGENTS.md"
        indented_agents.write_text(
            "# Rules\n\n"
            "<!-- task-archive:rules:start -->\n"
            "- line 1\n"
            "<!-- task-archive:rules:end -->\n\n"
            "  - indented sub-item\n",
            encoding="utf-8",
        )
        self.run_cli("setup-rules", "--target", str(indented_agents), "--remove")
        self.assertIn("\n\n  - indented sub-item\n", indented_agents.read_text(encoding="utf-8"))

    def test_v110_round2_edge_cases_readonly_doctor_search_setup_rules_and_stale_zero(self) -> None:
        """
        Verifies v1.1.0 Round 2 hardening: read-only evidence overwrite, comprehensive doctor checks,
        --stale-days 0 disabling stale alerts, Unicode casefold + uppercase .MD search, init rollback,
        and setup-rules boundary guards.
        """

        # 1. Read-only source file copied into evidence/ must remain writable and overwritable (copy & replace_case)
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "r2-edge",
            "--title",
            "Straße Audit",
            "--module",
            "Core",
            "--status",
            "in_progress",
            "--date",
            "2026-11-01",
        )
        task_id = "20261101_r2-edge"
        task_dir = self.archive_root / "tasks" / task_id

        ro_src1 = self.workspace / "Report.txt"
        ro_src2 = self.workspace / "report.txt"
        ro_src1.write_text("v1 readonly\n", encoding="utf-8")
        ro_src2.write_text("v2 updated\n", encoding="utf-8")
        ro_src1.chmod(stat.S_IREAD)
        try:
            self.run_cli(
                "collect",
                "--root",
                str(self.archive_root),
                "--task",
                task_id,
                "--from",
                str(ro_src1),
                "--date",
                "2026-11-01",
            )
            # Overwrite same-name copy with new content (would fail on Windows if archived copy stayed read-only)
            self.run_cli(
                "collect",
                "--root",
                str(self.archive_root),
                "--task",
                task_id,
                "--from",
                str(ro_src2),
                "--name",
                "Report.txt",
                "--overwrite",
                "--date",
                "2026-11-01",
            )
            # Replace case-variant entry with --overwrite
            self.run_cli(
                "collect",
                "--root",
                str(self.archive_root),
                "--task",
                task_id,
                "--from",
                str(ro_src2),
                "--name",
                "report.txt",
                "--overwrite",
                "--date",
                "2026-11-01",
            )
            archived_report = task_dir / "evidence" / "reports" / "report.txt"
            self.assertTrue(archived_report.is_file())
            self.assertEqual(archived_report.read_text(encoding="utf-8"), "v2 updated\n")
            # Reference the collected report so step 2 isolates --stale-days 0 without orphaned_evidence
            r2_task_md = task_dir / "TASK.md"
            r2_task_md.write_text(
                r2_task_md.read_text(encoding="utf-8") + "\nSee [report](evidence/reports/report.txt).\n",
                encoding="utf-8",
            )
        finally:
            ro_src1.chmod(stat.S_IREAD | stat.S_IWRITE)

        # 2. --stale-days 0 disables stale warnings in both index and doctor
        self.run_cli(
            "index",
            "--root",
            str(self.archive_root),
            "--stale-days",
            "0",
            "--today",
            "2026-12-09",
        )
        index_text = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("| In Progress |", index_text)
        self.assertNotIn("In Progress (stale", index_text)

        doc_zero = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--stale-days",
            "0",
            "--today",
            "2026-12-09",
            "--strict",
        )
        self.assertIn("FINDINGS=0", doc_zero.stdout)

        # 3. Search matches Unicode casefold (Straße <-> strasse) and uppercase legacy/*.MD
        legacy_dir = task_dir / "legacy"
        legacy_dir.mkdir(parents=True)
        (legacy_dir / "NOTES.MD").write_text("Legacy marker uppercase ext\n", encoding="utf-8")
        search_unicode = self.run_cli(
            "search",
            "--root",
            str(self.archive_root),
            "--max-hits",
            "6",
            "STRASSE",
            "UPPERCASE",
        )
        self.assertIn("MATCHES=1", search_unicode.stdout)
        self.assertIn("legacy/NOTES.MD", search_unicode.stdout)

        # 4. Doctor audits invalid config.json overrides/lang, non-string meta fields, missing TASK.md, and missing anchors
        doc_audit_root = self.workspace / "r2_doctor_audit"
        self.run_cli(
            "init",
            "--root",
            str(doc_audit_root),
            "--slug",
            "missing-doc",
            "--title",
            "Missing TASK.md",
            "--date",
            "2026-12-09",
        )
        self.run_cli(
            "init",
            "--root",
            str(doc_audit_root),
            "--slug",
            "bad-anchors",
            "--title",
            "Broken header anchors",
            "--date",
            "2026-12-09",
        )
        (doc_audit_root / "config.json").write_text(
            json.dumps(
                {
                    "lang": "!!!",
                    "stale_days": 7,
                    "overrides": {
                        "en": {
                            "unknown_key": "x",
                            "index_title": "{injected}",
                            "index_headers": ["only", "two"],
                            "task_status": {"in-progress": "Typo"},
                        }
                    },
                }
            )
            + "\n",
            encoding="utf-8",
        )
        missing_task_dir = doc_audit_root / "tasks" / "20261209_missing-doc"
        (missing_task_dir / "TASK.md").unlink()
        bad_meta = json.loads((missing_task_dir / "meta.json").read_text(encoding="utf-8"))
        bad_meta["module"] = 123
        bad_meta["lang"] = "!!!"
        (missing_task_dir / "meta.json").write_text(json.dumps(bad_meta) + "\n", encoding="utf-8")

        bad_anchor_dir = doc_audit_root / "tasks" / "20261209_bad-anchors"
        (bad_anchor_dir / "TASK.md").write_text("# Manual Spec\n\nNo header anchors here.\n", encoding="utf-8")

        audit_proc = self.run_cli(
            "doctor",
            "--root",
            str(doc_audit_root),
            "--today",
            "2026-12-09",
            "--strict",
            expect_ok=False,
        )
        self.assertEqual(audit_proc.returncode, 1)
        self.assertIn("[invalid_config] config.json:", audit_proc.stdout)
        self.assertIn("unknown override key 'unknown_key'", audit_proc.stdout)
        self.assertIn("invalid template override 'index_title'", audit_proc.stdout)
        self.assertIn("6-item list", audit_proc.stdout)
        self.assertIn("valid status keys", audit_proc.stdout)
        self.assertIn("[malformed_doc] 20261209_missing-doc:", audit_proc.stdout)
        self.assertIn("[malformed_doc] 20261209_bad-anchors:", audit_proc.stdout)
        self.assertIn("`module`", audit_proc.stdout)
        self.assertIn("`lang`", audit_proc.stdout)

        # 5. init rejects non-file config.json upfront and rolls back both task_dir and config.json if render_index fails
        rollback_root = self.workspace / "r2_rollback_arch"
        (rollback_root / "config.json").mkdir(parents=True)
        rb_proc = self.run_cli(
            "init",
            "--root",
            str(rollback_root),
            "--slug",
            "should-rollback",
            "--title",
            "Rollback test",
            "--lang",
            "zh",
            "--date",
            "2026-12-09",
            expect_ok=False,
        )
        self.assertNotEqual(rb_proc.returncode, 0)
        self.assertFalse((rollback_root / "tasks" / "20261209_should-rollback").exists())

        post_mkdir_rb_root = self.workspace / "r3_post_mkdir_rollback"
        (post_mkdir_rb_root / "INDEX.md").mkdir(parents=True)
        rb2_proc = self.run_cli(
            "init",
            "--root",
            str(post_mkdir_rb_root),
            "--slug",
            "post-mkdir-rb",
            "--title",
            "Post mkdir rollback",
            "--lang",
            "zh",
            "--date",
            "2026-12-09",
            expect_ok=False,
        )
        self.assertNotEqual(rb2_proc.returncode, 0)
        self.assertFalse((post_mkdir_rb_root / "tasks" / "20261209_post-mkdir-rb").exists())
        self.assertFalse((post_mkdir_rb_root / "config.json").exists())

        # 6. setup-rules rejects directory targets, project-root --root, external --root --gitignore, and dedups /**
        sr_repo = self.workspace / "sr_edge_repo"
        sr_repo.mkdir()
        sr_dir_target = sr_repo / "dir_as_target"
        sr_dir_target.mkdir()
        self.run_cli("setup-rules", "--target", str(sr_dir_target), expect_ok=False)

        sr_agents = sr_repo / "AGENTS.md"
        self.run_cli("setup-rules", "--target", str(sr_agents), "--root", ".", expect_ok=False)

        outside_arch = self.workspace / "external_shared_archive"
        self.run_cli(
            "setup-rules",
            "--target",
            str(sr_agents),
            "--root",
            str(outside_arch),
            "--gitignore",
            expect_ok=False,
        )
        ext_ok = self.run_cli(
            "setup-rules",
            "--target",
            str(sr_agents),
            "--root",
            str(outside_arch),
        )
        self.assertIn("RULES_ACTION=created", ext_ok.stdout)
        self.assertIn(outside_arch.resolve().as_posix(), sr_agents.read_text(encoding="utf-8"))

        # .gitignore containing .agent-archive/** must be treated as already ignoring .agent-archive/
        gi_glob = sr_repo / ".gitignore"
        gi_glob.write_text(".agent-archive/**\n", encoding="utf-8")
        gi_proc = self.run_cli("setup-rules", "--target", str(sr_agents), "--gitignore")
        self.assertIn("GITIGNORE_ACTION=unchanged", gi_proc.stdout)
        self.assertEqual(gi_glob.read_text(encoding="utf-8"), ".agent-archive/**\n")

        # 7. Fenced TASK.md header anchors must not hijack sync_task_header
        fenced_task_md = task_dir / "TASK.md"
        original_task_md = fenced_task_md.read_text(encoding="utf-8")
        fenced_prefix = (
            "```markdown\n"
            "<!-- task-archive:header:start -->\n"
            "- Fake fenced header\n"
            "<!-- task-archive:header:end -->\n"
            "```\n\n"
        )
        fenced_task_md.write_text(fenced_prefix + original_task_md, encoding="utf-8")
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "blocked",
            "--date",
            "2026-11-02",
        )
        updated_fenced = fenced_task_md.read_text(encoding="utf-8")
        self.assertIn("- Fake fenced header\n", updated_fenced)
        self.assertIn("(`blocked`)", updated_fenced)

    def test_missing_h1_doctor_detection_and_header_sync_recovery(self) -> None:
        """
        Verifies doctor detects a missing leading H1 in TASK.md and header sync restores it cleanly.
        """

        # 1. Initialize a Chinese task archive and strip the leading H1 from TASK.md
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "zh",
            "--slug",
            "h1-recovery",
            "--title",
            "修复缓存一致率",
            "--status",
            "in_progress",
            "--date",
            "2026-12-11",
        )
        task_id = "20261211_h1-recovery"
        task_md = self.archive_root / "tasks" / task_id / "TASK.md"
        original_text = task_md.read_text(encoding="utf-8")
        marker_idx = original_text.index("<!-- task-archive:header:start -->")
        body_note = "正文保留标记：需在恢复首行标题后保持不变。"
        broken_text = original_text[marker_idx:] + f"\n{body_note}\n"
        task_md.write_bytes(broken_text.replace("\n", "\r\n").encode("utf-8"))

        # 2. doctor --strict must flag the missing leading H1 as malformed_doc
        bad_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-11",
            "--strict",
            expect_ok=False,
        )
        self.assertEqual(bad_doc.returncode, 1)
        self.assertIn(f"[malformed_doc] {task_id}:", bad_doc.stdout)
        self.assertIn("# <标题>", bad_doc.stdout)

        # 3. Running checkpoint restores line-1 H1 while preserving body and CRLF line endings
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--summary",
            "同步头部并自动恢复首行标题",
            "--date",
            "2026-12-11",
        )
        healed_raw = task_md.read_bytes()
        self.assertIn(b"\r\n", healed_raw)
        healed_lines = healed_raw.decode("utf-8").splitlines()
        self.assertEqual(healed_lines[0], "# 修复缓存一致率")
        self.assertEqual(healed_lines[1], "")
        self.assertEqual(healed_lines[2], "<!-- task-archive:header:start -->")
        self.assertIn(body_note, healed_raw.decode("utf-8"))

        # 4. doctor --strict must pass with zero findings after recovery
        clean_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-11",
            "--strict",
        )
        self.assertIn("FINDINGS=0", clean_doc.stdout)

        # 5. An existing custom H1 heading must be preserved without duplicating a second H1
        custom_text = healed_raw.decode("utf-8").replace("\r\n", "\n").replace("# 修复缓存一致率", "# 自定义任务标题", 1)
        task_md.write_text(custom_text, encoding="utf-8")
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "done",
            "--date",
            "2026-12-11",
        )
        final_text = task_md.read_text(encoding="utf-8")
        self.assertTrue(final_text.startswith("# 自定义任务标题\n\n<!-- task-archive:header:start -->"))
        self.assertEqual(final_text.count("\n# "), 0)
        self.assertNotIn("# 修复缓存一致率", final_text)

    def test_markdown_lint_checks_exemptions_config_and_dedup(self) -> None:
        """
        Verifies built-in Markdown formatting checks across checkpoint, set-status, and doctor,
        including all 12 rules, markdownlint-disable* directives, TASK.md MD041 deduplication,
        --no-check-markdown, config.json toggling/validation, and localized messages.
        """

        # 1. Initialize a Chinese task archive and verify clean starter docs pass with zero Markdown issues
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "zh",
            "--slug",
            "md-lint-demo",
            "--title",
            "Markdown 规范体检测试",
            "--status",
            "in_progress",
            "--date",
            "2026-12-13",
        )
        task_id = "20261213_md-lint-demo"
        task_dir = self.archive_root / "tasks" / task_id
        task_md = task_dir / "TASK.md"
        changelog_md = task_dir / "CHANGELOG.md"

        clean_cp = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--summary",
            "初始模板通过检查",
            "--date",
            "2026-12-13",
        )
        self.assertIn("MARKDOWN_ISSUES=0", clean_cp.stdout)

        # 2. Introduce representative violations across MD001/MD010/MD022/MD025/MD028/MD031/MD032/MD040/MD047/MD058/MD060
        dirty_task_body = (
            "# Markdown 规范体检测试\n\n"
            "<!-- task-archive:header:start -->\n"
            "- **任务 ID**: `20261213_md-lint-demo`\n"
            "<!-- task-archive:header:end -->\n\n"
            "# 多余的一级标题\n\n"
            "## 二级标题\n"
            "紧贴标题的正文触发 MD022\n"
            "- 紧贴正文的列表触发 MD032\n\n"
            "#### 跳级标题触发 MD001\n\n"
            "> 第一段引用\n\n"
            "> 第二段引用触发 MD028\n\n"
            "紧贴代码块\n"
            "```\n"
            "\tcode with tab\n"
            "```\n\n"
            "紧贴表格\n"
            "|ColA| ColB |\n"
            "| --- | --- |\n"
            "| 1 | 2 |"
        )
        task_md.write_text(dirty_task_body, encoding="utf-8")

        # Strip leading H1 from CHANGELOG.md to verify MD041 runs on non-TASK.md docs
        changelog_md.write_text("No heading on line 1.\n", encoding="utf-8")

        # checkpoint reports all warnings in Chinese without blocking (exit code 0)
        cp_warn = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--summary",
            "检测格式告警",
            "--date",
            "2026-12-13",
        )
        self.assertEqual(cp_warn.returncode, 0)
        for expected_rule in (
            "[markdown:MD001]",
            "[markdown:MD010]",
            "[markdown:MD022]",
            "[markdown:MD025]",
            "[markdown:MD028]",
            "[markdown:MD031]",
            "[markdown:MD032]",
            "[markdown:MD040]",
            "[markdown:MD041]",
            "[markdown:MD047]",
            "[markdown:MD058]",
            "[markdown:MD060]",
        ):
            self.assertIn(expected_rule, cp_warn.stdout, f"Missing {expected_rule} in checkpoint output")

        self.assertIn("硬 Tab", cp_warn.stdout)
        self.assertIn("CHANGELOG.md:1", cp_warn.stdout)

        # set-status also warns without blocking, and --no-check-markdown skips the check
        status_warn = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--date",
            "2026-12-13",
        )
        self.assertIn("[markdown:MD040]", status_warn.stdout)

        status_skip = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--status",
            "in_progress",
            "--no-check-markdown",
            "--date",
            "2026-12-13",
        )
        self.assertNotIn("MARKDOWN_ISSUES=", status_skip.stdout)

        # doctor --strict fails with [markdown_lint] findings, and --no-check-markdown suppresses them
        doc_strict = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--strict",
            expect_ok=False,
        )
        self.assertEqual(doc_strict.returncode, 1)
        self.assertIn(f"[markdown_lint] {task_id}: [MD040] TASK.md:", doc_strict.stdout)
        self.assertIn(f"[markdown_lint] {task_id}: [MD041] CHANGELOG.md:1", doc_strict.stdout)

        doc_skip = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--no-check-markdown",
            "--strict",
        )
        self.assertIn("FINDINGS=0", doc_skip.stdout)

        # 3. Verify TASK.md missing leading H1 is reported only once under malformed_doc (not duplicated as MD041)
        changelog_md.write_text("# Changelog\n\n- Ready.\n", encoding="utf-8")
        task_md.write_text(
            "<!-- task-archive:header:start -->\n"
            "- **任务 ID**: `20261213_md-lint-demo`\n"
            "<!-- task-archive:header:end -->\n\n"
            "## 1. 目标与约束\n\n"
            "正文正常。\n",
            encoding="utf-8",
        )
        dedup_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--strict",
            expect_ok=False,
        )
        self.assertIn(f"[malformed_doc] {task_id}:", dedup_doc.stdout)
        self.assertNotIn("[MD041] TASK.md:", dedup_doc.stdout)

        # 4. Verify wrapped list continuations, nested list quotes, quoted lists, and markdownlint-disable* directives
        task_md.write_text(
            "# Markdown 规范体检测试\n\n"
            "<!-- task-archive:header:start -->\n"
            "- **任务 ID**: `20261213_md-lint-demo`\n"
            "<!-- task-archive:header:end -->\n\n"
            "- Wrapped unordered list item that continues\n"
            "  on an indented second line.\n"
            "  - Nested bullet with\n"
            "    indented continuation line.\n"
            "  > Nested blockquote inside list item.\n\n"
            "10. Ordered list item that wraps\n"
            "    onto an indented continuation.\n\n"
            "> - Quoted list item with\n"
            ">   wrapped continuation line.\n\n"
            "<!-- markdownlint-disable-next-line fenced-code-language -->\n"
            "```\n"
            "plain block\n"
            "```\n\n"
            "<!-- markdownlint-disable MD010 -->\n"
            "```text\n"
            "\tallowed tab\n"
            "```\n"
            "<!-- markdownlint-enable MD010 -->\n",
            encoding="utf-8",
        )
        exempt_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--strict",
        )
        self.assertIn("FINDINGS=0", exempt_doc.stdout)

        # Verify an indented fence tightly following a list item reports only MD031 without false MD032
        task_md.write_text(
            "# Markdown 规范体检测试\n\n"
            "<!-- task-archive:header:start -->\n"
            "- **任务 ID**: `20261213_md-lint-demo`\n"
            "<!-- task-archive:header:end -->\n\n"
            "- Item:\n"
            "  ```sh\n"
            "  echo ok\n"
            "  ```\n",
            encoding="utf-8",
        )
        tight_fence_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("FINDINGS=1", tight_fence_doc.stdout)
        self.assertIn("[MD031] TASK.md:8", tight_fence_doc.stdout)
        self.assertNotIn("[MD032]", tight_fence_doc.stdout)

        # 5. Verify config.json markdown_lint=false disables checks and non-boolean values fail config validation
        task_md.write_text(dirty_task_body, encoding="utf-8")
        cfg_path = self.archive_root / "config.json"
        cfg_path.write_text('{"lang": "zh", "markdown_lint": false}\n', encoding="utf-8")
        cfg_disabled_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--strict",
        )
        self.assertIn("FINDINGS=0", cfg_disabled_doc.stdout)

        cfg_disabled_cp = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            task_id,
            "--summary",
            "配置关闭后跳过检查",
            "--date",
            "2026-12-13",
        )
        self.assertNotIn("MARKDOWN_ISSUES=", cfg_disabled_cp.stdout)

        cfg_path.write_text('{"lang": "en", "markdown_lint": "false"}\n', encoding="utf-8")
        bad_cfg_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-13",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("[invalid_config] config.json:", bad_cfg_doc.stdout)
        self.assertIn("markdown_lint must be a boolean", bad_cfg_doc.stdout)

    def test_v130_host_session_env_autodetect_and_agent_normalization(self) -> None:
        """
        Verifies host session environment auto-detection, cross-agent isolation, and agent name normalization.
        """

        agy_uuid = "11223344-5566-7788-99aa-bbccddeeff00"

        # 1. Omitting --session-id and --agent under ANTIGRAVITY_CONVERSATION_ID auto-registers Antigravity UUID
        init_proc = self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "zh",
            "--slug",
            "env-autodetect",
            "--title",
            "Host env session test",
            "--status",
            "in_progress",
            "--summary",
            "Initial draft plan",
            "--date",
            "2026-12-16",
            env_overrides={"ANTIGRAVITY_CONVERSATION_ID": agy_uuid},
        )
        self.assertIn(f"SESSION_ID={agy_uuid}", init_proc.stdout)
        task_dir = self.archive_root / "tasks" / "20261216_env-autodetect"
        meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(len(meta["sessions"]), 1)
        self.assertEqual(meta["sessions"][0]["agent"], "Antigravity")
        self.assertEqual(meta["sessions"][0]["session_id"], agy_uuid)
        sessions_md = (task_dir / "SESSIONS.md").read_text(encoding="utf-8")
        self.assertIn(f"[`11223344`](conversation://{agy_uuid})", sessions_md)

        # 2. checkpoint with --summary under the same host env automatically refreshes the session summary
        cp_proc = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_env-autodetect",
            "--status",
            "done",
            "--close-sessions",
            "--summary",
            "Final verified summary",
            "--note",
            "Completed full regression checks",
            "--date",
            "2026-12-16",
            env_overrides={"ANTIGRAVITY_CONVERSATION_ID": agy_uuid},
        )
        self.assertIn(f"SESSION_ID={agy_uuid}", cp_proc.stdout)
        meta_after = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(len(meta_after["sessions"]), 1)
        self.assertEqual(meta_after["sessions"][0]["status"], "done")
        self.assertEqual(meta_after["sessions"][0]["summary"], "Final verified summary")

        # 3. Explicit --agent Codex must NOT borrow ANTIGRAVITY_CONVERSATION_ID, and lowercase agent names normalize
        codex_init = self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "explicit-agent",
            "--title",
            "Explicit agent isolation",
            "--status",
            "in_progress",
            "--agent",
            "codex",
            "--date",
            "2026-12-16",
            env_overrides={"ANTIGRAVITY_CONVERSATION_ID": agy_uuid},
        )
        self.assertNotIn(agy_uuid, codex_init.stdout)
        codex_meta = json.loads(
            (self.archive_root / "tasks" / "20261216_explicit-agent" / "meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(codex_meta["sessions"][0]["agent"], "Codex")

        # 4. Lowercase "antigravity" normalizes to "Antigravity" and pairs cleanly with ANTIGRAVITY_CONVERSATION_ID
        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_explicit-agent",
            "--agent",
            "antigravity",
            "--summary",
            "Taken over by Antigravity",
            "--date",
            "2026-12-16",
            env_overrides={"ANTIGRAVITY_CONVERSATION_ID": agy_uuid},
        )
        codex_meta_2 = json.loads(
            (self.archive_root / "tasks" / "20261216_explicit-agent" / "meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(codex_meta_2["sessions"][-1]["agent"], "Antigravity")
        self.assertEqual(codex_meta_2["sessions"][-1]["session_id"], agy_uuid)

    def test_v130_checkpoint_summary_sync_note_root_fallback_and_shim(self) -> None:
        """
        Verifies sole active session summary sync on --close-sessions, --note shorthand,
        HINT [changelog_skipped], workspace-root fallback, and plugin-root scripts/task_archive.py shim.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--slug",
            "cp-ergonomics",
            "--title",
            "Checkpoint Ergonomics",
            "--status",
            "in_progress",
            "--agent",
            "Codex",
            "--session-id",
            "sess-1",
            "--summary",
            "Outdated initial draft",
            "--date",
            "2026-12-16",
        )
        task_dir = self.archive_root / "tasks" / "20261216_cp-ergonomics"

        # 1. --note cannot be combined with --change-title or --change-summary
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_cp-ergonomics",
            "--note",
            "Quick note",
            "--change-title",
            "Conflict",
            "--change-summary",
            "Conflict",
            expect_ok=False,
        )

        # 2. --note appends CHANGELOG.md with localized default heading and accepts --verification
        note_proc = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_cp-ergonomics",
            "--note",
            "Refactored scroll layout",
            "--verification",
            "12 tests passed",
            "--date",
            "2026-12-16",
        )
        self.assertIn("CHANGELOG_DOC=", note_proc.stdout)
        self.assertNotIn("HINT [changelog_skipped]", note_proc.stdout)
        changelog_text = (task_dir / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn("## 2026-12-16 - Milestone Update", changelog_text)
        self.assertIn("Refactored scroll layout", changelog_text)
        self.assertIn("12 tests passed", changelog_text)

        # 3. Passing workspace root (even when workspace has unrelated config.json / tasks/) resolves automatically
        #    with HINT [root_resolved], and --close-sessions + --summary updates the sole active session summary
        (self.workspace / "config.json").write_text('{"app": true}\n', encoding="utf-8")
        (self.workspace / "tasks").mkdir(exist_ok=True)
        close_proc = self.run_cli(
            "checkpoint",
            "--root",
            str(self.workspace),
            "--task",
            "20261216_cp-ergonomics",
            "--status",
            "done",
            "--close-sessions",
            "--summary",
            "Shipped final version",
            "--date",
            "2026-12-16",
        )
        self.assertIn("HINT [root_resolved]", close_proc.stdout)
        self.assertIn("HINT [changelog_skipped]", close_proc.stdout)
        meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sessions"][0]["status"], "done")
        self.assertEqual(meta["sessions"][0]["summary"], "Shipped final version")

        # 4. Plugin-root forwarding shim scripts/task_archive.py executes doctor cleanly
        shim_script = SCRIPT_PATH.parent.parent.parent.parent / "scripts" / "task_archive.py"
        self.assertTrue(shim_script.is_file(), f"Missing forwarding shim: {shim_script}")
        env = os.environ.copy()
        for key in ("ANTIGRAVITY_CONVERSATION_ID", "CLAUDE_SESSION_ID", "CODEX_THREAD_ID"):
            env.pop(key, None)

        shim_proc = subprocess.run(
            [sys.executable, "-B", str(shim_script), "doctor", "--root", str(self.archive_root), "--today", "2026-12-16", "--strict"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        self.assertEqual(shim_proc.returncode, 0, f"Shim failed: {shim_proc.stdout}\n{shim_proc.stderr}")
        self.assertIn("FINDINGS=0", shim_proc.stdout)

    def test_v130_doctor_evidence_audits_untracked_refs_and_collect_size_hint(self) -> None:
        """
        Verifies orphaned_evidence, oversized_evidence, max_evidence_mb config validation,
        non-blocking untracked_ref advisories, and collect large-file size hints.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--slug",
            "evidence-audit",
            "--title",
            "Evidence Audit",
            "--status",
            "in_progress",
            "--ref",
            "CL:100001",
            "--date",
            "2026-12-16",
        )
        task_dir = self.archive_root / "tasks" / "20261216_evidence-audit"

        # 1. Create a small referenced screenshot (with space in filename), an orphan screenshot, and a >2 MiB report
        src_ref = self.workspace / "final shot.png"
        src_ref.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 128)
        src_orphan = self.workspace / "unused_tmp.png"
        src_orphan.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 128)
        src_large = self.workspace / "huge_log.txt"
        src_large.write_bytes(b"A" * (2 * 1024 * 1024 + 512 * 1024))

        collect_proc = self.run_cli(
            "collect",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_evidence-audit",
            "--from",
            str(src_ref),
            "--from",
            str(src_orphan),
            "--from",
            str(src_large),
            "--date",
            "2026-12-16",
        )
        self.assertIn("HINT [large_evidence]", collect_proc.stdout)
        self.assertIn("evidence/reports/huge_log.txt", collect_proc.stdout)

        # Reference final shot.png (encoded) and huge_log.txt, plus mention untracked CL 200002 & PR#88
        task_md = task_dir / "TASK.md"
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + "\nSee [final](evidence/screenshots/final%20shot.png) and [log](evidence/reports/huge_log.txt).\n"
            + "Follow-up in CL 200002 and PR#88 (already tracked CL 100001).\n",
            encoding="utf-8",
        )

        # 2. doctor flags unused_tmp.png as orphaned_evidence, huge_log.txt under --max-evidence-mb 2,
        #    and emits untracked_ref as ADVISORY without inflating FINDINGS
        doc_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--max-evidence-mb",
            "2",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("FINDINGS=2", doc_proc.stdout)
        self.assertIn("[orphaned_evidence] 20261216_evidence-audit:", doc_proc.stdout)
        self.assertIn("unused_tmp.png", doc_proc.stdout)
        self.assertNotIn("final shot.png", doc_proc.stdout)
        self.assertIn("[oversized_evidence] 20261216_evidence-audit:", doc_proc.stdout)
        self.assertIn("huge_log.txt", doc_proc.stdout)
        self.assertIn("ADVISORIES=1", doc_proc.stdout)
        self.assertIn("CL:200002", doc_proc.stdout)
        self.assertIn("PR#88", doc_proc.stdout)
        self.assertNotIn("100001", doc_proc.stdout)

        # 3. Removing orphan + setting max_evidence_mb=0 passes --strict even with ADVISORY present
        (task_dir / "evidence" / "screenshots" / "unused_tmp.png").unlink()
        cfg_path = self.archive_root / "config.json"
        cfg_path.write_text('{"lang": "en", "max_evidence_mb": 0}\n', encoding="utf-8")
        ok_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--strict",
        )
        self.assertIn("FINDINGS=0", ok_doc.stdout)
        self.assertIn("ADVISORIES=1", ok_doc.stdout)

        # 4. Invalid max_evidence_mb in config.json is caught by invalid_config
        cfg_path.write_text('{"lang": "en", "max_evidence_mb": -1}\n', encoding="utf-8")
        bad_cfg = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("max_evidence_mb must be a finite non-negative number", bad_cfg.stdout)

    def test_v130_doctor_fix_dry_run_and_prune_orphaned_evidence(self) -> None:
        """
        Verifies doctor --fix --dry-run preview, safe --fix (H1 restore + lingering session settlement),
        opt-in --prune-orphaned-evidence, and option validation guards.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--slug",
            "fixable-task",
            "--title",
            "Fixable Archive Task",
            "--status",
            "in_progress",
            "--agent",
            "Codex",
            "--session-id",
            "fix-sess",
            "--date",
            "2026-12-16",
        )
        task_dir = self.archive_root / "tasks" / "20261216_fixable-task"

        # Introduce three issues: closed task with lingering active session, stripped H1, and orphaned screenshot
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_fixable-task",
            "--status",
            "done",
            "--date",
            "2026-12-16",
        )
        task_md = task_dir / "TASK.md"
        raw_lines = task_md.read_text(encoding="utf-8").splitlines()
        task_md.write_text("\n".join(raw_lines[2:]) + "\n", encoding="utf-8")

        ev_dir = task_dir / "evidence" / "screenshots"
        ev_dir.mkdir(parents=True, exist_ok=True)
        orphan_file = ev_dir / "stale_capture.png"
        orphan_file.write_bytes(b"PNG")

        # 1. --dry-run / --prune-orphaned-evidence require --fix
        self.run_cli("doctor", "--root", str(self.archive_root), "--dry-run", expect_ok=False)
        self.run_cli("doctor", "--root", str(self.archive_root), "--prune-orphaned-evidence", expect_ok=False)

        # 2. --fix --dry-run reports all 3 planned fixes without mutating disk
        dry_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--fix",
            "--prune-orphaned-evidence",
            "--dry-run",
        )
        self.assertIn("FIX_MODE=dry-run", dry_proc.stdout)
        self.assertIn("WOULD_FIX=3", dry_proc.stdout)
        self.assertTrue(orphan_file.exists())
        self.assertFalse(task_md.read_text(encoding="utf-8").startswith("# "))

        # 3. Default --fix repairs H1 and lingering sessions while leaving orphan evidence untouched
        fix_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--fix",
        )
        self.assertIn("FIX_MODE=apply", fix_proc.stdout)
        self.assertIn("FIXED_COUNT=2", fix_proc.stdout)
        self.assertIn("FINDINGS=1", fix_proc.stdout)
        self.assertIn("[orphaned_evidence]", fix_proc.stdout)
        self.assertTrue(task_md.read_text(encoding="utf-8").startswith("# Fixable Archive Task"))
        self.assertTrue(orphan_file.exists())
        meta = json.loads((task_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertEqual(meta["sessions"][0]["status"], "done")

        # 4. --fix --prune-orphaned-evidence deletes the unreferenced file and passes --strict cleanly
        prune_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--fix",
            "--prune-orphaned-evidence",
            "--strict",
        )
        self.assertIn("FIXED_COUNT=1", prune_proc.stdout)
        self.assertIn("FINDINGS=0", prune_proc.stdout)
        self.assertFalse(orphan_file.exists())

    def test_v130_task_lineage_parent_related_and_doctor_validation(self) -> None:
        """
        Verifies parent/related_tasks metadata, TASK.md relative links, checkpoint updates,
        and doctor broken_relation / self-reference / type validation.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "zh",
            "--slug",
            "epic-input",
            "--title",
            "输入系统总专题",
            "--module",
            "Input",
            "--status",
            "in_progress",
            "--date",
            "2026-12-10",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "peer-hud",
            "--title",
            "HUD 联动",
            "--module",
            "UI",
            "--status",
            "done",
            "--date",
            "2026-12-12",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "child-scroll",
            "--title",
            "滚轮拦截子任务",
            "--module",
            "Input",
            "--status",
            "in_progress",
            "--parent",
            "20261210_epic-input",
            "--related",
            "20261212_peer-hud",
            "--date",
            "2026-12-16",
        )
        child_dir = self.archive_root / "tasks" / "20261216_child-scroll"
        child_md = (child_dir / "TASK.md").read_text(encoding="utf-8")
        self.assertIn("[20261210_epic-input](../20261210_epic-input/TASK.md)", child_md)
        self.assertIn("[20261212_peer-hud](../20261212_peer-hud/TASK.md)", child_md)

        # 1. Valid relations pass doctor --strict cleanly (including relative link scan)
        clean_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--strict",
        )
        self.assertIn("FINDINGS=0", clean_doc.stdout)

        # 2. Missing target rejected upfront on init/checkpoint; checkpoint --parent "" clears parent
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "bad-parent",
            "--title",
            "Bad Parent",
            "--parent",
            "20261201_nonexistent",
            expect_ok=False,
        )
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_child-scroll",
            "--parent",
            "",
            "--date",
            "2026-12-16",
        )
        cleared_meta = json.loads((child_dir / "meta.json").read_text(encoding="utf-8"))
        self.assertNotIn("parent", cleared_meta)
        self.assertNotIn("20261210_epic-input", (child_dir / "TASK.md").read_text(encoding="utf-8"))

        # 3. doctor catches missing relation targets and self-references under broken_relation
        cleared_meta["parent"] = "20261216_child-scroll"
        cleared_meta["related_tasks"] = ["20261201_deleted-task"]
        (child_dir / "meta.json").write_text(json.dumps(cleared_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        broken_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("[broken_relation] 20261216_child-scroll:", broken_doc.stdout)
        self.assertIn("20261201_deleted-task", broken_doc.stdout)

    def test_v130_list_and_stats_subcommands_plain_and_json(self) -> None:
        """
        Verifies list filters (--active, --parent, --module, --limit, --json) and stats summary/disk metrics.
        """

        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--slug",
            "epic-core",
            "--title",
            "Core Epic",
            "--module",
            "Core",
            "--status",
            "in_progress",
            "--agent",
            "Codex",
            "--date",
            "2026-12-01",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "child-ui",
            "--title",
            "Child UI",
            "--module",
            "UI",
            "--status",
            "in_progress",
            "--parent",
            "20261201_epic-core",
            "--date",
            "2026-12-15",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "done-task",
            "--title",
            "Done Task",
            "--module",
            "Core",
            "--status",
            "done",
            "--date",
            "2026-12-14",
        )

        # Seed one evidence file and one legacy file for disk footprint verification
        ev_file = self.archive_root / "tasks" / "20261215_child-ui" / "evidence" / "reports" / "out.txt"
        ev_file.parent.mkdir(parents=True, exist_ok=True)
        ev_file.write_bytes(b"X" * 4096)
        leg_file = self.archive_root / "tasks" / "20261201_epic-core" / "legacy" / "old.md"
        leg_file.parent.mkdir(parents=True, exist_ok=True)
        leg_file.write_bytes(b"Y" * 2048)

        # 1. list --active + --status conflict guard, --parent filter, and clean JSON via workspace-root fallback
        self.run_cli(
            "list",
            "--root",
            str(self.archive_root),
            "--active",
            "--status",
            "done",
            expect_ok=False,
        )
        active_proc = self.run_cli("list", "--root", str(self.archive_root), "--active")
        self.assertIn("COUNT=2", active_proc.stdout)
        self.assertIn("20261215_child-ui", active_proc.stdout)
        self.assertIn("parent=20261201_epic-core", active_proc.stdout)
        self.assertNotIn("20261214_done-task", active_proc.stdout)

        parent_json_proc = self.run_cli(
            "list",
            "--root",
            str(self.workspace),
            "--parent",
            "20261201_epic-core",
            "--limit",
            "1",
            "--json",
        )
        parsed_list = json.loads(parent_json_proc.stdout)
        self.assertEqual(parsed_list["count"], 1)
        self.assertEqual(parsed_list["tasks"][0]["id"], "20261215_child-ui")

        # 2. stats plain text and JSON report task counts, stale count, sessions, modules, and disk footprint
        stats_plain = self.run_cli(
            "stats",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
        )
        self.assertIn("# Archive Statistics", stats_plain.stdout)
        self.assertIn("Core: 2", stats_plain.stdout)

        stats_json_proc = self.run_cli(
            "stats",
            "--root",
            str(self.workspace),
            "--today",
            "2026-12-16",
            "--json",
        )
        stats_data = json.loads(stats_json_proc.stdout)
        self.assertEqual(stats_data["tasks"]["total"], 3)
        self.assertEqual(stats_data["tasks"]["active"], 2)
        self.assertEqual(stats_data["tasks"]["done"], 1)
        self.assertEqual(stats_data["tasks"]["stale"], 1)
        self.assertEqual(stats_data["sessions"]["active"], 1)
        self.assertEqual(stats_data["disk"]["evidence_files"], 1)
        self.assertEqual(stats_data["disk"]["evidence_bytes"], 4096)
        self.assertEqual(stats_data["disk"]["legacy_files"], 1)
        self.assertEqual(stats_data["disk"]["legacy_bytes"], 2048)

    def test_v130_index_monthly_folding_threshold_and_config_validation(self) -> None:
        """
        Verifies INDEX.md monthly <details> folding above index_fold_after, 0 disabling,
        Markdown lint cleanliness of folded output, and config.json validation.
        """

        sys.path.insert(0, str(SCRIPT_PATH.parent))
        import markdown_lint

        for idx, (dt, slug) in enumerate(
            [
                ("2026-12-15", "dec-new"),
                ("2026-12-10", "dec-mid"),
                ("2026-11-20", "nov-old"),
                ("2026-10-05", "oct-old"),
            ],
            start=1,
        ):
            self.run_cli(
                "init",
                "--root",
                str(self.archive_root),
                "--lang",
                "en",
                "--slug",
                slug,
                "--title",
                f"Completed Task {idx}",
                "--status",
                "done",
                "--date",
                dt,
            )

        # 1. Default threshold (20) renders flat table without <details>
        flat_index = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertNotIn("<details>", flat_index)

        # 2. --fold-after 2 --save-config keeps top 2 inline, folds 2026-11 and 2026-10 by month, and passes lint
        self.run_cli(
            "index",
            "--root",
            str(self.archive_root),
            "--fold-after",
            "2",
            "--save-config",
            "--today",
            "2026-12-16",
        )
        cfg = json.loads((self.archive_root / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["index_fold_after"], 2)

        folded_index = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("<summary>Older completed tasks (2026-11, 1)</summary>", folded_index)
        self.assertIn("<summary>Older completed tasks (2026-10, 1)</summary>", folded_index)
        self.assertEqual(folded_index.count("<details>"), 2)
        md_issues = markdown_lint.lint_markdown_text(folded_index)
        self.assertEqual(md_issues, [], f"Folded INDEX.md had markdown lint issues: {md_issues}")

        # 3. --fold-after 0 disables folding cleanly
        self.run_cli(
            "index",
            "--root",
            str(self.archive_root),
            "--fold-after",
            "0",
            "--today",
            "2026-12-16",
        )
        unfolded_index = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertNotIn("<details>", unfolded_index)

        # 4. Invalid index_fold_after in config.json is flagged by doctor invalid_config
        (self.archive_root / "config.json").write_text('{"lang": "en", "index_fold_after": true}\n', encoding="utf-8")
        bad_cfg = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("index_fold_after must be a non-negative integer", bad_cfg.stdout)

    def test_v130_round1_clean_room_regressions(self) -> None:
        """
        Verifies all Round 1 clean-room fixes: unreadable-doc orphan safety, CommonMark escaped &
        prefix-boundary evidence matching, invalid parent/related_tasks meta tolerance, H1 pre-content
        no-op fix accuracy, set-status/checkpoint session-summary & resurrection guards, workspace
        index.md collision, cross-newline ref false positives, multi-host env priority, shim exit codes,
        and non-English locale warn_md_fence_language tab-escape absence.
        """

        import task_archive as ta

        # 1. All 9 non-English locales must have ```text without literal TAB corruption in warn_md_fence_language
        for lang in ta.BUILTIN_LANGS:
            if lang == "en":
                continue

            raw_pack = json.loads((ta.LOCALES_DIR / f"{lang}.json").read_text(encoding="utf-8"))
            self.assertNotIn("\t", raw_pack["warn_md_fence_language"], f"Literal tab in {lang}.json")
            self.assertIn("```text", raw_pack["warn_md_fence_language"], f"Missing ```text in {lang}.json")

        # 2. Seed task with CommonMark escaped link, prefix-similar evidence, cross-newline Review heading,
        #    and workspace docs index.md collision
        (self.workspace / "index.md").write_text("# Docs Home\n", encoding="utf-8")
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--slug",
            "cr-r1",
            "--title",
            "Clean Room Round 1",
            "--status",
            "in_progress",
            "--agent",
            "Codex",
            "--session-id",
            "s-orig",
            "--summary",
            "Draft summary",
            "--date",
            "2026-12-16",
        )
        task_dir = self.archive_root / "tasks" / "20261216_cr-r1"
        ev_reports = task_dir / "evidence" / "reports"
        ev_reports.mkdir(parents=True, exist_ok=True)
        escaped_file = ev_reports / "a(1).txt"
        escaped_file.write_text("ok\n", encoding="utf-8")
        titled_file = ev_reports / "titled.log"
        titled_file.write_text("titled\n", encoding="utf-8")
        dot_prefix_file = ev_reports / "dot_inline.log"
        dot_prefix_file.write_text("dot\n", encoding="utf-8")
        sentence_end_file = ev_reports / "sentence_end.log"
        sentence_end_file.write_text("end\n", encoding="utf-8")
        (ev_reports / "run.log.bak").write_text("backup\n", encoding="utf-8")
        orphan_prefix = ev_reports / "run.log"
        orphan_prefix.write_text("unused\n", encoding="utf-8")

        task_md = task_dir / "TASK.md"
        task_md.write_text(
            task_md.read_text(encoding="utf-8")
            + "\nSee [escaped](evidence/reports/a\\(1\\).txt), "
            + '[titled](./evidence/reports/titled.log "Test report"), '
            + "`./evidence/reports/dot_inline.log`, "
            + "and [bak](evidence/reports/run.log.bak). "
            + "Details in evidence/reports/sentence_end.log.\n\n"
            + "## Code Review\n\n2026-12-16: verified no cross-newline ref false positive.\n",
            encoding="utf-8",
        )

        # Workspace-root fallback skips unrelated docs index.md (no tasks/ beside it),
        # escaped/titled/dot-prefixed/sentence-end refs are NOT orphaned, run.log IS orphaned,
        # and "## Code Review\n\n2026-12-16" produces zero ADVISORIES
        doc_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.workspace),
            "--today",
            "2026-12-16",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("HINT [root_resolved]", doc_proc.stdout)
        self.assertIn("FINDINGS=1", doc_proc.stdout)
        self.assertIn("run.log", doc_proc.stdout)
        self.assertNotIn("a(1).txt", doc_proc.stdout)
        self.assertNotIn("titled.log", doc_proc.stdout)
        self.assertNotIn("dot_inline.log", doc_proc.stdout)
        self.assertNotIn("sentence_end.log", doc_proc.stdout)
        self.assertNotIn("ADVISORIES=", doc_proc.stdout)

        # 3. Unreadable CHANGELOG.md must abort orphan pruning rather than deleting valid evidence
        chg_path = task_dir / "CHANGELOG.md"
        orig_chg = chg_path.read_bytes()
        chg_path.write_bytes(b"\xff\xfe invalid utf-8")
        try:
            safe_prune = self.run_cli(
                "doctor",
                "--root",
                str(self.archive_root),
                "--today",
                "2026-12-16",
                "--fix",
                "--prune-orphaned-evidence",
            )
            self.assertIn("FIXED_COUNT=0", safe_prune.stdout)
            self.assertTrue(escaped_file.exists())
            self.assertTrue(orphan_prefix.exists())
        finally:
            chg_path.write_bytes(orig_chg)
            orphan_prefix.unlink()

        # 4. Content before an existing H1 must NOT cause doctor --fix to report a phantom FIXED_COUNT=1
        orig_task_md = task_md.read_text(encoding="utf-8")
        task_md.write_text("Intro note before heading\n\n" + orig_task_md, encoding="utf-8")
        phantom_fix = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-16",
            "--fix",
        )
        self.assertIn("FIXED_COUNT=0", phantom_fix.stdout)
        task_md.write_text(orig_task_md, encoding="utf-8")

        # 5. Invalid parent/related_tasks types in meta.json must not crash checkpoint/list
        meta_path = task_dir / "meta.json"
        corrupt_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        corrupt_meta["parent"] = 123
        corrupt_meta["related_tasks"] = "20261210_not_a_list"
        meta_path.write_text(json.dumps(corrupt_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        list_ok = self.run_cli("list", "--root", str(self.archive_root), "--json")
        self.assertEqual(json.loads(list_ok.stdout)["tasks"][0]["related_tasks"], [])
        bad_rel_doc = self.run_cli("doctor", "--root", str(self.archive_root), "--strict", expect_ok=False)
        self.assertIn("`parent`", bad_rel_doc.stdout)
        self.assertIn("`related_tasks`", bad_rel_doc.stdout)
        # Clean up corrupt meta via checkpoint
        self.run_cli("checkpoint", "--root", str(self.archive_root), "--task", "20261216_cr-r1", "--date", "2026-12-16")

        # 6. checkpoint --session-summary with --close-sessions on non-closed status keeps explicit session summary
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_cr-r1",
            "--status",
            "in_progress",
            "--summary",
            "Task level summary",
            "--agent",
            "Codex",
            "--session-id",
            "s-orig",
            "--session-summary",
            "Explicit session summary",
            "--close-sessions",
            "--date",
            "2026-12-16",
        )
        meta_s = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta_s["sessions"][0]["status"], "done")
        self.assertEqual(meta_s["sessions"][0]["summary"], "Explicit session summary")

        # 7. Host env var must NOT resurrect a superseded/done session on metadata-only checkpoint,
        #    and multi-host env prefers explicit --agent's matching env var
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_cr-r1",
            "--tags",
            "cleanup",
            "--date",
            "2026-12-16",
            env_overrides={"CODEX_THREAD_ID": "s-orig"},
        )
        meta_no_resurrect = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta_no_resurrect["sessions"][0]["status"], "done")

        self.run_cli(
            "log-session",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_cr-r1",
            "--agent",
            "Codex",
            "--summary",
            "Codex inside Antigravity terminal",
            "--date",
            "2026-12-16",
            env_overrides={
                "ANTIGRAVITY_CONVERSATION_ID": "11111111-2222-3333-4444-555555555555",
                "CODEX_THREAD_ID": "codex-nested-99",
            },
        )
        meta_nested = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta_nested["sessions"][-1]["session_id"], "codex-nested-99")
        self.assertEqual(meta_nested["sessions"][-1]["status"], "active")

        # 8. set-status --close-sessions --summary syncs sole active session even when host env holds a different ID
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261216_cr-r1",
            "--status",
            "done",
            "--close-sessions",
            "--summary",
            "Closed from another session",
            "--date",
            "2026-12-16",
            env_overrides={"ANTIGRAVITY_CONVERSATION_ID": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"},
        )
        meta_closed = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta_closed["sessions"][-1]["status"], "done")
        self.assertEqual(meta_closed["sessions"][-1]["summary"], "Closed from another session")

        # 9. Forwarding shim propagates non-zero exit codes cleanly
        shim_script = SCRIPT_PATH.parent.parent.parent.parent / "scripts" / "task_archive.py"
        shim_fail = subprocess.run(
            [sys.executable, "-B", str(shim_script), "doctor", "--root", str(self.archive_root), "--dry-run"],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertNotEqual(shim_fail.returncode, 0)

    def test_v140_goal_type_todo_status_progress_rollup_and_index(self) -> None:
        """
        Verifies v1.4.0 goal item type, todo backlog status, stale exemptions, subtask progress
        aggregation, INDEX.md layout, list/search/stats outputs, and backward compatibility.
        """

        # 1. Legacy meta.json without a 'type' field defaults to 'task' and omits Active Goals section
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "legacy-task",
            "--title",
            "Legacy task without type",
            "--status",
            "draft",
            "--module",
            "Core",
            "--date",
            "2026-12-01",
        )
        legacy_dir = self.archive_root / "tasks" / "20261201_legacy-task"
        legacy_meta_path = legacy_dir / "meta.json"
        legacy_meta = json.loads(legacy_meta_path.read_text(encoding="utf-8"))
        legacy_meta.pop("type", None)
        legacy_meta_path.write_text(json.dumps(legacy_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-02")
        legacy_index = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertNotIn("## Active Goals", legacy_index)
        self.assertIn("## Todo", legacy_index)
        self.assertNotIn("- **Type**:", (legacy_dir / "TASK.md").read_text(encoding="utf-8"))
        legacy_doc = self.run_cli("doctor", "--root", str(self.archive_root), "--today", "2026-12-02", "--strict")
        self.assertIn("FINDINGS=0", legacy_doc.stdout)

        # 2. Create a long-running goal and linked subtasks spanning done/active/todo/abandoned
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "arch-v2",
            "--title",
            "Architecture v2 Goal",
            "--type",
            "goal",
            "--status",
            "in_progress",
            "--module",
            "Platform",
            "--summary",
            "Coordinate platform v2 milestones",
            "--date",
            "2026-12-01",
        )
        goal_id = "20261201_arch-v2"
        goal_md = (self.archive_root / "tasks" / goal_id / "TASK.md").read_text(encoding="utf-8")
        self.assertIn("- **Type**: Goal (`goal`)", goal_md)

        for slug, title, status in (
            ("sub-done", "Finished subtask", "done"),
            ("sub-active", "Active subtask", "in_progress"),
            ("sub-todo", "Planned backlog subtask", "todo"),
            ("sub-dropped", "Dropped experiment", "abandoned"),
        ):
            self.run_cli(
                "init",
                "--root",
                str(self.archive_root),
                "--slug",
                slug,
                "--title",
                title,
                "--status",
                status,
                "--parent",
                goal_id,
                "--module",
                "Platform",
                "--date",
                "2026-12-01",
            )

        # 3. After 30 days, only draft/in_progress normal tasks are flagged stale; goal and todo are exempt
        self.run_cli("index", "--root", str(self.archive_root), "--today", "2026-12-31")
        idx_text = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn(
            "(Active Goals: 1, Active/Draft/Blocked: 2, Todo: 1, Done: 1, Abandoned/Archived: 1)",
            idx_text,
        )
        self.assertIn("## Active Goals", idx_text)
        self.assertIn("| Goal | Status | Progress | Module | Updated | Summary |", idx_text)
        self.assertIn("1/3 done (1 active, 1 todo)", idx_text)
        self.assertIn("## Todo", idx_text)

        # Open goal appears only in Active Goals, not duplicated in Active/Draft/Blocked or Todo sections
        goals_sec, rest_after_goals = idx_text.split("## Active, Draft, and Blocked", 1)
        self.assertIn(goal_id, goals_sec)
        self.assertNotIn(goal_id, rest_after_goals)

        # Todo task and active goals are never marked stale; active/draft tasks are marked stale
        goals_table = goals_sec.split("## Active Goals", 1)[1]
        active_sec = rest_after_goals.split("## Todo", 1)[0]
        todo_sec = idx_text.split("## Todo", 1)[1].split("## Completed", 1)[0]
        self.assertIn("20261201_sub-todo", todo_sec)
        self.assertNotIn("stale", todo_sec)
        self.assertNotIn("stale", goals_table)
        self.assertIn("(stale 30d)", active_sec)

        # Generated INDEX.md with Active Goals and Todo passes built-in markdown_lint with zero issues
        lint_script = SCRIPT_PATH.parent / "markdown_lint.py"
        lint_proc = subprocess.run(
            [sys.executable, "-B", str(lint_script), str(self.archive_root / "INDEX.md")],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(lint_proc.returncode, 0, lint_proc.stdout + lint_proc.stderr)

        # 4. Verify list, search, and stats behavior with --type and todo status
        list_goals = self.run_cli("list", "--root", str(self.archive_root), "--type", "goal", "--json")
        goals_payload = json.loads(list_goals.stdout)
        self.assertEqual(goals_payload["count"], 1)
        self.assertEqual(goals_payload["tasks"][0]["type"], "goal")
        self.assertEqual(
            goals_payload["tasks"][0]["progress"],
            {"total": 4, "effective_total": 3, "done": 1, "active": 1, "todo": 1, "closed": 1},
        )

        list_goals_plain = self.run_cli("list", "--root", str(self.archive_root), "--type", "goal")
        self.assertIn("[In Progress [Goal]]", list_goals_plain.stdout)
        self.assertIn("1/3 done (1 active, 1 todo)", list_goals_plain.stdout)

        list_active = self.run_cli("list", "--root", str(self.archive_root), "--active", "--json")
        active_ids = {item["id"] for item in json.loads(list_active.stdout)["tasks"]}
        self.assertNotIn("20261201_sub-todo", active_ids)
        self.assertIn("20261201_sub-active", active_ids)

        list_todo = self.run_cli("list", "--root", str(self.archive_root), "--status", "todo", "--json")
        self.assertEqual([item["id"] for item in json.loads(list_todo.stdout)["tasks"]], ["20261201_sub-todo"])

        search_goals = self.run_cli("search", "--root", str(self.archive_root), "--type", "goal")
        self.assertIn("MATCHES=1", search_goals.stdout)
        self.assertIn("[In Progress [Goal]]", search_goals.stdout)

        stats_json = json.loads(
            self.run_cli("stats", "--root", str(self.archive_root), "--today", "2026-12-31", "--json").stdout
        )
        self.assertEqual(stats_json["tasks"]["total"], 6)
        self.assertEqual(stats_json["tasks"]["goals"], 1)
        self.assertEqual(stats_json["tasks"]["active"], 2)
        self.assertEqual(stats_json["tasks"]["todo"], 1)
        self.assertEqual(stats_json["tasks"]["done"], 1)
        self.assertEqual(stats_json["tasks"]["closed"], 1)
        self.assertEqual(stats_json["tasks"]["stale"], 2)

        # 5. checkpoint supports --type alongside --kind (evidence routing) without CLI conflict
        report_src = self.workspace / "milestone-report.txt"
        report_src.write_text("ok\n", encoding="utf-8")
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261201_legacy-task",
            "--type",
            "goal",
            "--status",
            "done",
            "--close-sessions",
            "--kind",
            "report",
            "--from",
            str(report_src),
            "--note",
            "Promoted and completed goal",
            "--date",
            "2026-12-31",
        )
        idx_after_close = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        done_sec = idx_after_close.split("## Completed", 1)[1].split("## Abandoned and Archived", 1)[0]
        self.assertIn("Done [Goal]", done_sec)

        # Closing the remaining open goal removes the Active Goals section completely
        self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            goal_id,
            "--status",
            "done",
            "--close-sessions",
            "--date",
            "2026-12-31",
        )
        final_index = (self.archive_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertNotIn("## Active Goals", final_index)

        # 6. Verify Chinese localization rendering for goals and todo sections
        zh_root = self.workspace / "zh_goal_arch" / ".agent-archive"
        self.run_cli(
            "init",
            "--root",
            str(zh_root),
            "--lang",
            "zh",
            "--slug",
            "zh-goal",
            "--title",
            "中文阶段目标",
            "--type",
            "goal",
            "--status",
            "in_progress",
            "--date",
            "2026-12-25",
        )
        self.run_cli(
            "init",
            "--root",
            str(zh_root),
            "--slug",
            "zh-sub-done",
            "--title",
            "已完成子任务",
            "--status",
            "done",
            "--parent",
            "20261225_zh-goal",
            "--date",
            "2026-12-25",
        )
        self.run_cli(
            "init",
            "--root",
            str(zh_root),
            "--slug",
            "zh-sub-todo",
            "--title",
            "待办子任务",
            "--status",
            "todo",
            "--parent",
            "20261225_zh-goal",
            "--date",
            "2026-12-25",
        )
        zh_index = (zh_root / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("## 活跃目标", zh_index)
        self.assertIn("## 待办", zh_index)
        self.assertIn("1/2 已完成（进行中 0，待办 1）", zh_index)

    def test_v140_unchecked_todos_hint_goal_ready_advisory_and_validation(self) -> None:
        """
        Verifies non-blocking HINT [unchecked_todos] on done transitions (skipping code fences),
        doctor advisories (unchecked_todos and goal_ready_to_close), and schema/override validation.
        """

        # 1. Seed a goal and two subtasks; put unchecked checkboxes in prose and inside a code fence
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "ship-v14",
            "--title",
            "Ship v1.4",
            "--type",
            "goal",
            "--status",
            "in_progress",
            "--date",
            "2026-12-20",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "impl-core",
            "--title",
            "Implement core",
            "--status",
            "in_progress",
            "--parent",
            "20261220_ship-v14",
            "--date",
            "2026-12-20",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "dropped-goal",
            "--title",
            "Goal with only abandoned child",
            "--type",
            "goal",
            "--status",
            "in_progress",
            "--date",
            "2026-12-20",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "abandoned-child",
            "--title",
            "Abandoned child",
            "--status",
            "abandoned",
            "--parent",
            "20261220_dropped-goal",
            "--date",
            "2026-12-20",
        )

        impl_md = self.archive_root / "tasks" / "20261220_impl-core" / "TASK.md"
        base_text = impl_md.read_text(encoding="utf-8")
        appended_text = (
            base_text
            + "\n- [x] Finished item\n"
            + "- [ ] Leftover prose todo\n"
            + "1. [ ] Numbered leftover todo\n\n"
            + "```markdown\n"
            + "- [ ] Example inside code fence must be ignored\n"
            + "```\n"
        )
        impl_md.write_text(appended_text, encoding="utf-8")

        # 2. Both set-status and checkpoint emit non-blocking HINT [unchecked_todos] with exact prose count
        set_proc = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_impl-core",
            "--status",
            "done",
            "--close-sessions",
            "--date",
            "2026-12-25",
        )
        self.assertIn("HINT [unchecked_todos]", set_proc.stdout)
        self.assertIn("2 unchecked", set_proc.stdout)

        cp_proc = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_impl-core",
            "--status",
            "done",
            "--note",
            "Re-verified done checkpoint",
            "--date",
            "2026-12-25",
        )
        self.assertIn("HINT [unchecked_todos]", cp_proc.stdout)
        self.assertIn("2 unchecked", cp_proc.stdout)

        # 3. doctor --strict reports unchecked_todos and goal_ready_to_close as ADVISORIES (FINDINGS=0)
        doc_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
        )
        self.assertIn("FINDINGS=0", doc_proc.stdout)
        self.assertIn("ADVISORIES=2", doc_proc.stdout)
        self.assertIn("[unchecked_todos] 20261220_impl-core:", doc_proc.stdout)
        self.assertIn("[goal_ready_to_close] 20261220_ship-v14:", doc_proc.stdout)
        self.assertNotIn("20261220_dropped-goal", doc_proc.stdout)

        # 4. Legacy subset custom overrides remain valid; invalid task_type / index_goal_headers / meta.type fail
        cfg_path = self.archive_root / "config.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "lang": "en",
                    "overrides": {
                        "en": {
                            "index_totals": "Total {total} ({active}/{done}/{closed})",
                            "hook_header": "Archive {root_name}: {active}/{done}/{closed}",
                            "task_type": {"goal": "Milestone"},
                            "index_goal_headers": ["G", "S", "P", "M", "U", "D"],
                        }
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        valid_override_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
        )
        self.assertIn("FINDINGS=0", valid_override_doc.stdout)

        cfg_path.write_text(
            json.dumps(
                {
                    "lang": "en",
                    "overrides": {
                        "en": {
                            "task_type": {"epic": "Invalid"},
                            "index_goal_headers": ["Only", "Two"],
                        }
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        bad_cfg_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("task_type", bad_cfg_doc.stdout)
        self.assertIn("index_goal_headers", bad_cfg_doc.stdout)

        # Invalid meta.json type value is flagged as malformed_meta
        cfg_path.unlink()
        goal_meta_path = self.archive_root / "tasks" / "20261220_ship-v14" / "meta.json"
        bad_meta = json.loads(goal_meta_path.read_text(encoding="utf-8"))
        bad_meta["type"] = "epic"
        goal_meta_path.write_text(json.dumps(bad_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        bad_type_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("malformed_meta", bad_type_doc.stdout)
        self.assertIn("Unsupported task type", bad_type_doc.stdout)

    def test_v140_structured_records_dedup_changelog_and_recall(self) -> None:
        """
        Verifies checkpoint --decision/--ruled-out/--finding, log-change --kind, deduplication,
        CHANGELOG.md Markdown hygiene, and cross-task recall filtering/sorting/JSON output.
        """

        # 1. Seed two tasks in different modules
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "auth-refresh",
            "--title",
            "Auth token refresh",
            "--status",
            "in_progress",
            "--module",
            "Auth",
            "--ref",
            "PR#42",
            "--date",
            "2026-12-20",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "storage-lru",
            "--title",
            "Storage LRU tuning",
            "--status",
            "done",
            "--module",
            "Storage",
            "--date",
            "2026-12-19",
        )

        # 2. Single structured record via checkpoint with --reason (no --note/--change-title needed)
        cp_ruled = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--ruled-out",
            "Cross-tab lock via localStorage",
            "--reason",
            "Safari private mode drops storage events intermittently",
            "--date",
            "2026-12-21",
        )
        self.assertIn("RECORDS_ADDED=1", cp_ruled.stdout)
        self.assertNotIn("HINT [changelog_skipped]", cp_ruled.stdout)
        self.assertIn("MARKDOWN_ISSUES=0", cp_ruled.stdout)

        # Re-running the same (kind, text, reason) refreshes date monotonically without duplicating
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--ruled-out",
            "Cross-tab lock via localStorage",
            "--reason",
            "Safari private mode drops storage events intermittently",
            "--date",
            "2026-12-22",
        )
        self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--ruled-out",
            "Cross-tab lock via localStorage",
            "--reason",
            "Safari private mode drops storage events intermittently",
            "--date",
            "2026-12-21",
        )
        auth_meta = json.loads(
            (self.archive_root / "tasks" / "20261220_auth-refresh" / "meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(len(auth_meta["records"]), 1)
        self.assertEqual(auth_meta["records"][0]["date"], "2026-12-22")
        self.assertEqual(
            auth_meta["records"][0]["reason"],
            "Safari private mode drops storage events intermittently",
        )

        # 3a. Multiple structured records without --note render under localized Key Records heading
        #     and populate explicit session summary via fallback_record_summary when omitted
        cp_multi_only = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--decision",
            "Rotate refresh token on every reuse",
            "--finding",
            "Clock skew exceeded 15s on legacy mobile clients",
            "--agent",
            "Codex",
            "--session-id",
            "codex-rec-fallback",
            "--date",
            "2026-12-22",
        )
        self.assertIn("RECORDS_ADDED=2", cp_multi_only.stdout)
        self.assertIn("MARKDOWN_ISSUES=0", cp_multi_only.stdout)
        auth_meta_after_fallback = json.loads(
            (self.archive_root / "tasks" / "20261220_auth-refresh" / "meta.json").read_text(encoding="utf-8")
        )
        fallback_sess = next(
            s for s in auth_meta_after_fallback["sessions"] if s["session_id"] == "codex-rec-fallback"
        )
        self.assertEqual(fallback_sess["summary"], "[Decision] Rotate refresh token on every reuse")
        auth_changelog_mid = (
            self.archive_root / "tasks" / "20261220_auth-refresh" / "CHANGELOG.md"
        ).read_text(encoding="utf-8")
        self.assertIn("## 2026-12-22 - Key Records", auth_changelog_mid)

        # 3b. Multiple structured records combined with --note merge cleanly under one CHANGELOG entry
        cp_multi = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--note",
            "Finalized sliding token window",
            "--decision",
            "Use dual-token sliding expiration instead of silent re-login",
            "--finding",
            "Legacy lock added 180ms p95 latency under burst load",
            "--reason",
            "Prevent concurrent refresh storms",
            "--date",
            "2026-12-23",
        )
        self.assertIn("RECORDS_ADDED=2", cp_multi.stdout)
        self.assertIn("MARKDOWN_ISSUES=0", cp_multi.stdout)
        auth_changelog = (
            self.archive_root / "tasks" / "20261220_auth-refresh" / "CHANGELOG.md"
        ).read_text(encoding="utf-8")
        self.assertIn("- **[Decision]**: Use dual-token sliding expiration instead of silent re-login", auth_changelog)
        self.assertIn("- **[Finding]**: Legacy lock added 180ms p95 latency under burst load", auth_changelog)

        # 4. log-change --kind mirrors a structured record into meta.json
        lc_proc = self.run_cli(
            "log-change",
            "--root",
            str(self.archive_root),
            "--task",
            "20261219_storage-lru",
            "--title",
            "Cache benchmark",
            "--summary",
            "LRU cap at 256 MB keeps RSS flat under replay",
            "--reason",
            "Measured over 24h production trace",
            "--kind",
            "finding",
            "--date",
            "2026-12-24",
        )
        self.assertIn("RECORDS_ADDED=1", lc_proc.stdout)

        # 5. Upfront validation rejects blank structured flags and dangling --reason
        blank_flag = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--decision",
            "   ",
            expect_ok=False,
        )
        self.assertNotEqual(blank_flag.returncode, 0)

        dangling_reason = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_auth-refresh",
            "--reason",
            "No target entry",
            expect_ok=False,
        )
        self.assertNotEqual(dangling_reason.returncode, 0)

        # 6. Cross-task recall filters by module, kind, status, task, keyword, limit, and JSON
        recall_all = json.loads(self.run_cli("recall", "--root", str(self.archive_root), "--json").stdout)
        self.assertEqual(recall_all["count"], 6)
        self.assertEqual(recall_all["total_matched"], 6)
        # Newest record date (2026-12-24) comes first
        self.assertEqual(recall_all["records"][0]["task_id"], "20261219_storage-lru")
        self.assertEqual(recall_all["records"][0]["kind"], "finding")

        recall_auth = self.run_cli("recall", "--root", str(self.archive_root), "--module", "Auth")
        self.assertIn("RECORDS=5", recall_auth.stdout)
        self.assertIn("[Ruled Out] 2026-12-22 (`20261220_auth-refresh`, Auth):", recall_auth.stdout)
        self.assertIn("Reason: Safari private mode drops storage events intermittently", recall_auth.stdout)

        recall_done_status = json.loads(
            self.run_cli("recall", "--root", str(self.archive_root), "--status", "done", "--json").stdout
        )
        self.assertEqual(recall_done_status["count"], 1)
        self.assertEqual(recall_done_status["records"][0]["task_id"], "20261219_storage-lru")

        recall_safari = json.loads(
            self.run_cli("recall", "safari", "--root", str(self.archive_root), "--kind", "ruled_out", "--json").stdout
        )
        self.assertEqual(recall_safari["count"], 1)
        self.assertEqual(recall_safari["records"][0]["text"], "Cross-tab lock via localStorage")

        recall_limited = json.loads(
            self.run_cli("recall", "--root", str(self.archive_root), "--limit", "2", "--json").stdout
        )
        self.assertEqual(recall_limited["count"], 2)
        self.assertEqual(recall_limited["total_matched"], 6)

        recall_unlimited = json.loads(
            self.run_cli("recall", "--root", str(self.archive_root), "--limit", "0", "--json").stdout
        )
        self.assertEqual(recall_unlimited["count"], 6)

        # Reject negative --limit and path-traversal --task values cleanly
        neg_limit = self.run_cli("recall", "--root", str(self.archive_root), "--limit", "-1", expect_ok=False)
        self.assertNotEqual(neg_limit.returncode, 0)

        traversal_task = self.run_cli(
            "recall", "--root", str(self.archive_root), "--task", "../escape", expect_ok=False
        )
        self.assertNotEqual(traversal_task.returncode, 0)

        # Renamed task folder matches --task by both new folder name and original meta['id']
        renamed_src = self.archive_root / "tasks" / "20261219_storage-lru"
        renamed_dst = self.archive_root / "tasks" / "20261219_storage-lru-renamed"
        renamed_src.rename(renamed_dst)
        try:
            by_dir = json.loads(
                self.run_cli(
                    "recall", "--root", str(self.archive_root), "--task", "20261219_storage-lru-renamed", "--json"
                ).stdout
            )
            by_meta_id = json.loads(
                self.run_cli(
                    "recall", "--root", str(self.archive_root), "--task", "20261219_storage-lru", "--json"
                ).stdout
            )
            self.assertEqual(by_dir["count"], 1)
            self.assertEqual(by_meta_id["count"], 1)
            self.assertEqual(by_meta_id["records"][0]["task_id"], "20261219_storage-lru-renamed")
        finally:
            renamed_dst.rename(renamed_src)

        recall_empty = self.run_cli("recall", "nonexistent-keyword", "--root", str(self.archive_root))
        self.assertIn("RECORDS=0", recall_empty.stdout)
        self.assertIn("No matching structured records.", recall_empty.stdout)

    def test_v140_sparse_archive_hint_and_records_doctor_validation(self) -> None:
        """
        Verifies non-blocking HINT [sparse_archive] on done transitions (skipping code fences),
        doctor validation for malformed meta.records and config overrides.record_kind, and resilience.
        """

        # 1. Closing a freshly initialized task with untouched placeholders triggers HINT [sparse_archive]
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "sparse-task",
            "--title",
            "Sparse task",
            "--status",
            "in_progress",
            "--date",
            "2026-12-20",
        )
        sparse_done = self.run_cli(
            "set-status",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_sparse-task",
            "--status",
            "done",
            "--close-sessions",
            "--date",
            "2026-12-25",
        )
        self.assertIn("HINT [sparse_archive]", sparse_done.stdout)
        self.assertIn("no milestone changelog entries or structured records", sparse_done.stdout)
        self.assertIn("template placeholder(s)", sparse_done.stdout)

        # 2. Replacing placeholders (even with a fenced TBD example) and logging a decision clears the hint
        task_md = self.archive_root / "tasks" / "20261220_sparse-task" / "TASK.md"
        cleaned_text = task_md.read_text(encoding="utf-8").replace(": TBD", ": Documented")
        cleaned_text += "\n```markdown\n- **Scope**: TBD\n- **Out of Scope**: TBD\n- **Acceptance Criteria**: TBD\n```\n"
        task_md.write_text(cleaned_text, encoding="utf-8")

        rich_done = self.run_cli(
            "checkpoint",
            "--root",
            str(self.archive_root),
            "--task",
            "20261220_sparse-task",
            "--status",
            "done",
            "--decision",
            "Keep single-pass parser",
            "--reason",
            "Zero extra memory allocations",
            "--date",
            "2026-12-25",
        )
        self.assertNotIn("HINT [sparse_archive]", rich_done.stdout)

        # 3. doctor validates malformed meta.records while recall stays resilient
        meta_path = self.archive_root / "tasks" / "20261220_sparse-task" / "meta.json"
        corrupt_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        corrupt_meta["records"] = [
            {"kind": "decision", "date": "2026-12-25", "text": "Valid record"},
            {"kind": "unknown_kind", "date": "2026-12-25", "text": "Bad kind"},
            {"kind": "finding", "date": "not-a-date", "text": "Bad date"},
            {"kind": "ruled_out", "date": "2026-12-25", "text": "Bad reason type", "reason": 42},
        ]
        meta_path.write_text(json.dumps(corrupt_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        recall_resilient = json.loads(self.run_cli("recall", "--root", str(self.archive_root), "--json").stdout)
        self.assertEqual(recall_resilient["count"], 3)

        bad_rec_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("record #2", bad_rec_doc.stdout)
        self.assertIn("record #3", bad_rec_doc.stdout)
        self.assertIn("record #4", bad_rec_doc.stdout)

        # Non-list meta.records reports invalid field
        corrupt_meta["records"] = "bad-records-string"
        meta_path.write_text(json.dumps(corrupt_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        bad_list_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("`records`", bad_list_doc.stdout)

        # 4. doctor validates overrides.record_kind in config.json
        corrupt_meta.pop("records", None)
        meta_path.write_text(json.dumps(corrupt_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        cfg_path = self.archive_root / "config.json"
        cfg_path.write_text(
            json.dumps(
                {
                    "lang": "en",
                    "overrides": {
                        "en": {
                            "record_kind": {"invalid_rec": "Oops"},
                        }
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        bad_ov_doc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("valid record kind keys", bad_ov_doc.stdout)

    def test_v140_doctor_task_filter_scoping_fixes_and_goal_advisory(self) -> None:
        """
        Verifies repeatable doctor --task scoping, missing/invalid task errors, malformed/symlink
        task reporting, scoped --fix/--dry-run/--prune-orphaned-evidence, and sibling goal advisories.
        """

        # 1. Seed clean, stale/broken, fixable-A/B, missing-meta, and open-goal tasks
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--lang",
            "en",
            "--slug",
            "clean-task",
            "--title",
            "Clean Task",
            "--status",
            "in_progress",
            "--date",
            "2026-12-25",
        )
        self.run_cli(
            "init",
            "--root",
            str(self.archive_root),
            "--slug",
            "stale-broken",
            "--title",
            "Stale Broken Task",
            "--status",
            "in_progress",
            "--date",
            "2026-12-10",
        )
        stale_doc = self.archive_root / "tasks" / "20261210_stale-broken" / "TASK.md"
        stale_doc.write_text(
            stale_doc.read_text(encoding="utf-8") + "\nSee [missing](evidence/missing.log).\n",
            encoding="utf-8",
        )

        # Create two fixable tasks with identical issues (missing H1, lingering session, orphan evidence)
        for slug, sess_id in (("fix-target-a", "sess-a"), ("fix-target-b", "sess-b")):
            self.run_cli(
                "init",
                "--root",
                str(self.archive_root),
                "--slug",
                slug,
                "--title",
                f"Fix {slug}",
                "--status",
                "in_progress",
                "--agent",
                "Codex",
                "--session-id",
                sess_id,
                "--date",
                "2026-12-25",
            )
            task_id = f"20261225_{slug}"
            self.run_cli(
                "set-status",
                "--root",
                str(self.archive_root),
                "--task",
                task_id,
                "--status",
                "done",
                "--date",
                "2026-12-25",
            )
            t_dir = self.archive_root / "tasks" / task_id
            t_md = t_dir / "TASK.md"
            raw_lines = t_md.read_text(encoding="utf-8").splitlines()
            t_md.write_text("\n".join(raw_lines[2:]) + "\n", encoding="utf-8")
            ev_dir = t_dir / "evidence" / "screenshots"
            ev_dir.mkdir(parents=True, exist_ok=True)
            (ev_dir / f"orphan_{slug}.png").write_bytes(b"PNG")

        # Create a task directory lacking meta.json and a stray non-directory file under tasks/
        tasks_root = self.archive_root / "tasks"
        missing_meta_dir = tasks_root / "20261225_no-meta-dir"
        missing_meta_dir.mkdir(parents=True, exist_ok=True)
        (tasks_root / "stray.txt").write_text("not a task dir\n", encoding="utf-8")

        # Create two open goals whose active-scope subtasks are all done
        for goal_slug, child_slug in (
            ("epic-ready", "epic-child"),
            ("other-epic-ready", "other-child"),
        ):
            self.run_cli(
                "init",
                "--root",
                str(self.archive_root),
                "--type",
                "goal",
                "--slug",
                goal_slug,
                "--title",
                f"Goal {goal_slug}",
                "--status",
                "in_progress",
                "--date",
                "2026-12-25",
            )
            self.run_cli(
                "init",
                "--root",
                str(self.archive_root),
                "--slug",
                child_slug,
                "--title",
                f"Child {child_slug}",
                "--parent",
                f"20261225_{goal_slug}",
                "--status",
                "in_progress",
                "--date",
                "2026-12-25",
            )
            self.run_cli(
                "set-status",
                "--root",
                str(self.archive_root),
                "--task",
                f"20261225_{child_slug}",
                "--status",
                "done",
                "--close-sessions",
                "--date",
                "2026-12-25",
            )

        # 2. Single and repeatable --task scopes SCANNED_TASKS and FINDINGS strictly
        clean_only = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_clean-task",
            "--task",
            "20261225_clean-task",
            "--today",
            "2026-12-25",
            "--strict",
        )
        self.assertIn("SCANNED_TASKS=1", clean_only.stdout)
        self.assertIn("FINDINGS=0", clean_only.stdout)

        pair_check = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_clean-task",
            "--task",
            "20261210_stale-broken",
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("SCANNED_TASKS=2", pair_check.stdout)
        self.assertIn("FINDINGS=2", pair_check.stdout)
        self.assertIn("[stale_task] 20261210_stale-broken", pair_check.stdout)
        self.assertIn("[link_issue] 20261210_stale-broken", pair_check.stdout)
        self.assertNotIn("20261225_no-meta-dir", pair_check.stdout)
        self.assertNotIn("20261225_fix-target-a", pair_check.stdout)
        self.assertNotIn("20261225_fix-target-b", pair_check.stdout)

        # 3. Non-existent, stray-file, and invalid traversal --task fail loudly
        missing_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_does-not-exist",
            "--today",
            "2026-12-25",
            expect_ok=False,
        )
        self.assertNotIn("SCANNED_TASKS=0", missing_proc.stdout)
        self.assertIn("Task directory not found", missing_proc.stderr)

        stray_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "stray.txt",
            "--today",
            "2026-12-25",
            expect_ok=False,
        )
        self.assertIn("Task directory not found", stray_proc.stderr)

        traversal_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "../escape",
            "--today",
            "2026-12-25",
            expect_ok=False,
        )
        self.assertIn("Invalid --task", traversal_proc.stderr)

        # 4. Targeted directory missing meta.json (and symlink when OS allows) reports [malformed_meta]
        no_meta_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_no-meta-dir",
            "--today",
            "2026-12-25",
            "--strict",
            expect_ok=False,
        )
        self.assertIn("SCANNED_TASKS=0", no_meta_proc.stdout)
        self.assertIn("FINDINGS=1", no_meta_proc.stdout)
        self.assertIn("[malformed_meta] 20261225_no-meta-dir", no_meta_proc.stdout)

        external_target = self.workspace / "external_dir"
        external_target.mkdir(parents=True, exist_ok=True)
        symlink_dir = tasks_root / "20261225_symlink-dir"
        symlink_created = False
        try:
            os.symlink(str(external_target), str(symlink_dir), target_is_directory=True)
            symlink_created = True
        except (OSError, NotImplementedError):
            symlink_created = False

        if symlink_created:
            symlink_proc = self.run_cli(
                "doctor",
                "--root",
                str(self.archive_root),
                "--task",
                "20261225_symlink-dir",
                "--today",
                "2026-12-25",
                "--strict",
                expect_ok=False,
            )
            self.assertIn("SCANNED_TASKS=0", symlink_proc.stdout)
            self.assertIn("FINDINGS=1", symlink_proc.stdout)
            self.assertIn("[malformed_meta] 20261225_symlink-dir", symlink_proc.stdout)

        # 5. Scoped --fix --prune-orphaned-evidence (and --dry-run) touches only targeted task A
        task_a_dir = tasks_root / "20261225_fix-target-a"
        task_b_dir = tasks_root / "20261225_fix-target-b"
        orphan_a = task_a_dir / "evidence" / "screenshots" / "orphan_fix-target-a.png"
        orphan_b = task_b_dir / "evidence" / "screenshots" / "orphan_fix-target-b.png"

        dry_scoped = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_fix-target-a",
            "--today",
            "2026-12-25",
            "--fix",
            "--prune-orphaned-evidence",
            "--dry-run",
        )
        self.assertIn("FIX_MODE=dry-run", dry_scoped.stdout)
        self.assertIn("WOULD_FIX=3", dry_scoped.stdout)
        self.assertIn("20261225_fix-target-a", dry_scoped.stdout)
        self.assertNotIn("20261225_fix-target-b", dry_scoped.stdout)
        self.assertTrue(orphan_a.exists())
        self.assertTrue(orphan_b.exists())
        self.assertFalse((task_a_dir / "TASK.md").read_text(encoding="utf-8").startswith("# "))

        apply_scoped = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_fix-target-a",
            "--today",
            "2026-12-25",
            "--fix",
            "--prune-orphaned-evidence",
            "--strict",
        )
        self.assertIn("FIX_MODE=apply", apply_scoped.stdout)
        self.assertIn("FIXED_COUNT=3", apply_scoped.stdout)
        self.assertIn("SCANNED_TASKS=1", apply_scoped.stdout)
        self.assertIn("FINDINGS=0", apply_scoped.stdout)
        self.assertTrue((task_a_dir / "TASK.md").read_text(encoding="utf-8").startswith("# Fix fix-target-a"))
        self.assertEqual(
            json.loads((task_a_dir / "meta.json").read_text(encoding="utf-8"))["sessions"][0]["status"],
            "done",
        )
        self.assertFalse(orphan_a.exists())

        # Unrelated task B remains untouched across H1, lingering session, and orphaned evidence
        self.assertFalse((task_b_dir / "TASK.md").read_text(encoding="utf-8").startswith("# "))
        self.assertEqual(
            json.loads((task_b_dir / "meta.json").read_text(encoding="utf-8"))["sessions"][0]["status"],
            "active",
        )
        self.assertTrue(orphan_b.exists())

        # 6. Targeted open goal emits [goal_ready_to_close] using sibling subtask metadata only for itself
        goal_proc = self.run_cli(
            "doctor",
            "--root",
            str(self.archive_root),
            "--task",
            "20261225_epic-ready",
            "--today",
            "2026-12-25",
            "--strict",
        )
        self.assertIn("SCANNED_TASKS=1", goal_proc.stdout)
        self.assertIn("FINDINGS=0", goal_proc.stdout)
        self.assertIn("ADVISORIES=1", goal_proc.stdout)
        self.assertIn("[goal_ready_to_close] 20261225_epic-ready", goal_proc.stdout)
        self.assertNotIn("20261225_other-epic-ready", goal_proc.stdout)


if __name__ == "__main__":
    unittest.main()
