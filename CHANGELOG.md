# Changelog

All notable changes to `task-archive` are documented in this file.

## [1.3.0] - 2026-12-16

### Added

- **Automatic host session detection & agent normalization**: `init`, `checkpoint`, and `log-session` automatically read `ANTIGRAVITY_CONVERSATION_ID`, `CLAUDE_SESSION_ID`, or `CODEX_THREAD_ID` when `--session-id` / `--agent` are omitted, and normalize common agent platform casing (`Antigravity`, `ClaudeCode`, `Codex`, `Cursor`, etc.).
- **Plugin-root forwarding script (`scripts/task_archive.py`)**: thin `runpy` wrapper forwarding to `skills/task-archive/scripts/task_archive.py` so both shorthand plugin paths and standalone skill paths work without duplicating code.
- **Shorthand milestone notes & workspace-root fallback**: added `checkpoint --note` for one-flag `CHANGELOG.md` entries, non-blocking `HINT [changelog_skipped]` reminders when metadata changes without a changelog entry, `HINT [large_evidence]` notices for collected files over 2 MB, and automatic `<root>/.agent-archive/` resolution when existing-archive commands receive a workspace root by mistake.
- **Expanded `doctor` auditing & `--fix`**: added `orphaned_evidence` detection, `oversized_evidence` detection (configurable via `max_evidence_mb` in `config.json` or `--max-evidence-mb`, default `5`, `0` disables), non-blocking `ADVISORIES` for `CL`/`Review`/`PR` references mentioned in `TASK.md` but absent from `meta.refs`, and `doctor --fix` (with `--dry-run` and opt-in `--prune-orphaned-evidence`) to restore missing H1 headings, close open sessions on finished tasks, and rebuild `INDEX.md`.
- **Lifecycle hook upgrades**: `hooks/session_start.py` now filters out Antigravity subagent sessions via `transcriptPath` inspection, expands upward repository lookup beyond `.git` to `.svn`, `.hg`, `.p4config`, `.ugs`, and `.uedependencies`, and adds `--event pre-compact` wired into `hooks/claude-codex-hooks.json` (`PreCompact`) to show a checkpoint reminder before context compaction.
- **Task lineage & archive browsing**: added optional `parent` and `related_tasks` metadata fields (`init` / `checkpoint` `--parent` & `--related`, relative links in `TASK.md` header, and `doctor` `broken_relation` validation), read-only `list` (`--active`, `--status`, `--module`, `--parent`, `--limit`, `--json`) and `stats` (task/session/module counts and `evidence/` / `legacy/` disk usage, with `--json`) subcommands, plus automatic monthly `<details>` folding for older completed tasks in `INDEX.md` (`index_fold_after` in `config.json` / `index --fold-after`, default `20`, `0` disables).

### Changed

- **Session summary sync on closure**: `checkpoint --summary` and `set-status --summary` with `--close-sessions` (and auto-detected host sessions in `checkpoint`) now refresh the matching or sole active session's summary in `SESSIONS.md` instead of leaving it frozen on the initial draft.
- **Hardened `markdown_lint.py` & locale escaping fix**: synced the hardened `markdown_lint.py` from `markdown-lint` (fixing unmatched `-->` prose arrows, unknown `markdownlint-disable` rule names, and 4-space indented list false positives, plus recursive directory scanning) and fixed literal tab escaping in `warn_md_fence_language` across all 9 non-English locale catalogs.
- **Multilingual catalogs, rules, docs & tests**: added 22 localized keys across all 10 built-in languages (`locales/*.json`), updated `SKILL.md`, `rules/AGENTS.md`, all 10 READMEs (including centered header layout and broader non-coding tagline), and plugin manifests to `1.3.0`, and expanded automated tests from 38 to 49 cases.

## [1.2.0] - 2026-12-13

### Added

- **Standalone Markdown static linter (`skills/task-archive/scripts/markdown_lint.py`)**: pure Python 3.8+ standard-library linter checking 12 high-signal GFM / default `markdownlint` rules (`MD001`, `MD010`, `MD022`, `MD025`, `MD028`, `MD031`, `MD032`, `MD040`, `MD041`, `MD047`, `MD058`, `MD060`) with YAML frontmatter support, CommonMark fence and blockquote handling, HTML-comment blank semantics, `markdownlint-disable*` directive exemptions, and an optional standalone CLI.
- **Built-in archive Markdown checks across CLI workflows**: `checkpoint` and `set-status` report localized line-level `MARKDOWN_ISSUES` warnings without blocking milestones; `doctor` audits core task docs under the `markdown_lint` category (deduplicating `TASK.md` `MD041` against `malformed_doc`) and fails with `--strict`. Supports `--no-check-markdown` and `"markdown_lint": false` in `config.json` (with boolean type validation in `doctor`).
- **Leading H1 heading auto-healing & diagnostics for `TASK.md`**: `sync_task_header` automatically restores a missing `# <Title>` heading above metadata header anchors while preserving custom H1 titles and line endings; `doctor` flags missing leading H1 headings across all 10 built-in languages.

### Changed

- **Self-contained formatting guidance & localized docs**: added concise, language-neutral Markdown formatting rules in `SKILL.md` so standalone Skill and Plugin users get clean Markdown without external host rules; updated all 10 built-in locale catalogs (`locales/*.json`), all 10 READMEs (`README.md`, `docs/README.*.md`), `CONTRIBUTING.md`, and expanded automated tests from 36 to 38 cases.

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
