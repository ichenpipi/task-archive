"""
Tests for the cross-client SessionStart lifecycle hook and plugin hook commands.

Covers silent no-op behavior on projects without .agent-archive/, localized
active-task injection across Antigravity, Claude Code/Codex/WorkBuddy, Cursor,
and Copilot formats, plus real shell execution of bundled hook commands.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


# Plugin root directory containing hooks/, skills/, and plugin manifests
PLUGIN_ROOT = Path(__file__).resolve().parent.parent

# CLI script path for preparing test archive fixtures
CLI_SCRIPT = PLUGIN_ROOT / "skills" / "task-archive" / "scripts" / "task_archive.py"

# SessionStart hook script under test
HOOK_SCRIPT = PLUGIN_ROOT / "hooks" / "session_start.py"


class SessionStartHookTestCase(unittest.TestCase):
    """
    Verifies SessionStart hook behavior, output schemas, and cross-platform invocation.
    """

    def setUp(self) -> None:
        """
        Creates an isolated temporary workspace directory for each test.
        """

        self._temp_dir = tempfile.TemporaryDirectory(prefix="task-archive-hook-test-")
        self.workspace = Path(self._temp_dir.name)

    def tearDown(self) -> None:
        """
        Cleans up the temporary workspace after each test completes.
        """

        self._temp_dir.cleanup()

    def run_hook(
        self,
        payload: dict[str, object],
        *extra_args: str,
        env_overrides: dict[str, str] | None = None,
    ) -> dict[str, object]:
        """
        Runs session_start.py with JSON on stdin and parses its JSON stdout.

        :param payload: Input hook JSON object
        :param extra_args: Optional CLI arguments for session_start.py
        :param env_overrides: Optional environment variable overrides
        :returns: Parsed JSON object from stdout
        """

        env = os.environ.copy()
        for key in ("PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CURSOR_PROJECT_DIR", "COPILOT_CLI"):
            env.pop(key, None)

        if env_overrides:
            env.update(env_overrides)

        proc = subprocess.run(
            [sys.executable, "-B", str(HOOK_SCRIPT), *extra_args],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"Hook failed: {proc.stderr}")
        return json.loads(proc.stdout)

    def seed_archive(self, lang: str = "en") -> None:
        """
        Populates self.workspace/.agent-archive with one active task and one completed task.

        :param lang: Archive language code (en / zh)
        """

        archive_root = self.workspace / ".agent-archive"
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "init",
                "--root",
                str(archive_root),
                "--lang",
                lang,
                "--slug",
                "active-feature",
                "--title",
                "Active task title" if lang == "en" else "活跃任务标题",
                "--module",
                "Core",
                "--status",
                "in_progress",
                "--ref",
                "PR#55",
                "--summary",
                "Working on token refresh" if lang == "en" else "正在推进令牌刷新重构",
                "--date",
                "2026-11-20",
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "init",
                "--root",
                str(archive_root),
                "--lang",
                lang,
                "--slug",
                "done-feature",
                "--title",
                "Done task" if lang == "en" else "已完成任务",
                "--status",
                "done",
                "--date",
                "2026-12-01",
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    def test_silent_noop_when_no_archive_exists(self) -> None:
        """
        Verifies projects without .agent-archive/ return an empty JSON object with zero noise.
        """

        out = self.run_hook({"workspacePaths": [str(self.workspace)]})
        self.assertEqual(out, {})

    def test_antigravity_and_chinese_output_protocol(self) -> None:
        """
        Verifies Antigravity injectSteps format and Chinese localized stale-task summary.
        """

        self.seed_archive(lang="zh")
        out = self.run_hook(
            {
                "conversationId": "11111111-2222-3333-4444-555555555555",
                "workspacePaths": [str(self.workspace)],
            },
            "--today",
            "2026-12-04",
        )
        self.assertIn("injectSteps", out)
        steps = out["injectSteps"]
        self.assertIsInstance(steps, list)
        msg = steps[0]["systemMessage"]["systemMessage"]
        self.assertIn("检测到项目任务归档", msg)
        self.assertIn("20261120_active-feature", msg)
        self.assertIn("停滞 14 天", msg)
        self.assertIn("已完成：1", msg)

    def test_claude_codex_cursor_and_copilot_protocols(self) -> None:
        """
        Verifies output schemas for Claude Code/Codex, Cursor, and Copilot CLI hosts.
        """

        self.seed_archive(lang="en")

        # Claude Code / Codex / WorkBuddy
        claude_out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-04")
        hook_out = claude_out["hookSpecificOutput"]
        self.assertEqual(hook_out["hookEventName"], "SessionStart")
        self.assertIn("20261120_active-feature", hook_out["additionalContext"])
        self.assertIn("stale 14d", hook_out["additionalContext"])

        # Cursor
        cursor_out = self.run_hook(
            {"workspace_roots": [str(self.workspace)]},
            "--today",
            "2026-12-04",
        )
        self.assertIn("additional_context", cursor_out)
        self.assertIn("20261120_active-feature", cursor_out["additional_context"])

        # Copilot CLI
        copilot_out = self.run_hook(
            {"cwd": str(self.workspace)},
            "--today",
            "2026-12-04",
            env_overrides={"COPILOT_CLI": "1"},
        )
        self.assertIn("additionalContext", copilot_out)
        self.assertIn("20261120_active-feature", copilot_out["additionalContext"])

    def test_bundled_hook_manifest_commands_execute_cross_platform(self) -> None:
        """
        Verifies the exact shell commands in hooks.json and claude-codex-hooks.json run cleanly.
        """

        self.seed_archive(lang="en")

        # 1. Antigravity root hooks.json command runs from PLUGIN_ROOT
        agy_hooks = json.loads((PLUGIN_ROOT / "hooks.json").read_text(encoding="utf-8"))
        agy_cmd = agy_hooks["task-archive-recall"]["SessionStart"][0]["command"]
        agy_proc = subprocess.run(
            agy_cmd,
            shell=True,
            cwd=str(PLUGIN_ROOT),
            input=json.dumps({"workspacePaths": [str(self.workspace)]}),
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertEqual(agy_proc.returncode, 0, f"Antigravity hook cmd failed: {agy_proc.stderr}")
        agy_json = json.loads(agy_proc.stdout)
        self.assertIn("injectSteps", agy_json)

        # 2. Claude Code / Codex hooks/claude-codex-hooks.json command uses CLAUDE_PLUGIN_ROOT
        cc_hooks = json.loads((PLUGIN_ROOT / "hooks" / "claude-codex-hooks.json").read_text(encoding="utf-8"))
        cc_cmd = cc_hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        env = os.environ.copy()
        env["CLAUDE_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
        cc_proc = subprocess.run(
            cc_cmd,
            shell=True,
            cwd=str(self.workspace),
            input=json.dumps({"cwd": str(self.workspace)}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
        self.assertEqual(cc_proc.returncode, 0, f"Claude/Codex hook cmd failed: {cc_proc.stderr}")
        cc_json = json.loads(cc_proc.stdout)
        self.assertIn("hookSpecificOutput", cc_json)
        self.assertIn("20261120_active-feature", cc_json["hookSpecificOutput"]["additionalContext"])

        # 3. Cursor hooks/cursor-hooks.json command uses CURSOR_PLUGIN_ROOT and emits additional_context
        cur_hooks = json.loads((PLUGIN_ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(cur_hooks["version"], 1)
        cur_cmd = cur_hooks["hooks"]["sessionStart"][0]["command"]
        cur_env = os.environ.copy()
        cur_env.pop("CLAUDE_PLUGIN_ROOT", None)
        cur_env.pop("PLUGIN_ROOT", None)
        cur_env["CURSOR_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
        cur_proc = subprocess.run(
            cur_cmd,
            shell=True,
            cwd=str(self.workspace),
            input=json.dumps({"workspace_roots": [str(self.workspace)]}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=cur_env,
        )
        self.assertEqual(cur_proc.returncode, 0, f"Cursor hook cmd failed: {cur_proc.stderr}")
        cur_json = json.loads(cur_proc.stdout)
        self.assertIn("additional_context", cur_json)
        self.assertIn("20261120_active-feature", cur_json["additional_context"])

        # Confirm neither command created a stray literal NUL file on Unix or Windows
        self.assertNotIn("NUL", [entry.name for entry in PLUGIN_ROOT.iterdir()])
        self.assertNotIn("NUL", [entry.name for entry in self.workspace.iterdir()])

    def test_subdirectory_upward_lookup_and_multi_workspace_disambiguation(self) -> None:
        """
        Verifies upward search inside Git repos, non-Git boundary protection, and multi-root aggregation.
        """

        # Mark self.workspace as a Git repo so nested subdirectories resolve up to repo root
        (self.workspace / ".git").mkdir()
        self.seed_archive(lang="en")
        nested_dir = self.workspace / "packages" / "web"
        nested_dir.mkdir(parents=True)

        # 1. Subdirectory inside a Git repo walks up to repo/.agent-archive and includes folder name
        sub_out = self.run_hook({"cwd": str(nested_dir)}, "--today", "2026-12-04")
        sub_ctx = sub_out["hookSpecificOutput"]["additionalContext"]
        self.assertIn(f"`{self.workspace.name}/.agent-archive/`", sub_ctx)
        self.assertNotIn("task_archive.py search", sub_ctx)

        # 2. Non-Git child directory does NOT climb above itself to grab an unrelated parent archive
        non_git_parent = self.workspace.parent / (self.workspace.name + "_nongit_parent")
        non_git_child = non_git_parent / "subproject"
        (non_git_parent / ".agent-archive" / "tasks").mkdir(parents=True, exist_ok=True)
        non_git_child.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "init",
                "--root",
                str(non_git_parent / ".agent-archive"),
                "--slug",
                "parent-only",
                "--title",
                "Parent task",
                "--status",
                "in_progress",
                "--date",
                "2026-12-01",
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

        # 3. Multi-root workspace: empty archive in root 1 does not hide active tasks in root 2,
        #    and two populated roots are both reported together
        ws_empty_archive = self.workspace.parent / (self.workspace.name + "_empty_arch")
        (ws_empty_archive / ".agent-archive" / "tasks").mkdir(parents=True, exist_ok=True)
        ws_second_active = self.workspace.parent / (self.workspace.name + "_second_active")
        ws_second_active.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "init",
                "--root",
                str(ws_second_active / ".agent-archive"),
                "--slug",
                "second-root-task",
                "--title",
                "Second root active task",
                "--status",
                "in_progress",
                "--date",
                "2026-12-03",
            ],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        try:
            # Non-Git child stays silent
            non_git_out = self.run_hook({"cwd": str(non_git_child)}, "--today", "2026-12-04")
            self.assertEqual(non_git_out, {})

            # Root 1 empty archive skipped, root 2 reported
            skip_empty_out = self.run_hook(
                {"workspacePaths": [str(ws_empty_archive), str(self.workspace)]},
                "--today",
                "2026-12-04",
            )
            skip_msg = skip_empty_out["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn(f"`{self.workspace.name}/.agent-archive/`", skip_msg)

            # Both active roots reported together
            both_out = self.run_hook(
                {"workspacePaths": [str(self.workspace), str(ws_second_active)]},
                "--today",
                "2026-12-04",
            )
            both_msg = both_out["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("20261120_active-feature", both_msg)
            self.assertIn("20261203_second-root-task", both_msg)

            # claude-codex-hooks.json with PLUGIN_ROOT (no CLAUDE_PLUGIN_ROOT) still emits hookSpecificOutput
            cc_hooks = json.loads((PLUGIN_ROOT / "hooks" / "claude-codex-hooks.json").read_text(encoding="utf-8"))
            cc_cmd = cc_hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]
            env = os.environ.copy()
            env.pop("CLAUDE_PLUGIN_ROOT", None)
            env.pop("CODEX_PLUGIN_ROOT", None)
            env["PLUGIN_ROOT"] = str(PLUGIN_ROOT)
            cc_proc = subprocess.run(
                cc_cmd,
                shell=True,
                cwd=str(self.workspace),
                input=json.dumps({"cwd": str(self.workspace)}),
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
            )
            self.assertEqual(cc_proc.returncode, 0, cc_proc.stderr)
            cc_json = json.loads(cc_proc.stdout)
            self.assertIn("hookSpecificOutput", cc_json)
            self.assertNotIn("injectSteps", cc_json)
            # Multi-root isolation: one workspace with invalid stale_days does not silence healthy workspaces
            ws_badcfg = self.workspace.parent / (self.workspace.name + "_badcfg")
            ws_badcfg_root = ws_badcfg / ".agent-archive"
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(CLI_SCRIPT),
                    "init",
                    "--root",
                    str(ws_badcfg_root),
                    "--slug",
                    "badcfg-task",
                    "--title",
                    "Task with negative stale_days config",
                    "--status",
                    "in_progress",
                    "--date",
                    "2026-12-03",
                ],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            (ws_badcfg_root / "config.json").write_text(
                json.dumps({"lang": "en", "stale_days": -5}) + "\n",
                encoding="utf-8",
            )
            try:
                isolated_out = self.run_hook(
                    {"workspacePaths": [str(ws_badcfg), str(self.workspace)]},
                    "--today",
                    "2026-12-04",
                )
                isolated_msg = isolated_out["injectSteps"][0]["systemMessage"]["systemMessage"]
                self.assertIn("20261120_active-feature", isolated_msg)
                self.assertIn("20261203_badcfg-task", isolated_msg)

                # Invalid --today falls back cleanly to local today instead of dropping context
                bad_today_out = self.run_hook(
                    {"cwd": str(self.workspace)},
                    "--today",
                    "not-a-date",
                )
                self.assertIn("20261120_active-feature", bad_today_out["hookSpecificOutput"]["additionalContext"])

                # Nested workspaces [repo/pkg, repo/pkg/sub] must NOT leak repo/.agent-archive
                nested_repo = self.workspace.parent / (self.workspace.name + "_nested_leak")
                (nested_repo / ".git").mkdir(parents=True, exist_ok=True)
                pkg_dir = nested_repo / "pkg"
                sub_dir = pkg_dir / "sub"
                sub_dir.mkdir(parents=True, exist_ok=True)
                for target_root, slug in ((nested_repo / ".agent-archive", "root-only"), (pkg_dir / ".agent-archive", "pkg-only")):
                    subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            str(CLI_SCRIPT),
                            "init",
                            "--root",
                            str(target_root),
                            "--slug",
                            slug,
                            "--title",
                            slug,
                            "--module",
                            "ModA\nModB",
                            "--status",
                            "in_progress",
                            "--date",
                            "2026-12-03",
                        ],
                        check=True,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                    )
                try:
                    nested_out = self.run_hook(
                        {"workspacePaths": [str(pkg_dir), str(sub_dir)]},
                        "--today",
                        "2026-12-04",
                    )
                    nested_msg = nested_out["injectSteps"][0]["systemMessage"]["systemMessage"]
                    self.assertIn("20261203_pkg-only", nested_msg)
                    self.assertNotIn("20261203_root-only", nested_msg)
                    self.assertIn("ModA ModB", nested_msg)
                finally:
                    import shutil as _shutil2

                    _shutil2.rmtree(nested_repo, ignore_errors=True)
            finally:
                import shutil as _shutil

                _shutil.rmtree(ws_badcfg, ignore_errors=True)
        finally:
            import shutil

            shutil.rmtree(non_git_parent, ignore_errors=True)
            shutil.rmtree(ws_empty_archive, ignore_errors=True)
            shutil.rmtree(ws_second_active, ignore_errors=True)

    def test_multilingual_hook_output_across_all_builtin_locales(self) -> None:
        """
        Verifies SessionStart hook renders native localized context for every built-in non-English locale.
        """

        import shutil

        expected_markers = {
            "zh-tw": ("偵測到專案任務封存", "目前未結束任務", "停滯 14 天"),
            "ja": ("プロジェクトアーカイブ", "未完了タスク", "14 日滞留"),
            "ko": ("프로젝트 아카이브", "미완료 작업", "14일 정체"),
            "es": ("Archivo detectado", "Tareas abiertas", "inactiva 14d"),
            "fr": ("Archive détectée", "Tâches ouvertes", "inactive 14j"),
            "de": ("Archiv gefunden", "Offene Aufgaben", "14 Tg. inaktiv"),
            "pt": ("Arquivo detectado", "Tarefas abertas", "parada há 14d"),
            "ru": ("Обнаружен архив", "Открытые задачи", "простой 14 дн."),
        }
        for lang, markers in expected_markers.items():
            ws = self.workspace.parent / f"{self.workspace.name}_lang_{lang}"
            ws.mkdir(parents=True, exist_ok=True)
            try:
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(CLI_SCRIPT),
                        "init",
                        "--root",
                        str(ws / ".agent-archive"),
                        "--lang",
                        lang,
                        "--slug",
                        "hook-i18n",
                        "--title",
                        f"Task {lang}",
                        "--status",
                        "in_progress",
                        "--date",
                        "2026-11-20",
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                out = self.run_hook({"cwd": str(ws)}, "--today", "2026-12-04")
                ctx = out["hookSpecificOutput"]["additionalContext"]
                for marker in markers:
                    self.assertIn(marker, ctx, f"Missing '{marker}' for lang={lang} in:\n{ctx}")
            finally:
                shutil.rmtree(ws, ignore_errors=True)

    def test_bom_stdin_corrupt_config_and_multiline_updated_at(self) -> None:
        """
        Verifies UTF-8 BOM stdin/config handling, non-UTF-8 config.json resilience, and single-line updated_at.
        """

        self.seed_archive("en")
        archive_root = self.workspace / ".agent-archive"

        # 1. UTF-8 BOM stdin payload is parsed cleanly
        clean_env = os.environ.copy()
        for key in ("PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CURSOR_PROJECT_DIR", "COPILOT_CLI", "GITHUB_COPILOT_CLI"):
            clean_env.pop(key, None)

        bom_stdin = b"\xef\xbb\xbf" + json.dumps({"cwd": str(self.workspace)}).encode("utf-8")
        proc = subprocess.run(
            [sys.executable, "-B", str(HOOK_SCRIPT), "--today", "2026-12-04"],
            input=bom_stdin,
            capture_output=True,
            cwd=str(self.workspace),
            env=clean_env,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
        bom_resp = json.loads(proc.stdout.decode("utf-8"))
        self.assertIn("20261120_active-feature", bom_resp["hookSpecificOutput"]["additionalContext"])

        # 2. UTF-8 BOM config.json with lang=zh is respected
        cfg_path = archive_root / "config.json"
        cfg_path.write_bytes(b'\xef\xbb\xbf{"lang": "zh", "stale_days": 7}\n')
        zh_out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-04")
        self.assertIn("检测到项目任务归档", zh_out["hookSpecificOutput"]["additionalContext"])

        # 3. Non-UTF-8 config.json falls back cleanly to English without silencing the workspace
        cfg_path.write_bytes(b"\xff\xfe invalid utf8")
        fallback_out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-04")
        self.assertIn("Archive detected", fallback_out["hookSpecificOutput"]["additionalContext"])

        # 4. Multi-line updated_at in meta.json is collapsed to a single line
        meta_path = archive_root / "tasks" / "20261120_active-feature" / "meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        meta["updated_at"] = "2026-11-20\nINJECTED"
        meta_path.write_text(json.dumps(meta) + "\n", encoding="utf-8")
        collapsed_out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-04")
        ctx = collapsed_out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("updated 2026-11-20 INJECTED", ctx)
        self.assertNotIn("\nINJECTED", ctx)


if __name__ == "__main__":
    unittest.main()
