<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Mémoire de tâches persistante pour agents IA — enregistrez plans, décisions et preuves à chaque jalon afin que toute nouvelle session reprenne exactement là où vous vous êtes arrêté.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | Français | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` enregistre plans, révisions, pointeurs de session et preuves de test dans `.agent-archive/` à chaque jalon naturel. Vous pouvez l'installer comme **Agent Skill autonome** ou comme **Plugin complet** (avec rappel automatique au démarrage dans Antigravity, Claude Code, Codex, WorkBuddy et Cursor).

## Pourquoi l'utiliser ?

Les vraies sessions IA se terminent rarement par un bilan propre. Quand le contexte dérive ou que les priorités changent, on ferme l'onglet et on ouvre un nouveau chat, en perdant les plans en cours, les pistes déjà écartées et les rapports stockés dans des dossiers temporaires.

`task-archive` règle trois irritants quotidiens :

1. **Fonctionne même si vous quittez en cours de session** : Écrit aux vrais jalons (plan validé, retours de revue corrigés, tests passés) sans attendre de commande de clôture. Lorsqu'une nouvelle session reprend la tâche, elle vérifie le code réel et marque l'ancienne session active comme `superseded`.
2. **Un dossier par tâche, sans liens temporaires cassés** : Regroupe spécification vivante (`TASK.md`), historique (`CHANGELOG.md`), index des sessions (`SESSIONS.md`) et rapports/captures (`evidence/`), et alerte si un document pointe encore vers `%TEMP%`, `/tmp` ou un fichier manquant.
3. **Les nouvelles sessions se souviennent du travail passé** : Maintient un `INDEX.md` racine (signalant les tâches `draft` / `in_progress` sans mise à jour depuis 7+ jours), propose une recherche rapide `search` et injecte automatiquement un résumé `SessionStart` en mode plugin.

## Aperçu concret

Lorsque vous ouvrez une nouvelle session dans un projet contenant `.agent-archive/`, le plugin injecte automatiquement ce résumé compact :

```text
[task-archive] Archive détectée dans `.agent-archive/` (2 en cours/brouillon/bloquées, 3 terminées, 0 abandonnées/archivées).
Tâches ouvertes :
- `20261201_auth-refresh` [En cours] (Auth; PR#42; mise à jour 2026-12-03): Flux de rafraîchissement implémenté ; tests d'intégration en attente
- `20261120_cache-eviction` [Brouillon (inactive 14j)] (Storage; mise à jour 2026-11-20): Analyser le pic mémoire LRU sous forte charge
Avant de déboguer, modifier ou relire un module lié, consultez `.agent-archive/INDEX.md` ou utilisez la skill `task-archive` pour rechercher les notes précédentes ; créez ou mettez à jour une archive à chaque jalon pour `/plan`, les tâches multi-étapes ou les revues.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Installation

Nécessite Python 3.8+ sans aucune dépendance externe. Les deux modes utilisent le même script principal.

### Option A : Skill seule (compatible avec tout agent prenant en charge `SKILL.md`)

Installation via [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+) :

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Ou copiez `skills/task-archive/` (`SKILL.md`, `scripts/` et `locales/`) dans le dossier de skills de votre client :

| Client | Chemin projet | Chemin global |
| :--- | :--- | :--- |
| Antigravity / Codex / générique | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` est entièrement autonome et ne dépend d'aucun fichier externe de plugin ou de hook.

### Option B : Plugin complet (ajoute le rappel automatique `SessionStart`)

Une fois installé comme plugin, chaque nouvelle session vérifie automatiquement la présence de `.agent-archive/` :

- **Archive trouvée** : injecte un résumé compact (jusqu'à 8 tâches ouvertes, décompte des tâches terminées/closes et alertes sur dossiers corrompus), avec prise en charge des sous-dossiers Git/SVN/Hg/Perforce/UE et des espaces de travail multi-racines.
- **Aucune archive** : retourne silencieusement `{}` sans consommer de tokens.

Configuration par client :

| Client | Configuration du plugin |
| :--- | :--- |
| **Antigravity** | Placez le dépôt dans `~/.gemini/config/plugins/task-archive/` ou `<repo>/.agents/plugins/task-archive/` (utilise `plugin.json`, `hooks.json`, `rules/AGENTS.md` et `skills/`). |
| **Claude Code / WorkBuddy** | Ajoutez ce dépôt comme marketplace de plugins (par ex. `/plugin marketplace add ichenpipi/task-archive` puis `/plugin install task-archive@task-archive` dans Claude Code) ou enregistrez `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (charge `skills/` et `hooks/claude-codex-hooks.json`). |
| **Codex** | Installez ce dépôt en tant que dossier plugin Codex via `.codex-plugin/plugin.json` (charge `skills/` et `hooks/claude-codex-hooks.json`). |
| **Cursor** | Installez le plugin via `.cursor-plugin/plugin.json` (charge `skills/` et `hooks/cursor-hooks.json`), ou installez la Skill (Option A) puis exécutez `setup-rules --target .cursor/rules/task-archive.mdc` pour activer le rappel permanent, avec `.cursor/hooks.json` en option ci-dessous. |

Exemple optionnel de `.cursor/hooks.json` (Cursor impose `"version": 1` et `"sessionStart"` en camelCase ; utilisez `python3` sur macOS/Linux si besoin et `/` ou `\\` dans les chemins JSON sous Windows) :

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

### Vérifier l'installation

Remplacez `<skill directory>` par votre dossier installé de la skill `task-archive`, et `python` par `python3` ou `py -3` selon votre environnement :

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Essayez ensuite dans une nouvelle session :

> Vérifie `.agent-archive/` pour des notes existantes sur ce module, ou crée une archive de tâche avant de commencer.

## Comment les nouvelles sessions retrouvent l'historique

1. **Déclencheur Skill (`SKILL.md`)** : Zéro configuration. Se déclenche dès que `.agent-archive/` existe avant un débogage, refactoring, design ou revue, tout en ignorant les questions rapides.
2. **Règle projet guidée sur 2 lignes (`setup-rules`)** : Idéal en mode Skill seule. Avec votre accord, ajoute un rappel géré de 2 lignes encadré par des marqueurs HTML dans `AGENTS.md`, `CLAUDE.md` ou `.cursor/rules/task-archive.mdc` (`--dry-run`, `--gitignore`, `--remove`).
3. **Hook `SessionStart` (+ règles intégrées sur Antigravity)** : Idéal en mode Plugin. Affiche automatiquement les tâches ouvertes au démarrage sans modifier les fichiers du projet ; Antigravity charge également `rules/AGENTS.md`.

## Points forts

- **Zéro dépendance** : Bibliothèque standard Python 3.8+ uniquement (`skills/task-archive/scripts/` et `hooks/session_start.py`).
- **Multilingue** : 10 langues intégrées (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) couvrant modèles, index, diagnostics, `setup-rules` et hooks `SessionStart`, avec langue par défaut dans `.agent-archive/config.json` et surcharges libres pour toute autre langue.
- **Une commande par jalon** : `checkpoint` met à jour le statut, complète `CHANGELOG.md`, actualise `SESSIONS.md`, copie les preuves dans `evidence/`, synchronise l'en-tête de `TASK.md`, vérifie les liens et le formatage Markdown et régénère `INDEX.md` en une seule exécution.
- **Fonctionne sans ID de session hôte** : Utilise l'ID fourni par le client lorsqu'il existe, ou génère un identifiant court (`YYYYMMDD-<agent>-<6hex>`) réutilisable dans la même session.
- **Audit global** : `doctor` (avec `--strict` pour sortir avec le code 1 en CI) repère les `config.json` invalides, métadonnées corrompues, liens relatifs cassés ou avec antislashs, chemins temporaires ou absolus locaux (hors blocs de code), problèmes de formatage Markdown (désactivable via `"markdown_lint": false`), tâches inactives et tâches closes ayant encore une session active.

## Structure d'une archive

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

## Commandes CLI

| Commande | Action |
| :--- | :--- |
| `init` | Crée `tasks/YYYYMMDD_<slug>/`, génère les fichiers initiaux, enregistre optionnellement une session initiale et met à jour `INDEX.md` |
| `search` | Recherche par mot-clé, `--module`, `--status` ou `--ref` (inclut les notes migrées en lecture seule dans `tasks/<id>/legacy/*.md` sauf avec `--no-legacy`) |
| `checkpoint` | Met à jour statut, changelog (`--note` ou `--change-title`/`--change-summary`), résumé de session autodétecté, preuves, en-tête `TASK.md` et `INDEX.md` en une commande |
| `setup-rules` | Ajoute, met à jour ou retire proprement la règle de rappel gérée sur 2 lignes dans `AGENTS.md`, `CLAUDE.md`, `.mdc` ou dossiers cachés de règles (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Ajoute ou met à jour une ligne de session ; ajoutez `--supersede-active` lors d'une reprise |
| `log-change` | Ajoute une note d'itération/revue dans `CHANGELOG.md`, fusionne les références et synchronise l'en-tête `TASK.md` |
| `collect` | Copie rapports, logs ou captures dans `evidence/` et affiche les liens Markdown relatifs |
| `set-status` | Met à jour statut et résumé, synchronise l'en-tête `TASK.md`, clôt optionnellement les sessions actives et contrôle les liens et le formatage Markdown |
| `doctor` | Audite toute l'archive (`config.json`, métadonnées, risques de liens, formatage Markdown, preuves orphelines ou volumineuses, tâches inactives, sessions non closes ; `--fix` / `--dry-run` répare sûrement ; `--strict` retourne 1) |
| `index` | Reconstruit `<root>/INDEX.md` avec indicateurs d'inactivité (utilisez `--save-config` pour enregistrer `--lang` / `--stale-days` / `--fold-after` dans `config.json`) |
| `list` | Liste les tâches avec les filtres `--active`, `--status`, `--module`, `--parent`, `--limit` et `--json` |
| `stats` | Résume le nombre de tâches, sessions, modules et l'espace disque (`evidence/` et `legacy/`), avec `--json` |

## Libellés de langue personnalisés (`config.json`)

Codes intégrés : `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (les balises régionales comme `fr-CA`, `zh-HK` ou `pt-BR` sont normalisées automatiquement).

Pour ajouter une autre langue ou personnaliser des libellés, modifiez `.agent-archive/config.json` :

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

Toute clé absente de `overrides.<lang>` conserve la traduction intégrée de cette langue (ou retombe sur l'anglais par défaut pour une langue personnalisée). Consultez `LOCALES["en"]` dans `skills/task-archive/scripts/task_archive.py` pour la liste complète des clés.

## Sécurité et anonymisation

Gardez `.agent-archive/` hors du contrôle de version (ex. Git) sauf souhait explicite de partage, et supprimez toujours clés API, jetons, mots de passe, clés privées et données personnelles sensibles avant d'écrire ou de collecter des logs.

## Lancer les tests

```sh
python -B -m unittest discover -s tests -v
```

## Licence

Licence MIT. Voir [LICENSE](../LICENSE).
