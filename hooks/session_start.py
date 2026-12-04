#!/usr/bin/env python3
"""
Cross-client SessionStart lifecycle hook for task-archive plugins.

Inspects the active workspace for an existing .agent-archive/ directory and
injects a compact active-task summary into the new session's system context.
Exits silently with an empty payload when no archive exists so projects
without .agent-archive/ incur zero token overhead.
"""

from __future__ import annotations

import argparse
from datetime import date
import json
import os
from pathlib import Path
import sys
from typing import Any


# Maximum number of active/pending tasks listed in the injected startup summary
MAX_ACTIVE_ITEMS = 8

# Maximum character length for a single task summary line in the injected context
MAX_SUMMARY_CHARS = 100

# Resolve sibling task_archive.py module without requiring installation as a package
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "task-archive" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import task_archive as ta  # noqa: E402


def read_stdin_payload() -> dict[str, Any]:
    """
    Safely reads and parses the JSON hook payload from standard input.

    :returns: Parsed JSON object, or an empty dictionary when stdin is empty or invalid
    """

    if sys.stdin is None or sys.stdin.isatty():
        return {}

    try:
        if hasattr(sys.stdin, "buffer"):
            raw = sys.stdin.buffer.read().decode("utf-8-sig", errors="replace").lstrip("\ufeff").strip()
        else:
            raw = sys.stdin.read().lstrip("\ufeff").strip()
    except OSError:
        return {}

    if not raw:
        return {}

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}

    return parsed if isinstance(parsed, dict) else {}


def detect_host_format(payload: dict[str, Any], explicit_format: str) -> str:
    """
    Detects the host client output protocol from CLI flag, payload fields, and environment.

    :param payload: Parsed stdin hook payload
    :param explicit_format: Explicit --format override or "auto"
    :returns: Protocol key (antigravity / claude-codex / cursor / copilot)
    """

    if explicit_format != "auto":
        return explicit_format

    # Antigravity payloads carry camelCase workspacePaths or artifactDirectoryPath
    has_agy_payload = (
        "workspacePaths" in payload or
        "artifactDirectoryPath" in payload or
        "conversationId" in payload
    )
    if has_agy_payload:
        return "antigravity"

    if os.environ.get("CURSOR_PROJECT_DIR") or "workspace_roots" in payload:
        return "cursor"

    if os.environ.get("COPILOT_CLI") or os.environ.get("GITHUB_COPILOT_CLI"):
        return "copilot"

    if os.environ.get("PLUGIN_ROOT") and not os.environ.get("CLAUDE_PLUGIN_ROOT"):
        return "antigravity"

    return "claude-codex"


def resolve_workspace_roots(payload: dict[str, Any], explicit_workspace: str) -> list[Path]:
    """
    Collects candidate workspace root directories ordered by priority.

    :param payload: Parsed stdin hook payload
    :param explicit_workspace: Optional explicit --workspace override
    :returns: Deduplicated list of existing workspace directories
    """

    candidates: list[str] = []
    if explicit_workspace.strip():
        candidates.append(explicit_workspace.strip())

    # Prefer explicit workspace lists from Antigravity or Cursor payloads
    for list_key in ("workspacePaths", "workspace_roots"):
        raw_list = payload.get(list_key)
        if isinstance(raw_list, list):
            for entry in raw_list:
                if isinstance(entry, str) and entry.strip():
                    candidates.append(entry.strip())

    raw_cwd = payload.get("cwd")
    if isinstance(raw_cwd, str) and raw_cwd.strip():
        candidates.append(raw_cwd.strip())

    cursor_dir = os.environ.get("CURSOR_PROJECT_DIR", "").strip()
    if cursor_dir:
        candidates.append(cursor_dir)

    if not candidates:
        candidates.append(os.getcwd())

    roots: list[Path] = []
    seen: set[Path] = set()
    for raw_path in candidates:
        try:
            resolved = Path(raw_path).expanduser().resolve()
        except OSError:
            continue

        if resolved.is_dir() and resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)

    return roots


def find_git_repo_root(start_dir: Path) -> Path | None:
    """
    Finds the enclosing Git repository root for start_dir, or None outside Git repos.

    :param start_dir: Starting directory path
    :returns: Enclosing directory containing .git, or None
    """

    current = start_dir
    while True:
        if (current / ".git").exists():
            return current

        parent = current.parent
        if parent == current:
            return None

        current = parent


def find_archive_roots(
    workspace_roots: list[Path],
    root_name: str,
) -> list[tuple[Path, str]]:
    """
    Collects all initialized archive directories across the open workspaces.

    For a workspace inside a Git repository, walks upward up to the enclosing
    .git root so nested subdirectories still find the repo archive. For non-Git
    workspaces, checks only the workspace directory itself to avoid accidentally
    picking up unrelated archives from parent or home directories.

    :param workspace_roots: Ordered candidate workspace root paths
    :param root_name: Archive directory name (default .agent-archive)
    :returns: Ordered deduplicated list of (archive_root, display_label) tuples
    """

    multi_workspace = len(workspace_roots) > 1
    found: list[tuple[Path, str]] = []
    seen_archives: set[Path] = set()

    for ws_root in workspace_roots:
        git_root = find_git_repo_root(ws_root)
        search_dirs: list[Path] = []
        current = ws_root
        while True:
            search_dirs.append(current)
            if git_root is None or current == git_root:
                break

            parent = current.parent
            if parent == current:
                break

            current = parent

        for directory in search_dirs:
            candidate = (directory / root_name).resolve()
            if candidate in seen_archives:
                break

            if (candidate / ta.TASKS_DIR_NAME).is_dir():
                seen_archives.add(candidate)
                if multi_workspace or directory != ws_root:
                    label = f"{directory.name}/{root_name}" if directory.name else root_name
                else:
                    label = root_name

                found.append((candidate, label))
                break

    return found


def build_startup_context(
    archive_root: Path,
    root_name: str,
    today_iso: str | None = None,
) -> str:
    """
    Builds a compact localized startup summary for active tasks in archive_root.

    :param archive_root: Located archive root directory
    :param root_name: Display directory name (for example .agent-archive)
    :param today_iso: Optional reference date (YYYY-MM-DD) for stale calculation
    :returns: Compact plain-text summary, or empty string when no tasks exist
    """

    tasks_root = archive_root / ta.TASKS_DIR_NAME
    if not tasks_root.is_dir():
        return ""

    effective_lang = ta.resolve_effective_lang(archive_root)
    loc = ta.get_locale_strings(archive_root, effective_lang)
    try:
        stale_days = ta.resolve_effective_stale_days(archive_root, None)
    except ValueError:
        stale_days = ta.DEFAULT_STALE_DAYS

    try:
        today_date = date.fromisoformat(ta.parse_iso_date(today_iso))
    except ValueError:
        today_date = date.today()

    active_records: list[dict[str, Any]] = []
    done_count = 0
    closed_count = 0

    for child in sorted(tasks_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue

        if not (child / ta.META_FILE_NAME).is_file():
            continue

        try:
            meta = ta.load_meta(child)
        except Exception:
            continue

        status_key = str(meta.get("status", "in_progress"))
        if status_key in ("in_progress", "draft", "blocked"):
            active_records.append(meta)
        elif status_key == "done":
            done_count += 1
        else:
            closed_count += 1

    total_count = len(active_records) + done_count + closed_count
    if total_count == 0:
        return ""

    def sort_key(item: dict[str, Any]) -> tuple[str, str]:
        """
        Orders active records by updated_at then task ID descending.

        :param item: Task metadata dictionary
        :returns: Sorting tuple
        """

        return (str(item.get("updated_at", "")), str(item.get("id", "")))

    active_records.sort(key=sort_key, reverse=True)

    lines = [
        loc["hook_header"].format(
            root_name=root_name,
            active=len(active_records),
            done=done_count,
            closed=closed_count,
        )
    ]

    if active_records:
        lines.append(loc["hook_open_tasks_heading"])
        for record in active_records[:MAX_ACTIVE_ITEMS]:
            task_id = " ".join(str(record.get("id", "")).splitlines()).strip()
            status_key = str(record.get("status", "in_progress"))
            status_label = loc["task_status"].get(status_key, status_key)
            updated_raw = " ".join(str(record.get("updated_at") or "-").splitlines()).strip() or "-"

            if status_key in ta.STALE_CHECK_STATUSES:
                try:
                    idle_days = (today_date - date.fromisoformat(updated_raw)).days
                    if idle_days >= stale_days:
                        status_label += loc["index_stale_suffix"].format(days=idle_days)
                except ValueError:
                    pass

            meta_parts: list[str] = []
            module_text = " ".join(str(record.get("module") or "").splitlines()).strip()
            if module_text:
                meta_parts.append(module_text)

            refs_list = [
                " ".join(item.splitlines()).strip()
                for item in ta.normalize_refs(record.get("refs"))
                if " ".join(item.splitlines()).strip()
            ]
            if refs_list:
                meta_parts.append(", ".join(refs_list[:3]))

            meta_parts.append(loc["hook_updated_prefix"].format(date=updated_raw))
            summary = " ".join(str(record.get("summary") or record.get("title") or "").splitlines()).strip()
            if len(summary) > MAX_SUMMARY_CHARS:
                summary = summary[: MAX_SUMMARY_CHARS - 3].rstrip() + "..."

            lines.append(f"- `{task_id}` [{status_label}] ({'; '.join(meta_parts)}): {summary}")

        if len(active_records) > MAX_ACTIVE_ITEMS:
            remaining = len(active_records) - MAX_ACTIVE_ITEMS
            lines.append(loc["hook_more_tasks"].format(remaining=remaining, root_name=root_name))

    lines.append(loc["hook_footer"].format(root_name=root_name))

    return "\n".join(lines)


def format_hook_response(host_format: str, context: str) -> dict[str, Any]:
    """
    Encodes the injected startup context into the host client's expected JSON schema.

    :param host_format: Target protocol key (antigravity / claude-codex / cursor / copilot)
    :param context: Plain-text context to inject, or empty string for no-op
    :returns: JSON-serializable response dictionary
    """

    if not context:
        return {}

    if host_format == "antigravity":
        return {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": context,
                    }
                }
            ]
        }

    if host_format == "cursor":
        return {
            "additional_context": context,
        }

    if host_format == "copilot":
        return {
            "additionalContext": context,
        }

    # Claude Code, Codex, WorkBuddy, CodeBuddy, and Qoder share hookSpecificOutput
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": context,
        }
    }


def main(argv: list[str] | None = None) -> int:
    """
    Hook entrypoint reading stdin JSON, inspecting .agent-archive/, and emitting host JSON.

    :param argv: Optional CLI argument list
    :returns: Always 0 so hook errors never block session startup
    """

    parser = argparse.ArgumentParser(description="SessionStart hook for task-archive.")
    parser.add_argument(
        "--format",
        default="auto",
        choices=("auto", "antigravity", "claude-codex", "cursor", "copilot"),
        help="Output protocol format (default: auto-detect)",
    )
    parser.add_argument("--root-name", default=ta.DEFAULT_ARCHIVE_ROOT, help="Archive directory name")
    parser.add_argument("--workspace", default="", help="Optional workspace path override")
    parser.add_argument("--today", default=None, help="Optional reference date YYYY-MM-DD")
    args = parser.parse_args(argv)

    try:
        payload = read_stdin_payload()
        host_format = detect_host_format(payload, args.format)
        workspace_roots = resolve_workspace_roots(payload, args.workspace)
        matched_archives = find_archive_roots(workspace_roots, args.root_name)
        context_blocks: list[str] = []
        for archive_root, display_label in matched_archives:
            # Isolate per-workspace errors so one broken archive never silences healthy workspaces
            try:
                block = build_startup_context(
                    archive_root=archive_root,
                    root_name=display_label,
                    today_iso=args.today,
                )
            except Exception:
                continue

            if block:
                context_blocks.append(block)

        context = "\n\n".join(context_blocks)

        response = format_hook_response(host_format, context)
        encoded = json.dumps(response, ensure_ascii=False).encode("utf-8")
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(encoded)
            sys.stdout.buffer.flush()
        else:
            sys.stdout.write(json.dumps(response, ensure_ascii=True))
            sys.stdout.flush()
    except Exception:
        # Fail open so a startup hook can never disrupt a user's session
        if hasattr(sys.stdout, "buffer"):
            sys.stdout.buffer.write(b"{}")
            sys.stdout.buffer.flush()
        else:
            sys.stdout.write("{}")
            sys.stdout.flush()

    return 0


if __name__ == "__main__":
    sys.exit(main())
