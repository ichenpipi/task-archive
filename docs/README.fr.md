<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Mémoire de tâches persistante pour agents IA : enregistrez plans, décisions et preuves à chaque jalon afin que toute nouvelle session reprenne exactement là où vous vous êtes arrêté.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | Français | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` enregistre plans, historique des révisions, pointeurs de session et preuves de vérification dans un dossier local `.agent-archive/` à chaque jalon naturel. Vous pouvez l'installer en **Plugin complet** (recommandé, avec rappel automatique au démarrage sur Antigravity, Claude Code, Codex, WorkBuddy et Cursor) ou en **Agent Skill autonome**.

## Pourquoi la compaction et la mémoire intégrées ne suffisent pas

Sur une tâche en plusieurs étapes avec un agent IA, deux situations reviennent sans cesse : la conversation s'allonge et dérive, ou une autre priorité vous interrompt. La plupart du temps, vous fermez l'onglet et ouvrez un nouveau chat sans demander de bilan. Le plan validé, les contraintes découvertes et les rapports laissés dans des dossiers temporaires disparaissent, et la session suivante retombe dans les mêmes impasses qu'hier.

Les fonctions natives des clients couvrent chacune un besoin différent :

- **Compaction du contexte (`Compact`)** : Ressemble à un compte rendu de réunion. Elle garde généralement la liste des fichiers modifiés, tout en perdant les raisons d'un rejet ou la contrainte qui a fait échouer la première piste.
- **Mémoire globale** : Pratique pour vos préférences transverses (langue, style), mais inadaptée au plan par étapes, aux dépendances et aux captures de vérification d'une tâche précise.
- **Panneaux Plan ou Artifact intégrés** : Liés à une session ou à un seul client. Changez de chat ou passez d'Antigravity à Claude Code, Codex ou Cursor, et le contexte reste bloqué.

> **Idée clé : traitez chaque tour comme s'il pouvait être le dernier de la session.**

`task-archive` fonctionne comme une sauvegarde automatique (checkpoint) dans un jeu. Dès qu'un jalon est atteint (plan validé, revue intégrée, tests réussis ou impasse écartée), l'agent enregistre l'état et les décisions dans `.agent-archive/` au sein de votre espace de travail.

![Sessions classiques contre sauvegarde automatique par jalons task-archive](../assets/workflow-compare.png)

## Comment se déroule une reprise entre sessions

1. **Planifier et sauvegarder en continu** : Lors d'un `/plan` ou d'une tâche en plusieurs étapes, l'agent crée un dossier dans `.agent-archive/tasks/YYYYMMDD_<slug>/`, note objectifs, contraintes et étapes dans `TASK.md`, consigne les révisions et pistes écartées dans `CHANGELOG.md`, et copie rapports ou captures dans `evidence/`.
2. **Fermer le chat sans résumé forcé** : Si le contexte dérive ou que vous changez de sujet, fermez la session telle quelle. Le dernier jalon est déjà sur disque.
3. **Rappel automatique dans la session suivante (ou un autre client)** : Ouvrez un nouveau chat dans le même projet, même depuis un autre client équipé du Plugin : `SessionStart` injecte un bref résumé des tâches ouvertes. Mentionnez simplement le module sans donner de chemin : l'agent lit `TASK.md` et `CHANGELOG.md`, vérifie l'état actuel des fichiers avant d'agir, marque la session interrompue comme `superseded` et reprend le fil.

![Structure de l'archive et rappel automatique SessionStart](../assets/session-handoff-preview.png)

Voici le résumé exact ajouté par le Plugin lorsqu'un dossier `.agent-archive/` est présent :

```text
[task-archive] Archive détectée dans `.agent-archive/` (1 objectif(s) actif(s), 2 en cours/brouillon/bloquées, 1 à faire, 3 terminées, 0 abandonnées/archivées).
Objectifs actifs :
- `20261201_auth-v2` [En cours] (1/3 terminées (1 en cours, 1 à faire); Auth; mise à jour 2026-12-03): Finaliser la migration d'authentification v2
Tâches ouvertes :
- `20261201_auth-refresh` [En cours] (Auth; PR#42; mise à jour 2026-12-03): Flux de rafraîchissement implémenté ; tests d'intégration en attente
- `20261120_cache-eviction` [Brouillon (inactive 14j)] (Storage; mise à jour 2026-11-20): Analyser le pic mémoire LRU sous forte charge
Avant de déboguer, modifier ou relire un module lié, consultez `.agent-archive/INDEX.md` ou utilisez la skill `task-archive` pour rechercher les notes précédentes ; créez ou mettez à jour une archive à chaque jalon pour `/plan`, les tâches multi-étapes ou les revues.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Fonctionnalités clés

### 1. Rappel automatique par tâche sans mention manuelle

Les notes manuelles échouent dès qu'on oublie de les citer avec `@` deux jours plus tard. Avec le Plugin, chaque nouvelle session charge uniquement une courte liste de tâches ouvertes au lieu d'injecter des dizaines de tâches terminées. Dès que vous déboguez, modifiez, concevez ou relisez un module, l'agent consulte d'abord `.agent-archive/` (y compris les décisions de tâches terminées), vérifie l'état réel et poursuit.

### 2. Silencieux au repos, portable entre clients et langues

Les questions ponctuelles et micro-retouches ne déclenchent rien ; seuls `/plan`, le travail par étapes, les cycles de revue ou les ajustements qui s'étendent créent ou mettent à jour une archive. Dans un projet sans `.agent-archive/`, le hook `SessionStart` renvoie `{}` en silence avec zéro token consommé, et les sous-agents Antigravity sont filtrés automatiquement.

Chaque archive étant composée de simple Markdown et JSON en local (hors gestion de versions par défaut), vous pouvez planifier dans Antigravity aujourd'hui et terminer dans Claude Code, Codex, WorkBuddy ou Cursor demain. Modèles, index, diagnostics et hooks sont fournis en 10 langues (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) et personnalisables via `config.json`.

### 3. Vérifications et réparations intégrées pour les objectifs, tâches à faire et archives terminées

Des notes IA libres accumulent vite liens morts, chemins temporaires, statuts figés et erreurs de mise en forme. `checkpoint` vérifie chaque sauvegarde et `doctor` audite toute l'archive :

- Distingue **objectifs à long terme (`--type goal`)**, **tâches à faire (`--status todo`)**, tâches actives et archives terminées : les objectifs et tâches à faire ne déclenchent pas d'alerte d'inactivité, `INDEX.md` agrège automatiquement l'avancement des sous-tâches de chaque objectif actif ; `checkpoint --decision / --ruled-out / --finding` permet d'enregistrer en une commande décisions clés, pistes écartées et constats intermédiaires, puis de les rappeler par module sur l'ensemble des tâches via `recall` ; et le passage au statut `done` affiche un rappel non bloquant si des cases `- [ ]` restent non cochées dans `TASK.md` ou si l'archive semble succincte.
- Signale les `config.json` / `meta.json` invalides, les liens cassés ou avec antislashs, les chemins `/tmp`, `%TEMP%` et chemins absolus locaux (hors blocs de code), ainsi que les erreurs Markdown (désactivable via `"markdown_lint": false`).
- Repère les fichiers orphelins ou trop lourds dans `evidence/`, les tâches inactives au-delà du seuil (7 jours par défaut), les tâches closes gardant une session active, les références citées dans `TASK.md` absentes de `meta.refs`, ainsi que les objectifs actifs dont toutes les sous-tâches valides sont terminées et qui peuvent être évalués pour clôture.
- Répare sereinement les défauts courants avec `doctor --fix` (aperçu `--dry-run` et option `--prune-orphaned-evidence`), et garde les archives volumineuses lisibles grâce à `list`, `stats` et au pliage mensuel `<details>` dans `INDEX.md`.

## Installation

Nécessite Python 3.8+ sans aucune dépendance externe. Les deux modes utilisent le même script principal.

Si vous préférez éviter la configuration manuelle, collez simplement l'URL GitHub de ce dépôt dans votre agent IA et demandez-lui d'installer le Plugin complet en suivant ce README.

### Option A : Plugin complet (Recommandé, ajoute le rappel automatique `SessionStart`)

Une fois installé comme plugin, chaque nouvelle session vérifie automatiquement la présence de `.agent-archive/` :

- **Archive trouvée** : injecte un résumé compact incluant les objectifs actifs (jusqu'à 3, avec avancement des sous-tâches), les tâches ouvertes (jusqu'à 8), les compteurs à faire et terminées/closes ainsi que les alertes sur dossiers corrompus, avec prise en charge des sous-dossiers Git/SVN/Hg/Perforce/UE et des espaces de travail multi-racines. Dans Claude Code et Codex, un hook `PreCompact` rappelle également de sauvegarder avant la compaction du contexte (en excluant automatiquement les tâches `todo` non démarrées).
- **Aucune archive** : retourne silencieusement `{}` sans consommer de tokens.

Configuration par client :

| Client | Configuration du plugin |
| :--- | :--- |
| **Antigravity** | Placez le dépôt dans `~/.gemini/config/plugins/task-archive/` ou `<repo>/.agents/plugins/task-archive/` (utilise `plugin.json`, `hooks.json`, `rules/AGENTS.md` et `skills/`). |
| **Claude Code / WorkBuddy** | Ajoutez ce dépôt comme marketplace de plugins (par ex. `/plugin marketplace add ichenpipi/task-archive` puis `/plugin install task-archive@task-archive` dans Claude Code) ou enregistrez `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (charge `skills/` et `hooks/claude-codex-hooks.json`). |
| **Codex** | Installez ce dépôt en tant que dossier plugin Codex via `.codex-plugin/plugin.json` (charge `skills/` et `hooks/claude-codex-hooks.json`). |
| **Cursor** | Installez le plugin via `.cursor-plugin/plugin.json` (charge `skills/` et `hooks/cursor-hooks.json`), ou installez la Skill (Option B) puis exécutez `setup-rules --target .cursor/rules/task-archive.mdc` pour activer le rappel permanent, avec `.cursor/hooks.json` en option ci-dessous. |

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

### Option B : Skill seule (Léger, compatible avec tout agent prenant en charge `SKILL.md`)

Installation via [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+) :

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Ou copiez `skills/task-archive/` (`SKILL.md`, `references/`, `scripts/` et `locales/`) dans le dossier de skills de votre client :

| Client | Chemin projet | Chemin global |
| :--- | :--- | :--- |
| Antigravity / Codex / générique | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` est entièrement autonome et ne dépend d'aucun fichier externe de plugin ou de hook.

### Vérifier l'installation

Remplacez `<skill directory>` par votre dossier installé de la skill `task-archive`, et `python` par `python3` ou `py -3` selon votre environnement :

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Une fois installé, inutile de mémoriser les options CLI. Continuez à travailler normalement avec `/plan`, vos analyses ou vos revues : l'agent sauvegarde à chaque jalon. Pour enregistrer manuellement à tout moment, mentionnez `task-archive` ou essayez dans une nouvelle session :

> Vérifie `.agent-archive/` pour des notes existantes sur ce module, ou crée une archive de tâche avant de commencer.

## Comment les nouvelles sessions retrouvent l'historique

1. **Déclencheur Skill (`SKILL.md`)** : Zéro configuration. Se déclenche dès que `.agent-archive/` existe avant un débogage, refactoring, design ou revue, tout en ignorant les questions rapides.
2. **Règle projet guidée sur 2 lignes (`setup-rules`)** : Idéal en mode Skill seule. Avec votre accord, ajoute un rappel géré de 2 lignes encadré par des marqueurs HTML dans `AGENTS.md`, `CLAUDE.md` ou `.cursor/rules/task-archive.mdc` (`--dry-run`, `--gitignore`, `--remove`).
3. **Hook `SessionStart` (+ règles intégrées sur Antigravity)** : Idéal en mode Plugin. Affiche automatiquement les tâches ouvertes au démarrage sans modifier les fichiers du projet ; Antigravity charge également `rules/AGENTS.md`.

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

Chaque dossier de tâche rassemble tout ce qu'il faut pour une reprise à froid :

- **`TASK.md`** : Spécification vivante regroupant objectifs, contexte vérifié, plan, avancement, pistes écartées et commandes de vérification.
- **`CHANGELOG.md`** : Journal chronologique des révisions du plan, corrections de revue et raisons des décisions.
- **`SESSIONS.md`** : Index léger des sessions (détecté automatiquement via les variables d'environnement hôtes, ou identifiant réutilisable `YYYYMMDD-<agent>-<6hex>`), sans copier les transcriptions complètes.
- **`evidence/`** : Rapports, journaux et captures référencés par chemins relatifs afin d'éviter tout lien mort après nettoyage des dossiers temporaires.

## Commandes CLI

| Commande | Action |
| :--- | :--- |
| `init` | Crée `tasks/YYYYMMDD_<slug>/` (avec `--type task\|goal` et `--status todo\|draft\|...`), génère les fichiers initiaux, enregistre optionnellement une session initiale et met à jour `INDEX.md` |
| `search` | Recherche par mot-clé, `--module`, `--status`, `--type` ou `--ref` (inclut les notes migrées en lecture seule dans `tasks/<id>/legacy/*.md` sauf avec `--no-legacy`) |
| `recall` | Rappelle les décisions structurées, pistes écartées et constats clés sur l'ensemble des tâches par mot-clé, `--module`, `--kind decision\|ruled_out\|finding`, `--status` ou `--task`, avec prise en charge de `--limit` et `--json` |
| `checkpoint` | Met à jour statut/type (`--type`), consigne les décisions structurées/pistes écartées/constats clés (`--decision` / `--ruled-out` / `--finding`), changelog (`--note` ou `--change-title`/`--change-summary`), résumé de session autodétecté, preuves, en-tête `TASK.md`, vérifications au passage à `done` (cases `- [ ]` non cochées et archive succincte) et `INDEX.md` en une commande |
| `setup-rules` | Ajoute, met à jour ou retire proprement la règle de rappel gérée sur 2 lignes dans `AGENTS.md`, `CLAUDE.md`, `.mdc` ou dossiers cachés de règles (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Ajoute ou met à jour une ligne de session ; ajoutez `--supersede-active` lors d'une reprise |
| `log-change` | Ajoute une note d'itération/revue dans `CHANGELOG.md`, fusionne les références, enregistre optionnellement dans `meta.json` via `--kind` pour `recall` et synchronise l'en-tête `TASK.md` |
| `collect` | Copie rapports, logs ou captures dans `evidence/` et affiche les liens Markdown relatifs |
| `set-status` | Met à jour statut et résumé, synchronise l'en-tête `TASK.md`, clôt optionnellement les sessions actives et contrôle les liens, le formatage Markdown ainsi que les rappels en `done` (cases `- [ ]` non cochées et archive succincte) |
| `doctor` | Audite l'archive (`--task` répétable pour limiter l'audit et les réparations à des tâches précises) : `config.json`, métadonnées, risques de liens, formatage Markdown, preuves orphelines ou volumineuses, tâches inactives, sessions non closes, cases non cochées dans les tâches `done` et objectifs prêts à clôturer (`--fix` / `--dry-run` répare sûrement ; `--strict` retourne 1) |
| `index` | Reconstruit `<root>/INDEX.md` groupé par objectifs actifs, tâches en cours, à faire, terminées et abandonnées/archivées avec indicateurs d'inactivité (utilisez `--save-config` pour enregistrer `--lang` / `--stale-days` / `--fold-after` dans `config.json`) |
| `list` | Liste les tâches et l'avancement des objectifs avec les filtres `--active`, `--status`, `--type`, `--module`, `--parent`, `--limit` et `--json` |
| `stats` | Résume les objectifs actifs, les compteurs de tâches par statut/inactives/malformées, les sessions, les modules et l'espace disque (`evidence/` et `legacy/`), avec `--json` |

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
