<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Memória persistente de tarefas para agentes de IA — registre planos, decisões e evidências em cada marco para que qualquer nova sessão retome o trabalho exatamente de onde você parou.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | Português | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

O `task-archive` salva planos, revisões, ponteiros de sessão e evidências de teste em `.agent-archive/` a cada marco natural. Você pode instalá-lo como **Agent Skill independente** ou como **Plugin completo** (com lembrete automático ao iniciar sessão no Antigravity, Claude Code, Codex, WorkBuddy e Cursor).

## Por que usar?

Sessões reais com IA raramente terminam com um resumo caprichado. Quando o contexto desvia ou as prioridades mudam, você fecha a aba e abre um novo chat, perdendo planos inacabados, abordagens já descartadas e relatórios salvos em pastas temporárias.

O `task-archive` resolve três dores do dia a dia:

1. **Funciona mesmo se você sair no meio da sessão**: Grava em marcos reais (plano aprovado, ajustes de review aplicados, testes aprovados) em vez de esperar um pedido de encerramento. Quando uma nova sessão retoma a tarefa, verifica o código atual e marca a sessão anterior como `superseded`.
2. **Uma pasta por tarefa, sem links temporários quebrados**: Mantém juntos a especificação viva (`TASK.md`), o histórico (`CHANGELOG.md`), o índice de sessões (`SESSIONS.md`) e relatórios/capturas (`evidence/`), avisando se algum documento ainda apontar para `%TEMP%`, `/tmp` ou arquivos inexistentes.
3. **Novas sessões lembram do trabalho anterior**: Mantém um `INDEX.md` na raiz (sinalizando tarefas `draft` / `in_progress` sem atualização há 7+ dias), oferece busca rápida (`search`) e injeta um resumo automático de `SessionStart` no modo plugin.

## Como aparece na prática

Ao abrir uma nova sessão em um projeto com `.agent-archive/`, o plugin injeta automaticamente este resumo compacto:

```text
[task-archive] Arquivo detectado em `.agent-archive/` (2 em andamento/rascunho/bloqueadas, 3 concluídas, 0 abandonadas/arquivadas).
Tarefas abertas:
- `20261201_auth-refresh` [Em andamento] (Auth; PR#42; atualizada 2026-12-03): Fluxo de refresh implementado; testes de integração pendentes
- `20261120_cache-eviction` [Rascunho (parada há 14d)] (Storage; atualizada 2026-11-20): Investigar pico de memória LRU sob rajadas de carga
Antes de depurar, editar ou revisar um módulo relacionado, verifique `.agent-archive/INDEX.md` ou use a skill `task-archive` para buscar notas anteriores; crie ou atualize um arquivo de tarefa a cada marco para `/plan`, tarefas em etapas ou revisões.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Instalação

Requer Python 3.8+ sem pacotes de terceiros. Ambos os modos usam o mesmo script principal.

### Opção A: Somente Skill (funciona em qualquer agente compatível com `SKILL.md`)

Instale via [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Ou copie `skills/task-archive/` (`SKILL.md`, `scripts/` e `locales/`) para a pasta de skills do seu cliente:

| Cliente | Caminho da skill no projeto | Caminho global da skill |
| :--- | :--- | :--- |
| Antigravity / Codex / genérico | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` é totalmente autocontido e não depende de nenhum arquivo externo de plugin ou hook.

### Opção B: Plugin completo (adiciona lembrete automático no `SessionStart`)

Instalado como plugin, cada nova sessão verifica automaticamente a existência de `.agent-archive/`:

- **Arquivo encontrado**: injeta um resumo compacto (até 8 tarefas abertas, contagens de concluídas/encerradas e alertas de pastas corrompidas), com suporte a subdiretórios Git/SVN/Hg/Perforce/UE e workspaces multirraiz.
- **Nenhum arquivo**: sai silenciosamente com `{}` e custo zero de tokens.

Configuração por cliente:

| Cliente | Configuração do plugin |
| :--- | :--- |
| **Antigravity** | Coloque o repositório em `~/.gemini/config/plugins/task-archive/` ou `<repo>/.agents/plugins/task-archive/` (usa `plugin.json`, `hooks.json`, `rules/AGENTS.md` e `skills/`). |
| **Claude Code / WorkBuddy** | Adicione este repositório como marketplace de plugins (ex.: `/plugin marketplace add ichenpipi/task-archive` e depois `/plugin install task-archive@task-archive` no Claude Code) ou registre `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (carrega `skills/` e `hooks/claude-codex-hooks.json`). |
| **Codex** | Instale este repositório como diretório de plugin Codex usando `.codex-plugin/plugin.json` (carrega `skills/` e `hooks/claude-codex-hooks.json`). |
| **Cursor** | Instale como plugin Cursor via `.cursor-plugin/plugin.json` (carrega `skills/` e `hooks/cursor-hooks.json`), ou instale a Skill (Opção A) e execute `setup-rules --target .cursor/rules/task-archive.mdc` para ativar a regra permanente, com `.cursor/hooks.json` opcional abaixo. |

Exemplo opcional de `.cursor/hooks.json` (o Cursor exige `"version": 1` e `"sessionStart"` em camelCase; use `python3` no macOS/Linux se necessário e `/` ou `\\` em caminhos JSON no Windows):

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

### Verificar a instalação

Substitua `<skill directory>` pela pasta instalada da skill `task-archive` e `python` por `python3` ou `py -3` se necessário:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Depois teste em uma nova sessão:

> Verifique se há notas anteriores em `.agent-archive/` sobre este módulo ou crie um arquivo de tarefa antes de começarmos.

## Como novas sessões lembram do trabalho passado

1. **Gatilho da Skill (`SKILL.md`)**: Zero configuração. Ativa quando `.agent-archive/` existe antes de depurar, refatorar, projetar ou revisar, ignorando perguntas rápidas.
2. **Regra de projeto guiada de 2 linhas (`setup-rules`)**: Ideal para instalações somente Skill. Com sua aprovação, adiciona um lembrete gerenciado de 2 linhas envolvido por marcadores HTML em `AGENTS.md`, `CLAUDE.md` ou `.cursor/rules/task-archive.mdc` (`--dry-run`, `--gitignore`, `--remove`).
3. **Hook `SessionStart` (+ regras integradas no Antigravity)**: Ideal para instalações de Plugin. Mostra tarefas abertas automaticamente ao iniciar cada sessão sem editar arquivos do projeto; o Antigravity também carrega `rules/AGENTS.md`.

## Recursos principais

- **Zero dependências**: Apenas biblioteca padrão do Python 3.8+ (`skills/task-archive/scripts/` e `hooks/session_start.py`).
- **No seu idioma**: Inclui 10 idiomas nativos (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`) cobrindo modelos, índices, diagnósticos, `setup-rules` e hooks `SessionStart`, com padrão por repositório em `.agent-archive/config.json` e personalização para qualquer outro idioma.
- **Um comando por marco**: `checkpoint` atualiza status, acrescenta `CHANGELOG.md`, atualiza `SESSIONS.md`, copia arquivos para `evidence/`, sincroniza o cabeçalho de `TASK.md`, verifica links e formatação Markdown e reconstrói `INDEX.md` em uma única chamada.
- **Funciona sem ID de sessão do host**: Usa o ID real quando o cliente expõe, ou gera um ID curto (`YYYYMMDD-<agent>-<6hex>`) reutilizável na mesma sessão.
- **Auditoria completa**: `doctor` (com `--strict` para sair com código 1 em CI) detecta `config.json` inválido, metadados quebrados, links relativos mortos ou com barras invertidas, caminhos temporários ou absolutos locais (pulando blocos de código), problemas de formatação Markdown (desativável com `"markdown_lint": false`), tarefas paradas e tarefas encerradas que ainda possuem sessões ativas.

## Estrutura do arquivo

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

| Comando | O que faz |
| :--- | :--- |
| `init` | Cria `tasks/YYYYMMDD_<slug>/`, escreve arquivos iniciais, registra opcionalmente a sessão inicial e atualiza `INDEX.md` |
| `search` | Busca tarefas por palavra-chave, `--module`, `--status` ou `--ref` (inclui notas migradas somente leitura em `tasks/<id>/legacy/*.md`, exceto com `--no-legacy`) |
| `checkpoint` | Atualiza status, changelog (`--note` ou `--change-title`/`--change-summary`), resumo de sessão autodetectado, evidências, cabeçalho de `TASK.md` e `INDEX.md` de uma vez |
| `setup-rules` | Adiciona, atualiza ou remove de forma limpa a regra gerenciada de 2 linhas em `AGENTS.md`, `CLAUDE.md`, `.mdc` ou pastas ocultas de regras (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Adiciona ou atualiza uma linha de sessão; use `--supersede-active` ao assumir uma tarefa interrompida |
| `log-change` | Acrescenta uma nota de iteração/review ao `CHANGELOG.md`, mescla referências e sincroniza o cabeçalho de `TASK.md` |
| `collect` | Copia relatórios, logs ou capturas para `evidence/` e imprime links Markdown relativos |
| `set-status` | Atualiza status e resumo, sincroniza o cabeçalho de `TASK.md`, encerra sessões ativas opcionalmente e checa links e formatação Markdown |
| `doctor` | Audita todo o arquivo em busca de `config.json` ou metadados inválidos, riscos de link, formatação Markdown, evidências órfãs ou grandes, tarefas paradas e sessões não encerradas (`--fix` / `--dry-run` repara com segurança; `--strict` retorna 1) |
| `index` | Reconstrói `<root>/INDEX.md` com marcadores de inatividade (use `--save-config` para salvar `--lang` / `--stale-days` / `--fold-after` em `config.json`) |
| `list` | Lista tarefas com filtros `--active`, `--status`, `--module`, `--parent`, `--limit` e saída `--json` |
| `stats` | Resume contagens de tarefas, sessões, módulos e uso de disco (`evidence/` e `legacy/`), com `--json` |

## Rótulos de idioma personalizados (`config.json`)

Códigos de idioma integrados: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (tags regionais como `pt-BR`, `zh-HK` ou `ja-JP` são normalizadas automaticamente).

Para adicionar outro idioma ou personalizar textos, edite `.agent-archive/config.json`:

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

Qualquer chave omitida em `overrides.<lang>` mantém a tradução nativa desse idioma (ou volta ao inglês padrão no caso de idiomas personalizados). Veja `LOCALES["en"]` em `skills/task-archive/scripts/task_archive.py` para a lista completa de chaves.

## Segurança e remoção de segredos

Mantenha `.agent-archive/` fora do controle de versão (ex.: Git), salvo se desejar compartilhá-lo explicitamente, e sempre remova chaves de API, tokens, senhas, chaves privadas e dados pessoais sensíveis antes de gravar documentos ou coletar logs.

## Executar testes

```sh
python -B -m unittest discover -s tests -v
```

## Licença

Licença MIT. Consulte [LICENSE](../LICENSE).
