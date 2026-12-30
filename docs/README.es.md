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

`task-archive` guarda planes, historial de revisiones, punteros de sesión y evidencia de verificación en una carpeta local `.agent-archive/` en cada hito natural. Puedes instalarlo como **Plugin completo** (recomendado, con recordatorio automático al inicio en Antigravity, Claude Code, Codex, WorkBuddy y Cursor) o como **Agent Skill independiente**.

## Por qué la compactación y la memoria integradas no bastan

Al avanzar en tareas de varios pasos con un agente de IA, casi siempre ocurre lo mismo: la conversación se alarga y pierde foco, o te interrumpe otra prioridad. Casi nunca te detienes a pedir un resumen final; cierras la pestaña y abres un chat nuevo. El plan acordado, las restricciones descubiertas y los informes en carpetas temporales se pierden, y la siguiente sesión vuelve a tropezar con los mismos callejones sin salida de ayer.

Las funciones integradas de cada cliente cubren capas distintas:

- **Compactación de contexto (`Compact`)**: Funciona como un acta de reunión. Suele conservar qué archivos cambiaron, pero pierde por qué se descartó un enfoque o qué limitación rompió el primer intento.
- **Memoria global**: Sirve para preferencias entre proyectos (idioma, formato, estilo), no para guardar el plan por fases, las dependencias y las capturas de verificación de una tarea concreta.
- **Paneles integrados de Plan o Artifacts**: Quedan atados a una sesión o a un solo cliente. Si cambias de chat o pasas de Antigravity a Claude Code, Codex o Cursor, el contexto se queda atrás.

> **Idea clave: trata cada turno como si pudiera ser el último de la sesión.**

`task-archive` funciona como el autoguardado (checkpoints) de un videojuego. Al llegar a un hito (plan acordado, revisión aplicada, pruebas superadas o vía descartada), el agente guarda el estado y las decisiones en `.agent-archive/` dentro de tu espacio de trabajo.

![Sesiones tradicionales frente al autoguardado por hitos de task-archive](../assets/workflow-compare.png)

## Cómo funciona un relevo real entre sesiones

1. **Planifica y guarda sobre la marcha**: Durante `/plan` o tareas por fases, el agente crea una carpeta en `.agent-archive/tasks/YYYYMMDD_<slug>/`, anota objetivos, restricciones y pasos en `TASK.md`, registra cambios y caminos descartados en `CHANGELOG.md` y copia informes o capturas en `evidence/`.
2. **Cierra el chat cuando pierda foco**: Si el contexto se vuelve ruidoso o cambia tu prioridad, ciérralo sin pedir resumen. El último hito ya está guardado en disco.
3. **Recuperación automática en la siguiente sesión (o en otro cliente)**: Al volver al proyecto, incluso desde otro cliente con el Plugin instalado, `SessionStart` inyecta un resumen breve de las tareas abiertas. Menciona el módulo sin indicar ninguna ruta: el agente lee `TASK.md` y `CHANGELOG.md`, comprueba el estado actual del proyecto antes de actuar, marca la sesión interrumpida como `superseded` y continúa.

![Estructura del archivo y recordatorio automático en SessionStart](../assets/session-handoff-preview.png)

Este es el resumen exacto que añade el Plugin al detectar `.agent-archive/`:

```text
[task-archive] Archivo detectado en `.agent-archive/` (1 objetivo(s) activo(s), 2 activas/borrador/bloqueadas, 1 por hacer, 3 completadas, 0 abandonadas/archivadas).
Objetivos activos:
- `20261201_auth-v2` [En progreso] (1/3 completadas (1 en progreso, 1 por hacer); Auth; actualizada 2026-12-03): Completar la actualización de autenticación v2
Tareas abiertas:
- `20261201_auth-refresh` [En progreso] (Auth; PR#42; actualizada 2026-12-03): Flujo de refresco implementado; faltan pruebas de integración
- `20261120_cache-eviction` [Borrador (inactiva 14d)] (Storage; actualizada 2026-11-20): Investigar pico de memoria LRU bajo carga repentina
Antes de depurar, editar o revisar un módulo relacionado, consulta `.agent-archive/INDEX.md` o usa la skill `task-archive` para buscar notas previas; crea o actualiza un archivo de tarea en cada hito para `/plan`, tareas por etapas o revisiones.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Características principales

### 1. Recuperación automática por tarea sin recordatorios manuales

Las notas manuales fallan cuando olvidas mencionarlas con `@` dos días después. Con el Plugin, cada nueva sesión carga solo un resumen compacto de tareas abiertas sin llenar el contexto con decenas de tareas cerradas. Al depurar, editar, diseñar o revisar un módulo, el agente consulta primero `.agent-archive/` (incluidas decisiones de tareas ya completadas), verifica el estado actual y continúa.

### 2. Cero ruido en reposo, portátil entre clientes e idiomas

Las preguntas puntuales y pequeños retoques no activan el archivo; solo `/plan`, trabajo por fases, ciclos de revisión o ediciones que crecen en varias rondas crean o actualizan un archivo. En proyectos sin `.agent-archive/`, el hook `SessionStart` termina en silencio con `{}` y cero tokens, y los subagentes de Antigravity se filtran automáticamente.

Como cada archivo es Markdown y JSON local (fuera del control de versiones por defecto), puedes planificar hoy en Antigravity y terminar mañana en Claude Code, Codex, WorkBuddy o Cursor. Plantillas, índices, diagnósticos y hooks vienen en 10 idiomas (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) y se pueden personalizar en `config.json`.

### 3. Comprobaciones y correcciones integradas para objetivos, tareas por hacer y archivos completados

Las notas libres escritas por IA acumulan enlaces rotos, rutas temporales, estados obsoletos y formato desordenado. `checkpoint` valida cada guardado y `doctor` audita todo el archivo:

- Distingue **objetivos a largo plazo (`--type goal`)**, **tareas por hacer (`--status todo`)**, tareas activas y archivos completados: ni los objetivos ni las tareas por hacer generan alertas de inactividad, `INDEX.md` resume automáticamente el progreso de las subtareas de cada objetivo activo; permite registrar en un solo comando decisiones clave, intentos descartados y hallazgos intermedios con `checkpoint --decision / --ruled-out / --finding` y recuperarlos entre tareas por módulo con `recall`; y marcar una tarea como `done` muestra un aviso no bloqueante si aún quedan elementos `- [ ]` sin marcar en `TASK.md` o si el registro parece escaso.
- Detecta `config.json` o `meta.json` inválidos, enlaces rotos o con barras invertidas, rutas `/tmp`, `%TEMP%` y rutas absolutas locales (ignorando bloques de código) y errores de formato Markdown (desactivable con `"markdown_lint": false`).
- Localiza archivos huérfanos o demasiado grandes en `evidence/`, tareas estancadas sin cambios (7 días por defecto), tareas cerradas con sesiones aún activas, referencias citadas en `TASK.md` que faltan en `meta.refs` y objetivos activos cuyas subtareas vigentes ya están completadas y pueden evaluarse para cierre.
- Repara problemas comunes de forma segura con `doctor --fix` (con vista previa `--dry-run` y `--prune-orphaned-evidence` opcional) y mantiene ordenados los archivos grandes mediante `list`, `stats` y plegado mensual `<details>` en `INDEX.md`.

## Instalación

Requiere Python 3.8+ sin dependencias externas. Ambos modos usan el mismo script principal.

Si prefieres no configurar nada a mano, pega la URL de este repositorio en tu agente de IA y pídele que instale el Plugin completo siguiendo este README.

### Opción A: Plugin completo (Recomendado, añade recordatorio automático en `SessionStart`)

Al instalarlo como plugin, cada nueva sesión comprueba automáticamente si existe `.agent-archive/`:

- **Archivo encontrado**: inyecta un resumen compacto con objetivos activos (hasta 3, con progreso de subtareas), tareas abiertas (hasta 8), conteos de tareas por hacer y completadas/cerradas, y avisos de carpetas dañadas, con soporte para subdirectorios Git/SVN/Hg/Perforce/UE y espacios de trabajo multirraíz. En Claude Code y Codex también incluye un hook `PreCompact` que recuerda guardar con checkpoint antes de compactar el contexto (excluyendo automáticamente las tareas `todo` aún no iniciadas).
- **Sin archivo**: finaliza silenciosamente con `{}` y cero consumo de tokens.

Configuración por cliente:

| Cliente | Configuración del plugin |
| :--- | :--- |
| **Antigravity** | Coloca el repositorio en `~/.gemini/config/plugins/task-archive/` o `<repo>/.agents/plugins/task-archive/` (usa `plugin.json`, `hooks.json`, `rules/AGENTS.md` y `skills/`). |
| **Claude Code / WorkBuddy** | Añade este repositorio como marketplace de plugins (por ejemplo, `/plugin marketplace add ichenpipi/task-archive` y luego `/plugin install task-archive@task-archive` en Claude Code) o registra `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (carga `skills/` y `hooks/claude-codex-hooks.json`). |
| **Codex** | Instala este repositorio como directorio de plugin de Codex usando `.codex-plugin/plugin.json` (carga `skills/` y `hooks/claude-codex-hooks.json`). |
| **Cursor** | Instala el plugin mediante `.cursor-plugin/plugin.json` (carga `skills/` y `hooks/cursor-hooks.json`), o instala la Skill (Opción B) y ejecuta `setup-rules --target .cursor/rules/task-archive.mdc` para activar la regla siempre activa, con `.cursor/hooks.json` opcional abajo. |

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

### Opción B: Solo Skill (Ligero, compatible con cualquier agente que soporte `SKILL.md`)

Instala con [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

O copia `skills/task-archive/` (`SKILL.md`, `references/`, `scripts/` y `locales/`) en la carpeta de skills de tu cliente:

| Cliente | Ruta de skill del proyecto | Ruta global de skill |
| :--- | :--- | :--- |
| Antigravity / Codex / genérico | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` es totalmente autocontenido y no depende de archivos externos de plugin o hooks.

### Verifica la instalación

Reemplaza `<skill directory>` por tu carpeta instalada de `task-archive` y usa `python3` o `py -3` si es necesario en tu sistema:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Una vez instalado no necesitas memorizar flags de CLI. Sigue trabajando con normalidad con `/plan`, depuración o revisiones y el agente guardará hitos automáticamente. Si quieres guardar manualmente en cualquier momento, menciona `task-archive` o prueba esto en una nueva sesión:

> Revisa `.agent-archive/` en busca de notas previas sobre este módulo, o crea un archivo de tarea antes de empezar.

## Cómo recuerdan las nuevas sesiones el trabajo previo

1. **Activación por Skill (`SKILL.md`)**: Sin configuración. Se activa cuando existe `.agent-archive/` y comienzas a depurar, refactorizar, diseñar o revisar, ignorando preguntas rápidas de un turno.
2. **Regla guiada de 2 líneas (`setup-rules`)**: Ideal para instalaciones solo Skill. Con tu aprobación, inserta un recordatorio gestionado de 2 líneas con marcadores HTML en `AGENTS.md`, `CLAUDE.md` o `.cursor/rules/task-archive.mdc` (soporta `--dry-run`, `--gitignore` y `--remove`).
3. **Hook `SessionStart` (+ reglas incluidas en Antigravity)**: Ideal para instalaciones de Plugin. Muestra las tareas abiertas automáticamente al iniciar cada sesión sin editar archivos del proyecto; Antigravity además carga `rules/AGENTS.md` de serie.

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

Cada carpeta de tarea reúne todo lo necesario para retomar el trabajo en frío:

- **`TASK.md`**: Documento vivo con objetivos, contexto verificado, plan, progreso actual, enfoques descartados y comandos de verificación.
- **`CHANGELOG.md`**: Registro cronológico de revisiones del plan, ajustes tras feedback y motivos de cada decisión.
- **`SESSIONS.md`**: Índice ligero de sesiones participantes (detecta variables de entorno del cliente o genera un ID reutilizable `YYYYMMDD-<agent>-<6hex>`), sin volcar transcripciones completas.
- **`evidence/`**: Informes, registros y capturas vinculados mediante rutas relativas para que nada se rompa al limpiar carpetas temporales.

## Comandos CLI

| Comando | Descripción |
| :--- | :--- |
| `init` | Crea `tasks/YYYYMMDD_<slug>/` (con `--type task\|goal` y `--status todo\|draft\|...`), genera los archivos iniciales, registra opcionalmente la sesión inicial y actualiza `INDEX.md` |
| `search` | Busca tareas por palabra clave, `--module`, `--status`, `--type` o `--ref` (incluye notas migradas opcionales en `tasks/<id>/legacy/*.md` salvo con `--no-legacy`) |
| `recall` | Recupera decisiones estructuradas, intentos descartados y hallazgos clave en todas las tareas filtrando por palabra clave, `--module`, `--kind decision\|ruled_out\|finding`, `--status` o `--task`, con soporte para `--limit` y `--json` |
| `checkpoint` | Actualiza estado o tipo (`--type`), registra rápidamente decisiones estructuradas/intentos descartados/hallazgos clave (`--decision` / `--ruled-out` / `--finding`), changelog (`--note` o `--change-title`/`--change-summary`), resumen de sesión autodetectado, evidencia, cabecera de `TASK.md`, comprobación al pasar a `done` de elementos `- [ ]` sin marcar o registros escasos e `INDEX.md` en una llamada |
| `setup-rules` | Añade, actualiza o elimina limpiamente la regla gestionada de 2 líneas en `AGENTS.md`, `CLAUDE.md`, `.mdc` o carpetas ocultas de reglas (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Añade o actualiza una fila de sesión; usa `--supersede-active` al relevar una tarea interrumpida |
| `log-change` | Añade una nota de iteración o revisión a `CHANGELOG.md`, fusiona referencias, escribe opcionalmente en `meta.json` mediante `--kind` para consultas con `recall` y sincroniza la cabecera de `TASK.md` |
| `collect` | Copia informes, logs o capturas a `evidence/` e imprime enlaces Markdown relativos |
| `set-status` | Actualiza estado y resumen, sincroniza la cabecera de `TASK.md`, cierra sesiones activas opcionalmente y revisa enlaces, formato Markdown y los avisos al pasar a `done` de elementos `- [ ]` sin marcar o registros escasos |
| `doctor` | Audita el archivo (usa `--task` repetible para limitar la auditoría y las reparaciones a tareas específicas) por `config.json` o metadatos inválidos, riesgos de enlaces, formato Markdown, evidencias huérfanas o sobredimensionadas, tareas estancadas, sesiones abiertas, elementos sin marcar en tareas `done` y objetivos listos para cerrar (`--fix` / `--dry-run` repara de forma segura; `--strict` sale con código 1) |
| `index` | Regenera `<root>/INDEX.md` agrupado por objetivos activos, en curso, por hacer, completadas y abandonadas/archivadas con marcas de inactividad (usa `--save-config` para guardar `--lang` / `--stale-days` / `--fold-after` en `config.json`) |
| `list` | Lista tareas y progreso de objetivos con filtros `--active`, `--status`, `--type`, `--module`, `--parent`, `--limit` y salida `--json` |
| `stats` | Resume objetivos activos, conteos de tareas por estado/estancadas/dañadas, sesiones, módulos y uso de disco (`evidence/` y `legacy/`), con soporte `--json` |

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
