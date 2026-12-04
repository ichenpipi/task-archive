#!/usr/bin/env python3
"""
Checkpoint-first task archive CLI for multi-session AI agent workflows.

Manages task folders, living specs with synced metadata headers, iteration
logs, session indexes, self-contained verification evidence, cross-platform
link health checks, workspace diagnostics (doctor), search, and root
INDEX.md generation with built-in multilingual support (10 languages) and
config-driven localization overrides.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import string
import sys
from typing import Any
from urllib.parse import quote, unquote


# region Constants and Data Models

# Default archive root directory name relative to the workspace root
DEFAULT_ARCHIVE_ROOT = ".agent-archive"

# Subdirectory storing structured task folders
TASKS_DIR_NAME = "tasks"

# Root index file generated from task metadata
INDEX_FILE_NAME = "INDEX.md"

# Optional archive-level configuration file (stores default language and overrides)
CONFIG_FILE_NAME = "config.json"

# Per-task metadata file (single source of truth for indexing and sessions)
META_FILE_NAME = "meta.json"

# Living task specification and handoff document
TASK_DOC_NAME = "TASK.md"

# Iteration, review, and decision history document
CHANGELOG_DOC_NAME = "CHANGELOG.md"

# Rendered session index document
SESSIONS_DOC_NAME = "SESSIONS.md"

# Self-contained verification evidence directory
EVIDENCE_DIR_NAME = "evidence"

# Subdirectory for test reports, logs, and structured outputs
REPORTS_SUBDIR_NAME = "reports"

# Subdirectory for verification screenshots and visual comparisons
SCREENSHOTS_SUBDIR_NAME = "screenshots"

# Default idle-day threshold before marking an active task as stale
DEFAULT_STALE_DAYS = 7

# Default fallback language code when neither CLI nor archive config specifies one
DEFAULT_LANG = "en"

# Directory storing bundled external locale catalogs alongside scripts/
LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"

# Canonical built-in language codes shipped with this skill
BUILTIN_LANGS = ("en", "zh", "zh-tw", "ja", "ko", "es", "fr", "de", "pt", "ru")

# In-memory cache of loaded external locale JSON packs keyed by canonical code
_LOADED_BUILTIN_LOCALES: dict[str, dict[str, Any]] = {}

# Start marker protecting the auto-synced metadata header in TASK.md
TASK_HEADER_START = "<!-- task-archive:header:start -->"

# End marker protecting the auto-synced metadata header in TASK.md
TASK_HEADER_END = "<!-- task-archive:header:end -->"

# Start marker protecting the auto-rendered table in SESSIONS.md
SESSIONS_TABLE_START = "<!-- task-archive:sessions:start -->"

# End marker preserving manual notes appended below the table in SESSIONS.md
SESSIONS_TABLE_END = "<!-- task-archive:sessions:end -->"

# Start marker for managed cold-start recall rules in AGENTS.md / CLAUDE.md
RULES_BLOCK_START = "<!-- task-archive:rules:start -->"

# End marker for managed cold-start recall rules in AGENTS.md / CLAUDE.md
RULES_BLOCK_END = "<!-- task-archive:rules:end -->"

# Valid task lifecycle states
TASK_STATUSES = (
    "draft",
    "in_progress",
    "blocked",
    "done",
    "abandoned",
    "archived",
)

# Closed task lifecycle states where active sessions should normally be settled
CLOSED_TASK_STATUSES = frozenset({"done", "abandoned", "archived"})

# Valid session lifecycle states
SESSION_STATUSES = (
    "active",
    "done",
    "superseded",
    "abandoned",
)

# Active task states eligible for stale-day highlighting
STALE_CHECK_STATUSES = frozenset({"draft", "in_progress"})

# Lowercase file extensions automatically routed to evidence/screenshots/
IMAGE_EXTENSIONS = frozenset({
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".bmp",
    ".svg",
})

# Windows reserved device names disallowed as cross-platform file or folder stems
WINDOWS_RESERVED_NAMES = frozenset({
    "CON",
    "PRN",
    "AUX",
    "NUL",
    "COM1",
    "COM2",
    "COM3",
    "COM4",
    "COM5",
    "COM6",
    "COM7",
    "COM8",
    "COM9",
    "LPT1",
    "LPT2",
    "LPT3",
    "LPT4",
    "LPT5",
    "LPT6",
    "LPT7",
    "LPT8",
    "LPT9",
})

# Regex rejecting unsafe cross-platform single-segment filename characters (including drive colon and control chars)
UNSAFE_FILENAME_CHARS_PATTERN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

# Regex stripping filesystem- and Markdown-unsafe characters from slugs and generated IDs
INVALID_SLUG_CHARS_PATTERN = re.compile(r'[<>:"/\\|?#%()\[\]*\x00-\x1f\s]+')

# Regex detecting CommonMark fenced code block opening delimiters (backtick info strings cannot contain backticks)
FENCE_OPEN_PATTERN = re.compile(r"^\s*(?:(`{3,})[^`]*$|(~{3,}).*$)")

# Regex detecting fenced code block closing delimiters (fence chars and optional whitespace only)
FENCE_CLOSE_PATTERN = re.compile(r"^\s*(`{3,}|~{3,})\s*$")

# Regex detecting standard UUID session IDs for Antigravity deep links
UUID_PATTERN = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

# Regex detecting HTTP/HTTPS URLs so URL path segments like /tmp/ do not trigger local temp-path warnings
HTTP_URL_PATTERN = re.compile(r"https?://[^\s)>\"']+", re.IGNORECASE)

# Regex detecting URI schemes (http://, vscode://, obsidian://, etc.)
URI_SCHEME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")

# Regex detecting temporary directory paths that risk breaking after cleanup
TEMP_PATH_PATTERN = re.compile(
    r"(AppData[/\\]Local[/\\]Temp|%TEMP%|%TMP%|\$TMPDIR|/tmp/|/var/folders/)",
    re.IGNORECASE,
)

# Regex detecting bare Windows drive absolute paths in prose (including after CJK punctuation)
WINDOWS_ABS_PATH_PATTERN = re.compile(
    r"(?:^|[\s(`\"'：:（【「『，、；;])([A-Za-z]:[/\\][^\s)`\"'>）】」』，、；;。]+)"
)

# Regex detecting bare macOS/Linux user-home absolute paths in prose (including after CJK punctuation)
UNIX_HOME_PATH_PATTERN = re.compile(
    r"(?:^|[\s(`\"'：:（【「『，、；;])(/(?:Users|home)/[^\s)`\"'>）】」』，、；;。]+)"
)

# Built-in localization catalogs for generated Markdown documents and CLI messages
LOCALES: dict[str, dict[str, Any]] = {
    "en": {
        "task_status": {
            "draft": "Draft",
            "in_progress": "In Progress",
            "blocked": "Blocked",
            "done": "Done",
            "abandoned": "Abandoned",
            "archived": "Archived",
        },
        "session_status": {
            "active": "Active",
            "done": "Done",
            "superseded": "Superseded",
            "abandoned": "Abandoned",
        },
        "none": "None",
        "tbd": "TBD",
        "label_task_id": "Task ID",
        "label_status": "Status",
        "label_module": "Module",
        "label_refs": "References",
        "label_created": "Created",
        "label_updated": "Last Updated",
        "label_related_docs": "Related Docs",
        "link_changelog": "Changelog",
        "link_sessions": "Sessions",
        "link_task": "Task Spec",
        "task_default_summary": "Add background, goals, and acceptance criteria.",
        "sec_1_title": "1. Goals and Constraints",
        "sec_1_scope": "Scope",
        "sec_1_out_of_scope": "Out of Scope",
        "sec_1_acceptance": "Acceptance Criteria",
        "sec_2_title": "2. Context and Findings",
        "sec_2_facts": "Verified Facts",
        "sec_2_open": "Open Questions",
        "sec_3_title": "3. Detailed Plan",
        "sec_3_body": "Document actionable design, interfaces, edge cases, and trade-offs.",
        "sec_4_title": "4. Approvals and Execution Plan",
        "sec_4_approved": "Approved",
        "sec_4_pending": "Pending Approval",
        "sec_4_steps": "Steps and Stage Verification",
        "sec_5_title": "5. Progress and Verification",
        "sec_5_done": "Completed",
        "sec_5_in_progress": "In Progress",
        "sec_5_in_progress_default": "Task initialized",
        "sec_5_todo": "Next Up",
        "sec_5_evidence": "Verification Evidence",
        "sec_5_evidence_hint": "Store durable reports and screenshots under `evidence/` using relative links.",
        "sec_5_blockers": "Blockers and Ruled-Out Attempts",
        "sec_6_title": "6. Handoff Guide",
        "sec_6_next": "Immediate Next Action",
        "sec_6_commands": "Commands and Environment Notes",
        "changelog_title_suffix": "Iteration and Review Log",
        "changelog_intro": "Chronological record of plan revisions, review fixes, scope updates, and key decisions. Back to [{task_link}]({task_doc}).",
        "changelog_init_title": "Task Initialized",
        "changelog_init_default": "Initialized task archive folder.",
        "changelog_label_note": "Note",
        "changelog_label_changes": "Changes",
        "changelog_label_reason": "Reason and Decision",
        "changelog_label_refs": "References",
        "changelog_label_verification": "Verification",
        "sessions_title_suffix": "Session Index",
        "sessions_intro": "Tracks participating sessions and milestone summaries without duplicating raw transcripts. Back to [{task_link}]({task_doc}).",
        "sessions_headers": ("Last Updated", "Started", "Agent", "Session ID", "Status", "Summary"),
        "sessions_empty": "No sessions recorded yet",
        "session_init_default": "Initialized task archive",
        "index_title": "Task Archive Index",
        "index_subtitle": "Auto-generated by `task_archive.py index`. Reference date: {today} (stale threshold: {stale_days}d).",
        "index_totals": "**Total Tasks**: {total} (Active/Draft/Blocked: {active}, Done: {done}, Abandoned/Archived: {closed})",
        "index_sec_active": "Active, Draft, and Blocked",
        "index_sec_done": "Completed",
        "index_sec_closed": "Abandoned and Archived",
        "index_sec_other": "Other Standalone Artifacts",
        "index_sec_malformed": "Malformed Task Directories",
        "index_headers": ("Task", "Status", "Module", "Refs", "Updated", "Summary"),
        "index_stale_suffix": " (stale {days}d)",
        "kind_dir": "dir",
        "kind_file": "file",
        "err_missing_meta": "missing {meta_file}",
        "err_invalid_meta": "failed to parse {meta_file}: {error}",
        "warn_temp_path": "Temporary directory path detected; collect durable evidence into evidence/ using relative links.",
        "warn_file_uri": "file:// absolute URI detected; if this points to verification evidence, move it into evidence/ with a relative link.",
        "warn_broken_rel": "Relative link target does not exist.",
        "warn_abs_path": "Local absolute path detected; collect durable reports or screenshots into evidence/ using relative links.",
        "search_filename_hit": "Filename match: {path}",
        "search_label_module": "Module",
        "search_label_updated": "Updated",
        "doctor_stale_task": "Task has been idle in `{status}` for {days}d (last updated {updated_at}).",
        "doctor_lingering_session": "Closed task (`{status}`) still has {count} active session(s).",
        "doctor_id_mismatch": "meta.json id `{meta_id}` does not match folder name `{folder_name}`.",
        "doctor_invalid_date": "meta.json field `{field}` has invalid ISO date `{value}`.",
        "doctor_invalid_config": "config.json is invalid or unreadable: {error}",
        "doctor_date_order": "meta.json created_at ({created_at}) is later than updated_at ({updated_at}).",
        "doctor_invalid_field": "meta.json field `{field}` has invalid type or value.",
        "doctor_invalid_session": "meta.json session #{index} has missing session_id or unsupported status `{status}`.",
        "rules_line_1": "- Before debugging, refactoring, designing, or reviewing a module, check `{root}/INDEX.md` (or use the `task-archive` skill to search prior tasks) if `{root}/` exists, and verify notes against live code.",
        "rules_line_2": "- For multi-session, multi-stage, or review-heavy work, use the `task-archive` skill to save plans, decisions, and verification results at each milestone.",
        "hook_header": "[task-archive] Archive detected at `{root_name}/` ({active} active/draft/blocked, {done} done, {closed} abandoned/archived).",
        "hook_open_tasks_heading": "Open tasks (active/draft/blocked):",
        "hook_updated_prefix": "updated {date}",
        "hook_more_tasks": "- ({remaining} more in `{root_name}/INDEX.md`)",
        "hook_footer": "Before debugging, editing, or reviewing a related module, check `{root_name}/INDEX.md` or use the `task-archive` skill to search prior notes; update the task archive at each milestone.",
    },
}


@dataclass(frozen=True)
class LinkIssue:
    """
    Represents a single link health risk found inside a task document.
    """

    # Document filename relative to the task directory
    doc_name: str

    # 1-based line number containing the risk
    line_no: int

    # Risk category (temp_path / broken_relative / external_absolute)
    kind: str

    # Raw matched path or link destination
    target: str

    # Localized guidance message for maintainers
    message: str


@dataclass(frozen=True)
class SearchHit:
    """
    Represents one matching snippet returned by task search.
    """

    # Source relative to the task directory, or meta.json:<field>
    source: str

    # 1-based line number (0 for metadata or filename-only matches)
    line_no: int

    # Single-line matching text snippet
    snippet: str


@dataclass(frozen=True)
class TaskSearchResult:
    """
    Aggregates search matches and ranking weight for one task.
    """

    # Loaded task metadata dictionary
    meta: dict[str, Any]

    # Resolved task directory path
    task_dir: Path

    # Ranking priority (3=metadata, 2=core docs, 1=legacy docs, 0=filter only)
    priority: int

    # Top snippets collected for display
    hits: list[SearchHit]


@dataclass(frozen=True)
class DoctorFinding:
    """
    Represents a single diagnostic finding emitted by the doctor subcommand.
    """

    # Finding category (malformed_meta / link_issue / stale_task / lingering_session)
    category: str

    # Task directory name or identifier
    task_id: str

    # Human-readable diagnostic description
    detail: str


# endregion


# region Logging, Localization, and General Utilities


def log_error(func_name: str, message: str, **fields: Any) -> None:
    """
    Writes a structured English error message to standard error.

    :param func_name: Function name emitting the diagnostic
    :param message: English sentence ending with punctuation
    :param fields: Optional key-value context fields
    """

    parts: list[str] = []
    for key, value in fields.items():
        if isinstance(value, str):
            parts.append(f'{key}: "{value}"')
        else:
            parts.append(f"{key}: {value}")

    suffix = ""
    if parts:
        suffix = " " + ", ".join(parts)

    sys.stderr.write(f"[task-archive] {func_name}() > {message}{suffix}\n")


def normalize_lang_code(raw_lang: str | None) -> str:
    """
    Normalizes user-provided language tags to a canonical built-in or BCP-47 base code.

    Distinguishes Traditional Chinese (zh-tw / zh-hk / zh-mo / zh-hant) from Simplified
    Chinese (zh / zh-cn / zh-sg / zh-hans) and resolves common aliases for built-in locales.

    :param raw_lang: Raw language tag such as zh-CN, zh-TW, en-US, ja-JP, pt-BR, or None
    :returns: Canonical lowercase language code
    """

    if raw_lang is None:
        return ""

    cleaned = raw_lang.strip().lower().replace("_", "-")
    if not cleaned or not re.fullmatch(r"[a-z0-9-]+", cleaned):
        return ""

    # Traditional Chinese tags map to zh-tw
    if (
        cleaned in ("zh-tw", "zh-hk", "zh-mo", "zh-hant", "traditional-chinese", "cht") or
        cleaned.startswith("zh-hant-")
    ):
        return "zh-tw"

    # Simplified Chinese tags map to zh
    if cleaned in ("chinese", "zh", "chs") or cleaned.startswith("zh-"):
        return "zh"

    # Common language name and country-code aliases
    alias_map = {
        "english": "en",
        "japanese": "ja",
        "jp": "ja",
        "korean": "ko",
        "kr": "ko",
        "spanish": "es",
        "french": "fr",
        "german": "de",
        "portuguese": "pt",
        "russian": "ru",
    }
    if cleaned in alias_map:
        return alias_map[cleaned]

    base = cleaned.split("-", 1)[0]
    return alias_map.get(base, base)


def load_archive_config(archive_root: Path) -> dict[str, Any]:
    """
    Loads optional archive-level configuration from config.json.

    :param archive_root: Resolved archive root directory
    :returns: Configuration dictionary (empty when config.json does not exist)
    """

    config_path = archive_root / CONFIG_FILE_NAME
    if not config_path.is_file():
        return {}

    try:
        with config_path.open("r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}

    if not isinstance(data, dict):
        return {}

    return data


def write_utf8_lf(file_path: Path, content: str) -> None:
    """
    Writes UTF-8 text using LF line endings in a way compatible with Python 3.8+.

    :param file_path: Destination file path
    :param content: Text content to write
    """

    with file_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def detect_file_newline(file_path: Path) -> str:
    """
    Detects whether an existing text file uses CRLF or LF line endings.

    :param file_path: Existing or target file path
    :returns: "\\r\\n" if the existing file contains CRLF, otherwise "\\n"
    """

    if not file_path.is_file():
        return "\n"

    raw = file_path.read_bytes()
    if b"\r\n" in raw:
        return "\r\n"

    return "\n"


def detect_file_bom(file_path: Path) -> bool:
    """
    Detects whether an existing text file starts with a UTF-8 byte order mark (BOM).

    :param file_path: Existing or target file path
    :returns: True when the file exists and starts with UTF-8 BOM bytes
    """

    if not file_path.is_file():
        return False

    return file_path.read_bytes().startswith(b"\xef\xbb\xbf")


def write_utf8_with_newline(
    file_path: Path,
    content: str,
    newline: str,
    bom: bool = False,
) -> None:
    """
    Writes UTF-8 text using a specified line ending style (LF or CRLF) and optional BOM.

    :param file_path: Destination file path
    :param content: Normalized LF text content to write
    :param newline: Target line ending string ("\\n" or "\\r\\n")
    :param bom: When True, preserves a leading UTF-8 BOM
    """

    normalized = content.replace("\r\n", "\n")
    encoding = "utf-8-sig" if bom else "utf-8"
    with file_path.open("w", encoding=encoding, newline=newline) as handle:
        handle.write(normalized)


def encode_markdown_link_path(rel_posix: str) -> str:
    """
    Percent-encodes a POSIX relative path for safe use as a Markdown link target.

    :param rel_posix: Relative POSIX path (using forward slashes)
    :returns: URL-encoded Markdown link destination preserving path separators
    """

    return quote(rel_posix, safe="/-_.~")


def save_archive_config(archive_root: Path, config: dict[str, Any]) -> None:
    """
    Persists archive-level configuration to config.json in UTF-8 format.

    :param archive_root: Resolved archive root directory
    :param config: Configuration dictionary to persist
    """

    archive_root.mkdir(parents=True, exist_ok=True)
    config_path = archive_root / CONFIG_FILE_NAME
    serialized = json.dumps(config, ensure_ascii=False, indent=2) + "\n"
    write_utf8_lf(config_path, serialized)


def resolve_effective_lang(
    archive_root: Path,
    cli_lang: str | None = None,
    task_meta: dict[str, Any] | None = None,
) -> str:
    """
    Resolves the active language code using CLI > task meta > archive config > default.

    :param archive_root: Resolved archive root directory
    :param cli_lang: Explicit language passed via CLI
    :param task_meta: Optional loaded task metadata dictionary
    :returns: Canonical language code
    """

    normalized_cli = normalize_lang_code(cli_lang)
    if normalized_cli:
        return normalized_cli

    if task_meta is not None:
        raw_task_lang = task_meta.get("lang")
        if isinstance(raw_task_lang, str):
            normalized_task = normalize_lang_code(raw_task_lang)
            if normalized_task:
                return normalized_task

    config = load_archive_config(archive_root)
    raw_cfg_lang = config.get("lang")
    if isinstance(raw_cfg_lang, str):
        normalized_cfg = normalize_lang_code(raw_cfg_lang)
        if normalized_cfg:
            return normalized_cfg

    return DEFAULT_LANG


def resolve_effective_stale_days(archive_root: Path, cli_stale_days: int | None) -> int:
    """
    Resolves and validates the active stale-day threshold from CLI or archive config.json.

    :param archive_root: Resolved archive root directory
    :param cli_stale_days: Optional explicit CLI threshold (must be >= 0)
    :returns: Non-negative integer day threshold
    """

    if cli_stale_days is not None:
        if cli_stale_days < 0:
            raise ValueError(f"--stale-days must be a non-negative integer, got {cli_stale_days}.")

        return cli_stale_days

    config = load_archive_config(archive_root)
    cfg_stale = config.get("stale_days", DEFAULT_STALE_DAYS)
    if isinstance(cfg_stale, int) and not isinstance(cfg_stale, bool):
        if cfg_stale < 0:
            raise ValueError(f"config.json stale_days must be non-negative, got {cfg_stale}.")

        return cfg_stale

    return DEFAULT_STALE_DAYS


def merge_locale_overlay(
    merged: dict[str, Any],
    base: dict[str, Any],
    overlay: dict[str, Any],
) -> None:
    """
    Merges validated localized strings from an overlay dictionary onto a base catalog.

    Enforces value types, 6-column table headers, and safe format placeholders so malformed
    locale packs or user overrides cannot break rendering.

    :param merged: Target mutable catalog dictionary
    :param base: Canonical base schema dictionary (LOCALES["en"])
    :param overlay: Candidate locale overrides dictionary
    """

    formatter = string.Formatter()
    for key, value in overlay.items():
        if key in ("task_status", "session_status"):
            if isinstance(value, dict):
                for status_k, status_v in value.items():
                    if isinstance(status_k, str) and isinstance(status_v, str):
                        merged[key][status_k] = status_v
        elif key in ("index_headers", "sessions_headers"):
            if (
                isinstance(value, (list, tuple)) and
                len(value) == 6 and
                all(isinstance(col, str) for col in value)
            ):
                merged[key] = tuple(value)
        elif key in base and isinstance(base[key], str) and isinstance(value, str):
            # Reject custom format templates that introduce unknown placeholders or broken braces
            base_fields = {
                fname
                for _, fname, _, _ in formatter.parse(base[key])
                if fname is not None
            }
            try:
                override_fields = {
                    fname
                    for _, fname, _, _ in formatter.parse(value)
                    if fname is not None
                }
            except ValueError:
                continue

            if override_fields.issubset(base_fields):
                merged[key] = value


def load_builtin_locale(lang: str) -> dict[str, Any]:
    """
    Loads a built-in locale catalog from locales/<lang>.json merged over the English base.

    Falls back cleanly to English when the locale file does not exist or cannot be parsed.

    :param lang: Canonical language code
    :returns: Fresh mutable localization dictionary
    """

    base = LOCALES[DEFAULT_LANG]
    if lang == DEFAULT_LANG:
        copy_en: dict[str, Any] = dict(base)
        copy_en["task_status"] = dict(base["task_status"])
        copy_en["session_status"] = dict(base["session_status"])
        return copy_en

    cached = _LOADED_BUILTIN_LOCALES.get(lang)
    if cached is None:
        resolved: dict[str, Any] = dict(base)
        resolved["task_status"] = dict(base["task_status"])
        resolved["session_status"] = dict(base["session_status"])

        # Only attempt external lookup for safe single-segment locale filenames
        if re.fullmatch(r"[a-z0-9-]+", lang):
            locale_file = LOCALES_DIR / f"{lang}.json"
            if locale_file.is_file():
                try:
                    with locale_file.open("r", encoding="utf-8") as handle:
                        raw_pack = json.load(handle)
                except (OSError, json.JSONDecodeError):
                    raw_pack = None

                if isinstance(raw_pack, dict):
                    merge_locale_overlay(resolved, base, raw_pack)

        _LOADED_BUILTIN_LOCALES[lang] = resolved
        cached = resolved

    result: dict[str, Any] = dict(cached)
    result["task_status"] = dict(cached["task_status"])
    result["session_status"] = dict(cached["session_status"])
    return result


def get_locale_strings(archive_root: Path, lang: str) -> dict[str, Any]:
    """
    Returns the localized string catalog with optional config.json overrides merged in.

    :param archive_root: Resolved archive root directory
    :param lang: Canonical language code
    :returns: Localization dictionary for document rendering
    """

    base = LOCALES[DEFAULT_LANG]
    merged = load_builtin_locale(lang)

    # Merge optional user-defined overrides from config.json["overrides"] with normalized key matching
    config = load_archive_config(archive_root)
    overrides_map = config.get("overrides")
    if isinstance(overrides_map, dict):
        # Apply alias/case-variant keys first (for example zh-TW or pt-BR)
        for raw_key, candidate in overrides_map.items():
            if isinstance(raw_key, str) and raw_key != lang and normalize_lang_code(raw_key) == lang:
                if isinstance(candidate, dict):
                    merge_locale_overlay(merged, base, candidate)

        # Apply exact canonical key last so it takes highest precedence
        exact_overrides = overrides_map.get(lang)
        if isinstance(exact_overrides, dict):
            merge_locale_overlay(merged, base, exact_overrides)

    return merged


def parse_iso_date(raw_date: str | None) -> str:
    """
    Validates and returns a YYYY-MM-DD date string.

    :param raw_date: External date string, defaulting to local today when omitted
    :returns: Valid ISO date string
    """

    if raw_date is None or raw_date.strip() == "":
        return date.today().isoformat()

    parsed = datetime.strptime(raw_date.strip(), "%Y-%m-%d").date()
    return parsed.isoformat()


def sanitize_slug(raw_slug: str) -> str:
    """
    Sanitizes a topic slug into a cross-platform directory name segment.

    :param raw_slug: Raw topic slug
    :returns: Cleaned safe slug segment
    """

    cleaned = INVALID_SLUG_CHARS_PATTERN.sub("-", raw_slug.strip())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-._")
    if not cleaned:
        raise ValueError("Slug becomes empty after sanitization.")

    return cleaned


def generate_session_id(agent: str, date_iso: str) -> str:
    """
    Generates a stable, human-readable fallback session ID when the host platform provides none.

    :param agent: Agent platform name
    :param date_iso: ISO date string (YYYY-MM-DD)
    :returns: Generated identifier in the form YYYYMMDD-<agent>-<6hex>
    """

    compact_date = date_iso.replace("-", "")
    cleaned_agent = re.sub(r"[^a-z0-9]+", "-", agent.strip().lower()).strip("-")
    if not cleaned_agent:
        cleaned_agent = "session"

    suffix = secrets.token_hex(3)
    return f"{compact_date}-{cleaned_agent}-{suffix}"


def parse_multi_values(items: list[str] | None) -> list[str]:
    """
    Expands repeatable and comma-separated CLI values while preserving unique order.

    :param items: Raw CLI argument list
    :returns: Deduplicated list of trimmed non-empty strings
    """

    result: list[str] = []
    seen: set[str] = set()
    if not items:
        return result

    for entry in items:
        for token in entry.split(","):
            value = token.strip()
            if value and value not in seen:
                seen.add(value)
                result.append(value)

    return result


def normalize_refs(raw_refs: Any) -> list[str]:
    """
    Normalizes task references into a flat unique string list.

    :param raw_refs: Raw refs field loaded from meta.json (list or legacy mapping)
    :returns: Deduplicated list of reference strings such as PR#42 or JIRA-123
    """

    normalized: list[str] = []
    seen: set[str] = set()

    if isinstance(raw_refs, list):
        for item in raw_refs:
            text = str(item).strip()
            if text and text not in seen:
                seen.add(text)
                normalized.append(text)
    elif isinstance(raw_refs, dict):
        # Smoothly expand legacy keyed reference maps into prefixed strings
        for prefix, values in raw_refs.items():
            if not isinstance(values, list):
                continue

            prefix_upper = str(prefix).strip().upper()
            for item in values:
                text = str(item).strip()
                if not text:
                    continue

                labeled = f"{prefix_upper}:{text}" if prefix_upper else text
                if labeled not in seen:
                    seen.add(labeled)
                    normalized.append(labeled)

    return normalized


def merge_unique_strings(existing: list[str], additions: list[str]) -> list[str]:
    """
    Appends unseen items from additions into existing while preserving order.

    :param existing: Current string list
    :param additions: New string items to append
    :returns: Merged unique list
    """

    merged = list(existing)
    seen = set(existing)
    for item in additions:
        if item not in seen:
            seen.add(item)
            merged.append(item)

    return merged


def collapse_single_line(text: str) -> str:
    """
    Collapses embedded line breaks into single spaces for headings and inline fields.

    :param text: Raw text that may contain newlines
    :returns: Single-line trimmed text
    """

    return " ".join(text.splitlines()).strip()


def escape_markdown_cell(text: str) -> str:
    """
    Escapes line breaks and pipe characters for safe Markdown table cells.

    :param text: Raw cell text
    :returns: Single-line escaped cell text
    """

    collapsed = collapse_single_line(text)
    return collapsed.replace("|", "\\|")


def escape_markdown_link_label(label: str) -> str:
    """
    Escapes square brackets and backslashes so link labels remain valid CommonMark.

    :param label: Raw visible link label text
    :returns: Escaped Markdown link label
    """

    escaped = label.replace("\\", "\\\\")
    return escaped.replace("[", "\\[").replace("]", "\\]")


def validate_safe_single_segment(raw_name: str, label: str) -> str:
    """
    Validates that a filename or folder identifier is a safe, cross-platform single path segment.

    Rejects empty strings, path separators, drive/ADS colons, control or wildcard characters,
    dot segments, trailing dots, and Windows reserved device names.

    :param raw_name: Candidate filename or folder ID
    :param label: Human-readable field label for error diagnostics
    :returns: Trimmed validated segment name
    """

    cleaned = raw_name.strip()
    if not cleaned:
        raise ValueError(f"Invalid {label}: cannot be empty or whitespace.")

    if cleaned in (".", ".."):
        raise ValueError(f"Invalid {label}: {cleaned}")

    if UNSAFE_FILENAME_CHARS_PATTERN.search(cleaned) is not None:
        raise ValueError(f"Invalid {label}: contains unsupported path characters ({cleaned})")

    if cleaned.endswith("."):
        raise ValueError(f"Invalid {label}: cannot end with a dot ({cleaned})")

    stem = cleaned.split(".", 1)[0].upper()
    if stem in WINDOWS_RESERVED_NAMES:
        raise ValueError(f"Invalid {label}: uses Windows reserved name ({cleaned})")

    return cleaned


def compute_file_sha256(file_path: Path) -> str:
    """
    Computes the lowercase SHA-256 hex digest of a file.

    :param file_path: Target file path
    :returns: 64-character lowercase SHA-256 hex string
    """

    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break

            hasher.update(chunk)

    return hasher.hexdigest()


# endregion


# region Path Resolution and Metadata Persistence


def resolve_archive_root(raw_root: str) -> Path:
    """
    Resolves the archive root directory to an absolute path.

    :param raw_root: Raw archive root path from CLI
    :returns: Resolved absolute Path
    """

    return Path(raw_root).expanduser().resolve()


def resolve_task_dir(archive_root: Path, task_id: str) -> Path:
    """
    Locates and validates an existing task directory by task ID.

    :param archive_root: Resolved archive root directory
    :param task_id: Task folder name (for example 20261204_my-task)
    :returns: Validated task directory Path
    """

    safe_id = validate_safe_single_segment(task_id, "task id")
    tasks_root = (archive_root / TASKS_DIR_NAME).resolve()
    task_dir = (tasks_root / safe_id).resolve()
    if task_dir.parent != tasks_root:
        raise ValueError(f"Invalid task id escapes tasks directory: {task_id}")

    if not task_dir.is_dir():
        raise FileNotFoundError(f"Task directory not found: {task_dir}")

    meta_path = task_dir / META_FILE_NAME
    if not meta_path.is_file():
        raise FileNotFoundError(f"Task metadata not found: {meta_path}")

    return task_dir


def load_meta(task_dir: Path) -> dict[str, Any]:
    """
    Loads and normalizes meta.json from a task directory.

    :param task_dir: Task directory path
    :returns: Normalized metadata dictionary
    """

    meta_path = task_dir / META_FILE_NAME
    with meta_path.open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)

    if not isinstance(data, dict):
        raise ValueError(f"Invalid metadata format in {meta_path}")

    # Validate required string fields and lifecycle status so malformed meta.json fails early
    for required_field in ("id", "title", "status", "created_at", "updated_at"):
        field_val = data.get(required_field)
        if not isinstance(field_val, str) or not field_val.strip():
            raise ValueError(f"Missing or invalid required field '{required_field}' in {meta_path}")

    if data["status"] not in TASK_STATUSES:
        raise ValueError(f"Unsupported task status '{data['status']}' in {meta_path}")

    data["refs"] = normalize_refs(data.get("refs"))
    if not isinstance(data.get("tags"), list):
        data["tags"] = []

    raw_sessions = data.get("sessions")
    if raw_sessions is None:
        data["sessions"] = []
    elif not isinstance(raw_sessions, list) or not all(isinstance(entry, dict) for entry in raw_sessions):
        raise ValueError(f"Invalid 'sessions' list in {meta_path}: every entry must be an object")

    return data


def save_meta(task_dir: Path, meta: dict[str, Any]) -> None:
    """
    Persists task metadata to meta.json in UTF-8 format with LF newlines.

    :param task_dir: Task directory path
    :param meta: Metadata dictionary to write
    """

    meta_path = task_dir / META_FILE_NAME
    serialized = json.dumps(meta, ensure_ascii=False, indent=2) + "\n"
    write_utf8_lf(meta_path, serialized)


# endregion


# region Document Rendering and Core Mutation Helpers


def build_task_header_block(meta: dict[str, Any], loc: dict[str, Any]) -> str:
    """
    Renders the auto-synced metadata header block delimited by anchor comments in TASK.md.

    :param meta: Task metadata dictionary
    :param loc: Resolved localization string catalog
    :returns: Multi-line Markdown header block including start and end markers
    """

    status_key = collapse_single_line(str(meta["status"]))
    status_label = collapse_single_line(str(loc["task_status"].get(status_key, status_key)))
    module_text = collapse_single_line(str(meta.get("module") or "")) or loc["tbd"]
    refs_list = [collapse_single_line(item) for item in normalize_refs(meta.get("refs")) if collapse_single_line(item)]
    refs_text = ", ".join(refs_list) if refs_list else loc["none"]
    task_id = collapse_single_line(str(meta["id"]))
    created_at = collapse_single_line(str(meta["created_at"]))
    updated_at = collapse_single_line(str(meta["updated_at"]))

    lines = [
        TASK_HEADER_START,
        f"- **{loc['label_task_id']}**: `{task_id}`",
        f"- **{loc['label_status']}**: {status_label} (`{status_key}`)",
        f"- **{loc['label_module']}**: {module_text}",
        f"- **{loc['label_refs']}**: {refs_text}",
        f"- **{loc['label_created']}**: {created_at}",
        f"- **{loc['label_updated']}**: {updated_at}",
        f"- **{loc['label_related_docs']}**: [{loc['link_changelog']}]({CHANGELOG_DOC_NAME}) | [{loc['link_sessions']}]({SESSIONS_DOC_NAME})",
        TASK_HEADER_END,
    ]
    return "\n".join(lines)


def sync_task_header(task_dir: Path, meta: dict[str, Any], loc: dict[str, Any]) -> bool:
    """
    Refreshes the anchored metadata header inside TASK.md without modifying body sections.

    :param task_dir: Task directory path
    :param meta: Latest task metadata dictionary
    :param loc: Resolved localization string catalog
    :returns: True if an anchored header block was updated, False otherwise
    """

    task_md_path = task_dir / TASK_DOC_NAME
    if not task_md_path.is_file():
        return False

    existing_newline = detect_file_newline(task_md_path)
    existing_bom = detect_file_bom(task_md_path)
    existing = task_md_path.read_text(encoding="utf-8-sig")
    start_idx = existing.find(TASK_HEADER_START)
    end_idx = existing.find(TASK_HEADER_END, start_idx + len(TASK_HEADER_START)) if start_idx != -1 else -1
    if start_idx == -1 or end_idx == -1:
        return False

    new_block = build_task_header_block(meta, loc)
    updated = (
        existing[:start_idx]
        + new_block
        + existing[end_idx + len(TASK_HEADER_END) :]
    )
    if updated != existing:
        write_utf8_with_newline(task_md_path, updated, existing_newline, bom=existing_bom)

    return True


def build_task_markdown(meta: dict[str, Any], loc: dict[str, Any]) -> str:
    """
    Renders the initial 6-section handoff-ready TASK.md template with synced header anchors.

    :param meta: Task metadata dictionary
    :param loc: Resolved localization string catalog
    :returns: Initial TASK.md content
    """

    title = collapse_single_line(str(meta["title"]))
    summary_text = (meta.get("summary") or loc["task_default_summary"]).strip()
    tbd = loc["tbd"]
    none_text = loc["none"]

    lines = [
        f"# {title}",
        "",
        build_task_header_block(meta, loc),
        "",
        f"## {loc['sec_1_title']}",
        "",
        summary_text,
        "",
        f"- **{loc['sec_1_scope']}**: {tbd}",
        f"- **{loc['sec_1_out_of_scope']}**: {tbd}",
        f"- **{loc['sec_1_acceptance']}**: {tbd}",
        "",
        f"## {loc['sec_2_title']}",
        "",
        f"- **{loc['sec_2_facts']}**: {tbd}",
        f"- **{loc['sec_2_open']}**: {tbd}",
        "",
        f"## {loc['sec_3_title']}",
        "",
        loc["sec_3_body"],
        "",
        f"## {loc['sec_4_title']}",
        "",
        f"- **{loc['sec_4_approved']}**: {none_text}",
        f"- **{loc['sec_4_pending']}**: {tbd}",
        f"- **{loc['sec_4_steps']}**: {tbd}",
        "",
        f"## {loc['sec_5_title']}",
        "",
        f"- **{loc['sec_5_done']}**: {none_text}",
        f"- **{loc['sec_5_in_progress']}**: {loc['sec_5_in_progress_default']}",
        f"- **{loc['sec_5_todo']}**: {tbd}",
        f"- **{loc['sec_5_evidence']}**: {loc['sec_5_evidence_hint']}",
        f"- **{loc['sec_5_blockers']}**: {none_text}",
        "",
        f"## {loc['sec_6_title']}",
        "",
        f"- **{loc['sec_6_next']}**: {tbd}",
        f"- **{loc['sec_6_commands']}**: {tbd}",
        "",
    ]
    return "\n".join(lines)


def build_initial_changelog(meta: dict[str, Any], loc: dict[str, Any]) -> str:
    """
    Renders the initial CHANGELOG.md skeleton.

    :param meta: Task metadata dictionary
    :param loc: Resolved localization string catalog
    :returns: Initial CHANGELOG.md content
    """

    intro = loc["changelog_intro"].format(
        task_link=loc["link_task"],
        task_doc=TASK_DOC_NAME,
    )
    title_text = collapse_single_line(str(meta["title"]))
    init_note = collapse_single_line(str(meta.get("summary") or "")) or loc["changelog_init_default"]
    lines = [
        f"# {title_text} - {loc['changelog_title_suffix']}",
        "",
        intro,
        "",
        f"## {collapse_single_line(str(meta['created_at']))} - {loc['changelog_init_title']}",
        "",
        f"- **{loc['changelog_label_note']}**: {init_note}",
        "",
    ]
    return "\n".join(lines)


def append_changelog_entry(
    task_dir: Path,
    meta: dict[str, Any],
    loc: dict[str, Any],
    current_date: str,
    title: str,
    summary: str,
    reason: str = "",
    verification: str = "",
    new_refs: list[str] | None = None,
) -> Path:
    """
    Appends a structured iteration or review record to CHANGELOG.md.

    :param task_dir: Task directory path
    :param meta: Task metadata dictionary
    :param loc: Resolved localization string catalog
    :param current_date: ISO date string for the entry heading
    :param title: Iteration or review heading title
    :param summary: Summary of changes made
    :param reason: Optional reason and decision rationale
    :param verification: Optional verification status note
    :param new_refs: Optional list of newly added references for this entry
    :returns: Path to CHANGELOG.md
    """

    safe_title = collapse_single_line(title)
    safe_summary = collapse_single_line(summary)
    safe_reason = collapse_single_line(reason)
    safe_verification = collapse_single_line(verification)
    safe_refs = [collapse_single_line(item) for item in (new_refs or []) if collapse_single_line(item)]

    entry_lines = [
        f"## {current_date} - {safe_title}",
        "",
        f"- **{loc['changelog_label_changes']}**: {safe_summary}",
    ]
    if safe_reason:
        entry_lines.append(f"- **{loc['changelog_label_reason']}**: {safe_reason}")

    if safe_refs:
        entry_lines.append(f"- **{loc['changelog_label_refs']}**: {', '.join(safe_refs)}")

    if safe_verification:
        entry_lines.append(
            f"- **{loc['changelog_label_verification']}**: {safe_verification}"
        )

    entry_lines.append("")

    changelog_path = task_dir / CHANGELOG_DOC_NAME
    existing_newline = detect_file_newline(changelog_path)
    existing_bom = detect_file_bom(changelog_path)
    existing_raw = changelog_path.read_text(encoding="utf-8-sig") if changelog_path.is_file() else ""
    if existing_raw.strip():
        existing = existing_raw.rstrip() + "\n\n"
    else:
        existing = build_initial_changelog(meta, loc).rstrip() + "\n\n"

    write_utf8_with_newline(
        changelog_path,
        existing + "\n".join(entry_lines),
        existing_newline,
        bom=existing_bom,
    )
    return changelog_path


def format_session_id_cell(agent: str, session_id: str) -> str:
    """
    Formats a session ID cell, linking Antigravity UUIDs via conversation:// URI.

    :param agent: Agent platform name
    :param session_id: Unique session identifier
    :returns: Formatted Markdown table cell
    """

    safe_id = escape_markdown_cell(session_id)
    is_agy = "antigravity" in agent.lower() or agent.lower() == "agy"
    if is_agy and UUID_PATTERN.match(session_id):
        short_id = session_id[:8]
        return f"[`{short_id}`](conversation://{session_id})"

    # Choose a backtick fence strictly longer than any run inside safe_id per CommonMark
    backtick_runs = re.findall(r"`+", safe_id)
    max_run = max((len(run) for run in backtick_runs), default=0)
    fence = "`" * (max_run + 1)
    if safe_id.startswith("`") or safe_id.endswith("`") or (safe_id.startswith(" ") and safe_id.endswith(" ")):
        return f"{fence} {safe_id} {fence}"

    return f"{fence}{safe_id}{fence}"


def upsert_session_record(
    meta: dict[str, Any],
    current_date: str,
    agent: str,
    session_id: str | None,
    status: str,
    summary: str,
    supersede_active: bool,
) -> tuple[str, str]:
    """
    Inserts or updates a session entry in meta["sessions"] and optionally supersedes older active ones.

    :param meta: Task metadata dictionary to mutate in place
    :param current_date: ISO date string for timestamps
    :param agent: Agent platform name
    :param session_id: Explicit session ID, or None/empty to auto-generate a fallback ID
    :param status: Session status enum value
    :param summary: Session goal or milestone summary
    :param supersede_active: Whether to mark other active sessions as superseded
    :returns: Tuple of (action: "added" | "updated", resolved_session_id)
    """

    resolved_agent = agent.strip() or "Unknown"
    if session_id and session_id.strip():
        target_session_id = session_id.strip()
    else:
        target_session_id = generate_session_id(resolved_agent, current_date)

    sessions: list[dict[str, Any]] = meta["sessions"]
    if supersede_active:
        for entry in sessions:
            is_other_active = (
                entry.get("session_id") != target_session_id and
                entry.get("status") == "active"
            )
            if is_other_active:
                entry["status"] = "superseded"
                entry["updated_at"] = current_date

    existing_entry: dict[str, Any] | None = None
    for entry in sessions:
        if entry.get("session_id") == target_session_id:
            existing_entry = entry
            break

    if existing_entry is not None:
        if resolved_agent != "Unknown":
            existing_entry["agent"] = resolved_agent

        existing_entry["status"] = status
        existing_entry["updated_at"] = current_date
        existing_entry["summary"] = summary.strip()
        return ("updated", target_session_id)

    sessions.append({
        "session_id": target_session_id,
        "agent": resolved_agent,
        "status": status,
        "started_at": current_date,
        "updated_at": current_date,
        "summary": summary.strip(),
    })
    return ("added", target_session_id)


def render_sessions_markdown(
    task_dir: Path,
    meta: dict[str, Any],
    loc: dict[str, Any],
) -> None:
    """
    Deterministically renders SESSIONS.md from meta.json while preserving manual footer notes.

    :param task_dir: Task directory path
    :param meta: Task metadata dictionary
    :param loc: Resolved localization string catalog
    """

    sessions_path = task_dir / SESSIONS_DOC_NAME
    existing_newline = detect_file_newline(sessions_path)
    existing_bom = detect_file_bom(sessions_path)

    # Preserve any hand-written content below the matched table end marker
    preserved_tail = ""
    if sessions_path.is_file():
        existing_text = sessions_path.read_text(encoding="utf-8-sig")
        start_index = existing_text.find(SESSIONS_TABLE_START)
        if start_index != -1:
            marker_index = existing_text.find(
                SESSIONS_TABLE_END,
                start_index + len(SESSIONS_TABLE_START),
            )
        else:
            marker_index = existing_text.rfind(SESSIONS_TABLE_END)

        if marker_index != -1:
            preserved_tail = existing_text[marker_index + len(SESSIONS_TABLE_END) :]

    intro = loc["sessions_intro"].format(
        task_link=loc["link_task"],
        task_doc=TASK_DOC_NAME,
    )
    headers = loc["sessions_headers"]
    title_text = collapse_single_line(str(meta["title"]))
    table_lines = [
        f"# {title_text} - {loc['sessions_title_suffix']}",
        "",
        intro,
        "",
        SESSIONS_TABLE_START,
        f"| {headers[0]} | {headers[1]} | {headers[2]} | {headers[3]} | {headers[4]} | {headers[5]} |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]

    sessions = meta.get("sessions", [])
    if not sessions:
        table_lines.append(f"| - | - | - | - | - | {loc['sessions_empty']} |")
    else:
        for entry in sessions:
            updated_at = escape_markdown_cell(str(entry.get("updated_at", "-")))
            started_at = escape_markdown_cell(str(entry.get("started_at", "-")))
            agent = escape_markdown_cell(str(entry.get("agent", "Unknown")))
            session_id = str(entry.get("session_id", "-"))
            status_key = str(entry.get("status", "active"))
            status_label = escape_markdown_cell(str(loc["session_status"].get(status_key, status_key)))
            summary = escape_markdown_cell(str(entry.get("summary", "")))
            id_cell = format_session_id_cell(agent, session_id)
            table_lines.append(
                f"| {updated_at} | {started_at} | {agent} | {id_cell} | {status_label} | {summary} |"
            )

    table_lines.append(SESSIONS_TABLE_END)
    body = "\n".join(table_lines)
    if preserved_tail:
        content = body + preserved_tail
    else:
        content = body + "\n"

    write_utf8_with_newline(sessions_path, content, existing_newline, bom=existing_bom)


def collect_evidence_files(
    task_dir: Path,
    raw_sources: list[str],
    kind: str = "auto",
    custom_name: str | None = None,
    overwrite: bool = False,
) -> list[str]:
    """
    Validates and copies evidence files into evidence/reports or evidence/screenshots.

    :param task_dir: Task directory path
    :param raw_sources: Source file path strings
    :param kind: Evidence routing mode (auto / report / screenshot)
    :param custom_name: Optional destination filename (only valid for single source)
    :param overwrite: Whether to overwrite differing destination files
    :returns: List of Markdown relative links for the collected files
    """

    sources = [Path(item).expanduser().resolve() for item in raw_sources]
    if custom_name is not None and len(sources) > 1:
        raise ValueError("Cannot use --name when collecting multiple files.")

    # Pre-validate every source, destination, and intra-batch collision before mutating disk
    copy_plan: list[tuple[Path, Path, bool, str, str]] = []
    planned_by_dest: dict[Path, tuple[Path, str]] = {}
    for source_path in sources:
        if not source_path.is_file():
            raise FileNotFoundError(f"Source file does not exist: {source_path}")

        if kind == "screenshot":
            subdir_name = SCREENSHOTS_SUBDIR_NAME
            is_image = True
        elif kind == "report":
            subdir_name = REPORTS_SUBDIR_NAME
            is_image = False
        else:
            is_image = source_path.suffix.lower() in IMAGE_EXTENSIONS
            subdir_name = SCREENSHOTS_SUBDIR_NAME if is_image else REPORTS_SUBDIR_NAME

        if custom_name is not None:
            target_name = validate_safe_single_segment(custom_name, "target filename")
        else:
            target_name = validate_safe_single_segment(source_path.name, "source filename")

        source_hash = compute_file_sha256(source_path)
        bucket_dir = (task_dir / EVIDENCE_DIR_NAME / subdir_name).resolve()
        dest_path = (bucket_dir / target_name).resolve()
        if dest_path.parent != bucket_dir:
            raise ValueError(f"Invalid target filename escapes evidence directory: {target_name}")

        # Guard against two different files in the same command targeting the same destination
        if dest_path in planned_by_dest:
            _, prev_hash = planned_by_dest[dest_path]
            if prev_hash != source_hash and not overwrite:
                raise ValueError(
                    f"Multiple source files with different content map to the same destination; "
                    f"collect separately with --name or pass --overwrite: {dest_path}"
                )

        if dest_path.exists():
            if not dest_path.is_file():
                raise ValueError(f"Destination path exists and is not a regular file: {dest_path}")

            same_content = source_hash == compute_file_sha256(dest_path)
            if not same_content and not overwrite:
                raise ValueError(
                    f"Destination file exists with different content; pass --name or --overwrite: {dest_path}"
                )

        planned_by_dest[dest_path] = (source_path, source_hash)
        copy_plan.append((source_path, dest_path, is_image, target_name, source_hash))

    collected_links: list[str] = []
    emitted_dests: set[Path] = set()
    for source_path, dest_path, is_image, target_name, source_hash in copy_plan:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if not dest_path.exists() or source_hash != compute_file_sha256(dest_path):
            shutil.copy2(source_path, dest_path)

        if dest_path in emitted_dests:
            continue

        emitted_dests.add(dest_path)
        rel_posix = dest_path.relative_to(task_dir).as_posix()
        encoded_rel = encode_markdown_link_path(rel_posix)
        safe_label = escape_markdown_link_label(target_name)
        if is_image:
            collected_links.append(f"![{safe_label}]({encoded_rel})")
        else:
            collected_links.append(f"[{safe_label}]({encoded_rel})")

    return collected_links


def close_active_sessions(meta: dict[str, Any], target_task_status: str, current_date: str) -> bool:
    """
    Transitions all currently active sessions to done or abandoned to match a closed task.

    :param meta: Task metadata dictionary to mutate in place
    :param target_task_status: Task status determining target session state
    :param current_date: ISO date string for updated_at
    :returns: True if any session status changed
    """

    target_session_status = "abandoned" if target_task_status == "abandoned" else "done"
    changed = False
    for entry in meta["sessions"]:
        if entry.get("status") == "active":
            entry["status"] = target_session_status
            entry["updated_at"] = current_date
            changed = True

    return changed


# endregion


# region Link Health Checks and Index Rendering


def iter_markdown_link_targets(line: str) -> list[str]:
    """
    Extracts raw destination segments from Markdown links and images on a single line.

    Supports escaped brackets in link labels, angle-bracket destinations containing spaces
    or parentheses, and balanced parentheses in unencoded destinations.

    :param line: Single line of Markdown text
    :returns: Ordered list of raw destination strings inside (...)
    """

    targets: list[str] = []
    length = len(line)
    idx = 0
    while idx < length:
        if line[idx] == "\\":
            idx += 2
            continue

        if line[idx] != "[":
            idx += 1
            continue

        # Scan for the matching unescaped ']' closing the link label
        bracket_depth = 1
        pos = idx + 1
        while pos < length and bracket_depth > 0:
            ch = line[pos]
            if ch == "\\":
                pos += 2
                continue

            if ch == "[":
                bracket_depth += 1
            elif ch == "]":
                bracket_depth -= 1

            pos += 1

        if bracket_depth != 0 or pos >= length or line[pos] != "(":
            idx += 1
            continue

        # Parse the link destination inside '(...)' supporting <...> and balanced parentheses
        dest_start = pos + 1
        cur = dest_start
        while cur < length and line[cur].isspace():
            cur += 1

        if cur < length and line[cur] == "<":
            close_angle = line.find(">", cur + 1)
            if close_angle == -1:
                idx = pos + 1
                continue

            close_paren = line.find(")", close_angle + 1)
            if close_paren == -1:
                idx = pos + 1
                continue

            targets.append(line[cur : close_angle + 1])
            idx = close_paren + 1
            continue

        paren_depth = 1
        while cur < length and paren_depth > 0:
            ch = line[cur]
            if ch == "\\":
                cur += 2
                continue

            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth -= 1
                if paren_depth == 0:
                    break

            cur += 1

        if paren_depth != 0:
            idx = pos + 1
            continue

        targets.append(line[dest_start:cur])
        idx = cur + 1

    return targets


def scan_task_link_issues(task_dir: Path, loc: dict[str, Any]) -> list[LinkIssue]:
    """
    Scans task documents for temp paths, cross-platform absolute paths, and broken links.

    Skips fenced code blocks (``` or ~~~) to avoid false positives on example commands and logs.

    :param task_dir: Task directory path
    :param loc: Resolved localization string catalog
    :returns: List of detected LinkIssue records
    """

    issues: list[LinkIssue] = []
    docs_to_scan = (TASK_DOC_NAME, CHANGELOG_DOC_NAME, SESSIONS_DOC_NAME)

    for doc_name in docs_to_scan:
        doc_path = task_dir / doc_name
        if not doc_path.is_file():
            continue

        try:
            lines = doc_path.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError) as exc:
            issues.append(
                LinkIssue(
                    doc_name=doc_name,
                    line_no=0,
                    kind="unreadable_doc",
                    target=doc_name,
                    message=str(exc),
                )
            )
            continue

        in_fence = False
        fence_char = ""
        fence_len = 0

        for line_no, line in enumerate(lines, start=1):
            # Track fenced code blocks so commands or logs inside them do not trigger false warnings
            if not in_fence:
                open_match = FENCE_OPEN_PATTERN.match(line)
                if open_match is not None:
                    marker = open_match.group(1) or open_match.group(2)
                    in_fence = True
                    fence_char = marker[0]
                    fence_len = len(marker)
                    continue
            else:
                close_match = FENCE_CLOSE_PATTERN.match(line)
                if close_match is not None:
                    marker = close_match.group(1)
                    if marker[0] == fence_char and len(marker) >= fence_len:
                        in_fence = False
                        fence_char = ""
                        fence_len = 0

                continue

            # Flag volatile temporary directory references while ignoring HTTP/HTTPS URL path segments
            non_http_line = HTTP_URL_PATTERN.sub("", line)
            temp_match = TEMP_PATH_PATTERN.search(non_http_line)
            if temp_match is not None:
                issues.append(
                    LinkIssue(
                        doc_name=doc_name,
                        line_no=line_no,
                        kind="temp_path",
                        target=temp_match.group(0),
                        message=loc["warn_temp_path"],
                    )
                )

            # Track absolute paths already reported via Markdown links to prevent duplicate bare-path warnings
            seen_abs: set[str] = set()

            # Validate Markdown link destinations (stripping optional link titles and decoding %XX)
            for raw_target_segment in iter_markdown_link_targets(line):
                raw_target = raw_target_segment.strip()
                if raw_target.startswith("<") and ">" in raw_target:
                    dest_part = raw_target[1 : raw_target.index(">")].strip()
                else:
                    dest_part = raw_target.split(None, 1)[0] if raw_target else ""

                clean_target = unquote(dest_part.split("#", 1)[0].split("?", 1)[0])
                if not clean_target:
                    continue

                lower_target = clean_target.lower()
                if lower_target.startswith("file://"):
                    issues.append(
                        LinkIssue(
                            doc_name=doc_name,
                            line_no=line_no,
                            kind="external_absolute",
                            target=clean_target,
                            message=loc["warn_file_uri"],
                        )
                    )
                    continue

                if lower_target.startswith("mailto:") or URI_SCHEME_PATTERN.match(clean_target):
                    continue

                # Classify absolute local filesystem paths in Markdown links as external_absolute rather than broken_relative
                if re.match(r"^[A-Za-z]:[/\\]", clean_target) or clean_target.startswith("/"):
                    seen_abs.add(clean_target)
                    seen_abs.add(dest_part)
                    if TEMP_PATH_PATTERN.search(clean_target) is None:
                        issues.append(
                            LinkIssue(
                                doc_name=doc_name,
                                line_no=line_no,
                                kind="external_absolute",
                                target=clean_target,
                                message=loc["warn_abs_path"],
                            )
                        )
                    continue

                resolved_target = (task_dir / clean_target).resolve()
                if not resolved_target.exists():
                    issues.append(
                        LinkIssue(
                            doc_name=doc_name,
                            line_no=line_no,
                            kind="broken_relative",
                            target=clean_target,
                            message=loc["warn_broken_rel"],
                        )
                    )

            # Flag bare Windows or macOS/Linux user-home absolute paths (excluding temp and link paths already caught)
            for pattern in (WINDOWS_ABS_PATH_PATTERN, UNIX_HOME_PATH_PATTERN):
                for abs_match in pattern.finditer(line):
                    abs_target = abs_match.group(1)
                    if abs_target in seen_abs:
                        continue

                    if TEMP_PATH_PATTERN.search(abs_target) is not None:
                        continue

                    seen_abs.add(abs_target)
                    issues.append(
                        LinkIssue(
                            doc_name=doc_name,
                            line_no=line_no,
                            kind="external_absolute",
                            target=abs_target,
                            message=loc["warn_abs_path"],
                        )
                    )

    return issues


def format_index_row(
    meta: dict[str, Any],
    today_date: date,
    stale_days: int,
    loc: dict[str, Any],
    dir_name: str | None = None,
) -> str:
    """
    Formats a single task metadata entry into an INDEX.md table row.

    :param meta: Task metadata dictionary
    :param today_date: Reference date for stale calculation
    :param stale_days: Threshold in days before appending a stale marker
    :param loc: Resolved localization string catalog
    :param dir_name: Actual directory name on disk (defaults to meta['id'])
    :returns: Single Markdown table row string
    """

    task_id = str(meta.get("id", ""))
    folder_segment = dir_name if dir_name else task_id
    raw_title = collapse_single_line(str(meta.get("title", task_id)))
    title = escape_markdown_link_label(raw_title).replace("|", "\\|")
    status_key = str(meta.get("status", "in_progress"))
    status_label = str(loc["task_status"].get(status_key, status_key))
    module_text = escape_markdown_cell(str(meta.get("module") or "-"))
    updated_raw = collapse_single_line(str(meta.get("updated_at", "-"))) or "-"
    summary = escape_markdown_cell(str(meta.get("summary") or "-"))

    # Highlight active tasks that have not been updated within stale_days
    if status_key in STALE_CHECK_STATUSES:
        try:
            updated_date = date.fromisoformat(updated_raw)
            idle_days = (today_date - updated_date).days
            if idle_days >= stale_days:
                status_label += loc["index_stale_suffix"].format(days=idle_days)
        except ValueError:
            pass

    status_cell = escape_markdown_cell(status_label)
    updated_cell = escape_markdown_cell(updated_raw)
    refs_list = normalize_refs(meta.get("refs"))
    ref_text = escape_markdown_cell(", ".join(refs_list) if refs_list else "-")
    encoded_folder = encode_markdown_link_path(folder_segment)
    task_link = f"[{title}]({TASKS_DIR_NAME}/{encoded_folder}/{TASK_DOC_NAME})"
    return f"| {task_link} | {status_cell} | {module_text} | {ref_text} | {updated_cell} | {summary} |"


def render_index(
    archive_root: Path,
    stale_days: int | None = None,
    today_iso: str | None = None,
    lang: str | None = None,
) -> Path:
    """
    Scans all task metadata under tasks/ and regenerates the root INDEX.md.

    :param archive_root: Resolved archive root directory
    :param stale_days: Optional override for stale-day threshold
    :param today_iso: Optional reference date (YYYY-MM-DD)
    :param lang: Optional explicit language code
    :returns: Path to the generated INDEX.md file
    """

    archive_root.mkdir(parents=True, exist_ok=True)
    tasks_root = archive_root / TASKS_DIR_NAME
    tasks_root.mkdir(parents=True, exist_ok=True)

    effective_lang = resolve_effective_lang(archive_root, cli_lang=lang)
    loc = get_locale_strings(archive_root, effective_lang)
    effective_stale_days = resolve_effective_stale_days(archive_root, stale_days)
    today_date = date.fromisoformat(parse_iso_date(today_iso))

    # Collect valid task records paired with their actual directory names and surface malformed directories
    records: list[tuple[str, dict[str, Any]]] = []
    malformed_dirs: list[tuple[str, str]] = []
    for child in sorted(tasks_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue

        meta_path = child / META_FILE_NAME
        if not meta_path.is_file():
            malformed_dirs.append(
                (child.name, loc["err_missing_meta"].format(meta_file=META_FILE_NAME))
            )
            continue

        try:
            meta = load_meta(child)
        except Exception as exc:
            malformed_dirs.append(
                (
                    child.name,
                    loc["err_invalid_meta"].format(meta_file=META_FILE_NAME, error=exc),
                )
            )
            continue

        records.append((child.name, meta))

    # Collect any standalone artifacts located directly under archive_root
    other_entries: list[Path] = []
    ignored_root_items = {TASKS_DIR_NAME, INDEX_FILE_NAME, CONFIG_FILE_NAME}
    for child in sorted(archive_root.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
        if child.name in ignored_root_items:
            continue

        other_entries.append(child)

    # Group tasks by lifecycle bucket and sort each bucket by recent update descending
    active_group: list[tuple[str, dict[str, Any]]] = []
    done_group: list[tuple[str, dict[str, Any]]] = []
    closed_group: list[tuple[str, dict[str, Any]]] = []
    for dir_name, record in records:
        status_key = str(record.get("status", "in_progress"))
        if status_key in ("in_progress", "draft", "blocked"):
            active_group.append((dir_name, record))
        elif status_key == "done":
            done_group.append((dir_name, record))
        else:
            closed_group.append((dir_name, record))

    def task_sort_key(item: tuple[str, dict[str, Any]]) -> tuple[str, str]:
        """
        Builds a deterministic sort key ordered by updated_at then task ID.

        :param item: Tuple of (directory name, task metadata dictionary)
        :returns: Tuple of (updated_at, id)
        """

        dir_name, meta_dict = item
        return (str(meta_dict.get("updated_at", "")), str(meta_dict.get("id", dir_name)))

    active_group.sort(key=task_sort_key, reverse=True)
    done_group.sort(key=task_sort_key, reverse=True)
    closed_group.sort(key=task_sort_key, reverse=True)

    headers = loc["index_headers"]
    header_line = (
        f"| {headers[0]} | {headers[1]} | {headers[2]} | "
        f"{headers[3]} | {headers[4]} | {headers[5]} |"
    )
    divider_line = "| :--- | :--- | :--- | :--- | :--- | :--- |"
    empty_row = f"| {loc['none']} | - | - | - | - | - |"

    lines = [
        f"# {loc['index_title']}",
        "",
        f"> {loc['index_subtitle'].format(today=today_date.isoformat(), stale_days=effective_stale_days)}",
        "",
        "- " + loc["index_totals"].format(
            total=len(records),
            active=len(active_group),
            done=len(done_group),
            closed=len(closed_group),
        ),
        "",
        f"## {loc['index_sec_active']}",
        "",
        header_line,
        divider_line,
    ]
    if not active_group:
        lines.append(empty_row)
    else:
        for dir_name, item in active_group:
            lines.append(format_index_row(item, today_date, effective_stale_days, loc, dir_name=dir_name))

    lines.extend([
        "",
        f"## {loc['index_sec_done']}",
        "",
        header_line,
        divider_line,
    ])
    if not done_group:
        lines.append(empty_row)
    else:
        for dir_name, item in done_group:
            lines.append(format_index_row(item, today_date, effective_stale_days, loc, dir_name=dir_name))

    lines.extend([
        "",
        f"## {loc['index_sec_closed']}",
        "",
        header_line,
        divider_line,
    ])
    if not closed_group:
        lines.append(empty_row)
    else:
        for dir_name, item in closed_group:
            lines.append(format_index_row(item, today_date, effective_stale_days, loc, dir_name=dir_name))

    if other_entries:
        lines.extend([
            "",
            f"## {loc['index_sec_other']}",
            "",
        ])
        for entry in other_entries:
            kind_label = loc["kind_dir"] if entry.is_dir() else loc["kind_file"]
            safe_entry_name = escape_markdown_link_label(collapse_single_line(entry.name))
            rel_href = encode_markdown_link_path(entry.name) + ("/" if entry.is_dir() else "")
            lines.append(f"- [{safe_entry_name}]({rel_href}) ({kind_label})")

    if malformed_dirs:
        lines.extend([
            "",
            f"## {loc['index_sec_malformed']}",
            "",
        ])
        for dir_name, reason in malformed_dirs:
            lines.append(f"- `{TASKS_DIR_NAME}/{dir_name}`: {reason}")

    lines.append("")
    index_path = archive_root / INDEX_FILE_NAME
    write_utf8_lf(index_path, "\n".join(lines))
    return index_path


# endregion


# region Search Helpers


def collect_task_search_result(
    task_dir: Path,
    meta: dict[str, Any],
    terms: list[str],
    include_legacy: bool,
    max_hits: int,
    loc: dict[str, Any],
) -> TaskSearchResult | None:
    """
    Searches one task folder across metadata, core docs, and optional legacy docs.

    :param task_dir: Resolved task directory path
    :param meta: Loaded task metadata dictionary
    :param terms: Lowercased search terms that must all match
    :param include_legacy: Whether to also search Markdown files inside legacy/
    :param max_hits: Maximum snippet hits to collect for this task
    :param loc: Resolved localization string catalog
    :returns: TaskSearchResult when matched, otherwise None
    """

    if not terms:
        return TaskSearchResult(
            meta=meta,
            task_dir=task_dir,
            priority=0,
            hits=[],
        )

    # Build structured metadata blob and ordered list of Markdown documents to scan
    refs_list = normalize_refs(meta.get("refs"))
    meta_fields = [
        ("id", str(meta.get("id") or "")),
        ("title", str(meta.get("title") or "")),
        ("module", str(meta.get("module") or "")),
        ("summary", str(meta.get("summary") or "")),
        ("tags", ", ".join(str(x) for x in meta.get("tags", []) if x is not None)),
        ("refs", ", ".join(refs_list)),
    ]
    meta_blob = "\n".join(value for _, value in meta_fields).lower()

    candidate_docs: list[tuple[Path, int]] = []
    for doc_name in (TASK_DOC_NAME, CHANGELOG_DOC_NAME, SESSIONS_DOC_NAME):
        doc_path = task_dir / doc_name
        if doc_path.is_file():
            candidate_docs.append((doc_path, 2))

    if include_legacy:
        legacy_dir = task_dir / "legacy"
        if legacy_dir.is_dir():
            for md_path in sorted(legacy_dir.rglob("*.md"), key=lambda p: p.as_posix().lower()):
                if md_path.is_file():
                    candidate_docs.append((md_path, 1))

    # Load all candidate documents so multi-term queries can match across docs in the same task
    loaded_docs: list[tuple[str, int, str, str]] = []
    corpus_parts: list[str] = [meta_blob]
    for doc_path, doc_priority in candidate_docs:
        rel_name = doc_path.relative_to(task_dir).as_posix()
        try:
            text = doc_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        combined_lower = rel_name.lower() + "\n" + text.lower()
        loaded_docs.append((rel_name, doc_priority, text, combined_lower))
        corpus_parts.append(combined_lower)

    whole_task_corpus = "\n".join(corpus_parts)
    if not all(term in whole_task_corpus for term in terms):
        return None

    hits: list[SearchHit] = []
    priority = 0

    # Score metadata hits highest (3 if all terms hit metadata, 2 if partial metadata hit)
    meta_hits_all = all(term in meta_blob for term in terms)
    meta_hits_any = any(term in meta_blob for term in terms)
    if meta_hits_all:
        priority = 3
    elif meta_hits_any:
        priority = 2

    if meta_hits_any and max_hits > 0:
        for field_name, field_value in meta_fields:
            if len(hits) >= max_hits:
                break

            if not field_value:
                continue

            lower_val = field_value.lower()
            if any(term in lower_val for term in terms):
                hits.append(
                    SearchHit(
                        source=f"{META_FILE_NAME}:{field_name}",
                        line_no=0,
                        snippet=field_value[:140],
                    )
                )

    # Collect matching snippets from core and legacy documents
    for rel_name, doc_priority, text, combined_lower in loaded_docs:
        if not any(term in combined_lower for term in terms):
            continue

        if doc_priority > priority:
            priority = doc_priority

        if len(hits) >= max_hits:
            continue

        matched_line = False
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            stripped = raw_line.strip()
            if not stripped:
                continue

            lower_line = stripped.lower()
            if any(term in lower_line for term in terms):
                hits.append(
                    SearchHit(
                        source=rel_name,
                        line_no=line_no,
                        snippet=stripped[:140],
                    )
                )
                matched_line = True
                if len(hits) >= max_hits:
                    break

        if not matched_line and len(hits) < max_hits:
            hits.append(
                SearchHit(
                    source=rel_name,
                    line_no=0,
                    snippet=loc["search_filename_hit"].format(path=rel_name),
                )
            )

    if priority == 0:
        priority = 1

    return TaskSearchResult(
        meta=meta,
        task_dir=task_dir,
        priority=priority,
        hits=hits,
    )


# endregion


# region Subcommand Handlers


def cmd_init(args: argparse.Namespace) -> int:
    """
    Initializes a new task archive folder, writes localized skeletons, and refreshes INDEX.md.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    title = collapse_single_line(args.title)
    if not title:
        raise ValueError("--title cannot be empty or whitespace.")

    if args.lang is not None and args.lang.strip() and not normalize_lang_code(args.lang):
        raise ValueError(f"Invalid --lang value: {args.lang!r}. Use letters, digits, and hyphens (for example en, zh, zh-TW, ja).")

    created_at = parse_iso_date(args.date)
    slug = sanitize_slug(args.slug)
    compact_date = created_at.replace("-", "")
    task_id = f"{compact_date}_{slug}"
    task_dir = archive_root / TASKS_DIR_NAME / task_id

    if task_dir.exists():
        log_error("cmd_init", "Task directory already exists.", TaskDir=str(task_dir))
        return 1

    # Resolve language and strings upfront; defer writing config.json until task_dir creation succeeds
    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang)
    config_path = archive_root / CONFIG_FILE_NAME
    had_config = config_path.is_file()
    should_persist_config = bool(normalize_lang_code(args.lang) and not had_config)
    loc = get_locale_strings(archive_root, effective_lang)

    meta: dict[str, Any] = {
        "id": task_id,
        "title": title,
        "status": args.status,
        "lang": effective_lang,
        "created_at": created_at,
        "updated_at": created_at,
        "module": collapse_single_line(args.module or ""),
        "refs": parse_multi_values(args.ref),
        "tags": parse_multi_values(args.tags),
        "summary": (args.summary or "").strip(),
        "sessions": [],
    }

    # Register an initial session when session metadata or --auto-session is provided
    should_register_session = (
        bool(args.session_id and args.session_id.strip()) or
        bool(args.session_summary and args.session_summary.strip()) or
        bool(args.auto_session) or
        (args.agent.strip() != "" and args.agent.strip() != "Unknown")
    )
    registered_session_id = ""
    if should_register_session:
        initial_summary = (
            args.session_summary or args.summary or loc["session_init_default"]
        ).strip()
        if args.status == "abandoned":
            initial_session_status = "abandoned"
        elif args.status in CLOSED_TASK_STATUSES:
            initial_session_status = "done"
        else:
            initial_session_status = "active"

        _, registered_session_id = upsert_session_record(
            meta=meta,
            current_date=created_at,
            agent=args.agent,
            session_id=args.session_id,
            status=initial_session_status,
            summary=initial_summary,
            supersede_active=False,
        )

    task_dir.mkdir(parents=True, exist_ok=False)
    if should_persist_config:
        save_archive_config(
            archive_root,
            {
                "lang": effective_lang,
                "stale_days": DEFAULT_STALE_DAYS,
            },
        )
    save_meta(task_dir, meta)
    write_utf8_lf(task_dir / TASK_DOC_NAME, build_task_markdown(meta, loc))
    write_utf8_lf(task_dir / CHANGELOG_DOC_NAME, build_initial_changelog(meta, loc))
    render_sessions_markdown(task_dir, meta, loc)

    # Respect an existing repo-level config.json language when regenerating INDEX.md
    index_lang = None if had_config else args.lang
    index_path = render_index(archive_root, today_iso=created_at, lang=index_lang)
    print(f"TASK_ID={task_id}")
    print(f"LANG={effective_lang}")
    if registered_session_id:
        print(f"SESSION_ID={registered_session_id}")

    print(f"TASK_DIR={task_dir}")
    print(f"INDEX_PATH={index_path}")
    return 0


def cmd_log_session(args: argparse.Namespace) -> int:
    """
    Idempotently records or updates a session entry in meta.json and SESSIONS.md.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    summary = args.summary.strip()
    if not summary:
        raise ValueError("--summary cannot be empty or whitespace.")

    task_dir = resolve_task_dir(archive_root, args.task)
    meta = load_meta(task_dir)
    current_date = parse_iso_date(args.date)

    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang, task_meta=meta)
    loc = get_locale_strings(archive_root, effective_lang)

    action, resolved_session_id = upsert_session_record(
        meta=meta,
        current_date=current_date,
        agent=args.agent,
        session_id=args.session_id,
        status=args.status,
        summary=summary,
        supersede_active=args.supersede_active,
    )

    meta["updated_at"] = current_date
    save_meta(task_dir, meta)
    sync_task_header(task_dir, meta, loc)
    render_sessions_markdown(task_dir, meta, loc)
    render_index(archive_root, today_iso=current_date)

    print(f"SESSION_ACTION={action}")
    print(f"SESSION_ID={resolved_session_id}")
    print(f"SESSIONS_DOC={task_dir / SESSIONS_DOC_NAME}")
    return 0


def cmd_log_change(args: argparse.Namespace) -> int:
    """
    Appends a structured iteration or review record to CHANGELOG.md and merges refs.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    title = args.title.strip()
    summary = args.summary.strip()
    if not title:
        raise ValueError("--title cannot be empty or whitespace.")

    if not summary:
        raise ValueError("--summary cannot be empty or whitespace.")

    task_dir = resolve_task_dir(archive_root, args.task)
    meta = load_meta(task_dir)
    current_date = parse_iso_date(args.date)

    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang, task_meta=meta)
    loc = get_locale_strings(archive_root, effective_lang)

    new_refs = parse_multi_values(args.ref)
    meta["refs"] = merge_unique_strings(meta["refs"], new_refs)
    meta["updated_at"] = current_date

    changelog_path = append_changelog_entry(
        task_dir=task_dir,
        meta=meta,
        loc=loc,
        current_date=current_date,
        title=title,
        summary=summary,
        reason=args.reason,
        verification=args.verification,
        new_refs=new_refs,
    )

    save_meta(task_dir, meta)
    sync_task_header(task_dir, meta, loc)
    render_index(archive_root, today_iso=current_date)
    print(f"CHANGELOG_DOC={changelog_path}")
    return 0


def cmd_collect(args: argparse.Namespace) -> int:
    """
    Copies verification reports, logs, or screenshots into evidence/ and prints relative links.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    task_dir = resolve_task_dir(archive_root, args.task)
    meta = load_meta(task_dir)
    current_date = parse_iso_date(args.date)
    effective_lang = resolve_effective_lang(archive_root, task_meta=meta)
    loc = get_locale_strings(archive_root, effective_lang)

    collected_links = collect_evidence_files(
        task_dir=task_dir,
        raw_sources=args.sources,
        kind=args.kind,
        custom_name=args.name,
        overwrite=args.overwrite,
    )

    meta["updated_at"] = current_date
    save_meta(task_dir, meta)
    sync_task_header(task_dir, meta, loc)
    render_index(archive_root, today_iso=current_date)

    for link in collected_links:
        print(f"EVIDENCE_LINK={link}")

    return 0


def cmd_set_status(args: argparse.Namespace) -> int:
    """
    Updates task status and summary, syncs TASK.md header, optionally closes sessions, and checks links.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    task_dir = resolve_task_dir(archive_root, args.task)
    meta = load_meta(task_dir)
    current_date = parse_iso_date(args.date)

    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang, task_meta=meta)
    loc = get_locale_strings(archive_root, effective_lang)

    meta["status"] = args.status
    meta["updated_at"] = current_date
    if args.summary is not None:
        meta["summary"] = args.summary.strip()

    if args.ref:
        meta["refs"] = merge_unique_strings(meta["refs"], parse_multi_values(args.ref))

    if args.close_sessions:
        if close_active_sessions(meta, args.status, current_date):
            render_sessions_markdown(task_dir, meta, loc)

    save_meta(task_dir, meta)
    sync_task_header(task_dir, meta, loc)
    index_path = render_index(archive_root, today_iso=current_date)

    print(f"TASK_ID={meta['id']}")
    print(f"STATUS={meta['status']}")
    print(f"INDEX_PATH={index_path}")

    if not args.no_check_links:
        issues = scan_task_link_issues(task_dir, loc)
        print(f"LINK_ISSUES={len(issues)}")
        for issue in issues:
            print(
                f"WARNING [{issue.kind}] {issue.doc_name}:{issue.line_no} "
                f"({issue.target}) - {issue.message}"
            )

    return 0


def cmd_checkpoint(args: argparse.Namespace) -> int:
    """
    Applies a milestone update across status, changelog, session, evidence, and index in one call with upfront validation.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    task_dir = resolve_task_dir(archive_root, args.task)
    meta = load_meta(task_dir)
    current_date = parse_iso_date(args.date)

    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang, task_meta=meta)
    loc = get_locale_strings(archive_root, effective_lang)

    # Validate paired and non-blank changelog/session arguments upfront so bad inputs abort cleanly
    if args.change_title is not None and not args.change_title.strip():
        raise ValueError("--change-title cannot be empty or whitespace.")

    if args.change_summary is not None and not args.change_summary.strip():
        raise ValueError("--change-summary cannot be empty or whitespace.")

    if args.session_summary is not None and not args.session_summary.strip():
        raise ValueError("--session-summary cannot be empty or whitespace.")

    change_title = (args.change_title or "").strip()
    change_summary = (args.change_summary or "").strip()
    session_summary = (args.session_summary or "").strip()

    if change_title and not change_summary:
        raise ValueError("--change-summary is required when --change-title is provided.")

    if change_summary and not change_title:
        raise ValueError("--change-title is required when --change-summary is provided.")

    if (args.reason.strip() or args.verification.strip()) and not change_title:
        raise ValueError("--change-title and --change-summary are required when using --reason or --verification.")

    has_session_options = (
        bool(args.session_id and args.session_id.strip()) or
        bool(args.supersede_active) or
        args.session_status is not None or
        (args.agent.strip() != "" and args.agent.strip() != "Unknown")
    )
    if has_session_options and not session_summary:
        raise ValueError(
            "--session-summary is required when using --session-id, --agent, --session-status, or --supersede-active."
        )

    if args.session_status == "active" and args.close_sessions:
        raise ValueError("--session-status active cannot be combined with --close-sessions.")

    # Step 1: Collect evidence files first so any source/conflict error aborts cleanly
    collected_links: list[str] = []
    if args.sources:
        collected_links = collect_evidence_files(
            task_dir=task_dir,
            raw_sources=args.sources,
            kind=args.kind,
            overwrite=args.overwrite,
        )

    # Step 2: Update status, summary, and references
    new_refs = parse_multi_values(args.ref)
    if new_refs:
        meta["refs"] = merge_unique_strings(meta["refs"], new_refs)

    if args.status:
        meta["status"] = args.status

    if args.summary is not None:
        meta["summary"] = args.summary.strip()

    meta["updated_at"] = current_date

    # Step 3: Append optional changelog record
    changelog_updated = False
    if change_title and change_summary:
        append_changelog_entry(
            task_dir=task_dir,
            meta=meta,
            loc=loc,
            current_date=current_date,
            title=change_title,
            summary=change_summary,
            reason=args.reason,
            verification=args.verification,
            new_refs=new_refs,
        )
        changelog_updated = True

    # Step 4: Upsert optional session summary and/or close active sessions
    session_action = ""
    resolved_session_id = ""
    sessions_dirty = False
    if session_summary:
        session_action, resolved_session_id = upsert_session_record(
            meta=meta,
            current_date=current_date,
            agent=args.agent,
            session_id=args.session_id,
            status=args.session_status or "active",
            summary=session_summary,
            supersede_active=args.supersede_active,
        )
        sessions_dirty = True

    if args.close_sessions:
        if close_active_sessions(meta, str(meta.get("status", "done")), current_date):
            sessions_dirty = True

    if sessions_dirty:
        render_sessions_markdown(task_dir, meta, loc)

    # Step 5: Persist metadata, sync TASK.md header, and refresh root index
    save_meta(task_dir, meta)
    header_synced = sync_task_header(task_dir, meta, loc)
    index_path = render_index(archive_root, today_iso=current_date)

    print(f"TASK_ID={meta['id']}")
    print(f"STATUS={meta['status']}")
    print(f"HEADER_SYNCED={header_synced}")
    if changelog_updated:
        print(f"CHANGELOG_DOC={task_dir / CHANGELOG_DOC_NAME}")

    if resolved_session_id:
        print(f"SESSION_ACTION={session_action}")
        print(f"SESSION_ID={resolved_session_id}")

    for link in collected_links:
        print(f"EVIDENCE_LINK={link}")

    print(f"INDEX_PATH={index_path}")

    if not args.no_check_links:
        issues = scan_task_link_issues(task_dir, loc)
        print(f"LINK_ISSUES={len(issues)}")
        for issue in issues:
            print(
                f"WARNING [{issue.kind}] {issue.doc_name}:{issue.line_no} "
                f"({issue.target}) - {issue.message}"
            )

    return 0


def cmd_index(args: argparse.Namespace) -> int:
    """
    Rescans task directories and regenerates the root INDEX.md.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    archive_root = resolve_archive_root(args.root)
    if args.stale_days is not None and args.stale_days < 0:
        raise ValueError(f"--stale-days must be a non-negative integer, got {args.stale_days}.")

    # Validate --today and explicit --lang upfront before persisting config.json
    validated_today = parse_iso_date(args.today)
    normalized_lang = ""
    if args.lang is not None and args.lang.strip():
        normalized_lang = normalize_lang_code(args.lang)
        if not normalized_lang:
            raise ValueError(
                f"Invalid --lang value: {args.lang!r}. Use letters, digits, and hyphens (for example en, zh, zh-TW, ja)."
            )

    if args.save_config:
        config = load_archive_config(archive_root)
        if normalized_lang:
            config["lang"] = normalized_lang

        if args.stale_days is not None:
            config["stale_days"] = args.stale_days

        if "lang" not in config:
            config["lang"] = resolve_effective_lang(archive_root)

        save_archive_config(archive_root, config)

    index_path = render_index(
        archive_root,
        stale_days=args.stale_days,
        today_iso=validated_today,
        lang=normalized_lang or None,
    )
    print(f"INDEX_PATH={index_path}")
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    """
    Searches archived tasks by keywords, module, status, or reference ID.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    if args.max_hits < 0:
        raise ValueError(f"--max-hits must be a non-negative integer, got {args.max_hits}.")

    archive_root = resolve_archive_root(args.root)
    tasks_root = archive_root / TASKS_DIR_NAME
    if not tasks_root.is_dir():
        print("MATCHES=0")
        return 0

    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang)
    loc = get_locale_strings(archive_root, effective_lang)

    terms = [token.strip().lower() for token in args.query if token.strip()]
    module_filter = (args.module or "").strip().lower()
    status_filter = (args.status or "").strip()
    ref_filter = (args.ref or "").strip().lower()

    results: list[TaskSearchResult] = []
    for child in sorted(tasks_root.iterdir(), key=lambda p: p.name):
        if not child.is_dir():
            continue

        meta_path = child / META_FILE_NAME
        if not meta_path.is_file():
            continue

        try:
            meta = load_meta(child)
        except Exception:
            continue

        if status_filter and str(meta.get("status", "")) != status_filter:
            continue

        if module_filter:
            meta_module = str(meta.get("module") or "").lower()
            if module_filter not in meta_module:
                continue

        if ref_filter:
            all_refs = [item.lower() for item in normalize_refs(meta.get("refs"))]
            if not any(ref_filter in item for item in all_refs):
                continue

        matched = collect_task_search_result(
            task_dir=child,
            meta=meta,
            terms=terms,
            include_legacy=not args.no_legacy,
            max_hits=args.max_hits,
            loc=loc,
        )
        if matched is not None:
            results.append(matched)

    def result_sort_key(item: TaskSearchResult) -> tuple[int, str, str]:
        """
        Orders search results by match priority, updated_at, and task ID descending.

        :param item: Aggregated task search result
        :returns: Sorting tuple
        """

        return (
            item.priority,
            str(item.meta.get("updated_at", "")),
            str(item.meta.get("id", "")),
        )

    results.sort(key=result_sort_key, reverse=True)
    print(f"MATCHES={len(results)}")
    for item in results:
        meta = item.meta
        task_id = str(meta.get("id", item.task_dir.name))
        title = str(meta.get("title", task_id))
        status_key = str(meta.get("status", "in_progress"))
        status_label = loc["task_status"].get(status_key, status_key)
        module_text = str(meta.get("module") or "-")
        updated_at = str(meta.get("updated_at", "-"))
        rel_task_doc = f"{TASKS_DIR_NAME}/{item.task_dir.name}/{TASK_DOC_NAME}"
        print(
            f"- [{status_label}] {task_id} | {title} | "
            f"{loc['search_label_module']}:{module_text} | "
            f"{loc['search_label_updated']}:{updated_at} | {rel_task_doc}"
        )
        for hit in item.hits:
            location = f"{hit.source}:{hit.line_no}" if hit.line_no > 0 else hit.source
            print(f"    * {location} -> {hit.snippet}")

    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    """
    Audits the entire archive root for malformed metadata, link risks, stale tasks, and lingering sessions.

    :param args: Parsed CLI arguments
    :returns: Process exit code (1 when --strict is set and findings exist, otherwise 0)
    """

    archive_root = resolve_archive_root(args.root)
    tasks_root = archive_root / TASKS_DIR_NAME
    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang)
    loc = get_locale_strings(archive_root, effective_lang)
    today_date = date.fromisoformat(parse_iso_date(args.today))

    findings: list[DoctorFinding] = []
    scanned_tasks = 0

    # Audit archive-level config.json before resolving stale_days from it
    config_path = archive_root / CONFIG_FILE_NAME
    if config_path.is_file():
        try:
            with config_path.open("r", encoding="utf-8-sig") as handle:
                raw_cfg = json.load(handle)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            findings.append(
                DoctorFinding(
                    category="invalid_config",
                    task_id=CONFIG_FILE_NAME,
                    detail=loc["doctor_invalid_config"].format(error=exc),
                )
            )
            raw_cfg = None

        if raw_cfg is not None and not isinstance(raw_cfg, dict):
            findings.append(
                DoctorFinding(
                    category="invalid_config",
                    task_id=CONFIG_FILE_NAME,
                    detail=loc["doctor_invalid_config"].format(error="root value must be a JSON object"),
                )
            )
        elif isinstance(raw_cfg, dict) and "stale_days" in raw_cfg:
            cfg_stale = raw_cfg["stale_days"]
            is_valid_stale = isinstance(cfg_stale, int) and not isinstance(cfg_stale, bool) and cfg_stale >= 0
            if not is_valid_stale:
                findings.append(
                    DoctorFinding(
                        category="invalid_config",
                        task_id=CONFIG_FILE_NAME,
                        detail=loc["doctor_invalid_config"].format(
                            error=f"stale_days must be a non-negative integer, got {cfg_stale!r}"
                        ),
                    )
                )

    if args.stale_days is not None:
        effective_stale_days = resolve_effective_stale_days(archive_root, args.stale_days)
    else:
        try:
            effective_stale_days = resolve_effective_stale_days(archive_root, None)
        except ValueError:
            effective_stale_days = DEFAULT_STALE_DAYS

    if tasks_root.is_dir():
        for child in sorted(tasks_root.iterdir(), key=lambda p: p.name):
            if not child.is_dir():
                continue

            meta_path = child / META_FILE_NAME
            if not meta_path.is_file():
                findings.append(
                    DoctorFinding(
                        category="malformed_meta",
                        task_id=child.name,
                        detail=loc["err_missing_meta"].format(meta_file=META_FILE_NAME),
                    )
                )
                continue

            try:
                with meta_path.open("r", encoding="utf-8-sig") as handle:
                    raw_meta = json.load(handle)
                meta = load_meta(child)
            except Exception as exc:
                findings.append(
                    DoctorFinding(
                        category="malformed_meta",
                        task_id=child.name,
                        detail=loc["err_invalid_meta"].format(meta_file=META_FILE_NAME, error=exc),
                    )
                )
                continue

            scanned_tasks += 1
            task_id = str(meta.get("id", child.name))
            status_key = str(meta.get("status", "in_progress"))
            created_raw = str(meta.get("created_at", ""))
            updated_raw = str(meta.get("updated_at", ""))

            # 0. Check folder-name consistency, field types, ISO dates, and session schema
            if task_id != child.name:
                findings.append(
                    DoctorFinding(
                        category="malformed_meta",
                        task_id=child.name,
                        detail=loc["doctor_id_mismatch"].format(
                            meta_id=task_id,
                            folder_name=child.name,
                        ),
                    )
                )

            if isinstance(raw_meta, dict):
                raw_tags = raw_meta.get("tags")
                if raw_tags is not None and not isinstance(raw_tags, list):
                    findings.append(
                        DoctorFinding(
                            category="malformed_meta",
                            task_id=child.name,
                            detail=loc["doctor_invalid_field"].format(field="tags"),
                        )
                    )

                raw_refs = raw_meta.get("refs")
                if raw_refs is not None and not isinstance(raw_refs, (list, dict)):
                    findings.append(
                        DoctorFinding(
                            category="malformed_meta",
                            task_id=child.name,
                            detail=loc["doctor_invalid_field"].format(field="refs"),
                        )
                    )

            parsed_dates: dict[str, date] = {}
            for date_field, date_value in (("created_at", created_raw), ("updated_at", updated_raw)):
                try:
                    parsed_dates[date_field] = date.fromisoformat(date_value)
                except ValueError:
                    findings.append(
                        DoctorFinding(
                            category="malformed_meta",
                            task_id=child.name,
                            detail=loc["doctor_invalid_date"].format(
                                field=date_field,
                                value=date_value,
                            ),
                        )
                    )

            if "created_at" in parsed_dates and "updated_at" in parsed_dates:
                if parsed_dates["created_at"] > parsed_dates["updated_at"]:
                    findings.append(
                        DoctorFinding(
                            category="malformed_meta",
                            task_id=child.name,
                            detail=loc["doctor_date_order"].format(
                                created_at=created_raw,
                                updated_at=updated_raw,
                            ),
                        )
                    )

            for idx, entry in enumerate(meta.get("sessions", []), start=1):
                entry_id = entry.get("session_id")
                entry_status = entry.get("status")
                has_valid_id = isinstance(entry_id, str) and bool(entry_id.strip())
                has_valid_status = isinstance(entry_status, str) and entry_status in SESSION_STATUSES
                if not has_valid_id or not has_valid_status:
                    findings.append(
                        DoctorFinding(
                            category="malformed_meta",
                            task_id=child.name,
                            detail=loc["doctor_invalid_session"].format(
                                index=idx,
                                status=str(entry_status),
                            ),
                        )
                    )

            # 1. Check stale active tasks
            if status_key in STALE_CHECK_STATUSES:
                try:
                    idle_days = (today_date - date.fromisoformat(updated_raw)).days
                    if idle_days >= effective_stale_days:
                        findings.append(
                            DoctorFinding(
                                category="stale_task",
                                task_id=task_id,
                                detail=loc["doctor_stale_task"].format(
                                    status=status_key,
                                    days=idle_days,
                                    updated_at=updated_raw,
                                ),
                            )
                        )
                except ValueError:
                    pass

            # 2. Check closed tasks with lingering active sessions
            if status_key in CLOSED_TASK_STATUSES:
                active_count = sum(
                    1 for entry in meta.get("sessions", [])
                    if isinstance(entry, dict) and entry.get("status") == "active"
                )
                if active_count > 0:
                    findings.append(
                        DoctorFinding(
                            category="lingering_session",
                            task_id=task_id,
                            detail=loc["doctor_lingering_session"].format(
                                status=status_key,
                                count=active_count,
                            ),
                        )
                    )

            # 3. Scan documents for temp paths, absolute paths, and broken relative links
            for issue in scan_task_link_issues(child, loc):
                findings.append(
                    DoctorFinding(
                        category="link_issue",
                        task_id=task_id,
                        detail=(
                            f"[{issue.kind}] {issue.doc_name}:{issue.line_no} "
                            f"({issue.target}) - {issue.message}"
                        ),
                    )
                )

    print(f"SCANNED_TASKS={scanned_tasks}")
    print(f"FINDINGS={len(findings)}")
    for item in findings:
        print(f"- [{item.category}] {item.task_id}: {item.detail}")

    if args.strict and findings:
        return 1

    return 0


def build_rules_block(archive_root_label: str, loc: dict[str, Any]) -> str:
    """
    Renders the anchored 2-line cold-start recall rules block for project instructions.

    :param archive_root_label: Display archive directory name (for example .agent-archive)
    :param loc: Resolved localization string catalog
    :returns: Anchored Markdown rules block
    """

    clean_root = archive_root_label.rstrip("/\\") or DEFAULT_ARCHIVE_ROOT
    lines = [
        RULES_BLOCK_START,
        loc["rules_line_1"].format(root=clean_root),
        loc["rules_line_2"].format(root=clean_root),
        RULES_BLOCK_END,
    ]
    return "\n".join(lines)


def ensure_gitignore_entry(gitignore_path: Path, entry: str, dry_run: bool) -> str:
    """
    Idempotently appends an archive ignore pattern to .gitignore.

    :param gitignore_path: Path to the target .gitignore file
    :param entry: Ignore pattern to ensure (for example .agent-archive/)
    :param dry_run: When True, report planned action without writing disk
    :returns: Action status (unchanged / added / would_add)
    """

    normalized_entry = entry.strip().rstrip("/") + "/"
    bare_entry = normalized_entry.rstrip("/")
    existing_bom = detect_file_bom(gitignore_path)
    existing_newline = detect_file_newline(gitignore_path)
    existing_text = ""
    if gitignore_path.is_file():
        existing_text = gitignore_path.read_text(encoding="utf-8-sig")
        for line in existing_text.splitlines():
            stripped = line.strip()
            if stripped in (normalized_entry, bare_entry, "/" + normalized_entry, "/" + bare_entry):
                return "unchanged"

    if dry_run:
        return "would_add"

    prefix = existing_text.rstrip() + "\n\n" if existing_text.strip() else ""
    gitignore_path.parent.mkdir(parents=True, exist_ok=True)
    write_utf8_with_newline(
        gitignore_path,
        prefix + normalized_entry + "\n",
        existing_newline,
        bom=existing_bom,
    )
    return "added"


def infer_rules_project_base(target_path: Path) -> Path:
    """
    Infers the project root directory owning a target rules file.

    Treats <repo>/.cursor/rules/*.mdc as owned by <repo> instead of .cursor/rules/.

    :param target_path: Resolved path to AGENTS.md, CLAUDE.md, or .mdc rules file
    :returns: Resolved project base directory
    """

    parent = target_path.parent
    if parent.name == "rules" and parent.parent.name == ".cursor":
        return parent.parent.parent

    return parent


def normalize_archive_root_label(raw_root: str, base_dir: Path | None = None) -> str:
    """
    Normalizes the archive root path for display in project rules and .gitignore.

    Preserves nested relative paths (such as docs/.agent-archive) relative to the
    target project base directory instead of stripping parent directories.

    :param raw_root: Raw --root string supplied via CLI
    :param base_dir: Optional project root directory owning the target rules file
    :returns: Clean POSIX-style display path
    """

    cleaned = raw_root.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]

    cleaned = cleaned.rstrip("/")
    if not cleaned:
        return DEFAULT_ARCHIVE_ROOT

    resolved_base = (base_dir or Path.cwd()).resolve()
    path_obj = Path(raw_root).expanduser()
    resolved_root = path_obj.resolve()

    # Prefer the path relative to the target project root whenever the archive lives inside it
    try:
        rel = resolved_root.relative_to(resolved_base).as_posix()
        if rel and rel != ".":
            return rel
    except ValueError:
        pass

    if path_obj.is_absolute():
        return path_obj.name or DEFAULT_ARCHIVE_ROOT

    return cleaned


def is_empty_generated_mdc(text: str) -> bool:
    """
    Returns True only when a .mdc file contains exclusively the auto-generated frontmatter shell.

    Preserves files starting with horizontal rules (----) or user-customized frontmatter fields.

    :param text: Remaining file content after removing the managed rules block
    :returns: True if only the tool-generated empty YAML frontmatter remains
    """

    stripped = text.strip()
    lines = stripped.splitlines()
    if len(lines) < 2 or lines[0].strip() != "---":
        return False

    # Find closing frontmatter delimiter and verify only tool-generated header lines remain
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            remainder = "\n".join(lines[idx + 1 :]).strip()
            if remainder != "":
                return False

            fm_lines = [entry.strip() for entry in lines[1:idx] if entry.strip()]
            if not fm_lines:
                return False

            for fm_line in fm_lines:
                is_generated_desc = fm_line.startswith("description: Task archiving reminders for ")
                is_generated_apply = fm_line == "alwaysApply: true"
                if not (is_generated_desc or is_generated_apply):
                    return False

            return True

    return False


def cmd_setup_rules(args: argparse.Namespace) -> int:
    """
    Idempotently installs, updates, or removes the 2-line cold-start rules block in a project rules file.

    :param args: Parsed CLI arguments
    :returns: Process exit code (0 on success)
    """

    if args.remove and args.gitignore:
        raise ValueError("--gitignore cannot be combined with --remove.")

    target_path = Path(args.target).expanduser().resolve()
    project_base = infer_rules_project_base(target_path)
    if args.root is None:
        archive_root = (project_base / DEFAULT_ARCHIVE_ROOT).resolve()
        root_label = DEFAULT_ARCHIVE_ROOT
    else:
        archive_root = resolve_archive_root(args.root)
        root_label = normalize_archive_root_label(args.root, base_dir=project_base)

    effective_lang = resolve_effective_lang(archive_root, cli_lang=args.lang)
    loc = get_locale_strings(archive_root, effective_lang)
    block = build_rules_block(root_label, loc)

    existing_newline = detect_file_newline(target_path)
    existing_bom = detect_file_bom(target_path)
    existing_text = target_path.read_text(encoding="utf-8-sig") if target_path.is_file() else ""
    start_idx = existing_text.find(RULES_BLOCK_START)
    end_idx = existing_text.find(RULES_BLOCK_END, start_idx + len(RULES_BLOCK_START)) if start_idx != -1 else -1
    has_block = start_idx != -1 and end_idx != -1

    if args.remove:
        if not has_block:
            print("RULES_ACTION=absent")
            print(f"TARGET={target_path}")
            return 0

        # Strip every managed rules block so manually duplicated blocks are also cleaned up
        new_text = existing_text
        while True:
            rem_start = new_text.find(RULES_BLOCK_START)
            if rem_start == -1:
                break

            rem_end = new_text.find(RULES_BLOCK_END, rem_start + len(RULES_BLOCK_START))
            if rem_end == -1:
                break

            before = new_text[:rem_start].rstrip()
            after = new_text[rem_end + len(RULES_BLOCK_END) :].lstrip()
            if before and after:
                new_text = before + "\n\n" + after
            elif before:
                new_text = before + "\n"
            elif after:
                new_text = after
            else:
                new_text = ""

        # Delete the file altogether when removing the managed block leaves it empty or an empty .mdc shell
        should_delete_file = (
            new_text.strip() == "" or
            (target_path.suffix.lower() == ".mdc" and is_empty_generated_mdc(new_text))
        )
        if should_delete_file:
            if args.dry_run:
                print("RULES_ACTION=would_remove_file")
            else:
                target_path.unlink()
                print("RULES_ACTION=removed_file")
        else:
            if args.dry_run:
                print("RULES_ACTION=would_remove")
            else:
                write_utf8_with_newline(target_path, new_text, existing_newline, bom=existing_bom)
                print("RULES_ACTION=removed")

        print(f"TARGET={target_path}")
        return 0

    if has_block:
        new_text = (
            existing_text[:start_idx]
            + block
            + existing_text[end_idx + len(RULES_BLOCK_END) :]
        )
        action = "unchanged" if new_text == existing_text else ("would_update" if args.dry_run else "updated")
    elif existing_text.strip():
        new_text = existing_text.rstrip() + "\n\n" + block + "\n"
        action = "would_append" if args.dry_run else "appended"
    else:
        # Add Cursor alwaysApply frontmatter automatically for new .mdc rule files
        if target_path.suffix.lower() == ".mdc":
            frontmatter = (
                "---\n"
                f"description: Task archiving reminders for {root_label}/\n"
                "alwaysApply: true\n"
                "---\n\n"
            )
            new_text = frontmatter + block + "\n"
        else:
            new_text = block + "\n"

        action = "would_create" if args.dry_run else "created"

    if not args.dry_run and action != "unchanged":
        target_path.parent.mkdir(parents=True, exist_ok=True)
        write_utf8_with_newline(target_path, new_text, existing_newline, bom=existing_bom)

    print(f"RULES_ACTION={action}")
    print(f"TARGET={target_path}")

    if args.gitignore:
        if args.gitignore_path:
            gitignore_path = Path(args.gitignore_path).expanduser().resolve()
        else:
            gitignore_path = project_base / ".gitignore"

        gi_action = ensure_gitignore_entry(gitignore_path, root_label, args.dry_run)
        print(f"GITIGNORE_ACTION={gi_action}")
        print(f"GITIGNORE_PATH={gitignore_path}")

    if args.dry_run:
        print("--- PREVIEW ---")
        print(block)

    return 0


# endregion


# region CLI Entrypoint


def build_parser() -> argparse.ArgumentParser:
    """
    Constructs the command-line argument parser and registers all subcommands.

    :returns: Configured ArgumentParser instance
    """

    parser = argparse.ArgumentParser(
        description=(
            "Checkpoint-first task archive CLI managing specs, iteration logs, "
            "session indexes, verification evidence, diagnostics, search, and root INDEX.md."
        )
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # init subcommand
    init_parser = subparsers.add_parser("init", help="Create a new task folder and document skeletons")
    init_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    init_parser.add_argument("--slug", required=True, help="Short topic slug for folder naming")
    init_parser.add_argument("--title", required=True, help="Task title in the target language")
    builtin_langs_text = ", ".join(BUILTIN_LANGS)
    init_parser.add_argument(
        "--lang",
        default=None,
        help=f"Language code for generated docs (built-in: {builtin_langs_text}; custom codes via config.json)",
    )
    init_parser.add_argument(
        "--status",
        default="draft",
        choices=TASK_STATUSES,
        help="Initial task lifecycle status",
    )
    init_parser.add_argument("--module", default="", help="Subsystem or module name")
    init_parser.add_argument("--summary", default="", help="One-sentence goal and current outcome")
    init_parser.add_argument(
        "--ref",
        action="append",
        help="External reference ID (for example PR#42, JIRA-123, CL:12345), repeatable or comma-separated",
    )
    init_parser.add_argument("--tags", action="append", help="Tags, repeatable or comma-separated")
    init_parser.add_argument("--agent", default="Unknown", help="Agent platform name")
    init_parser.add_argument("--session-id", default="", help="Initial session ID (auto-generated if omitted with --agent/--auto-session)")
    init_parser.add_argument("--session-summary", default="", help="Initial session summary")
    init_parser.add_argument(
        "--auto-session",
        action="store_true",
        help="Generate and register a fallback session ID automatically",
    )
    init_parser.add_argument("--date", default=None, help="Override date YYYY-MM-DD (default: today)")
    init_parser.set_defaults(handler=cmd_init)

    # log-session subcommand
    session_parser = subparsers.add_parser("log-session", help="Register or update a session entry (safe to re-run)")
    session_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    session_parser.add_argument("--task", required=True, help="Task folder name (for example 20261204_slug)")
    session_parser.add_argument(
        "--session-id",
        default="",
        help="Unique session identifier (auto-generated and printed when omitted)",
    )
    session_parser.add_argument("--agent", default="Unknown", help="Agent platform name")
    session_parser.add_argument("--lang", default=None, help="Optional language override")
    session_parser.add_argument(
        "--status",
        default="active",
        choices=SESSION_STATUSES,
        help="Session lifecycle status",
    )
    session_parser.add_argument("--summary", required=True, help="Goal or latest milestone summary for this session")
    session_parser.add_argument(
        "--supersede-active",
        action="store_true",
        help="Mark other currently active sessions as superseded during takeover",
    )
    session_parser.add_argument("--date", default=None, help="Override date YYYY-MM-DD (default: today)")
    session_parser.set_defaults(handler=cmd_log_session)

    # log-change subcommand
    change_parser = subparsers.add_parser("log-change", help="Append an iteration or review entry to CHANGELOG.md")
    change_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    change_parser.add_argument("--task", required=True, help="Task folder name")
    change_parser.add_argument("--title", required=True, help="Title of this iteration or review round")
    change_parser.add_argument("--summary", required=True, help="Summary of changes")
    change_parser.add_argument("--reason", default="", help="Reason and decision rationale")
    change_parser.add_argument("--verification", default="", help="Verification status for this round")
    change_parser.add_argument("--ref", action="append", help="Additional reference IDs, repeatable or comma-separated")
    change_parser.add_argument("--lang", default=None, help="Optional language override")
    change_parser.add_argument("--date", default=None, help="Override date YYYY-MM-DD (default: today)")
    change_parser.set_defaults(handler=cmd_log_change)

    # collect subcommand
    collect_parser = subparsers.add_parser("collect", help="Copy verification reports or screenshots into evidence/")
    collect_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    collect_parser.add_argument("--task", required=True, help="Task folder name")
    collect_parser.add_argument(
        "--from",
        dest="sources",
        action="append",
        required=True,
        help="Source file path, repeatable for multiple files",
    )
    collect_parser.add_argument(
        "--kind",
        default="auto",
        choices=("auto", "report", "screenshot"),
        help="Evidence bucket routing (default: auto by extension)",
    )
    collect_parser.add_argument("--name", default=None, help="Custom destination filename (single source only)")
    collect_parser.add_argument("--overwrite", action="store_true", help="Overwrite existing file with different content")
    collect_parser.add_argument("--date", default=None, help="Override date YYYY-MM-DD (default: today)")
    collect_parser.set_defaults(handler=cmd_collect)

    # set-status subcommand
    status_parser = subparsers.add_parser("set-status", help="Update task status and run link health checks")
    status_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    status_parser.add_argument("--task", required=True, help="Task folder name")
    status_parser.add_argument(
        "--status",
        required=True,
        choices=TASK_STATUSES,
        help="Target task status",
    )
    status_parser.add_argument("--summary", default=None, help="Update one-sentence task summary")
    status_parser.add_argument("--ref", action="append", help="Additional reference IDs, repeatable or comma-separated")
    status_parser.add_argument("--lang", default=None, help="Optional language override")
    status_parser.add_argument(
        "--close-sessions",
        action="store_true",
        help="Transition active sessions to done or abandoned to match task status",
    )
    status_parser.add_argument(
        "--no-check-links",
        action="store_true",
        help="Skip link and temp-path health checks",
    )
    status_parser.add_argument("--date", default=None, help="Override date YYYY-MM-DD (default: today)")
    status_parser.set_defaults(handler=cmd_set_status)

    # checkpoint compound subcommand
    cp_parser = subparsers.add_parser(
        "checkpoint",
        help="Update status, changelog, session, evidence, header, and index in one call",
    )
    cp_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    cp_parser.add_argument("--task", required=True, help="Task folder name")
    cp_parser.add_argument("--status", default=None, choices=TASK_STATUSES, help="Optional new task status")
    cp_parser.add_argument("--summary", default=None, help="Optional updated one-sentence task summary")
    cp_parser.add_argument("--ref", action="append", help="Additional reference IDs, repeatable or comma-separated")
    cp_parser.add_argument("--change-title", default=None, help="Optional changelog entry heading")
    cp_parser.add_argument("--change-summary", default=None, help="Changelog change summary (paired with --change-title)")
    cp_parser.add_argument("--reason", default="", help="Optional decision rationale for changelog entry")
    cp_parser.add_argument("--verification", default="", help="Optional verification note for changelog entry")
    cp_parser.add_argument("--agent", default="Unknown", help="Agent platform name for session update")
    cp_parser.add_argument("--session-id", default="", help="Session ID to update (auto-generated if omitted with --session-summary)")
    cp_parser.add_argument(
        "--session-status",
        default=None,
        choices=SESSION_STATUSES,
        help="Session status when --session-summary is supplied (default: active)",
    )
    cp_parser.add_argument("--session-summary", default=None, help="Optional session summary to register or refresh")
    cp_parser.add_argument(
        "--supersede-active",
        action="store_true",
        help="Mark other currently active sessions as superseded",
    )
    cp_parser.add_argument(
        "--close-sessions",
        action="store_true",
        help="Transition active sessions to done or abandoned to match task status",
    )
    cp_parser.add_argument(
        "--from",
        dest="sources",
        action="append",
        help="Optional evidence source file path, repeatable",
    )
    cp_parser.add_argument(
        "--kind",
        default="auto",
        choices=("auto", "report", "screenshot"),
        help="Evidence bucket routing for --from files",
    )
    cp_parser.add_argument("--overwrite", action="store_true", help="Overwrite differing evidence files")
    cp_parser.add_argument("--no-check-links", action="store_true", help="Skip link and temp-path health checks")
    cp_parser.add_argument("--lang", default=None, help="Optional language override")
    cp_parser.add_argument("--date", default=None, help="Override date YYYY-MM-DD (default: today)")
    cp_parser.set_defaults(handler=cmd_checkpoint)

    # index subcommand
    index_parser = subparsers.add_parser("index", help="Rescan tasks and regenerate INDEX.md")
    index_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    index_parser.add_argument("--lang", default=None, help="Language code for INDEX.md")
    index_parser.add_argument(
        "--save-config",
        action="store_true",
        help="Persist --lang and --stale-days into <root>/config.json",
    )
    index_parser.add_argument(
        "--stale-days",
        type=int,
        default=None,
        help="Idle-day threshold for marking active tasks as stale",
    )
    index_parser.add_argument("--today", default=None, help="Override reference date YYYY-MM-DD")
    index_parser.set_defaults(handler=cmd_index)

    # search subcommand
    search_parser = subparsers.add_parser("search", help="Search archived tasks by keyword, module, status, or ref")
    search_parser.add_argument("query", nargs="*", help="Case-insensitive keywords (all must match)")
    search_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    search_parser.add_argument("--module", default="", help="Filter by module substring")
    search_parser.add_argument(
        "--status",
        default="",
        choices=("",) + TASK_STATUSES,
        help="Filter by task status",
    )
    search_parser.add_argument("--ref", default="", help="Filter by reference ID substring")
    search_parser.add_argument("--lang", default=None, help="Optional language override for output labels")
    search_parser.add_argument(
        "--max-hits",
        type=int,
        default=3,
        help="Maximum matching snippets displayed per task",
    )
    search_parser.add_argument(
        "--no-legacy",
        action="store_true",
        help="Skip legacy/ subdirectories and search only metadata and core docs",
    )
    search_parser.set_defaults(handler=cmd_search)

    # doctor subcommand
    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Audit the entire archive for malformed metadata, link risks, stale tasks, and lingering sessions",
    )
    doctor_parser.add_argument("--root", default=DEFAULT_ARCHIVE_ROOT, help="Archive root directory")
    doctor_parser.add_argument("--stale-days", type=int, default=None, help="Override stale-day threshold")
    doctor_parser.add_argument("--today", default=None, help="Override reference date YYYY-MM-DD")
    doctor_parser.add_argument("--lang", default=None, help="Optional language override")
    doctor_parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any diagnostic finding is reported",
    )
    doctor_parser.set_defaults(handler=cmd_doctor)

    # setup-rules subcommand
    rules_parser = subparsers.add_parser(
        "setup-rules",
        help="Install, update, or remove the 2-line startup recall rule in AGENTS.md / CLAUDE.md / .mdc",
    )
    rules_parser.add_argument(
        "--target",
        default="AGENTS.md",
        help="Target rules file path (for example AGENTS.md, CLAUDE.md, or .cursor/rules/task-archive.mdc)",
    )
    rules_parser.add_argument(
        "--root",
        default=None,
        help="Archive root directory (defaults to .agent-archive beside the target project root)",
    )
    rules_parser.add_argument(
        "--lang",
        default=None,
        help=f"Language code for the rules snippet ({builtin_langs_text}, or custom config.json code)",
    )
    rules_parser.add_argument(
        "--gitignore",
        action="store_true",
        help="Also ensure the archive root directory is listed in .gitignore",
    )
    rules_parser.add_argument(
        "--gitignore-path",
        default=None,
        help="Path to .gitignore when --gitignore is enabled (defaults to .gitignore beside the target project root)",
    )
    rules_parser.add_argument(
        "--remove",
        action="store_true",
        help="Remove the managed task-archive rules block from --target",
    )
    rules_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned changes without modifying files",
    )
    rules_parser.set_defaults(handler=cmd_setup_rules)

    return parser


def main(argv: list[str] | None = None) -> int:
    """
    CLI entrypoint handling argument parsing, dispatch, and structured error reporting.

    :param argv: Optional argument list (defaults to sys.argv)
    :returns: Process exit code
    """

    # Ensure non-ASCII titles and search snippets never crash under Windows legacy codepages
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (FileNotFoundError, ValueError, OSError) as exc:
        log_error("main", "Command execution failed.", Error=str(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main())
