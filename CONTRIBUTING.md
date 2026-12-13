# Contributing to task-archive

Contributions are welcome, especially new language packs, bug reports, and cross-platform improvements.

## Core Design Principles

- **Zero third-party dependencies**: keep `skills/task-archive/scripts/` (`task_archive.py`, `markdown_lint.py`) and `hooks/session_start.py` on the Python 3.8+ standard library.
- **Standalone Skill guarantee**: `skills/task-archive/` must stay 100% self-contained with no runtime dependency on outer plugin manifests or hooks.
- **Cross-platform safety**: preserve UTF-8 encoding, LF line endings, and compatibility across Linux, macOS, and Windows.

## Adding a New Language (1 JSON File)

Built-in locales live in `skills/task-archive/locales/<lang>.json` (using English in `LOCALES["en"]` inside `skills/task-archive/scripts/task_archive.py` as the base schema):

1. Copy `skills/task-archive/locales/es.json` (or `zh.json`) to `skills/task-archive/locales/<code>.json` (lowercase BCP-47 base code such as `it.json`, `nl.json`, or `vi.json`).
2. Translate every string while keeping all `{placeholder}` names, backticked paths/commands (such as `evidence/`, `task_archive.py index`, `task-archive`, `{root}/INDEX.md`), and 6-column table headers intact.
3. Add the language code to `BUILTIN_LANGS` (and any common regional aliases to `normalize_lang_code`) in `skills/task-archive/scripts/task_archive.py`.
4. Run the test suite. `test_all_builtin_locales_parity_and_end_to_end` automatically verifies exact key parity, placeholder matching, and end-to-end rendering for every language.

## Running Tests

```sh
python -B -m unittest discover -s tests -v
```

Use `python3` on macOS/Linux if `python` is not mapped to Python 3. Please make sure all tests pass and no `__pycache__` artifacts are committed before opening a pull request.
