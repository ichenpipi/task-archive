# Changelog

All notable changes to `task-archive` are documented in this file.

## [1.1.0] - 2026-12-09

### Added

- **Direct skill/CLI paths & malformed-dir alerts in `SessionStart` hook**: appends plugin `SKILL.md` and `task_archive.py` paths once per startup context and surfaces broken task directories across all 10 built-in languages.
- **Expanded CLI flags & ergonomics**: added `init --session-status`, `collect --lang`, `checkpoint --name` / `--module` / `--tags`, automatic closed-task session status derivation, and `--stale-days 0` (and `config.json` `stale_days: 0`) to disable stale warnings across `index`, `doctor`, and hooks.
- **Comprehensive `doctor` auditing**: validates `config.json` (`lang`, `stale_days`, `overrides` keys/templates/headers/status maps), `meta.json` optional field types and session date order, symlinked/unsafe task directories, missing `TASK.md`, and missing paired header anchors (`malformed_doc`).
- **Repository line-ending policy & expanded test suite**: added `.gitattributes` enforcing LF for text files and marking image assets binary, and expanded cross-platform automated tests from 27 to 36 cases.

### Changed

- **Aligned 4-layer auto-trigger coverage**: synchronized `SKILL.md`, `rules/AGENTS.md`, `setup-rules` templates, and `SessionStart` hook guidance across all 10 languages for `/plan`, client artifacts, and small edits snowballing into multi-round work, and refined plugin manifest descriptions.
- **Cursor hook & documentation polish**: added `CLAUDE_PLUGIN_ROOT` fallback and `timeout: 10` to `hooks/cursor-hooks.json`, and synced `README.md`, `docs/README.*.md`, and `SKILL.md` with clearer phrasing and current CLI options.
- **Search & Markdown handling**: upgraded `search` to Unicode `.casefold()`, uppercase `legacy/*.MD` support, and symlink-safe directory walks; enabled fence-aware anchor matching (`skip_fences=True`) across `TASK.md`, `SESSIONS.md`, `doctor`, and `setup-rules`.

### Fixed

- **Security & fail-closed hooks**: removed untrusted workspace fallback when plugin-root env vars are unset; enforced bounded `stdin` reads (`1 MiB`), strict relative `--root-name` validation (rejecting traversal, drive colons, and leading `/` or `\`), and strict locale override template validation blocking format-spec/conversion injection.
- **Cross-platform file & write safety**: switched document/metadata writes and evidence copies to atomic replacement (`os.replace`) preserving POSIX permissions, CRLF/LF, and UTF-8 BOM; stripped read-only attributes on archived evidence copies; hardened self-collect case-only renames, intra-batch case collisions, `init` rollback (cleaning up `task_dir` and new `config.json`), and `setup-rules` symlink/directory/external-`--gitignore` guards.
- **Link scanner & date monotonicity**: skipped inline code spans, parsed quoted link titles and CommonMark escapes, flagged Windows backslash relative links (`backslash_relative`), deduplicated `C:/Users/...` paths against Unix `/Users/...`, and enforced strict `YYYY-MM-DD` monotonic dates.

## [1.0.0] - 2026-12-04

### Added

- **Checkpoint-first task archive CLI** (`skills/task-archive/scripts/task_archive.py`): pure Python 3.8+ standard library implementation with `init`, `checkpoint`, `collect`, `log-session`, `log-change`, `set-status`, `search`, `index`, `doctor`, and `setup-rules`.
- **Standalone Agent Skill & Multi-Client Plugin packaging**: self-contained `skills/task-archive/` works standalone on any `SKILL.md`-compatible agent, plus plugin manifests and `SessionStart` hooks for Antigravity, Claude Code, Codex, WorkBuddy, and Cursor (with `--format copilot` protocol support in `hooks/session_start.py`).
- **10 built-in languages**: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, and `ru` across templates, `INDEX.md`, diagnostics, `setup-rules`, `SessionStart` hooks, and localized READMEs (`docs/README.*.md`), plus custom overrides via `.agent-archive/config.json`.
- **Archive health & path safety**: `doctor --strict` audits broken metadata, temp/local paths, broken relative links (skipping fenced code blocks), stalled tasks, and lingering active sessions; strict single-segment path validation prevents cross-platform path traversal and Windows reserved-name issues.
- **Plugin icon assets**: vector `assets/logo.svg` and 256px transparent `assets/logo.png` wired into plugin manifests and READMEs.
- **Cross-platform automated test suite**: end-to-end CLI and hook tests verified across Ubuntu, macOS, and Windows on Python 3.8, 3.10, and 3.12.
