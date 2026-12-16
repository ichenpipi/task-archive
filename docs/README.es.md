<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Memoria persistente de tareas para agentes de IA: guarda planes, decisiones y evidencia en cada hito para que cualquier nueva sesión retome el trabajo justo donde lo dejaste.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | Español | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` guarda planes, revisiones, punteros de sesión y evidencia de pruebas en `.agent-archive/` en cada hito natural. Puedes instalarlo como **Agent Skill independiente** o como **Plugin completo** (con recordatorio automático al inicio de sesión en Antigravity, Claude Code, Codex, WorkBuddy y Cursor).

## ¿Qué problema resuelve?

Las sesiones reales con IA rara vez terminan con un resumen ordenado. Cuando el contexto se desvía o cambian las prioridades, cierras la pestaña y abres un chat nuevo, perdiendo planes a medio hacer, enfoques descartados e informes guardados en carpetas temporales.

`task-archive` resuelve tres problemas cotidianos:

1. **Funciona aunque abandones la sesión a mitad de camino**: Escribe en hitos reales (plan acordado, observaciones de revisión resueltas, pruebas aprobadas) en lugar de esperar un cierre manual. Al retomar en una nueva sesión, verifica el código actual y marca la sesión anterior como `superseded`.
2. **Una carpeta por tarea, sin enlaces temporales rotos**: Mantiene juntos la especificación viva (`TASK.md`), el historial (`CHANGELOG.md`), el índice de sesiones (`SESSIONS.md`) y los informes o capturas (`evidence/`), y avisa si algún documento aún apunta a `%TEMP%`, `/tmp` o archivos inexistentes.
3. **Las nuevas sesiones recuerdan el trabajo previo**: Mantiene un `INDEX.md` raíz (señalando tareas en `draft` o `in_progress` sin cambios durante 7+ días), ofrece búsqueda rápida (`search`) e inyecta un resumen automático de `SessionStart` cuando se instala como plugin.

## Cómo se ve en la práctica

Al abrir una nueva sesión en un proyecto que tiene `.agent-archive/`, el plugin inyecta automáticamente este resumen compacto:

```text
[task-archive] Archivo detectado en `.agent-archive/` (2 activas/borrador/bloqueadas, 3 completadas, 0 abandonadas/archivadas).
Tareas abiertas:
- `20261201_auth-refresh` [En progreso] (Auth; PR#42; actualizada 2026-12-03): Flujo de refresco implementado; faltan pruebas de integración
- `20261120_cache-eviction` [Borrador (inactiva 14d)] (Storage; actualizada 2026-11-20): Investigar pico de memoria LRU bajo carga repentina
Antes de depurar, editar o revisar un módulo relacionado, consulta `.agent-archive/INDEX.md` o usa la skill `task-archive` para buscar notas previas; crea o actualiza un archivo de tarea en cada hito para `/plan`, tareas por etapas o revisiones.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Instalación

Requiere Python 3.8+ sin dependencias externas. Ambos modos usan el mismo script principal.

### Opción A: Solo Skill (compatible con cualquier agente que soporte `SKILL.md`)

Instala con [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

O copia `skills/task-archive/` (`SKILL.md`, `scripts/` y `locales/`) en la carpeta de skills de tu cliente:

| Cliente | Ruta de skill del proyecto | Ruta global de skill |
| :--- | :--- | :--- |
| Antigravity / Codex / genérico | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` es totalmente autocontenido y no depende de archivos externos de plugin o hooks.

### Opción B: Plugin completo (añade recordatorio automático en `SessionStart`)

Al instalarlo como plugin, cada nueva sesión comprueba automáticamente si existe `.agent-archive/`:

- **Archivo encontrado**: inyecta un resumen compacto (hasta 8 tareas abiertas, conteo de completadas/cerradas y avisos de carpetas dañadas), con soporte para subdirectorios Git/SVN/Hg/Perforce/UE y espacios de trabajo multirraíz.
- **Sin archivo**: finaliza silenciosamente con `{}` y cero consumo de tokens.

Configuración por cliente:

| Cliente | Configuración del plugin |
| :--- | :--- |
| **Antigravity** | Coloca el repositorio en `~/.gemini/config/plugins/task-archive/` o `<repo>/.agents/plugins/task-archive/` (usa `plugin.json`, `hooks.json`, `rules/AGENTS.md` y `skills/`). |
| **Claude Code / WorkBuddy** | Añade este repositorio como marketplace de plugins (por ejemplo, `/plugin marketplace add ichenpipi/task-archive` y luego `/plugin install task-archive@task-archive` en Claude Code) o registra `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (carga `skills/` y `hooks/claude-codex-hooks.json`). |
| **Codex** | Instala este repositorio como directorio de plugin de Codex usando `.codex-plugin/plugin.json` (carga `skills/` y `hooks/claude-codex-hooks.json`). |
| **Cursor** | Instala el plugin mediante `.cursor-plugin/plugin.json` (carga `skills/` y `hooks/cursor-hooks.json`), o instala la Skill (Opción A) y ejecuta `setup-rules --target .cursor/rules/task-archive.mdc` para activar la regla siempre activa, con `.cursor/hooks.json` opcional abajo. |

Ejemplo opcional de `.cursor/hooks.json` (Cursor exige `"version": 1` y `"sessionStart"` en camelCase; usa `python3` en macOS/Linux si hace falta y `/` o `\\` en rutas JSON de Windows):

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

### Verifica la instalación

Reemplaza `<skill directory>` por tu carpeta instalada de `task-archive` y usa `python3` o `py -3` si es necesario en tu sistema:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Luego prueba en una sesión nueva:

> Revisa `.agent-archive/` en busca de notas previas sobre este módulo, o crea un archivo de tarea antes de empezar.

## Cómo recuerdan las nuevas sesiones el trabajo previo

1. **Activación por Skill (`SKILL.md`)**: Sin configuración. Se activa cuando existe `.agent-archive/` y comienzas a depurar, refactorizar, diseñar o revisar, ignorando preguntas rápidas de un turno.
2. **Regla guiada de 2 líneas (`setup-rules`)**: Ideal para instalaciones solo Skill. Con tu aprobación, inserta un recordatorio gestionado de 2 líneas con marcadores HTML en `AGENTS.md`, `CLAUDE.md` o `.cursor/rules/task-archive.mdc` (soporta `--dry-run`, `--gitignore` y `--remove`).
3. **Hook `SessionStart` (+ reglas incluidas en Antigravity)**: Ideal para instalaciones de Plugin. Muestra las tareas abiertas automáticamente al iniciar cada sesión sin editar archivos del proyecto; Antigravity además carga `rules/AGENTS.md` de serie.

## Características principales

- **Cero dependencias**: Solo biblioteca estándar de Python 3.8+ (`skills/task-archive/scripts/` y `hooks/session_start.py`).
- **En tu idioma**: Incluye 10 idiomas integrados (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) en plantillas, índice, diagnósticos, `setup-rules` y hooks `SessionStart`, con idioma por defecto en `.agent-archive/config.json` y sobrescritura personalizada para cualquier otro idioma.
- **Un comando por hito**: `checkpoint` actualiza estado, añade entrada en `CHANGELOG.md`, actualiza `SESSIONS.md`, copia evidencia en `evidence/`, sincroniza la cabecera de `TASK.md`, revisa enlaces y formato Markdown y regenera `INDEX.md` en una sola llamada.
- **Funciona sin ID de sesión del cliente**: Usa el ID real si el cliente lo expone, o genera uno corto (`YYYYMMDD-<agent>-<6hex>`) reutilizable durante la misma sesión.
- **Auditoría completa**: `doctor` (con `--strict` para código de salida 1 en CI) detecta `config.json` inválido, metadatos dañados, enlaces relativos rotos o con barras invertidas, rutas temporales o locales absolutas (omitiendo bloques de código), problemas de formato Markdown (configurable con `"markdown_lint": false`), tareas inactivas y tareas cerradas con sesiones aún activas.

## Estructura del archivo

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

## Comandos CLI

| Comando | Descripción |
| :--- | :--- |
| `init` | Crea `tasks/YYYYMMDD_<slug>/`, genera los archivos iniciales, registra opcionalmente la sesión inicial y actualiza `INDEX.md` |
| `search` | Busca tareas por palabra clave, `--module`, `--status` o `--ref` (incluye notas migradas opcionales en `tasks/<id>/legacy/*.md` salvo con `--no-legacy`) |
| `checkpoint` | Actualiza estado, changelog (`--note` o `--change-title`/`--change-summary`), resumen de sesión autodetectado, evidencia, cabecera de `TASK.md` e `INDEX.md` en una llamada |
| `setup-rules` | Añade, actualiza o elimina limpiamente la regla gestionada de 2 líneas en `AGENTS.md`, `CLAUDE.md`, `.mdc` o carpetas ocultas de reglas (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Añade o actualiza una fila de sesión; usa `--supersede-active` al relevar una tarea interrumpida |
| `log-change` | Añade una nota de iteración o revisión a `CHANGELOG.md`, fusiona referencias y sincroniza la cabecera de `TASK.md` |
| `collect` | Copia informes, logs o capturas a `evidence/` e imprime enlaces Markdown relativos |
| `set-status` | Actualiza estado y resumen, sincroniza la cabecera de `TASK.md`, cierra sesiones activas opcionalmente y revisa enlaces y formato Markdown |
| `doctor` | Audita todo el archivo por `config.json` o metadatos inválidos, riesgos de enlaces, formato Markdown, evidencias huérfanas o sobredimensionadas, tareas estancadas y sesiones abiertas (`--fix` / `--dry-run` repara de forma segura; `--strict` sale con código 1) |
| `index` | Regenera `<root>/INDEX.md` con marcas de inactividad (usa `--save-config` para guardar `--lang` / `--stale-days` / `--fold-after` en `config.json`) |
| `list` | Lista tareas con filtros `--active`, `--status`, `--module`, `--parent`, `--limit` y salida `--json` |
| `stats` | Resume conteos de tareas, sesiones, módulos y uso de disco (`evidence/` y `legacy/`), con soporte `--json` |

## Etiquetas de idioma personalizadas (`config.json`)

Códigos de idioma integrados: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (las etiquetas regionales como `es-MX`, `zh-HK` o `pt-BR` se normalizan automáticamente).

Para añadir otro idioma o personalizar textos, edita `.agent-archive/config.json`:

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

Cualquier clave omitida en `overrides.<lang>` conserva la traducción integrada de ese idioma (o vuelve al inglés por defecto en idiomas personalizados). Consulta `LOCALES["en"]` en `skills/task-archive/scripts/task_archive.py` para ver todas las claves disponibles.

## Seguridad y redacción de secretos

Mantén `.agent-archive/` fuera del control de versiones (por ejemplo, Git) salvo que quieras compartirlo explícitamente, y elimina siempre claves API, tokens, contraseñas, claves privadas y datos personales sensibles antes de escribir documentos o recopilar logs.

## Ejecutar pruebas

```sh
python -B -m unittest discover -s tests -v
```

## Licencia

Licencia MIT. Consulta [LICENSE](../LICENSE).
