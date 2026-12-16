<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Dauerhaftes Aufgabengedächtnis für KI-Agenten — sichere Pläne, Entscheidungen und Nachweise an jedem Meilenstein, damit jede neue Sitzung direkt dort weitermacht, wo du aufgehört hast.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | Deutsch | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` speichert Pläne, Revisionen, Sitzungszeiger und Testnachweise an jedem Meilenstein unter `.agent-archive/`. Du kannst es als **eigenständigen Agent Skill** oder als **vollständiges Plugin** (mit automatischem `SessionStart`-Hinweis in Antigravity, Claude Code, Codex, WorkBuddy und Cursor) installieren.

## Warum dieses Tool?

Echte KI-Sitzungen enden selten mit einer ordentlichen Abschluss-Zusammenfassung. Wenn der Kontext abdriftet oder sich Prioritäten ändern, schließt man den Tab und öffnet einen neuen Chat — und verliert dabei halbfertige Pläne, bereits verworfene Ansätze und Testberichte in Temp-Ordnern.

`task-archive` löst drei alltägliche Probleme:

1. **Funktioniert auch bei plötzlichem Abbruch**: Schreibt an echten Meilensteinen (Plan abgestimmt, Review-Feedback behoben, Tests grün) statt auf eine Abschlussaufforderung zu warten. Nimmt eine neue Sitzung die Aufgabe wieder auf, prüft sie den aktuellen Code und markiert die alte aktive Sitzung als `superseded`.
2. **Ein Ordner pro Aufgabe, keine kaputten Temp-Links**: Hält lebende Spezifikation (`TASK.md`), Änderungsverlauf (`CHANGELOG.md`), Sitzungsindex (`SESSIONS.md`) sowie Berichte/Screenshots (`evidence/`) zusammen und warnt bei `%TEMP%`, `/tmp` oder toten Links.
3. **Neue Sitzungen erinnern sich an frühere Arbeit**: Pflegt eine zentrale `INDEX.md` (markiert `draft`- und `in_progress`-Aufgaben nach 7+ Tagen ohne Update), bietet schnelle Suche (`search`) und injiziert als Plugin beim Sitzungsstart automatisch eine Übersicht offener Aufgaben.

## So sieht es in der Praxis aus

Wenn du in einem Projekt mit `.agent-archive/` eine neue Sitzung öffnest, injiziert das Plugin automatisch diese kompakte Übersicht:

```text
[task-archive] Archiv gefunden unter `.agent-archive/` (2 aktiv/Entwurf/blockiert, 3 erledigt, 0 abgebrochen/archiviert).
Offene Aufgaben:
- `20261201_auth-refresh` [In Arbeit] (Auth; PR#42; aktualisiert 2026-12-03): Refresh-Flow umgesetzt; Integrationstests offen
- `20261120_cache-eviction` [Entwurf (14 Tg. inaktiv)] (Storage; aktualisiert 2026-11-20): LRU-Speicherspitze unter Lastspitzen untersuchen
Vor dem Debuggen, Ändern oder Review eines zugehörigen Moduls `.agent-archive/INDEX.md` prüfen oder mit dem Skill `task-archive` frühere Notizen suchen; bei `/plan`, mehrstufigen oder review-intensiven Aufgaben ein Aufgabenarchiv an jedem Meilenstein anlegen oder aktualisieren.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Installation

Benötigt Python 3.8+ ohne Drittanbieter-Pakete. Beide Installationsarten nutzen dasselbe Kernskript.

### Option A: Nur Skill (funktioniert mit jedem Agent, der `SKILL.md` unterstützt)

Mit der [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+) installieren:

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Oder kopiere `skills/task-archive/` (`SKILL.md`, `scripts/` und `locales/`) in den Skill-Ordner deines Clients:

| Client | Projekt-Skill-Pfad | Globaler Skill-Pfad |
| :--- | :--- | :--- |
| Antigravity / Codex / allgemein | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` ist vollständig eigenständig und benötigt keine äußeren Plugin- oder Hook-Dateien.

### Option B: Vollständiges Plugin (mit automatischem `SessionStart`-Hinweis)

Als Plugin installiert prüft jede neue Sitzung automatisch auf `.agent-archive/`:

- **Archiv vorhanden**: Injiziert eine kompakte Übersicht (bis zu 8 offene Aufgaben, Zähler für erledigte/abgeschlossene Aufgaben sowie Hinweise auf beschädigte Aufgabenordner), inklusive Git/SVN/Hg/Perforce/UE-Unterordner-Suche und Multi-Root-Workspaces.
- **Kein Archiv**: Beendet sich lautlos mit `{}` ohne Token-Verbrauch.

Einrichtung je Client:

| Client | Plugin-Einrichtung |
| :--- | :--- |
| **Antigravity** | Repository unter `~/.gemini/config/plugins/task-archive/` oder `<repo>/.agents/plugins/task-archive/` ablegen (nutzt `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skills/`). |
| **Claude Code / WorkBuddy** | Als Plugin-Marketplace hinzufügen (z. B. `/plugin marketplace add ichenpipi/task-archive` und danach `/plugin install task-archive@task-archive` in Claude Code) oder `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` registrieren (lädt `skills/` und `hooks/claude-codex-hooks.json`). |
| **Codex** | Dieses Repository über `.codex-plugin/plugin.json` als Codex-Plugin-Ordner installieren (lädt `skills/` und `hooks/claude-codex-hooks.json`). |
| **Cursor** | Über `.cursor-plugin/plugin.json` als Cursor-Plugin installieren (lädt `skills/` und `hooks/cursor-hooks.json`), oder Skill installieren (Option A), `setup-rules --target .cursor/rules/task-archive.mdc` ausführen und optional `.cursor/hooks.json` wie unten ergänzen. |

Optionales `.cursor/hooks.json`-Beispiel (Cursor verlangt `"version": 1` und camelCase `"sessionStart"`; auf macOS/Linux ggf. `python3`, unter Windows in JSON `/` oder `\\` nutzen):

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

### Installation prüfen

Ersetze `<skill directory>` durch deinen installierten `task-archive`-Skill-Ordner und `python` bei Bedarf durch `python3` oder `py -3`:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Teste anschließend in einer neuen Sitzung:

> Prüfe `.agent-archive/` auf frühere Notizen zu diesem Modul oder lege ein Aufgabenarchiv an, bevor wir starten.

## Wie neue Sitzungen an frühere Arbeit denken

1. **Skill-Trigger (`SKILL.md`)**: Ohne Konfiguration. Greift, sobald `.agent-archive/` existiert und du Debuggen, Refactoring, Design oder Reviews startest; ignoriert kurze Einzelfragen.
2. **Geführte 2-Zeilen-Projektregel (`setup-rules`)**: Ideal für Skill-only. Fügt nach deiner Zustimmung einen verwalteten 2-Zeilen-Hinweis in HTML-Kommentarmarkern in `AGENTS.md`, `CLAUDE.md` oder `.cursor/rules/task-archive.mdc` ein (`--dry-run`, `--gitignore`, `--remove`).
3. **`SessionStart`-Hook (+ integrierte Regeln in Antigravity)**: Ideal für Plugin-Installationen. Zeigt offene Aufgaben automatisch beim Start jeder Sitzung, ohne Projektdateien zu ändern; Antigravity lädt zusätzlich `rules/AGENTS.md`.

## Funktionen im Überblick

- **Keine Abhängigkeiten**: Reine Python 3.8+ Standardbibliothek (`skills/task-archive/scripts/` und `hooks/session_start.py`).
- **In deiner Sprache**: 10 integrierte Sprachen (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) für Vorlagen, Index, Diagnose, `setup-rules` und `SessionStart`-Hooks; Repo-Standard in `.agent-archive/config.json` plus freie Überschreibungen für weitere Sprachen.
- **Ein Befehl pro Meilenstein**: `checkpoint` aktualisiert Status, ergänzt `CHANGELOG.md`, aktualisiert `SESSIONS.md`, kopiert Dateien nach `evidence/`, synchronisiert den `TASK.md`-Header, prüft Links und Markdown-Formatierung und erstellt `INDEX.md` neu.
- **Auch ohne Host-Sitzungs-ID**: Nutzt echte Client-IDs, falls vorhanden, oder erzeugt eine kurze Fallback-ID (`YYYYMMDD-<agent>-<6hex>`) zur Wiederverwendung in derselben Sitzung.
- **Gesamtprüfung**: `doctor` (mit `--strict` für CI-Exit-Code 1) findet ungültige `config.json`, defekte Metadaten, tote oder Backslash-Links, Temp- oder lokale Absolutpfade (Codeblöcke ausgenommen), Markdown-Formatierungsfehler (deaktivierbar über `"markdown_lint": false`), inaktive Aufgaben und abgeschlossene Aufgaben mit noch offenen Sitzungen.

## Archiv-Struktur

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

## CLI-Befehle

| Befehl | Funktion |
| :--- | :--- |
| `init` | Erstellt `tasks/YYYYMMDD_<slug>/`, legt Startdateien an, registriert optional die erste Sitzung und aktualisiert `INDEX.md` |
| `search` | Sucht Aufgaben nach Stichwort, `--module`, `--status` oder `--ref` (durchsucht auch optionale migrierte Notizen in `tasks/<id>/legacy/*.md`, außer mit `--no-legacy`) |
| `checkpoint` | Aktualisiert Status, Changelog (`--note` oder `--change-title`/`--change-summary`), automatisch erkannte Sitzungszusammenfassung, Nachweise, `TASK.md`-Header und `INDEX.md` in einem Aufruf |
| `setup-rules` | Fügt die verwaltete 2-Zeilen-Erinnerung in `AGENTS.md`, `CLAUDE.md`, `.mdc` oder versteckten Regelordnern (`.claude/`, `.github/`, `.codex/`, `.agents/`) hinzu, aktualisiert oder entfernt sie sauber |
| `log-session` | Fügt eine Sitzungszeile hinzu oder aktualisiert sie; `--supersede-active` markiert alte aktive Sitzungen bei Übernahme |
| `log-change` | Hängt einen Iterations-/Review-Eintrag an `CHANGELOG.md` an, führt Referenzen zusammen und synchronisiert den `TASK.md`-Header |
| `collect` | Kopiert Berichte, Logs oder Screenshots nach `evidence/` und gibt relative Markdown-Links aus |
| `set-status` | Aktualisiert Status und Zusammenfassung, synchronisiert `TASK.md`-Header, schließt optional aktive Sitzungen und prüft Links sowie Markdown-Formatierung |
| `doctor` | Prüft das gesamte Archiv auf ungültige `config.json`, Metadaten, Link-Risiken, Markdown-Formatierung, verwaiste/zu große Nachweise, veraltete Aufgaben und offene Sitzungen (`--fix` / `--dry-run` repariert sicher; `--strict` beendet mit Code 1) |
| `index` | Erzeugt `<root>/INDEX.md` mit Inaktivitätsmarkern neu (mit `--save-config` zum Speichern von `--lang` / `--stale-days` / `--fold-after` in `config.json`) |
| `list` | Listet Aufgaben mit Filtern `--active`, `--status`, `--module`, `--parent`, `--limit` und `--json` |
| `stats` | Fasst Aufgabenzahlen, Sitzungen, Module und Speicherverbrauch (`evidence/` & `legacy/`) zusammen (`--json` unterstützt) |

## Eigene Sprachlabels (`config.json`)

Integrierte Sprachcodes: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (regionale Tags wie `de-AT`, `zh-HK` oder `pt-BR` werden automatisch normalisiert).

Für weitere Sprachen oder angepasste Texte bearbeite `.agent-archive/config.json`:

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

Nicht überschriebene Schlüssel behalten die integrierte Übersetzung der jeweiligen Sprache (oder fallen bei eigenen Sprachen auf Englisch zurück). Alle verfügbaren Schlüssel findest du unter `LOCALES["en"]` in `skills/task-archive/scripts/task_archive.py`.

## Sicherheit und Anonymisierung

Halte `.agent-archive/` außerhalb der Versionskontrolle (z. B. Git), sofern du es nicht bewusst teilen möchtest, und entferne immer API-Keys, Tokens, Passwörter, private Schlüssel und sensible personenbezogene Daten vor dem Speichern oder Sammeln von Logs.

## Tests ausführen

```sh
python -B -m unittest discover -s tests -v
```

## Lizenz

MIT-Lizenz. Siehe [LICENSE](../LICENSE).
