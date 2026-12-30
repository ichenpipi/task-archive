<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

Memória persistente de tarefas para agentes de IA: registre planos, decisões e evidências em cada marco para que qualquer nova sessão retome o trabalho exatamente de onde você parou.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | Português | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

O `task-archive` salva planos, histórico de revisões, ponteiros de sessão e evidências de verificação em uma pasta local `.agent-archive/` a cada marco natural. Você pode instalá-lo como **Plugin completo** (recomendado, com lembrete automático ao iniciar no Antigravity, Claude Code, Codex, WorkBuddy e Cursor) ou como **Agent Skill independente**.

## Por que compactação e memória nativas não bastam

Ao avançar em tarefas de várias etapas com um agente de IA, duas situações acontecem o tempo todo: a conversa fica longa e perde o foco, ou outra prioridade interrompe você. Quase nunca paramos para pedir um resumo final; fechamos a aba e abrimos um novo chat. O plano combinado, as restrições descobertas e os relatórios em pastas temporárias somem, e a próxima sessão repete exatamente os becos sem saída já descartados ontem.

Os recursos nativos dos clientes cobrem camadas diferentes:

- **Compactação de contexto (`Compact`)**: Funciona como ata de reunião. Costuma preservar quais arquivos mudaram, mas perde por que uma abordagem foi descartada ou qual restrição quebrou a primeira tentativa.
- **Memória global**: Serve bem para preferências entre projetos (idioma, formato, estilo), mas não é o lugar para o plano por etapas, dependências e capturas de verificação de uma tarefa específica.
- **Painéis nativos de Plan ou Artifact**: Ficam presos a uma sessão ou a um único cliente. Troque de chat ou saia do Antigravity para Claude Code, Codex ou Cursor, e o contexto fica para trás.

> **Ideia central: trate cada turno como se pudesse ser o último da sessão.**

O `task-archive` funciona como o salvamento automático (checkpoint) de um jogo. Ao atingir um marco (plano fechado, revisão aplicada, testes aprovados ou caminho descartado), o agente salva estado e decisões em `.agent-archive/` dentro do seu workspace.

![Sessões tradicionais versus salvamento automático por marcos do task-archive](../assets/workflow-compare.png)

## Como funciona a passagem entre sessões

1. **Planeje e salve no caminho**: Durante `/plan` ou tarefas em etapas, o agente cria uma pasta em `.agent-archive/tasks/YYYYMMDD_<slug>/`, registra objetivos, restrições e passos em `TASK.md`, anota revisões e caminhos descartados em `CHANGELOG.md` e copia relatórios ou capturas para `evidence/`.
2. **Feche o chat quando perder o foco**: Se o contexto ficar poluído ou surgir outra demanda, feche sem pedir resumo. O último marco já está salvo em disco.
3. **Retomada automática na próxima sessão (ou em outro cliente)**: Ao abrir o mesmo projeto depois, mesmo em outro cliente com o Plugin instalado, o `SessionStart` injeta um resumo curto das tarefas abertas. Basta mencionar o módulo sem citar caminhos: o agente lê `TASK.md` e `CHANGELOG.md`, confere os arquivos atuais antes de agir, marca a sessão interrompida como `superseded` e continua.

![Estrutura do arquivo e lembrete automático no SessionStart](../assets/session-handoff-preview.png)

Este é o resumo exato adicionado pelo Plugin quando `.agent-archive/` existe:

```text
[task-archive] Arquivo detectado em `.agent-archive/` (1 objetivo(s) ativo(s), 2 em andamento/rascunho/bloqueadas, 1 a fazer, 3 concluídas, 0 abandonadas/arquivadas).
Objetivos ativos:
- `20261201_auth-v2` [Em andamento] (1/3 concluídas (1 em andamento, 1 a fazer); Auth; atualizada 2026-12-03): Concluir atualização da autenticação v2
Tarefas abertas:
- `20261201_auth-refresh` [Em andamento] (Auth; PR#42; atualizada 2026-12-03): Fluxo de refresh implementado; testes de integração pendentes
- `20261120_cache-eviction` [Rascunho (parada há 14d)] (Storage; atualizada 2026-11-20): Investigar pico de memória LRU sob rajadas de carga
Antes de depurar, editar ou revisar um módulo relacionado, verifique `.agent-archive/INDEX.md` ou use a skill `task-archive` para buscar notas anteriores; crie ou atualize um arquivo de tarefa a cada marco para `/plan`, tarefas em etapas ou revisões.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## Recursos principais

### 1. Retomada automática por tarefa sem lembretes manuais

Anotações manuais falham assim que você esquece de mencioná-las com `@` dois dias depois. Com o Plugin, cada nova sessão carrega apenas uma lista curta de tarefas abertas em vez de despejar dezenas de tarefas concluídas no contexto. Ao depurar, editar, projetar ou revisar um módulo, o agente consulta `.agent-archive/` primeiro (incluindo decisões de tarefas concluídas), verifica o estado atual e prossegue.

### 2. Zero ruído em repouso, portátil entre clientes e idiomas

Perguntas rápidas e pequenos ajustes não acionam o arquivamento; apenas `/plan`, trabalho em etapas, revisões ou edições que crescem em várias rodadas criam ou atualizam o arquivo. Em projetos sem `.agent-archive/`, o hook `SessionStart` sai em silêncio com `{}` e zero tokens, e subagentes do Antigravity são filtrados automaticamente.

Como tudo fica em Markdown e JSON locais no workspace (fora do controle de versão por padrão), você pode planejar hoje no Antigravity e concluir amanhã no Claude Code, Codex, WorkBuddy ou Cursor. Modelos, índices, diagnósticos e hooks vêm em 10 idiomas (`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`), personalizáveis via `config.json`.

### 3. Verificação e reparo integrados para objetivos, itens a fazer e arquivos concluídos

Notas livres feitas por IA acumulam links quebrados, caminhos temporários, status desatualizados e formatação irregular. O `checkpoint` valida cada marco e o `doctor` audita o arquivo inteiro:

- Separa claramente **objetivos de longo prazo (`--type goal`)**, **tarefas a fazer (`--status todo`)**, tarefas ativas e arquivos concluídos: objetivos e itens a fazer não disparam alertas de inatividade, o `INDEX.md` resume automaticamente o progresso das subtarefas dos objetivos ativos; permite registrar em um comando decisões-chave, tentativas descartadas e conclusões intermediárias com `checkpoint --decision / --ruled-out / --finding` e recuperá-las entre tarefas por módulo via `recall`; e marcar como `done` exibe um aviso não bloqueante caso ainda restem itens `- [ ]` desmarcados em `TASK.md` ou o registro pareça conciso demais.
- Aponta `config.json` / `meta.json` inválidos, links quebrados ou com barra invertida, caminhos `/tmp`, `%TEMP%` e absolutos locais (ignorando blocos de código), além de violações de Markdown (desativável com `"markdown_lint": false`).
- Identifica arquivos órfãos ou grandes demais em `evidence/`, tarefas paradas além do limite (padrão: 7 dias), tarefas fechadas ainda com sessão ativa, referências citadas em `TASK.md` ausentes em `meta.refs`, bem como objetivos ativos cujas subtarefas válidas já foram todas concluídas e podem ser avaliados para encerramento.
- Corrige problemas comuns com segurança via `doctor --fix` (com prévia `--dry-run` e `--prune-orphaned-evidence` opcional) e mantém arquivos extensos organizados com `list`, `stats` e recolhimento mensal `<details>` em `INDEX.md`.

## Instalação

Requer Python 3.8+ sem pacotes de terceiros. Ambos os modos usam o mesmo script principal.

Se preferir não configurar manualmente, cole a URL deste repositório no seu agente de IA e peça para ele instalar o Plugin completo seguindo este README.

### Opção A: Plugin completo (Recomendado, adiciona lembrete automático no `SessionStart`)

Instalado como plugin, cada nova sessão verifica automaticamente a existência de `.agent-archive/`:

- **Arquivo encontrado**: injeta um resumo compacto com objetivos ativos (até 3, com progresso de subtarefas), tarefas abertas (até 8), contagens de tarefas a fazer e concluídas/encerradas e alertas de pastas corrompidas, com suporte a subdiretórios Git/SVN/Hg/Perforce/UE e workspaces multirraiz. No Claude Code e no Codex, um hook `PreCompact` também lembra de salvar antes da compactação de contexto (excluindo automaticamente tarefas `todo` ainda não iniciadas).
- **Nenhum arquivo**: sai silenciosamente com `{}` e custo zero de tokens.

Configuração por cliente:

| Cliente | Configuração do plugin |
| :--- | :--- |
| **Antigravity** | Coloque o repositório em `~/.gemini/config/plugins/task-archive/` ou `<repo>/.agents/plugins/task-archive/` (usa `plugin.json`, `hooks.json`, `rules/AGENTS.md` e `skills/`). |
| **Claude Code / WorkBuddy** | Adicione este repositório como marketplace de plugins (ex.: `/plugin marketplace add ichenpipi/task-archive` e depois `/plugin install task-archive@task-archive` no Claude Code) ou registre `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` (carrega `skills/` e `hooks/claude-codex-hooks.json`). |
| **Codex** | Instale este repositório como diretório de plugin Codex usando `.codex-plugin/plugin.json` (carrega `skills/` e `hooks/claude-codex-hooks.json`). |
| **Cursor** | Instale como plugin Cursor via `.cursor-plugin/plugin.json` (carrega `skills/` e `hooks/cursor-hooks.json`), ou instale a Skill (Opção B) e execute `setup-rules --target .cursor/rules/task-archive.mdc` para ativar a regra permanente, com `.cursor/hooks.json` opcional abaixo. |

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

### Opção B: Somente Skill (Leve, funciona em qualquer agente compatível com `SKILL.md`)

Instale via [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) (Node.js 22.20+):

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

Ou copie `skills/task-archive/` (`SKILL.md`, `references/`, `scripts/` e `locales/`) para a pasta de skills do seu cliente:

| Cliente | Caminho da skill no projeto | Caminho global da skill |
| :--- | :--- | :--- |
| Antigravity / Codex / genérico | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` é totalmente autocontido e não depende de nenhum arquivo externo de plugin ou hook.

### Verificar a instalação

Substitua `<skill directory>` pela pasta instalada da skill `task-archive` e `python` por `python3` ou `py -3` se necessário:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

Depois de instalar, não precisa decorar flags de CLI. Continue trabalhando normalmente com `/plan`, depuração ou revisões e o agente salvará os marcos sozinho. Para salvar manualmente a qualquer hora, mencione `task-archive` ou teste em uma nova sessão:

> Verifique se há notas anteriores em `.agent-archive/` sobre este módulo ou crie um arquivo de tarefa antes de começarmos.

## Como novas sessões lembram do trabalho passado

1. **Gatilho da Skill (`SKILL.md`)**: Zero configuração. Ativa quando `.agent-archive/` existe antes de depurar, refatorar, projetar ou revisar, ignorando perguntas rápidas.
2. **Regra de projeto guiada de 2 linhas (`setup-rules`)**: Ideal para instalações somente Skill. Com sua aprovação, adiciona um lembrete gerenciado de 2 linhas envolvido por marcadores HTML em `AGENTS.md`, `CLAUDE.md` ou `.cursor/rules/task-archive.mdc` (`--dry-run`, `--gitignore`, `--remove`).
3. **Hook `SessionStart` (+ regras integradas no Antigravity)**: Ideal para instalações de Plugin. Mostra tarefas abertas automaticamente ao iniciar cada sessão sem editar arquivos do projeto; o Antigravity também carrega `rules/AGENTS.md`.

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

Cada pasta de tarefa reúne tudo o que é preciso para retomar o trabalho do zero:

- **`TASK.md`**: Documento vivo com objetivos, contexto verificado, plano, progresso atual, abordagens descartadas e comandos de verificação.
- **`CHANGELOG.md`**: Registro cronológico de mudanças de plano, ajustes de revisão e motivos de cada decisão.
- **`SESSIONS.md`**: Índice leve das sessões envolvidas (detecta variáveis de ambiente do cliente ou gera um ID reutilizável `YYYYMMDD-<agent>-<6hex>`), sem copiar transcrições inteiras.
- **`evidence/`**: Relatórios, logs e capturas referenciados por caminhos relativos para nada quebrar quando pastas temporárias forem limpas.

## Comandos CLI

| Comando | O que faz |
| :--- | :--- |
| `init` | Cria `tasks/YYYYMMDD_<slug>/` (com `--type task\|goal` e `--status todo\|draft\|...`), escreve arquivos iniciais, registra opcionalmente a sessão inicial e atualiza `INDEX.md` |
| `search` | Busca tarefas por palavra-chave, `--module`, `--status`, `--type` ou `--ref` (inclui notas migradas somente leitura em `tasks/<id>/legacy/*.md`, exceto com `--no-legacy`) |
| `recall` | Recupera decisões estruturadas, tentativas descartadas e conclusões-chave entre todas as tarefas por palavra-chave, `--module`, `--kind decision\|ruled_out\|finding`, `--status` ou `--task`, com suporte a `--limit` e `--json` |
| `checkpoint` | Atualiza status/tipo (`--type`), registra decisões estruturadas/tentativas descartadas/conclusões-chave (`--decision` / `--ruled-out` / `--finding`), changelog (`--note` ou `--change-title`/`--change-summary`), resumo de sessão autodetectado, evidências, cabeçalho de `TASK.md`, verificação ao marcar `done` (itens `- [ ]` desmarcados e registros concisos demais) e `INDEX.md` de uma vez |
| `setup-rules` | Adiciona, atualiza ou remove de forma limpa a regra gerenciada de 2 linhas em `AGENTS.md`, `CLAUDE.md`, `.mdc` ou pastas ocultas de regras (`.claude/`, `.github/`, `.codex/`, `.agents/`) |
| `log-session` | Adiciona ou atualiza uma linha de sessão; use `--supersede-active` ao assumir uma tarefa interrompida |
| `log-change` | Acrescenta uma nota de iteração/review ao `CHANGELOG.md`, mescla referências, grava opcionalmente em `meta.json` via `--kind` para consulta no `recall` e sincroniza o cabeçalho de `TASK.md` |
| `collect` | Copia relatórios, logs ou capturas para `evidence/` e imprime links Markdown relativos |
| `set-status` | Atualiza status e resumo, sincroniza o cabeçalho de `TASK.md`, encerra sessões ativas opcionalmente e checa links, formatação Markdown e avisos ao marcar `done` (itens `- [ ]` desmarcados e registros concisos demais) |
| `doctor` | Audita o arquivo (use `--task` repetível para limitar auditoria e reparos a tarefas específicas) em busca de `config.json` ou metadados inválidos, riscos de link, formatação Markdown, evidências órfãs ou grandes, tarefas paradas, sessões não encerradas, itens desmarcados em tarefas `done` e objetivos prontos para encerrar (`--fix` / `--dry-run` repara com segurança; `--strict` retorna 1) |
| `index` | Reconstrói `<root>/INDEX.md` agrupado por objetivos ativos, em andamento, a fazer, concluídas e abandonadas/arquivadas com marcadores de inatividade (use `--save-config` para salvar `--lang` / `--stale-days` / `--fold-after` em `config.json`) |
| `list` | Lista tarefas e progresso de objetivos com filtros `--active`, `--status`, `--type`, `--module`, `--parent`, `--limit` e saída `--json` |
| `stats` | Resume objetivos ativos, contagens de tarefas por status/paradas/inválidas, sessões, módulos e uso de disco (`evidence/` e `legacy/`), com `--json` |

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
