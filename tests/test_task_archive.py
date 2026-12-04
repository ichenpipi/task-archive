"""
End-to-end CLI test suite for task_archive.py.

Exercises initialization, localization, session takeover, changelog updates,
evidence collection, link health checks, indexing, and search through the
real command-line entrypoint in isolated temporary directories.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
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
    ) -> subprocess.CompletedProcess[str]:
        """
        Executes task_archive.py as a subprocess and asserts the expected exit status.

        :param args: CLI arguments passed after the script path
        :param expect_ok: Whether the command is expected to exit with code 0
        :returns: CompletedProcess containing captured stdout and stderr
        """

        proc = subprocess.run(
            [sys.executable, "-B", str(SCRIPT_PATH), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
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
            self.assertEqual(set(raw_pack["session_status"].keys()), set(base["session_status"].keys()), lang)
            self.assertEqual(len(raw_pack["index_headers"]), 6, lang)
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
        readme_files = [
            plugin_root / "README.md",
            plugin_root / "docs" / "README.zh-CN.md",
            plugin_root / "docs" / "README.zh-TW.md",
            plugin_root / "docs" / "README.ja.md",
            plugin_root / "docs" / "README.ko.md",
            plugin_root / "docs" / "README.es.md",
            plugin_root / "docs" / "README.fr.md",
            plugin_root / "docs" / "README.de.md",
            plugin_root / "docs" / "README.pt.md",
            plugin_root / "docs" / "README.ru.md",
        ]
        self.assertFalse((plugin_root / "README.zh-CN.md").exists())

        link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        img_re = re.compile(r'<img\s+[^>]*src="([^"]+)"')
        for md_file in readme_files:
            self.assertTrue(md_file.is_file(), f"Missing README: {md_file}")
            text = md_file.read_text(encoding="utf-8")
            self.assertIn("English", text)
            self.assertIn("简体中文", text)
            self.assertIn("Русский", text)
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


if __name__ == "__main__":
    unittest.main()
