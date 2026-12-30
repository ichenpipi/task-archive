<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Persistent task memory for AI agents: checkpoint plans, decisions, and evidence at every milestone so any new session picks up right where you left off.

English | [简体中文](docs/README.zh-CN.md) | [繁體中文](docs/README.zh-TW.md) | [日本語](docs/README.ja.md) | [한국어](docs/README.ko.md) | [Español](docs/README.es.md) | [Français](docs/README.fr.md) | [Deutsch](docs/README.de.md) | [Português](docs/README.pt.md) | [Русский](docs/README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](#custom-language-labels-configjson)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

</div>

`task-archive` saves plans, revision history, session pointers, and verification evidence into a local `.agent-archive/` folder at natural milestones. You can install it as a **full Plugin** (recommended, with automatic startup recall on Antigravity, Claude Code, Codex, WorkBuddy, and Cursor) or as a **standalone Agent Skill**.

## Why Built-in Compaction and Memory Are Not Enough

When you work through a multi-step task with an AI agent, two things happen constantly: the conversation grows long and starts drifting, or another priority interrupts you. Most of the time you close the tab and open a fresh chat without stopping for a wrap-up. The plan you agreed on, the constraints you uncovered, and any reports left in temp folders are gone. The next session then walks straight back into the dead ends you already ruled out.

Built-in client features each cover a different layer:

- **Context compaction (`Compact`)**: Works like meeting minutes. It usually keeps which files changed, while dropping why an approach was rejected or what subtle constraint broke the first attempt.
- **Global memory**: Works well for cross-project preferences (language, formatting, style), not for a single task's staged plan, dependency notes, and verification screenshots.
- **Built-in Plan or Artifact panels**: Tied to one session or one client. Switch chats, or move from Antigravity to Claude Code, Codex, or Cursor, and the context stays behind.

> **Core idea: treat every turn as if it might be the last turn of the session.**

`task-archive` works like auto-save (checkpoints) in a game. Whenever you reach a milestone (a plan is agreed, review feedback is addressed, checks pass, or a dead end is ruled out), the agent saves the current state into `.agent-archive/` inside your workspace.

![Traditional sessions vs task-archive milestone auto-save](assets/workflow-compare.png)

## How a Cross-Session Handoff Works

1. **Plan and checkpoint as you go**: During `/plan` or multi-stage work, the agent creates a folder under `.agent-archive/tasks/YYYYMMDD_<slug>/`, writes goals, constraints, and steps into `TASK.md`, logs revisions and rejected paths in `CHANGELOG.md`, and copies test reports or screenshots into `evidence/`.
2. **Walk away when context drifts**: If the chat gets noisy or you need to switch tasks, close it without asking for a summary. Your last milestone is already on disk.
3. **Auto-recall in the next session (or another client)**: Open a new chat in the same workspace, even in a different client. With the Plugin installed, `SessionStart` injects a short summary of open tasks. Mention the relevant module without naming any archive path: the agent reads `TASK.md` and `CHANGELOG.md`, verifies live files and version control state before acting, marks the interrupted session `superseded`, and picks up from there.

![Archive layout and automatic SessionStart recall](assets/session-handoff-preview.png)

Here is the exact startup summary the Plugin adds when `.agent-archive/` exists:

```text
[task-archive] Archive detected at `.agent-archive/` (1 active goal(s), 2 active/draft/blocked, 1 todo, 3 done, 0 abandoned/archived).
Active goals:
- `20261201_auth-v2` [In Progress] (1/3 done (1 active, 1 todo); Auth; updated 2026-12-03): Complete authentication v2 migration
Open tasks (active/draft/blocked):
- `20261201_auth-refresh` [In Progress] (Auth; PR#42; updated 2026-12-03): Refresh flow implemented; integration tests pending
- `20261120_cache-eviction` [Draft (stale 14d)] (Storage; updated 2026-11-20): Investigate LRU memory spike under burst load
Before debugging, editing, or reviewing a related module, check `.agent-archive/INDEX.md` or use the `task-archive` skill to search prior notes; create or update a task archive at each milestone for `/plan`, multi-stage, or review-heavy work.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Core Features

### 1. Automatic per-task recall without manual reminders

Manual notes fail when you forget to `@`-mention them two days later. With the Plugin installed, each new session only loads a compact list of open tasks instead of dumping every finished task into context. Whenever you debug, edit, design, or review a module, the agent checks `.agent-archive/` first (including completed tasks' past decisions), verifies the current workspace state, and continues without asking you to repeat the history.

### 2. Zero noise when idle, portable across clients and languages

Quick questions and one-line edits do not trigger archiving. It only activates for `/plan`, multi-stage work, review cycles, or small tweaks that grow into multi-round edits. In projects without `.agent-archive/`, the `SessionStart` hook exits silently with `{}` and zero token cost, and Antigravity subagents are filtered out automatically.

Because every archive is plain Markdown and JSON kept locally in your workspace (excluded from version control by default), you can plan in Antigravity today and finish in Claude Code, Codex, WorkBuddy, or Cursor tomorrow. Built-in templates, indexes, diagnostics, and hooks ship in 10 languages (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`), with custom overrides in `config.json`.

### 3. Built-in health checks across goals, todo items, and completed work

Free-form AI notes quickly accumulate broken links, temp-folder paths, stale open tasks, and messy formatting. `checkpoint` runs lightweight checks on every milestone, and `doctor` audits the entire archive:

- Separates **long-running goals (`--type goal`)**, **todo items (`--status todo`)**, active work, and completed archives: goals and todo items are exempt from stale warnings, `INDEX.md` rolls up subtask progress for active goals, `checkpoint --decision / --ruled-out / --finding` captures structured decisions, ruled-out attempts, and findings for cross-task `recall`, and marking a task `done` emits non-blocking hints if unchecked `- [ ]` items remain or the archive looks sparse.
- Flags invalid `config.json` or `meta.json`, dead or backslash relative links, `%TEMP%` / `/tmp` and local absolute paths (skipping code fences), and Markdown formatting violations (configurable via `"markdown_lint": false`).
- Spots orphaned or oversized files in `evidence/`, tasks untouched beyond the stale threshold (default 7 days), closed tasks that still have an active session, references mentioned in `TASK.md` that are missing from `meta.refs`, and open goals whose active-scope subtasks are all done.
- Repairs common issues safely with `doctor --fix` (with `--dry-run` preview and opt-in `--prune-orphaned-evidence`), and keeps large archives tidy with `list`, `stats`, and automatic monthly `<details>` folding in `INDEX.md`.

## Installation

Requires Python 3.8+ with zero third-party packages. Both installation modes share the same core script.

If you prefer not to configure files manually, paste this repository URL into your AI agent and ask it to install the full Plugin following this README.

### Option A: Full Plugin (Recommended, Adds Automatic `SessionStart` Recall)

Every new session checks the workspace for `.agent-archive/` automatically without modifying project files:

- **Archive found**: Injects a short summary (up to 3 active goals with subtask progress, up to 8 open tasks, todo/completed/closed counts, and malformed-folder alerts), supporting nested Git/SVN/Hg/Perforce/UE subdirectories and multi-root workspaces. On Claude Code and Codex, a `PreCompact` hook also reminds the agent to checkpoint before context compaction (skipping unstarted `todo` tasks).
- **No archive found**: Exits silently with `{}` and zero token cost.

Where to place or register the full repository:

| Client | Plugin setup |
| :--- | :--- |
| **Antigravity** | Place repo at `~/.gemini/config/plugins/task-archive/` or `<repo>/.agents/plugins/task-archive/` (uses root `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skills/`). |
| **Claude Code / WorkBuddy** | Add this repo as a plugin marketplace (for example `/plugin marketplace add ichenpipi/task-archive` then `/plugin install task-archive@task-archive` in Claude Code) or register its `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (loads `skills/` and `hooks/claude-codex-hooks.json`). |
| **Codex** | Install this repo as a Codex plugin directory using `.codex-plugin/plugin.json` (loads `skills/` and `hooks/claude-codex-hooks.json`). |
| **Cursor** | Install via `.cursor-plugin/plugin.json` (loads `skills/` and `hooks/cursor-hooks.json`), or install the Skill (Option B) and run `setup-rules --target .cursor/rules/task-archive.mdc` for always-on recall, with optional `.cursor/hooks.json` below. |

Optional `.cursor/hooks.json` example (Cursor requires `"version": 1` and `"sessionStart"`; use `python3` on macOS/Linux if needed, and `/` or `\\` in Windows JSON paths):

```json
{
  "version": 1,
  "hooks": {
    "sessionStart": [
      {
        "command": "python -B \"/abs/path/to/task-archive/hooks/session_start.py\" --format cursor"
      }
    ]
  }
}
```

### Option B: Skill-Only (Lightweight, Works on Any Agent Supporting `SKILL.md`)

Install with the [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Or copy `skills/task-archive/` (`SKILL.md`, `references/`, `scripts/`, and `locales/`) into your client's skills folder:

| Client | Project skill path | Global skill path |
| :--- | :--- | :--- |
| Antigravity / Codex / generic | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` is self-contained and does not depend on any outer plugin or hook file.

### Verify Your Installation

Replace `<skill directory>` with your installed `task-archive` skill folder, and substitute `python3` or `py -3` if needed on your system:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Once installed, you do not need to memorize CLI flags. Keep working normally with `/plan`, debugging, or reviews, and the agent will checkpoint at milestones on its own. To save manually at any point, mention `task-archive` or try this in a new session:

> Check `.agent-archive/` for prior notes on this module, or create a task archive before we start.

## How New Sessions Remember Past Work

1. **Skill trigger (`SKILL.md`)**: Works with zero config. Activates when `.agent-archive/` exists and you start debugging, refactoring, designing, or reviewing, while skipping quick one-off Q&A.
2. **Guided 2-line project rule (`setup-rules`)**: Best for Skill-only installs. With your approval, adds a managed 2-line reminder (wrapped in HTML comment markers so it can be updated or removed cleanly) to `AGENTS.md`, `CLAUDE.md`, or `.cursor/rules/task-archive.mdc` (supports `--dry-run`, `--gitignore`, and `--remove`).
3. **`SessionStart` hook (+ bundled rules on Antigravity)**: Best for Plugin installs. Surfaces open tasks at the start of every session without editing project files; Antigravity also loads the bundled 2-line `rules/AGENTS.md` automatically.

## Archive Layout

```text
.agent-archive/
├── config.json
├── INDEX.md
└── tasks/
    └── YYYYMMDD_<slug>/
        ├── meta.json
        ├── TASK.md
        ├── CHANGELOG.md
        ├── SESSIONS.md
        └── evidence/
            ├── reports/
            └── screenshots/
```

Each task folder keeps everything needed for a cold handoff together:

- **`TASK.md`**: Living spec with goals, verified context, plan, current progress, ruled-out approaches, and verification commands.
- **`CHANGELOG.md`**: Chronological log of plan revisions, review fixes, and why decisions changed.
- **`SESSIONS.md`**: Lightweight index of participating sessions (auto-detected from host environment variables when available, or a reusable fallback ID `YYYYMMDD-<agent>-<6hex>`), without dumping full chat transcripts.
- **`evidence/`**: Saved reports, logs, and screenshots linked via relative paths so nothing breaks when temp folders are cleared.

## CLI Commands

| Command | What it does |
| :--- | :--- |
| `init` | Create `tasks/YYYYMMDD_<slug>/` (with `--type task\|goal` and `--status todo\|draft\|...`), write localized starter files, optionally register an initial session, and refresh `INDEX.md` |
| `search` | Search tasks by keyword, `--module`, `--status`, `--type`, or `--ref` (also scans `tasks/<id>/legacy/*.md` archived notes unless `--no-legacy` is passed) |
| `recall` | Recall structured decisions, ruled-out attempts, and key findings across tasks by keyword, `--module`, `--kind decision\|ruled_out\|finding`, `--status`, or `--task` (supports `--limit` and `--json`) |
| `checkpoint` | Update status/type (`--type`), capture structured records (`--decision` / `--ruled-out` / `--finding`), changelog (`--note` or `--change-title`/`--change-summary`), auto-detected session summary, evidence files, `TASK.md` header, completion hints (`unchecked_todos` / `sparse_archive`), and `INDEX.md` in one call |
| `setup-rules` | Add, update, or cleanly remove the managed 2-line recall rule in `AGENTS.md`, `CLAUDE.md`, `.mdc`, or hidden client rule folders (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Add or update a session row; pass `--supersede-active` when taking over an interrupted task |
| `log-change` | Append an iteration/review note to `CHANGELOG.md`, merge refs, optionally mirror into `meta.json` via `--kind` for `recall`, and sync the `TASK.md` header |
| `collect` | Copy reports, logs, or screenshots into `evidence/` and print relative Markdown links |
| `set-status` | Update status and summary, sync `TASK.md` header, optionally close active sessions, and check links, Markdown formatting, and `done` completion hints |
| `doctor` | Audit the archive (pass repeatable `--task` to scope checks and fixes to specific task(s)) for invalid `config.json`, bad metadata, link risks, Markdown formatting, orphaned/oversized evidence, stalled tasks, unclosed sessions, unchecked `- [ ]` items on `done` tasks, and open goals ready to close (`--fix` with optional `--dry-run` repairs missing H1 and unclosed sessions; `--strict` exits 1 on findings) |
| `index` | Rebuild `<root>/INDEX.md` grouped by active goals, active work, todo, completed, and closed items with stale-day markers (pass `--save-config` to save `--lang` / `--stale-days` / `--fold-after` to `config.json`) |
| `list` | List tasks and goal progress with `--active`, `--status`, `--type`, `--module`, `--parent`, `--limit`, and `--json` filters |
| `stats` | Summarize active goals, task status/stale/malformed counts, sessions, modules, and disk usage (`evidence/` & `legacy/`) |

## Custom Language Labels (`config.json`)

Built-in language codes: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (regional tags like `zh-HK`, `zh-Hant`, `ja-JP`, `pt-BR` normalize automatically).

To add another language or customize labels, edit `.agent-archive/config.json`:

```json
{
  "lang": "it",
  "stale_days": 7,
  "overrides": {
    "it": {
      "index_title": "Indice dell'archivio attività"
    }
  }
}
```

Any key omitted from `overrides.<lang>` keeps the built-in language default (or falls back to English for custom languages). See `LOCALES["en"]` in `skills/task-archive/scripts/task_archive.py` for the full list of overrideable keys.

## Security and Redaction

Keep `.agent-archive/` out of version control (e.g., Git) unless you explicitly want to share it, and always remove API keys, tokens, passwords, private keys, and sensitive personal data before writing docs or collecting logs.

## Running Tests

```sh
python -B -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
