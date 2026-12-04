# Changelog

All notable changes to `task-archive` are documented in this file.

## [1.0.0] - 2026-12-04

### Added

- **Checkpoint-first task archive CLI** (`skills/task-archive/scripts/task_archive.py`): pure Python 3.8+ standard library implementation with `init`, `checkpoint`, `collect`, `log-session`, `log-change`, `set-status`, `search`, `index`, `doctor`, and `setup-rules`.
- **Standalone Agent Skill & Multi-Client Plugin packaging**: self-contained `skills/task-archive/` works standalone on any `SKILL.md`-compatible agent, plus plugin manifests and `SessionStart` hooks for Antigravity, Claude Code, Codex, WorkBuddy, Cursor, and Copilot CLI.
- **10 built-in languages**: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, and `ru` across templates, `INDEX.md`, diagnostics, `setup-rules`, `SessionStart` hooks, and localized READMEs (`docs/README.*.md`), plus custom overrides via `.agent-archive/config.json`.
- **Archive health & path safety**: `doctor --strict` audits broken metadata, temp/local paths, broken relative links (skipping fenced code blocks), stalled tasks, and lingering active sessions; strict single-segment path validation prevents cross-platform path traversal and Windows reserved-name issues.
- **Plugin icon assets**: vector `assets/logo.svg` and 256px transparent `assets/logo.png` wired into plugin manifests and READMEs.
- **Cross-platform automated test suite**: 27 end-to-end tests verified across Ubuntu, macOS, and Windows on Python 3.8, 3.10, and 3.12.
