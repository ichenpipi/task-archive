<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Постоянная память задач для ИИ-агентов — фиксируйте планы, решения и подтверждения на каждом этапе, чтобы любая новая сессия продолжала работу с того же места.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | Русский

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` сохраняет планы, ревизии, указатели сессий и артефакты проверок в `.agent-archive/` на каждом естественном этапе. Инструмент можно установить как **автономный Agent Skill** или как **полноценный Plugin** (с автоматическим напоминанием при запуске сессии в Antigravity, Claude Code, Codex, WorkBuddy и Cursor).

## Зачем это нужно?

Реальные сессии с ИИ редко заканчиваются аккуратным подведением итогов. Когда контекст разрастается или меняются приоритеты, вкладку просто закрывают и начинают новый чат — вместе с этим пропадают недописанные планы, уже отброшенные гипотезы и отчёты из временных папок.

`task-archive` решает три повседневные проблемы:

1. **Работает, даже если вы закрыли сессию внезапно**: Записывает состояние на реальных вехах (план согласован, замечания ревью исправлены, тесты прошли), не дожидаясь команды «подвести итоги». Новая сессия сверяется с реальным кодом и автоматически помечает старую активную сессию как `superseded`.
2. **Одна папка на задачу, никаких битых временных ссылок**: Хранит вместе спецификацию (`TASK.md`), журнал изменений (`CHANGELOG.md`), индекс сессий (`SESSIONS.md`) и отчёты/скриншоты (`evidence/`), предупреждая о ссылках на `%TEMP%`, `/tmp` и отсутствующие файлы.
3. **Новые сессии помнят прошлую работу**: Автоматически обновляет корневой `INDEX.md` (помечая задачи в статусе `draft` / `in_progress`, не обновлявшиеся 7+ дней), предоставляет быстрый `search` и в режиме плагина автоматически добавляет сводку при `SessionStart`.

## Как это выглядит в работе

Когда вы открываете новую сессию в проекте с `.agent-archive/`, плагин автоматически добавляет краткую сводку:

```text
[task-archive] Обнаружен архив `.agent-archive/` (в работе/черновики/заблокированы: 2, завершены: 3, отменены/в архиве: 0).
Открытые задачи:
- `20261201_auth-refresh` [В работе] (Auth; PR#42; обновлена 2026-12-03): Поток обновления токена реализован; требуются интеграционные тесты
- `20261120_cache-eviction` [Черновик (простой 14 дн.)] (Storage; обновлена 2026-11-20): Изучить всплеск памяти LRU при пиковой нагрузке
Перед отладкой, правкой или ревью связанного модуля проверьте `.agent-archive/INDEX.md` или найдите прошлые заметки через скилл `task-archive`; для `/plan`, поэтапных задач и ревью создавайте или обновляйте архив на каждом этапе.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Установка

Требуется только Python 3.8+ без сторонних зависимостей. Оба варианта установки используют один и тот же скрипт.

### Вариант A: Только Skill (работает в любом агенте с поддержкой `SKILL.md`)

Установка через [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Либо скопируйте `skills/task-archive/` (`SKILL.md`, `scripts/` и `locales/`) в папку скиллов вашего клиента:

| Клиент | Папка скилла в проекте | Глобальная папка скилла |
| :--- | :--- | :--- |
| Antigravity / Codex / общий | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

Каталог `skills/task-archive/` полностью автономен и не зависит от внешних файлов плагина или хуков.

### Вариант B: Полный Plugin (добавляет автоматический `SessionStart`-контекст)

При установке как плагин каждая новая сессия автоматически проверяет наличие `.agent-archive/`:

- **Архив найден**: добавляет краткую сводку (до 8 открытых задач, счётчики завершённых/закрытых и предупреждения о повреждённых каталогах), поддерживая вложенные подкаталоги Git/SVN/Hg/Perforce/UE и многокорневые рабочие пространства.
- **Архива нет**: тихо возвращает `{}` с нулевым расходом токенов.

Настройка по клиентам:

| Клиент | Установка плагина |
| :--- | :--- |
| **Antigravity** | Поместите репозиторий в `~/.gemini/config/plugins/task-archive/` или `<repo>/.agents/plugins/task-archive/` (использует `plugin.json`, `hooks.json`, `rules/AGENTS.md` и `skills/`). |
| **Claude Code / WorkBuddy** | Добавьте репозиторий как маркетплейс плагинов (например, `/plugin marketplace add ichenpipi/task-archive`, затем `/plugin install task-archive@task-archive` в Claude Code) либо зарегистрируйте `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (подключает `skills/` и `hooks/claude-codex-hooks.json`). |
| **Codex** | Установите репозиторий как каталог плагина Codex с `.codex-plugin/plugin.json` (подключает `skills/` и `hooks/claude-codex-hooks.json`). |
| **Cursor** | Установите как плагин Cursor через `.cursor-plugin/plugin.json` (загружает `skills/` и `hooks/cursor-hooks.json`), либо установите Skill (Вариант A), выполните `setup-rules --target .cursor/rules/task-archive.mdc` для постоянного правила и при желании добавьте `.cursor/hooks.json` ниже. |

Опциональный пример `.cursor/hooks.json` (Cursor требует `"version": 1` и `"sessionStart"` в camelCase; на macOS/Linux при необходимости `python3`, в JSON под Windows используйте `/` или `\\`):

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

### Проверка установки

Подставьте вместо `<skill directory>` установленную папку скилла `task-archive` и при необходимости замените `python` на `python3` или `py -3`:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Затем попробуйте в новой сессии:

> Проверь `.agent-archive/` на наличие прошлых заметок по этому модулю или создай архив задачи перед началом работы.

## Как новые сессии вспоминают прошлые задачи

1. **Триггер Skill (`SKILL.md`)**: Без настройки. Срабатывает, если есть `.agent-archive/` и вы начинаете отладку, рефакторинг, проектирование или ревью, игнорируя короткие разовые вопросы.
2. **Управляемое правило в 2 строки (`setup-rules`)**: Лучше всего для установки только Skill. С вашего согласия добавляет 2-строчное напоминание в HTML-маркерах в `AGENTS.md`, `CLAUDE.md` или `.cursor/rules/task-archive.mdc` (`--dry-run`, `--gitignore`, `--remove`).
3. **Хук `SessionStart` (+ встроенные правила в Antigravity)**: Для полной установки Plugin. Автоматически показывает открытые задачи в начале каждой сессии без правки файлов проекта; Antigravity также автоматически загружает `rules/AGENTS.md`.

## Основные возможности

- **Ноль зависимостей**: Только стандартная библиотека Python 3.8+ (`skills/task-archive/scripts/` и `hooks/session_start.py`).
- **Поддержка языков**: Встроено 10 языков (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) для шаблонов, индекса, диагностики, `setup-rules` и хуков `SessionStart`, с настройкой по умолчанию в `.agent-archive/config.json` и переопределением для любых других языков.
- **Одна команда на этап**: `checkpoint` за один вызов обновляет статус, дописывает `CHANGELOG.md`, обновляет `SESSIONS.md`, копирует файлы в `evidence/`, синхронизирует заголовок `TASK.md`, проверяет ссылки и форматирование Markdown и пересобирает `INDEX.md`.
- **Работает без ID сессии клиента**: Использует реальный ID от клиента, если он доступен, либо генерирует короткий резервный ID (`YYYYMMDD-<agent>-<6hex>`) для повторного использования в той же сессии.
- **Полная диагностика архива**: `doctor` (с флагом `--strict` для кода выхода 1 в CI) находит некорректный `config.json`, повреждённые метаданные, битые или содержащие обратные слэши относительные ссылки, временные и локальные абсолютные пути (пропуская блоки кода), ошибки форматирования Markdown (отключаемо через `"markdown_lint": false`), застоявшиеся задачи и закрытые задачи с незакрытыми сессиями.

## Структура архива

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

## Команды CLI

| Команда | Назначение |
| :--- | :--- |
| `init` | Создаёт `tasks/YYYYMMDD_<slug>/`, стартовые файлы, при необходимости регистрирует первую сессию и обновляет `INDEX.md` |
| `search` | Ищет задачи по ключевым словам, `--module`, `--status` или `--ref` (включая опциональные перенесённые заметки `tasks/<id>/legacy/*.md`, если не указан `--no-legacy`) |
| `checkpoint` | Обновляет статус, журнал изменений (`--note` или `--change-title`/`--change-summary`), автоопределяемую сводку сессии, файлы доказательств, заголовок `TASK.md` и `INDEX.md` одной командой |
| `setup-rules` | Добавляет, обновляет или аккуратно удаляет управляемое 2-строчное правило в `AGENTS.md`, `CLAUDE.md`, `.mdc` или скрытых каталогах правил (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Добавляет или обновляет строку сессии; `--supersede-active` помечает старые активные сессии при передаче |
| `log-change` | Добавляет запись об итерации или ревью в `CHANGELOG.md`, объединяет ссылки и синхронизирует заголовок `TASK.md` |
| `collect` | Копирует отчёты, логи и скриншоты в `evidence/` и выводит относительные Markdown-ссылки |
| `set-status` | Обновляет статус и краткое описание, синхронизирует заголовок `TASK.md`, опционально закрывает сессии и проверяет ссылки и форматирование Markdown |
| `doctor` | Проверяет весь архив на ошибки `config.json` и метаданных, проблемные ссылки, форматирование Markdown, неиспользуемые/крупные файлы в `evidence/`, застоявшиеся задачи и незакрытые сессии (`--fix` / `--dry-run` безопасно исправляет; `--strict` возвращает 1) |
| `index` | Пересобирает `<root>/INDEX.md` с пометками о простое (`--save-config` сохраняет `--lang` / `--stale-days` / `--fold-after` в `config.json`) |
| `list` | Выводит список задач с фильтрами `--active`, `--status`, `--module`, `--parent`, `--limit` и `--json` |
| `stats` | Показывает сводку по задачам, сессиям, модулям и объёму диска (`evidence/` и `legacy/`), поддерживает `--json` |

## Пользовательские языковые метки (`config.json`)

Встроенные коды языков: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (региональные теги вроде `ru-RU`, `zh-HK` или `pt-BR` нормализуются автоматически).

Чтобы добавить другой язык или изменить формулировки, отредактируйте `.agent-archive/config.json`:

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

Ключи, не указанные в `overrides.<lang>`, сохраняют встроенный перевод выбранного языка (а для пользовательских языков используют английский по умолчанию). Полный список ключей см. в `LOCALES["en"]` внутри `skills/task-archive/scripts/task_archive.py`.

## Безопасность и очистка секретов

Держите `.agent-archive/` вне системы контроля версий (например, Git), если не планируете делиться им явно, и всегда удаляйте API-ключи, токены, пароли, приватные ключи и чувствительные персональные данные перед записью документов или сбором логов.

## Запуск тестов

```sh
python -B -m unittest discover -s tests -v
```

## Лицензия

Лицензия MIT. См. [LICENSE](../LICENSE).
