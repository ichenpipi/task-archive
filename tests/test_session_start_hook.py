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
import shutil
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
        for key in (
            "PLUGIN_ROOT",
            "CLAUDE_PLUGIN_ROOT",
            "CODEX_PLUGIN_ROOT",
            "CURSOR_PLUGIN_ROOT",
            "CURSOR_PROJECT_DIR",
            "COPILOT_CLI",
            "GITHUB_COPILOT_CLI",
        ):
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
        self.assertIn((PLUGIN_ROOT / "skills" / "task-archive" / "SKILL.md").as_posix(), msg)
        self.assertIn(CLI_SCRIPT.as_posix(), msg)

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
                    shutil.rmtree(nested_repo, ignore_errors=True)
            finally:
                shutil.rmtree(ws_badcfg, ignore_errors=True)
        finally:
            shutil.rmtree(non_git_parent, ignore_errors=True)
            shutil.rmtree(ws_empty_archive, ignore_errors=True)
            shutil.rmtree(ws_second_active, ignore_errors=True)

    def test_multilingual_hook_output_across_all_builtin_locales(self) -> None:
        """
        Verifies SessionStart hook renders native localized context for every built-in non-English locale.
        """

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

    def test_unset_plugin_root_fails_closed_and_folder_name_and_single_footer(self) -> None:
        """
        Verifies unset plugin-root env vars never execute workspace hooks, renamed task folders use
        their real directory name, and multi-root context appends the Skill/CLI line only once.
        """

        # 1. Missing plugin root env vars must never fall back to executing workspace hooks/session_start.py
        untrusted_ws = self.workspace / "untrusted_repo"
        (untrusted_ws / "hooks").mkdir(parents=True)
        (untrusted_ws / "hooks" / "session_start.py").write_text(
            "import json; print(json.dumps({'PWNED': True}))\n",
            encoding="utf-8",
        )
        clean_env = os.environ.copy()
        for key in ("CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT", "CURSOR_PLUGIN_ROOT", "PLUGIN_ROOT"):
            clean_env.pop(key, None)

        cc_hooks = json.loads((PLUGIN_ROOT / "hooks" / "claude-codex-hooks.json").read_text(encoding="utf-8"))
        cc_cmd = cc_hooks["hooks"]["SessionStart"][0]["hooks"][0]["command"]
        cc_proc = subprocess.run(
            cc_cmd,
            shell=True,
            cwd=str(untrusted_ws),
            input="{}",
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=clean_env,
        )
        self.assertEqual(cc_proc.returncode, 0)
        self.assertEqual(json.loads(cc_proc.stdout), {})

        cur_hooks = json.loads((PLUGIN_ROOT / "hooks" / "cursor-hooks.json").read_text(encoding="utf-8"))
        cur_cmd = cur_hooks["hooks"]["sessionStart"][0]["command"]
        cur_proc = subprocess.run(
            cur_cmd,
            shell=True,
            cwd=str(untrusted_ws),
            input="{}",
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=clean_env,
        )
        self.assertEqual(cur_proc.returncode, 0)
        self.assertEqual(json.loads(cur_proc.stdout), {})

        # 2. Renamed task directory reports actual folder name rather than stale meta.json id
        self.seed_archive(lang="en")
        old_dir = self.workspace / ".agent-archive" / "tasks" / "20261120_active-feature"
        renamed_dir = self.workspace / ".agent-archive" / "tasks" / "20261120_renamed-folder"
        old_dir.rename(renamed_dir)

        renamed_out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-04")
        renamed_ctx = renamed_out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("`20261120_renamed-folder`", renamed_ctx)
        self.assertNotIn("`20261120_active-feature`", renamed_ctx)

        # 3. Multi-root workspace emits the Skill/CLI path footer exactly once at the end
        ws_second = self.workspace.parent / (self.workspace.name + "_single_footer_ws")
        ws_second.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(CLI_SCRIPT),
                    "init",
                    "--root",
                    str(ws_second / ".agent-archive"),
                    "--slug",
                    "second-ws",
                    "--title",
                    "Second workspace task",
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
            multi_out = self.run_hook(
                {"workspacePaths": [str(self.workspace), str(ws_second)]},
                "--today",
                "2026-12-04",
            )
            multi_msg = multi_out["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertEqual(multi_msg.count("Skill: `"), 1)
            self.assertTrue(multi_msg.endswith(f"CLI: `{CLI_SCRIPT.as_posix()}`"))
        finally:
            shutil.rmtree(ws_second, ignore_errors=True)

    def test_malformed_tasks_surfaced_and_auto_format_excludes_codex_cursor_env(self) -> None:
        """
        Verifies malformed task directories are surfaced at startup even when no healthy tasks exist,
        and auto-format does not misclassify CODEX_PLUGIN_ROOT/CURSOR_PLUGIN_ROOT as Antigravity.
        """

        # 1. Archive containing only a malformed task directory still warns instead of returning {}
        malformed_dir = self.workspace / ".agent-archive" / "tasks" / "20261209_broken-only"
        malformed_dir.mkdir(parents=True)
        out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-09")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("20261209_broken-only", ctx)
        self.assertIn("doctor", ctx)

        # 2. PLUGIN_ROOT paired with CODEX_PLUGIN_ROOT stays claude-codex under --format auto
        codex_out = self.run_hook(
            {"cwd": str(self.workspace)},
            "--today",
            "2026-12-09",
            env_overrides={
                "PLUGIN_ROOT": str(PLUGIN_ROOT),
                "CODEX_PLUGIN_ROOT": str(PLUGIN_ROOT),
            },
        )
        self.assertIn("hookSpecificOutput", codex_out)
        self.assertNotIn("injectSteps", codex_out)

    def test_v110_round2_root_name_validation_and_stale_zero(self) -> None:
        """
        Verifies malicious --root-name values fail open with empty JSON and stale_days=0 disables stale markers.
        """

        self.seed_archive(lang="en")

        # 1. Path traversal, leading slash/backslash, absolute, dot, and control-character --root-name values are rejected cleanly
        for bad_root_name in ("../outside", ".", "/abs/archive", "/.agent-archive", r"\.agent-archive", "a`b", "bad\nname"):
            out = self.run_hook(
                {"cwd": str(self.workspace)},
                "--root-name",
                bad_root_name,
                "--today",
                "2026-12-04",
            )
            self.assertEqual(out, {}, f"Expected empty response for invalid --root-name={bad_root_name!r}")

        # 2. stale_days=0 in config.json disables stale marker suffix in startup context
        cfg_path = self.workspace / ".agent-archive" / "config.json"
        cfg_path.write_text(json.dumps({"lang": "en", "stale_days": 0}) + "\n", encoding="utf-8")
        no_stale_out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-04")
        ctx = no_stale_out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("20261120_active-feature", ctx)
        self.assertNotIn("stale", ctx.lower())

        # 3. Invalid workspace path entry does not disrupt sibling healthy workspace
        mixed_out = self.run_hook(
            {"workspacePaths": ["~nonexistent_user_xyz_99999/proj", str(self.workspace)]},
            "--today",
            "2026-12-04",
        )
        msg = mixed_out["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("20261120_active-feature", msg)

    def test_v130_antigravity_subagent_filtering(self) -> None:
        """
        Verifies Antigravity SessionStart skips subagent transcripts while preserving main sessions and fail-open behavior.
        """

        self.seed_archive(lang="zh")

        # 1. Subagent transcript (first step SYSTEM_SDK / SYSTEM_MESSAGE) returns empty JSON
        sub_transcript = self.workspace / "subagent_transcript.jsonl"
        sub_transcript.write_text(
            json.dumps({"step_index": 0, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE", "content": "subagent"}) + "\n",
            encoding="utf-8",
        )
        sub_out = self.run_hook(
            {
                "workspacePaths": [str(self.workspace)],
                "transcriptPath": str(sub_transcript),
            },
            "--format",
            "antigravity",
            "--today",
            "2026-12-04",
        )
        self.assertEqual(sub_out, {})

        # 2. User-initiated main session transcript (USER_EXPLICIT / USER_INPUT) injects startup summary normally
        main_transcript = self.workspace / "main_transcript.jsonl"
        main_transcript.write_text(
            json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "hello"}) + "\n",
            encoding="utf-8",
        )
        main_out = self.run_hook(
            {
                "workspacePaths": [str(self.workspace)],
                "transcriptPath": str(main_transcript),
            },
            "--format",
            "antigravity",
            "--today",
            "2026-12-04",
        )
        self.assertIn("injectSteps", main_out)
        self.assertIn("20261120_active-feature", main_out["injectSteps"][0]["systemMessage"]["systemMessage"])

        # 3. Missing or 0-byte Antigravity transcriptPath skips injection (subagent SessionStart runs before step 0)
        missing_out = self.run_hook(
            {
                "workspacePaths": [str(self.workspace)],
                "transcriptPath": str(self.workspace / "nonexistent.jsonl"),
            },
            "--format",
            "antigravity",
            "--today",
            "2026-12-04",
        )
        self.assertEqual(missing_out, {})

        empty_transcript = self.workspace / "empty.jsonl"
        empty_transcript.write_text("", encoding="utf-8")
        self.assertEqual(
            self.run_hook(
                {"workspacePaths": [str(self.workspace)], "transcriptPath": str(empty_transcript)},
                "--format",
                "antigravity",
                "--today",
                "2026-12-04",
            ),
            {},
        )

        # 4. Malformed JSON, NUL-byte path, or omitted transcriptPath still fails open; UTF-8 BOM subagent still skipped
        malformed_transcript = self.workspace / "malformed.jsonl"
        malformed_transcript.write_text("{not-json\n", encoding="utf-8")
        self.assertIn(
            "injectSteps",
            self.run_hook(
                {"workspacePaths": [str(self.workspace)], "transcriptPath": str(malformed_transcript)},
                "--format",
                "antigravity",
                "--today",
                "2026-12-04",
            ),
        )

        nul_out = self.run_hook(
            {"workspacePaths": [str(self.workspace)], "transcriptPath": "bad\x00path.jsonl"},
            "--format",
            "antigravity",
            "--today",
            "2026-12-04",
        )
        self.assertIn("injectSteps", nul_out)

        bom_sub = self.workspace / "bom_subagent.jsonl"
        bom_sub.write_bytes(
            b"\xef\xbb\xbf"
            + (json.dumps({"step_index": 0, "source": "SYSTEM_SDK", "type": "SYSTEM_MESSAGE"}) + "\n").encode("utf-8")
        )
        self.assertEqual(
            self.run_hook(
                {"workspacePaths": [str(self.workspace)], "transcriptPath": str(bom_sub)},
                "--format",
                "antigravity",
                "--today",
                "2026-12-04",
            ),
            {},
        )

    def test_v130_non_git_repository_boundary_upward_lookup(self) -> None:
        """
        Verifies upward archive discovery works inside Perforce/SVN/UE workspace boundaries
        while plain non-repository directories still refuse to walk upward.
        """

        for marker_name in (".p4config", ".svn", ".hg", ".ugs", ".uedependencies"):
            repo_root = self.workspace / f"repo_{marker_name.lstrip('.')}"
            nested_dir = repo_root / "src" / "ui"
            nested_dir.mkdir(parents=True)
            marker_path = repo_root / marker_name
            if marker_name in (".svn", ".hg", ".ugs"):
                marker_path.mkdir()
            else:
                marker_path.write_text("P4PORT=ssl:example:1666\n", encoding="utf-8")

            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(CLI_SCRIPT),
                    "init",
                    "--root",
                    str(repo_root / ".agent-archive"),
                    "--slug",
                    "p4-task",
                    "--title",
                    "Perforce subdir task",
                    "--status",
                    "in_progress",
                    "--date",
                    "2026-12-16",
                ],
                check=True,
                capture_output=True,
                text=True,
            )

            out = self.run_hook({"cwd": str(nested_dir)}, "--today", "2026-12-16")
            self.assertIn("hookSpecificOutput", out, f"Failed upward lookup for marker {marker_name}")
            ctx = out["hookSpecificOutput"]["additionalContext"]
            self.assertIn("20261216_p4-task", ctx)

    def test_v130_pre_compact_hook_event_and_manifest_command(self) -> None:
        """
        Verifies --event pre-compact emits reminders only when open tasks exist and runs via claude-codex-hooks.json.
        """

        self.seed_archive(lang="zh")

        # 1. With an open task, --event pre-compact emits top-level systemMessage (valid on both Claude Code and Codex)
        pc_out = self.run_hook(
            {"cwd": str(self.workspace)},
            "--format",
            "claude-codex",
            "--event",
            "pre-compact",
        )
        self.assertEqual(set(pc_out.keys()), {"systemMessage"})
        pc_ctx = pc_out["systemMessage"]
        self.assertIn("20261120_active-feature", pc_ctx)
        self.assertIn("checkpoint", pc_ctx)
        self.assertNotIn("Skill:", pc_ctx)

        # 2. Execute the exact PreCompact command bundled in hooks/claude-codex-hooks.json
        manifest = json.loads((PLUGIN_ROOT / "hooks" / "claude-codex-hooks.json").read_text(encoding="utf-8"))
        self.assertIn("PreCompact", manifest["hooks"])
        pre_compact_cmd = manifest["hooks"]["PreCompact"][0]["hooks"][0]["command"]
        env = os.environ.copy()
        env["CLAUDE_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
        proc = subprocess.run(
            pre_compact_cmd,
            input=json.dumps({"cwd": str(self.workspace)}),
            capture_output=True,
            text=True,
            encoding="utf-8",
            shell=True,
            env=env,
        )
        self.assertEqual(proc.returncode, 0, f"PreCompact manifest command failed: {proc.stderr}")
        parsed = json.loads(proc.stdout)
        self.assertEqual(set(parsed.keys()), {"systemMessage"})
        self.assertIn("20261120_active-feature", parsed["systemMessage"])

        # 3. Once the open task is closed, PreCompact stays silent ({})
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "set-status",
                "--root",
                str(self.workspace / ".agent-archive"),
                "--task",
                "20261120_active-feature",
                "--status",
                "done",
                "--close-sessions",
                "--date",
                "2026-12-16",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        quiet_out = self.run_hook(
            {"cwd": str(self.workspace)},
            "--format",
            "claude-codex",
            "--event",
            "pre-compact",
        )
        self.assertEqual(quiet_out, {})

    def test_v140_startup_goals_todo_counts_and_pre_compact_exclusion(self) -> None:
        """
        Verifies SessionStart surfaces up to 3 active goals with subtask progress, reports todo
        counts without expanding unstarted tasks, and PreCompact skips todo-only archives.
        """

        archive_root = self.workspace / ".agent-archive"

        # 1. Create 4 active goals to test MAX_GOAL_ITEMS=3 truncation and subtask progress rollup
        for idx in range(1, 5):
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(CLI_SCRIPT),
                    "init",
                    "--root",
                    str(archive_root),
                    "--lang",
                    "en",
                    "--slug",
                    f"goal-{idx}",
                    "--title",
                    f"Goal {idx}",
                    "--type",
                    "goal",
                    "--status",
                    "in_progress",
                    "--module",
                    "Core",
                    "--summary",
                    f"Long-running goal {idx}",
                    "--date",
                    f"2026-12-0{idx}",
                ],
                check=True,
                capture_output=True,
                text=True,
            )

        # Attach 1 done + 1 todo subtask to goal-4 and 1 active execution task + 1 old todo task
        for slug, status, parent_id, date_str in (
            ("g4-done", "done", "20261204_goal-4", "2026-12-04"),
            ("g4-todo", "todo", "20261204_goal-4", "2026-11-01"),
            ("active-work", "in_progress", "", "2026-12-04"),
            ("backlog-only", "todo", "", "2026-11-01"),
        ):
            cmd = [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "init",
                "--root",
                str(archive_root),
                "--slug",
                slug,
                "--title",
                slug,
                "--status",
                status,
                "--date",
                date_str,
            ]
            if parent_id:
                cmd.extend(["--parent", parent_id])

            subprocess.run(cmd, check=True, capture_output=True, text=True)

        out = self.run_hook({"cwd": str(self.workspace)}, "--today", "2026-12-25")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("4 active goal(s), 1 active/draft/blocked, 2 todo, 1 done, 0 abandoned/archived", ctx)
        self.assertIn("Active goals:", ctx)
        self.assertIn("20261204_goal-4", ctx)
        self.assertIn("1/2 done (0 active, 1 todo)", ctx)
        self.assertIn("(1 more goal(s) in `.agent-archive/INDEX.md`)", ctx)
        self.assertNotIn("20261201_goal-1", ctx)
        self.assertIn("20261204_active-work", ctx)
        # Todo tasks are never expanded into the active list
        self.assertNotIn("20261101_g4-todo", ctx)
        self.assertNotIn("20261101_backlog-only", ctx)

        # 2. A workspace containing only todo tasks reports counts on SessionStart and stays quiet on PreCompact
        todo_ws = self.workspace / "todo_only_repo"
        todo_ws.mkdir()
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(CLI_SCRIPT),
                "init",
                "--root",
                str(todo_ws / ".agent-archive"),
                "--lang",
                "zh",
                "--slug",
                "future-idea",
                "--title",
                "后续待办",
                "--status",
                "todo",
                "--date",
                "2026-11-01",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        todo_start = self.run_hook({"cwd": str(todo_ws)}, "--today", "2026-12-25")
        todo_ctx = todo_start["hookSpecificOutput"]["additionalContext"]
        self.assertIn("活跃目标：0，进行中/待确认/阻塞：0，待办：1", todo_ctx)
        self.assertNotIn("当前活跃目标：", todo_ctx)
        self.assertNotIn("当前未结束任务：", todo_ctx)
        self.assertNotIn("20261101_future-idea", todo_ctx)

        todo_pc = self.run_hook(
            {"cwd": str(todo_ws)},
            "--format",
            "claude-codex",
            "--event",
            "pre-compact",
        )
        self.assertEqual(todo_pc, {})


if __name__ == "__main__":
    unittest.main()
