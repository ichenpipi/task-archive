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


# Maximum number of active goals listed in the injected startup summary
MAX_GOAL_ITEMS = 3

# Maximum number of active/pending tasks listed in the injected startup summary
MAX_ACTIVE_ITEMS = 8

# Maximum character length for a single task summary line in the injected context
MAX_SUMMARY_CHARS = 100

# Maximum stdin payload size read from host hook invocation (1 MiB)
MAX_STDIN_BYTES = 1024 * 1024

# Repository/workspace boundary markers allowing safe upward archive lookup
PROJECT_BOUNDARY_MARKERS = (
    ".git",
    ".svn",
    ".hg",
    ".p4config",
    ".ugs",
    ".uedependencies",
)

# Maximum number of open task IDs listed inline in a PreCompact reminder
MAX_PRE_COMPACT_TASKS = 3

# Resolve sibling task_archive.py module without requiring installation as a package
PLUGIN_ROOT = Path(__file__).resolve().parent.parent

# Directory containing the bundled task-archive CLI script
SCRIPTS_DIR = PLUGIN_ROOT / "skills" / "task-archive" / "scripts"

# Bundled SKILL.md path exposed in startup context for skill-budget-truncated sessions
SKILL_FILE = PLUGIN_ROOT / "skills" / "task-archive" / "SKILL.md"

# Bundled CLI script path exposed in startup context for direct milestone updates
CLI_SCRIPT_FILE = SCRIPTS_DIR / "task_archive.py"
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
            raw_bytes = sys.stdin.buffer.read(MAX_STDIN_BYTES + 1)
            if len(raw_bytes) > MAX_STDIN_BYTES:
                return {}

            raw = raw_bytes.decode("utf-8-sig", errors="replace").lstrip("\ufeff").strip()
        else:
            raw_text = sys.stdin.read(MAX_STDIN_BYTES + 1)
            if len(raw_text) > MAX_STDIN_BYTES:
                return {}

            raw = raw_text.lstrip("\ufeff").strip()
    except (OSError, UnicodeDecodeError):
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

    has_non_agy_plugin_root = (
        bool(os.environ.get("CLAUDE_PLUGIN_ROOT")) or
        bool(os.environ.get("CODEX_PLUGIN_ROOT")) or
        bool(os.environ.get("CURSOR_PLUGIN_ROOT"))
    )
    if os.environ.get("PLUGIN_ROOT") and not has_non_agy_plugin_root:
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
            is_valid_dir = resolved.is_dir()
        except (OSError, RuntimeError, ValueError):
            continue

        if is_valid_dir and resolved not in seen:
            seen.add(resolved)
            roots.append(resolved)

    return roots


def validate_hook_root_name(raw_root_name: str) -> str:
    """
    Validates that --root-name is a safe relative archive directory path without traversal or control characters.

    :param raw_root_name: Raw --root-name CLI value
    :returns: Normalized POSIX-style relative archive path
    """

    if not isinstance(raw_root_name, str):
        raise ValueError("Invalid --root-name: expected a string.")

    if any(ch in raw_root_name for ch in ("`", "\r", "\n", "\x00")):
        raise ValueError(f"Invalid --root-name: contains unsafe characters ({raw_root_name!r})")

    raw_stripped = raw_root_name.strip()
    raw_path = Path(raw_stripped)
    if raw_path.is_absolute() or raw_stripped.startswith(("/", "\\")) or ":" in raw_stripped:
        raise ValueError(f"Invalid --root-name: must be a relative path ({raw_root_name!r})")

    cleaned = raw_stripped.replace("\\", "/").rstrip("/")
    if not cleaned:
        raise ValueError("Invalid --root-name: cannot be empty.")

    segments: list[str] = []
    for segment in cleaned.split("/"):
        if not segment:
            raise ValueError(f"Invalid --root-name: contains empty path segment ({raw_root_name!r})")

        segments.append(ta.validate_safe_single_segment(segment, "archive root segment"))

    return "/".join(segments)


def is_antigravity_subagent(payload: dict[str, Any]) -> bool:
    """
    Determines whether an Antigravity hook payload belongs to a subagent session.

    In Antigravity, user-initiated main sessions flush step 0 (source="USER_EXPLICIT",
    type="USER_INPUT") to payload["transcriptPath"] before SessionStart hooks run, whereas
    subagent sessions invoke SessionStart before any user step exists (the transcript file is
    missing, 0-byte, or starts with a non-USER_INPUT system/agent step). Fails open (returns
    False) when transcriptPath is absent, unreadable, oversized, or malformed.

    :param payload: Parsed stdin hook payload
    :returns: True when the payload represents an Antigravity subagent session, False otherwise
    """

    raw_transcript = payload.get("transcriptPath")
    if not isinstance(raw_transcript, str) or not raw_transcript.strip() or "\x00" in raw_transcript:
        return False

    try:
        transcript_path = Path(raw_transcript.strip())
        try:
            transcript_stat = transcript_path.stat()
        except FileNotFoundError:
            # Antigravity subagents fire SessionStart before transcript.jsonl is created
            return True

        if not transcript_path.is_file():
            return False

        if transcript_stat.st_size == 0:
            return True

        with transcript_path.open("r", encoding="utf-8-sig", errors="replace") as handle:
            while True:
                raw_line = handle.readline(MAX_STDIN_BYTES + 1)
                if not raw_line:
                    # 0-byte transcript before step 0 indicates a subagent SessionStart
                    return True

                if len(raw_line) > MAX_STDIN_BYTES:
                    return False

                stripped = raw_line.lstrip("\ufeff").strip()
                if not stripped:
                    continue

                step = json.loads(stripped)
                if not isinstance(step, dict):
                    return False

                is_main_session = (
                    step.get("source") == "USER_EXPLICIT" and
                    step.get("type") == "USER_INPUT"
                )
                return not is_main_session
    except (OSError, ValueError, json.JSONDecodeError):
        return False


def find_project_boundary_root(start_dir: Path) -> Path | None:
    """
    Finds the enclosing VCS or project boundary root for start_dir, or None outside recognized repos.

    Recognizes Git (.git), Subversion (.svn), Mercurial (.hg), Perforce (.p4config), and
    Unreal Engine workspace roots (.ugs, .uedependencies) so nested subdirectories still locate
    the repository archive without walking into unrelated parent or home directories.
    Skips user-level ~/.p4config in the home directory to avoid treating $HOME as a repository root.

    :param start_dir: Starting directory path
    :returns: Enclosing directory containing a recognized boundary marker, or None
    """

    try:
        home_dir = Path.home().resolve()
    except (OSError, RuntimeError):
        home_dir = None

    current = start_dir
    while True:
        try:
            resolved_current = current.resolve()
            for marker in PROJECT_BOUNDARY_MARKERS:
                if marker == ".p4config" and home_dir is not None and resolved_current == home_dir:
                    continue

                if (current / marker).exists():
                    return current
        except OSError:
            return None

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

    For a workspace inside a recognized repository boundary (.git, .svn, .hg, .p4config, .ugs,
    .uedependencies), walks upward up to that boundary root so nested subdirectories still find
    the repo archive. Outside recognized boundaries, checks only the workspace directory itself
    to avoid picking up unrelated archives from parent or home directories.

    :param workspace_roots: Ordered candidate workspace root paths
    :param root_name: Archive directory name (default .agent-archive)
    :returns: Ordered deduplicated list of (archive_root, display_label) tuples
    """

    clean_root_name = validate_hook_root_name(root_name)
    multi_workspace = len(workspace_roots) > 1
    found: list[tuple[Path, str]] = []
    seen_archives: set[Path] = set()

    for ws_root in workspace_roots:
        boundary_root = find_project_boundary_root(ws_root)
        search_dirs: list[Path] = []
        current = ws_root
        while True:
            search_dirs.append(current)
            if boundary_root is None or current == boundary_root:
                break

            parent = current.parent
            if parent == current:
                break

            current = parent

        for directory in search_dirs:
            try:
                resolved_dir = directory.resolve()
                candidate = (resolved_dir / clean_root_name).resolve()
                if candidate == resolved_dir:
                    continue

                candidate.relative_to(resolved_dir)
                if candidate in seen_archives:
                    break

                tasks_dir = candidate / ta.TASKS_DIR_NAME
                if tasks_dir.is_symlink():
                    continue

                resolved_tasks = tasks_dir.resolve()
                resolved_tasks.relative_to(candidate)
                is_archive = tasks_dir.is_dir()
            except (OSError, RuntimeError, ValueError):
                continue

            if is_archive:
                seen_archives.add(candidate)
                if multi_workspace or directory != ws_root:
                    label = f"{directory.name}/{clean_root_name}" if directory.name else clean_root_name
                else:
                    label = clean_root_name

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
    if tasks_root.is_symlink() or not tasks_root.is_dir():
        return ""

    resolved_tasks_root = tasks_root.resolve()
    effective_lang = ta.resolve_effective_lang(archive_root)
    loc = ta.get_locale_strings(archive_root, effective_lang)
    stale_days = ta.resolve_effective_stale_days(archive_root, None)

    try:
        today_date = ta.parse_strict_iso_date(ta.parse_iso_date(today_iso))
    except ValueError:
        today_date = date.today()

    all_records: list[tuple[str, dict[str, Any]]] = []
    goal_records: list[tuple[str, dict[str, Any]]] = []
    active_records: list[tuple[str, dict[str, Any]]] = []
    malformed_dirs: list[str] = []
    todo_count = 0
    done_count = 0
    closed_count = 0

    for child in sorted(tasks_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue

        try:
            is_escaped = child.is_symlink() or child.resolve().parent != resolved_tasks_root
        except (OSError, RuntimeError):
            is_escaped = True

        if is_escaped:
            malformed_dirs.append(" ".join(child.name.splitlines()).strip())
            continue

        meta_path = child / ta.META_FILE_NAME
        if meta_path.is_symlink() or not meta_path.is_file():
            malformed_dirs.append(" ".join(child.name.splitlines()).strip())
            continue

        try:
            meta = ta.load_meta(child)
        except Exception:
            malformed_dirs.append(" ".join(child.name.splitlines()).strip())
            continue

        all_records.append((child.name, meta))
        bucket_key = ta.classify_archive_bucket(meta)
        if bucket_key == "goal":
            goal_records.append((child.name, meta))
        elif bucket_key == "active":
            active_records.append((child.name, meta))
        elif bucket_key == "todo":
            todo_count += 1
        elif bucket_key == "done":
            done_count += 1
        else:
            closed_count += 1

    total_count = len(goal_records) + len(active_records) + todo_count + done_count + closed_count
    if total_count == 0 and not malformed_dirs:
        return ""

    progress_map = ta.compute_goal_progress(all_records)

    def sort_key(item: tuple[str, dict[str, Any]]) -> tuple[str, str]:
        """
        Orders records by updated_at then task directory name descending.

        :param item: Tuple of (directory name, task metadata dictionary)
        :returns: Sorting tuple
        """

        dir_name, meta_dict = item
        return (str(meta_dict.get("updated_at", "")), str(meta_dict.get("id", dir_name)))

    goal_records.sort(key=sort_key, reverse=True)
    active_records.sort(key=sort_key, reverse=True)

    lines = [
        loc["hook_header"].format(
            root_name=root_name,
            goals=len(goal_records),
            active=len(active_records),
            todo=todo_count,
            done=done_count,
            closed=closed_count,
        )
    ]

    def format_summary_entry(
        dir_name: str,
        record: dict[str, Any],
        leading_meta: str | None = None,
        check_stale: bool = False,
    ) -> str:
        """
        Formats a single goal or active task record into one compact startup bullet line.

        :param dir_name: Task directory name on disk
        :param record: Loaded task metadata dictionary
        :param leading_meta: Optional leading metadata item (such as formatted goal progress)
        :param check_stale: When True, appends a stale-day suffix when eligible
        :returns: Single-line formatted Markdown bullet string
        """

        item_id = " ".join(dir_name.splitlines()).strip()
        status_key = str(record.get("status", "in_progress"))
        status_label = ta.collapse_single_line(str(loc["task_status"].get(status_key, status_key)))
        updated_raw = " ".join(str(record.get("updated_at") or "-").splitlines()).strip() or "-"

        if check_stale and stale_days > 0 and ta.is_stale_eligible(record):
            try:
                idle_days = (today_date - ta.parse_strict_iso_date(updated_raw)).days
                if idle_days >= stale_days:
                    status_label += loc["index_stale_suffix"].format(days=idle_days)
            except ValueError:
                pass

        meta_parts: list[str] = []
        if leading_meta:
            meta_parts.append(leading_meta)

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

        return f"- `{item_id}` [{status_label}] ({'; '.join(meta_parts)}): {summary}"

    if goal_records:
        lines.append(loc["hook_goals_heading"])
        for dir_name, record in goal_records[:MAX_GOAL_ITEMS]:
            progress_text = ta.format_goal_progress(progress_map.get(dir_name), loc)
            lines.append(format_summary_entry(dir_name, record, leading_meta=progress_text))

        if len(goal_records) > MAX_GOAL_ITEMS:
            remaining_goals = len(goal_records) - MAX_GOAL_ITEMS
            lines.append(loc["hook_more_goals"].format(remaining=remaining_goals, root_name=root_name))

    if active_records:
        lines.append(loc["hook_open_tasks_heading"])
        for dir_name, record in active_records[:MAX_ACTIVE_ITEMS]:
            lines.append(format_summary_entry(dir_name, record, check_stale=True))

        if len(active_records) > MAX_ACTIVE_ITEMS:
            remaining = len(active_records) - MAX_ACTIVE_ITEMS
            lines.append(loc["hook_more_tasks"].format(remaining=remaining, root_name=root_name))

    # Surface malformed task folders so broken metadata is never silently hidden at startup
    if malformed_dirs:
        shown_dirs = ", ".join(f"`{name}`" for name in malformed_dirs[:3])
        if len(malformed_dirs) > 3:
            shown_dirs += f" (+{len(malformed_dirs) - 3})"

        lines.append(loc["hook_malformed_notice"].format(count=len(malformed_dirs), dirs=shown_dirs))

    lines.append(loc["hook_footer"].format(root_name=root_name))

    return "\n".join(lines)


def build_pre_compact_context(
    archive_root: Path,
    root_name: str,
) -> str:
    """
    Builds a compact PreCompact reminder listing open tasks in archive_root, or empty string when none exist.

    :param archive_root: Located archive root directory
    :param root_name: Display directory name (for example .agent-archive)
    :returns: Localized PreCompact reminder text, or empty string when no active tasks exist
    """

    tasks_root = archive_root / ta.TASKS_DIR_NAME
    if tasks_root.is_symlink() or not tasks_root.is_dir():
        return ""

    resolved_tasks_root = tasks_root.resolve()
    effective_lang = ta.resolve_effective_lang(archive_root)
    loc = ta.get_locale_strings(archive_root, effective_lang)

    active_records: list[tuple[str, dict[str, Any]]] = []
    for child in sorted(tasks_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue

        try:
            if child.is_symlink() or child.resolve().parent != resolved_tasks_root:
                continue
        except (OSError, RuntimeError):
            continue

        meta_path = child / ta.META_FILE_NAME
        if meta_path.is_symlink() or not meta_path.is_file():
            continue

        try:
            meta = ta.load_meta(child)
        except Exception:
            continue

        status_key = str(meta.get("status", "in_progress"))
        if status_key in ta.OPEN_TASK_STATUSES:
            active_records.append((child.name, meta))

    if not active_records:
        return ""

    active_records.sort(
        key=lambda item: (str(item[1].get("updated_at", "")), str(item[1].get("id", item[0]))),
        reverse=True,
    )
    shown_ids = [
        f"`{' '.join(dir_name.splitlines()).strip()}`"
        for dir_name, _ in active_records[:MAX_PRE_COMPACT_TASKS]
    ]
    tasks_text = ", ".join(shown_ids)
    if len(active_records) > MAX_PRE_COMPACT_TASKS:
        tasks_text += f" (+{len(active_records) - MAX_PRE_COMPACT_TASKS})"

    return loc["hook_pre_compact"].format(
        active=len(active_records),
        root_name=root_name,
        tasks=tasks_text,
    )


def format_hook_response(
    host_format: str,
    context: str,
    event: str = "session-start",
) -> dict[str, Any]:
    """
    Encodes the injected hook context into the host client's expected JSON schema.

    :param host_format: Target protocol key (antigravity / claude-codex / cursor / copilot)
    :param context: Plain-text context to inject, or empty string for no-op
    :param event: Lifecycle event name (session-start / pre-compact)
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

    # PreCompact uses the universal top-level systemMessage field supported by both Claude Code and Codex
    if event == "pre-compact":
        return {
            "systemMessage": context,
        }

    # Claude Code, Codex, WorkBuddy, CodeBuddy, and Qoder share hookSpecificOutput for SessionStart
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

    parser = argparse.ArgumentParser(description="Lifecycle hook for task-archive.")
    parser.add_argument(
        "--format",
        default="auto",
        choices=("auto", "antigravity", "claude-codex", "cursor", "copilot"),
        help="Output protocol format (default: auto-detect)",
    )
    parser.add_argument(
        "--event",
        default="session-start",
        choices=("session-start", "pre-compact"),
        help="Lifecycle hook event (default: session-start)",
    )
    parser.add_argument("--root-name", default=ta.DEFAULT_ARCHIVE_ROOT, help="Archive directory name")
    parser.add_argument("--workspace", default="", help="Optional workspace path override")
    parser.add_argument("--today", default=None, help="Optional reference date YYYY-MM-DD")
    args = parser.parse_args(argv)

    try:
        safe_root_name = validate_hook_root_name(args.root_name)
        payload = read_stdin_payload()
        host_format = detect_host_format(payload, args.format)
        if host_format == "antigravity" and is_antigravity_subagent(payload):
            response: dict[str, Any] = {}
        else:
            workspace_roots = resolve_workspace_roots(payload, args.workspace)
            matched_archives = find_archive_roots(workspace_roots, safe_root_name)
            context_blocks: list[str] = []
            for archive_root, display_label in matched_archives:
                # Isolate per-workspace errors so one broken archive never silences healthy workspaces
                try:
                    if args.event == "pre-compact":
                        block = build_pre_compact_context(
                            archive_root=archive_root,
                            root_name=display_label,
                        )
                    else:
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
            if context and args.event != "pre-compact":
                # Append direct plugin paths once at the end across single- and multi-root workspaces
                context = f"{context}\nSkill: `{SKILL_FILE.as_posix()}` | CLI: `{CLI_SCRIPT_FILE.as_posix()}`"

            response = format_hook_response(host_format, context, event=args.event)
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
