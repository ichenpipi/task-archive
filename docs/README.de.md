<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Dauerhaftes Aufgabengedächtnis für KI-Agenten: sichere Pläne, Entscheidungen und Nachweise an jedem Meilenstein, damit jede neue Sitzung direkt dort weitermacht, wo du aufgehört hast.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | Deutsch | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` speichert Pläne, Änderungshistorie, Sitzungszeiger und Prüfnachweise an natürlichen Meilensteinen lokal unter `.agent-archive/`. Du kannst es als **vollständiges Plugin** (empfohlen, mit automatischem `SessionStart`-Hinweis in Antigravity, Claude Code, Codex, WorkBuddy und Cursor) oder als **eigenständigen Agent Skill** installieren.

## Warum eingebaute Komprimierung und Memory nicht ausreichen

Bei mehrstufigen Aufgaben mit einem KI-Agenten passiert ständig eines von zwei Dingen: Der Verlauf wird zu lang und driftet ab, oder eine andere Aufgabe drängt sich dazwischen. Meist schließt man den Tab und startet einen neuen Chat, ohne vorher eine Zusammenfassung schreiben zu lassen. Der abgestimmte Plan, gefundene Einschränkungen und Berichte in Temp-Ordnern sind weg, und die nächste Sitzung läuft genau wieder in die Sackgasse von gestern.

Die eingebauten Client-Funktionen decken jeweils andere Zwecke ab:

- **Kontextkomprimierung (`Compact`)**: Funktioniert wie ein Sitzungsprotokoll. Geänderte Dateien bleiben meist erhalten, aber warum ein Ansatz verworfen wurde oder welche Randbedingung den ersten Versuch blockierte, geht leicht verloren.
- **Globales Memory**: Gut für projektübergreifende Vorlieben (Sprache, Stil), aber ungeeignet für stufenweise Aufgabenpläne, Abhängigkeiten und Prüfnachweise eines einzelnen Vorhabens.
- **Eingebaute Plan- oder Artifact-Panels**: An eine Sitzung oder einen einzelnen Client gebunden. Wechselt man den Chat oder von Antigravity zu Claude Code, Codex oder Cursor, bleibt der Kontext zurück.

> **Leitgedanke: Behandle jeden Schritt so, als könnte er der letzte dieser Sitzung sein.**

`task-archive` arbeitet wie ein Auto-Save (Checkpoint) im Spiel. Sobald ein Meilenstein erreicht ist (Plan abgestimmt, Review eingearbeitet, Tests grün oder Sackgasse ausgeschlossen), speichert der Agent Stand und Gründe lokal unter `.agent-archive/`.

![Herkömmliche Sitzungen im Vergleich zu task-archive Meilenstein-Auto-Save](../assets/workflow-compare.png)

## So läuft eine sitzungsübergreifende Übergabe ab

1. **Planen und unterwegs sichern**: Bei `/plan` oder mehrstufigen Aufgaben legt der Agent einen Ordner unter `.agent-archive/tasks/YYYYMMDD_<slug>/` an, hält Ziele, Randbedingungen und Schritte in `TASK.md` fest, dokumentiert Änderungen und verworfene Wege in `CHANGELOG.md` und sammelt Berichte oder Screenshots in `evidence/`.
2. **Einfach schließen, wenn der Kontext driftet**: Wird der Chat unruhig oder wechselt die Priorität, schließt du ihn ohne Abschlusszusammenfassung. Der letzte Meilenstein liegt bereits auf der Platte.
3. **Automatischer Abruf in der nächsten Sitzung (oder im anderen Client)**: Öffnest du später denselben Arbeitsbereich, selbst in einem anderen Client, blendet das Plugin über `SessionStart` die offenen Aufgaben ein. Nenne einfach das betreffende Modul ohne Pfadangabe: Der Agent liest `TASK.md` und `CHANGELOG.md`, gleicht sie mit den aktuellen Dateien und dem Versionsstand ab, markiert die unterbrochene Sitzung als `superseded` und macht direkt weiter.

![Archivstruktur und automatischer SessionStart-Hinweis](../assets/session-handoff-preview.png)

Wenn `.agent-archive/` vorhanden ist, fügt das Plugin beim Start genau diese Zusammenfassung ein:

```text
[task-archive] Archiv gefunden unter `.agent-archive/` (1 aktive(s) Ziel(e), 2 aktiv/Entwurf/blockiert, 1 zu erledigen, 3 erledigt, 0 abgebrochen/archiviert).
Aktive Ziele:
- `20261201_auth-v2` [In Arbeit] (1/3 erledigt (1 aktiv, 1 zu erledigen); Auth; aktualisiert 2026-12-03): Authentifizierungssystem auf v2 umstellen
Offene Aufgaben:
- `20261201_auth-refresh` [In Arbeit] (Auth; PR#42; aktualisiert 2026-12-03): Refresh-Flow umgesetzt; Integrationstests offen
- `20261120_cache-eviction` [Entwurf (14 Tg. inaktiv)] (Storage; aktualisiert 2026-11-20): LRU-Speicherspitze unter Lastspitzen untersuchen
Vor dem Debuggen, Ändern oder Review eines zugehörigen Moduls `.agent-archive/INDEX.md` prüfen oder mit dem Skill `task-archive` frühere Notizen suchen; bei `/plan`, mehrstufigen oder review-intensiven Aufgaben ein Aufgabenarchiv an jedem Meilenstein anlegen oder aktualisieren.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Kernfunktionen

### 1. Automatischer Abruf pro Aufgabe ohne manuelles Erinnern

Manuelle Notizen scheitern daran, dass man zwei Tage später vergisst, sie mit `@` einzubinden. Mit dem Plugin lädt jede neue Sitzung nur eine knappe Liste offener Aufgaben statt dutzender erledigter Einträge. Sobald du ein Modul untersuchst, bearbeitest, entwirfst oder reviewst, prüft der Agent zuerst `.agent-archive/` (einschließlich früherer Entscheidungen abgeschlossener Aufgaben), verifiziert den aktuellen Stand und arbeitet weiter.

### 2. Kein Rauschen im Leerlauf, client- und sprachübergreifend portabel

Kurze Einzelfragen und Ein-Zeilen-Änderungen lösen kein Archiv aus; nur `/plan`, mehrstufige Arbeit, Reviews oder kleine Änderungen, die sich ausweiten, erzeugen oder aktualisieren Einträge. In Projekten ohne `.agent-archive/` beendet sich der `SessionStart`-Hook still mit `{}` und null Token-Kosten; Antigravity-Subagenten werden automatisch herausgefiltert.

Da jedes Archiv aus schlichtem Markdown und JSON im lokalen Arbeitsbereich besteht (standardmäßig außerhalb der Versionskontrolle), kannst du heute in Antigravity planen und morgen in Claude Code, Codex, WorkBuddy oder Cursor weitermachen. Vorlagen, Index, Diagnose und Hooks sind in 10 Sprachen integriert (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) und per `config.json` anpassbar.

### 3. Eingebaute Prüfung und Reparatur für Ziele, zu erledigende und abgeschlossene Aufgaben

Frei geschriebene KI-Notizen sammeln schnell tote Links, Temp-Pfade, vergessene Status und Formatfehler. `checkpoint` prüft bei jedem Meilenstein mit, und `doctor` auditiert das gesamte Archiv:

- Trennt klar zwischen **Langzeitzielen (`--type goal`)**, **Aufgaben im Status Zu erledigen (`--status todo`)**, aktiven Aufgaben und erledigten Archiven: Ziele und `todo`-Aufgaben lösen keine Inaktivitätswarnung aus, `INDEX.md` fasst automatisch den Fortschritt der Unteraufgaben aktiver Ziele zusammen; mit `checkpoint --decision / --ruled-out / --finding` lassen sich wichtige Entscheidungen, verworfene Ansätze und Zwischenerkenntnisse in einem Befehl festhalten und über `recall` modulbezogen aufgabenübergreifend abrufen; und beim Setzen auf `done` erscheint ein nicht blockierender Hinweis, falls in `TASK.md` noch nicht abgehakte `- [ ]`-Einträge stehen oder das Archiv knapp ausfällt.
- Meldet fehlerhafte `config.json` / `meta.json`, kaputte oder Backslash-Relativlinks, `/tmp` / `%TEMP%` und lokale absolute Pfade (Codeblöcke werden übersprungen) sowie Markdown-Regelverstöße (abschaltbar über `"markdown_lint": false`).
- Findet verwaiste oder zu große Dateien in `evidence/`, liegen gebliebene Aufgaben (Standard: 7 Tage), abgeschlossene Aufgaben mit noch aktiver Sitzung, Referenzen aus `TASK.md`, die in `meta.refs` fehlen, sowie aktive Ziele, deren gültige Unteraufgaben vollständig erledigt sind und die zum Abschluss geprüft werden können.
- Repariert gängige Probleme sicher per `doctor --fix` (mit `--dry-run`-Vorschau und optionalem `--prune-orphaned-evidence`) und hält große Archive mit `list`, `stats` und monatlicher `<details>`-Faltung in `INDEX.md` übersichtlich.

## Installation

Benötigt Python 3.8+ ohne Drittanbieter-Pakete. Beide Installationsarten nutzen dasselbe Kernskript.

Wenn du nicht manuell konfigurieren möchtest, füge diese GitHub-URL einfach in deinen KI-Agenten ein und lass ihn das vollständige Plugin anhand dieser README installieren.

### Option A: Vollständiges Plugin (Empfohlen, mit automatischem `SessionStart`-Hinweis)

Als Plugin installiert prüft jede neue Sitzung automatisch auf `.agent-archive/`:

- **Archiv vorhanden**: Injiziert eine kompakte Übersicht mit aktiven Zielen (bis zu 3, inkl. Unteraufgaben-Fortschritt), offenen Aufgaben (bis zu 8), Zählern für zu erledigende (`todo`) und erledigte/abgeschlossene Aufgaben sowie Hinweisen auf beschädigte Aufgabenordner, inklusive Git/SVN/Hg/Perforce/UE-Unterordner-Suche und Multi-Root-Workspaces. In Claude Code und Codex erinnert zusätzlich ein `PreCompact`-Hook vor der Kontextkomprimierung an das Sichern (noch nicht gestartete `todo`-Aufgaben werden automatisch ausgeschlossen).
- **Kein Archiv**: Beendet sich lautlos mit `{}` ohne Token-Verbrauch.

Einrichtung je Client:

| Client | Plugin-Einrichtung |
| :--- | :--- |
| **Antigravity** | Repository unter `~/.gemini/config/plugins/task-archive/` oder `<repo>/.agents/plugins/task-archive/` ablegen (nutzt `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skills/`). |
| **Claude Code / WorkBuddy** | Als Plugin-Marketplace hinzufügen (z. B. `/plugin marketplace add ichenpipi/task-archive` und danach `/plugin install task-archive@task-archive` in Claude Code) oder `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` registrieren (lädt `skills/` und `hooks/claude-codex-hooks.json`). |
| **Codex** | Dieses Repository über `.codex-plugin/plugin.json` als Codex-Plugin-Ordner installieren (lädt `skills/` und `hooks/claude-codex-hooks.json`). |
| **Cursor** | Über `.cursor-plugin/plugin.json` als Cursor-Plugin installieren (lädt `skills/` und `hooks/cursor-hooks.json`), oder Skill installieren (Option B), `setup-rules --target .cursor/rules/task-archive.mdc` ausführen und optional `.cursor/hooks.json` wie unten ergänzen. |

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

### Option B: Nur Skill (Leichtgewichtig, für jeden Agent mit `SKILL.md`-Unterstützung)

Mit der [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+) installieren:

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Oder kopiere `skills/task-archive/` (`SKILL.md`, `references/`, `scripts/` und `locales/`) in den Skill-Ordner deines Clients:

| Client | Projekt-Skill-Pfad | Globaler Skill-Pfad |
| :--- | :--- | :--- |
| Antigravity / Codex / allgemein | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` ist vollständig eigenständig und benötigt keine äußeren Plugin- oder Hook-Dateien.

### Installation prüfen

Ersetze `<skill directory>` durch deinen installierten `task-archive`-Skill-Ordner und `python` bei Bedarf durch `python3` oder `py -3`:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Nach der Installation musst du dir keine CLI-Flags merken. Arbeite einfach wie gewohnt mit `/plan`, Analysen oder Reviews weiter, der Agent sichert Meilensteine selbstständig. Für eine manuelle Sicherung erwähne einfach `task-archive` oder teste in einer neuen Sitzung:

> Prüfe `.agent-archive/` auf frühere Notizen zu diesem Modul oder lege ein Aufgabenarchiv an, bevor wir starten.

## Wie neue Sitzungen an frühere Arbeit denken

1. **Skill-Trigger (`SKILL.md`)**: Ohne Konfiguration. Greift, sobald `.agent-archive/` existiert und du Debuggen, Refactoring, Design oder Reviews startest; ignoriert kurze Einzelfragen.
2. **Geführte 2-Zeilen-Projektregel (`setup-rules`)**: Ideal für Skill-only. Fügt nach deiner Zustimmung einen verwalteten 2-Zeilen-Hinweis in HTML-Kommentarmarkern in `AGENTS.md`, `CLAUDE.md` oder `.cursor/rules/task-archive.mdc` ein (`--dry-run`, `--gitignore`, `--remove`).
3. **`SessionStart`-Hook (+ integrierte Regeln in Antigravity)**: Ideal für Plugin-Installationen. Zeigt offene Aufgaben automatisch beim Start jeder Sitzung, ohne Projektdateien zu ändern; Antigravity lädt zusätzlich `rules/AGENTS.md`.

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

Jeder Aufgabenordner bündelt alles, was für eine nahtlose Übergabe nötig ist:

- **`TASK.md`**: Lebende Hauptspezifikation mit Ziel, geprüftem Stand, Plan, Fortschritt, verworfenen Ansätzen und Prüfbefehlen.
- **`CHANGELOG.md`**: Chronologisches Protokoll von Planänderungen, Review-Anpassungen und Entscheidungsgründen.
- **`SESSIONS.md`**: Schlanker Index beteiligter Sitzungen (automatische Erkennung über Host-Umgebungsvariablen oder wiederverwendbare Fallback-ID `YYYYMMDD-<agent>-<6hex>`), ohne komplette Chat-Transkripte.
- **`evidence/`**: Gesicherte Berichte, Logs und Screenshots mit relativen Links, die auch nach dem Leeren von Temp-Ordnern funktionieren.

## CLI-Befehle

| Befehl | Funktion |
| :--- | :--- |
| `init` | Erstellt `tasks/YYYYMMDD_<slug>/` (mit `--type task\|goal` und `--status todo\|draft\|...`), legt Startdateien an, registriert optional die erste Sitzung und aktualisiert `INDEX.md` |
| `search` | Sucht Aufgaben nach Stichwort, `--module`, `--status`, `--type` oder `--ref` (durchsucht auch optionale migrierte Notizen in `tasks/<id>/legacy/*.md`, außer mit `--no-legacy`) |
| `recall` | Ruft strukturierte Entscheidungen, verworfene Ansätze und Kernerkenntnisse aufgabenübergreifend nach Stichwort, `--module`, `--kind decision\|ruled_out\|finding`, `--status` oder `--task` ab; unterstützt `--limit` und `--json` |
| `checkpoint` | Aktualisiert Status/Typ (`--type`), erfasst strukturierte Entscheidungen/verworfene Ansätze/Kernerkenntnisse (`--decision` / `--ruled-out` / `--finding`), Changelog (`--note` oder `--change-title`/`--change-summary`), automatisch erkannte Sitzungszusammenfassung, Nachweise, `TASK.md`-Header, Hinweise bei `done` (nicht abgehakte `- [ ]`-Einträge und knappes Archiv) sowie `INDEX.md` in einem Aufruf |
| `setup-rules` | Fügt die verwaltete 2-Zeilen-Erinnerung in `AGENTS.md`, `CLAUDE.md`, `.mdc` oder versteckten Regelordnern (`.claude/`, `.github/`, `.codex/`, `.agents/`) hinzu, aktualisiert oder entfernt sie sauber |
| `log-session` | Fügt eine Sitzungszeile hinzu oder aktualisiert sie; `--supersede-active` markiert alte aktive Sitzungen bei Übernahme |
| `log-change` | Hängt einen Iterations-/Review-Eintrag an `CHANGELOG.md` an, führt Referenzen zusammen, schreibt ihn optional per `--kind` für `recall` in `meta.json` mit und synchronisiert den `TASK.md`-Header |
| `collect` | Kopiert Berichte, Logs oder Screenshots nach `evidence/` und gibt relative Markdown-Links aus |
| `set-status` | Aktualisiert Status und Zusammenfassung, synchronisiert `TASK.md`-Header, schließt optional aktive Sitzungen und prüft Links, Markdown-Formatierung sowie Hinweise bei `done` (nicht abgehakte `- [ ]`-Einträge und knappes Archiv) |
| `doctor` | Prüft das Archiv (wiederholbares `--task` grenzt Prüfung und Reparatur auf bestimmte Aufgaben ein) auf ungültige `config.json`, Metadaten, Link-Risiken, Markdown-Formatierung, verwaiste/zu große Nachweise, veraltete Aufgaben, offene Sitzungen, nicht abgehakte Einträge bei erledigten Aufgaben und abschließbare Ziele (`--fix` / `--dry-run` repariert sicher; `--strict` beendet mit Code 1) |
| `index` | Erzeugt `<root>/INDEX.md` gruppiert nach aktiven Zielen, laufenden, zu erledigenden, erledigten und abgebrochenen/archivierten Aufgaben mit Inaktivitätsmarkern neu (mit `--save-config` zum Speichern von `--lang` / `--stale-days` / `--fold-after` in `config.json`) |
| `list` | Listet Aufgaben und Zielfortschritt mit Filtern `--active`, `--status`, `--type`, `--module`, `--parent`, `--limit` und `--json` |
| `stats` | Fasst aktive Ziele, Aufgabenzahlen nach Status/veraltet/fehlerhaft, Sitzungen, Module und Speicherverbrauch (`evidence/` & `legacy/`) zusammen (`--json` unterstützt) |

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
