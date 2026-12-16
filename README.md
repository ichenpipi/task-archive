<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Persistent task memory for AI agents — checkpoint plans, decisions, and evidence at every milestone, so any new session picks up right where you left off.

English | [简体中文](docs/README.zh-CN.md) | [繁體中文](docs/README.zh-TW.md) | [日本語](docs/README.ja.md) | [한국어](docs/README.ko.md) | [Español](docs/README.es.md) | [Français](docs/README.fr.md) | [Deutsch](docs/README.de.md) | [Português](docs/README.pt.md) | [Русский](docs/README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](#custom-language-labels-configjson)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

</div>

`task-archive` saves plans, revisions, session pointers, and test evidence into `.agent-archive/` at natural milestones. You can install it as a **standalone Agent Skill** or as a **full Plugin** (with automatic startup recall on Antigravity, Claude Code, Codex, WorkBuddy, and Cursor).

## Why Use It?

Real AI sessions rarely end with a neat wrap-up. When context drifts or priorities change, you close the tab and start a fresh chat, losing half-finished plans, ruled-out dead ends, and temp-folder test reports.

`task-archive` fixes three daily headaches:

1. **Works even if you walk away mid-session**: Writes at real milestones (plan agreed, review feedback addressed, tests passed) instead of waiting for a "wrap up" prompt. When a new session picks up the task, it verifies live code and marks the old active session `superseded`.
2. **One folder per task, no broken temp links**: Keeps the living spec (`TASK.md`), revision history (`CHANGELOG.md`), session index (`SESSIONS.md`), and saved reports/screenshots (`evidence/`) together, and warns if any doc still points to `%TEMP%`, `/tmp`, or a missing file.
3. **New sessions actually remember past work**: Maintains a root `INDEX.md` (flagging `draft` and `in_progress` tasks untouched for 7+ days), a fast `search` command, and an automatic `SessionStart` summary when installed as a plugin.

## What It Looks Like

When you open a fresh session in a project that has `.agent-archive/`, the plugin adds a short reminder automatically:

```text
[task-archive] Archive detected at `.agent-archive/` (2 active/draft/blocked, 3 done, 0 abandoned/archived).
Open tasks (active/draft/blocked):
- `20261201_auth-refresh` [In Progress] (Auth; PR#42; updated 2026-12-03): Refresh flow implemented; integration tests pending
- `20261120_cache-eviction` [Draft (stale 14d)] (Storage; updated 2026-11-20): Investigate LRU memory spike under burst load
Before debugging, editing, or reviewing a related module, check `.agent-archive/INDEX.md` or use the `task-archive` skill to search prior notes; create or update a task archive at each milestone for `/plan`, multi-stage, or review-heavy work.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Installation

Requires Python 3.8+ with zero third-party packages. Both installation modes use the same core script.

### Option A: Skill-Only (Works on Every Agent Supporting `SKILL.md`)

Install with the [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Or copy `skills/task-archive/` (`SKILL.md`, `scripts/`, and `locales/`) into your client's skills folder:

| Client | Project skill path | Global skill path |
| :--- | :--- | :--- |
| Antigravity / Codex / generic | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` is completely self-contained and does not depend on any outer plugin or hook file.

### Option B: Full Plugin (Adds Automatic `SessionStart` Recall)

When installed as a plugin, every new session checks for `.agent-archive/` automatically:

- **Archive found**: adds a short startup summary (up to 8 open tasks, completed/closed counts, and any malformed task-folder alerts), supporting nested Git/SVN/Hg/Perforce/UE subdirectories and multi-root workspaces.
- **No archive found**: exits silently with `{}` and zero token cost.

Where to place or register the full repository:

| Client | Plugin setup |
| :--- | :--- |
| **Antigravity** | Place repo at `~/.gemini/config/plugins/task-archive/` or `<repo>/.agents/plugins/task-archive/` (uses root `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skills/`). |
| **Claude Code / WorkBuddy** | Add this repo as a plugin marketplace (for example `/plugin marketplace add ichenpipi/task-archive` then `/plugin install task-archive@task-archive` in Claude Code) or register its `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (loads `skills/` and `hooks/claude-codex-hooks.json`). |
| **Codex** | Install this repo as a Codex plugin directory using `.codex-plugin/plugin.json` (loads `skills/` and `hooks/claude-codex-hooks.json`). |
| **Cursor** | Install via `.cursor-plugin/plugin.json` (loads `skills/` and `hooks/cursor-hooks.json`), or install the Skill (Option A) and run `setup-rules --target .cursor/rules/task-archive.mdc` for always-on recall, with optional `.cursor/hooks.json` below. |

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

### Verify Your Installation

Replace `<skill directory>` with your installed `task-archive` skill folder, and substitute `python3` or `py -3` if needed on your system:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Then try this in a new session:

> Check `.agent-archive/` for prior notes on this module, or create a task archive before we start.

## How New Sessions Remember Past Work

1. **Skill trigger (`SKILL.md`)**: Works with zero config. Triggers when `.agent-archive/` exists and you start debugging, refactoring, designing, or reviewing, while ignoring quick one-off Q&A.
2. **Guided 2-line project rule (`setup-rules`)**: Best for Skill-only installs. With your approval, adds a managed 2-line reminder (wrapped in HTML comment markers so it can be updated or removed cleanly) to `AGENTS.md`, `CLAUDE.md`, or `.cursor/rules/task-archive.mdc` (supports `--dry-run`, `--gitignore`, and `--remove`).
3. **`SessionStart` hook (+ bundled rules on Antigravity)**: Best for Plugin installs. Shows open tasks automatically at the start of every session without editing project files; Antigravity also loads the bundled 2-line `rules/AGENTS.md` automatically.

## What You Get

- **Zero dependencies**: Pure Python 3.8+ standard library (`skills/task-archive/scripts/` and `hooks/session_start.py`).
- **Matches your language**: Ships with 10 built-in languages (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) covering templates, indexes, diagnostics, `setup-rules`, and `SessionStart` hooks. Defaults are stored in `.agent-archive/config.json`, with custom overrides for any other language.
- **One command per milestone**: `checkpoint` updates status, appends `CHANGELOG.md`, updates `SESSIONS.md`, copies files into `evidence/`, refreshes the `TASK.md` header, checks links and Markdown formatting, and rebuilds `INDEX.md` in one call.
- **Works without host session IDs**: Uses your client's real conversation ID when exposed, or generates a short fallback ID (`YYYYMMDD-<agent>-<6hex>`) you can reuse within the same session.
- **Whole-archive health check**: `doctor` (with optional `--strict` CI exit code) finds invalid `config.json`, broken metadata, dead/backslash relative links, temp paths, Windows/macOS/Linux absolute paths (skipping code fences), Markdown formatting violations (configurable via `"markdown_lint": false`), stalled tasks, and closed tasks that still have an active session.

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

## CLI Commands

| Command | What it does |
| :--- | :--- |
| `init` | Create `tasks/YYYYMMDD_<slug>/`, write localized starter files, optionally register an initial session, and refresh `INDEX.md` |
| `search` | Search tasks by keyword, `--module`, `--status`, or `--ref` (also scans `tasks/<id>/legacy/*.md` archived notes unless `--no-legacy` is passed) |
| `checkpoint` | Update status, changelog (`--note` or `--change-title`/`--change-summary`), auto-detected session summary, evidence files, `TASK.md` header, and `INDEX.md` in one call |
| `setup-rules` | Add, update, or cleanly remove the managed 2-line recall rule in `AGENTS.md`, `CLAUDE.md`, `.mdc`, or hidden client rule folders (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Add or update a session row; pass `--supersede-active` when taking over an interrupted task |
| `log-change` | Append an iteration/review note to `CHANGELOG.md`, merge refs, and sync the `TASK.md` header |
| `collect` | Copy reports, logs, or screenshots into `evidence/` and print relative Markdown links |
| `set-status` | Update status and summary, sync `TASK.md` header, optionally close active sessions, and check links and Markdown formatting |
| `doctor` | Audit the archive for invalid `config.json`, bad metadata, link risks, Markdown formatting, orphaned/oversized evidence, stalled tasks, and unclosed sessions (`--fix` with optional `--dry-run` repairs missing H1 and unclosed sessions; `--strict` exits 1 on findings) |
| `index` | Rebuild `<root>/INDEX.md` with stale-day markers (pass `--save-config` to save `--lang` / `--stale-days` / `--fold-after` to `config.json`) |
| `list` | List tasks with `--active`, `--status`, `--module`, `--parent`, `--limit`, and `--json` filters |
| `stats` | Summarize task counts, stale/malformed counts, sessions, modules, and disk usage (`evidence/` & `legacy/`) |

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
