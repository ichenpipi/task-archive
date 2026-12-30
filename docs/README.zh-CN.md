<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

给 AI Agent 装上跨会话任务记忆：在每个关键节点存下方案、决策和证据，随时关掉会话，另开新对话也能自动接上进度。

[English](../README.md) | 简体中文 | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

支持两种安装方式：**安装完整插件**（推荐，在 Antigravity、Claude Code、Codex、WorkBuddy 和 Cursor 中，开新会话会自动带入未结束任务），或**只装 Skill**（适用于所有支持 `SKILL.md` 的 Agent）。

## 为什么自带压缩和 Memory 还不够？

用 Agent 推进复杂任务时，经常遇到上下文越聊越长、输出开始跑偏，或者手头突然插进来别的事。多数时候不会特意停下来让 AI 写总结，顺手把旧会话晾在一边另开新对话，前面花几十分钟理清的方案、约束条件和临时目录里的验证报告就全断了线。更麻烦的是重复踩坑：上个会话已经排除的死胡同或刚被打回的做法，换个会话 AI 又原封不动再走一遍。

客户端自带的功能各有适用范围：

- **上下文压缩（Compact）**：更像长会议的纪要，压完后改过哪些文件大致还在，但为什么放弃某个方案、踩过什么底层限制，这类细节很容易丢。
- **全局 Memory**：适合记跨项目的个人偏好（如回复语言、排版习惯），不适合塞具体任务的分阶段计划、调用关系和验证截图。
- **自带 Plan / Artifact 面板**：大多绑在当前会话或单个客户端里，一换会话，或者从 Antigravity 切到 Codex、Claude Code、Cursor，上下文还是接不上。

> **核心理念：把每一轮对话都当成随时可能停掉的最后一轮。**

`task-archive` 的思路类似游戏里的自动存档（Checkpoint）：不指望聊完再总结，只要走到关键节点（定完方案、改完评审、跑过验证，或排除了走不通的思路），AI 就顺手把进度和结论写进工作区本地的 `.agent-archive/` 目录。

![传统会话与 task-archive 关键节点自动存档对比](../assets/workflow-compare.zh-CN.png)

## 一次真实的跨会话接力

1. **推进中自动建档与存档**：在 `/plan` 或多阶段任务里，Agent 会自动在 `.agent-archive/tasks/YYYYMMDD_<slug>/` 下建档，把目标、约束和实施步骤记进 `TASK.md`，把方案修订和排除原因记到 `CHANGELOG.md`，并把临时目录里的验证报告或截图收进 `evidence/`。
2. **聊偏或切事时直接关会话**：上下文变长跑偏或需要切换任务时，不用强行拉回来，也不必特意让它写收尾总结，直接搁置当前会话即可，上一个里程碑已经落盘。
3. **新会话（甚至换客户端）自动读档**：第二天打开项目，就算换了另一个客户端，只要装了 Plugin 版，开新会话时 `SessionStart` 就会把未结束任务摘要带进上下文。照平时习惯直接聊相关模块，不用提归档路径，Agent 会自己读完 `TASK.md` 和 `CHANGELOG.md`，先对照最新工作区文件与版本状态核实进度，把中断的旧会话标成“已接替”再继续干。

![任务归档目录结构与新会话自动读档效果](../assets/session-handoff-preview.zh-CN.png)

在已有 `.agent-archive/` 的项目里新开会话时，插件实际注入的摘要如下：

```text
[task-archive] 检测到项目任务归档 `.agent-archive/`（活跃目标：1，进行中/待确认/阻塞：2，待办：1，已完成：3，已放弃/已归档：0）。
当前活跃目标：
- `20261201_auth-v2` [进行中] (1/3 已完成（进行中 1，待办 1）; Auth; 更新 2026-12-03): 完成认证体系 v2 升级
当前未结束任务：
- `20261201_auth-refresh` [进行中] (Auth; PR#42; 更新 2026-12-03): 已完成刷新流程改造，待补集成测试
- `20261120_cache-eviction` [待确认（停滞 14 天）] (Storage; 更新 2026-11-20): 排查突发流量下 LRU 内存尖刺
开始排查、修改或评审相关模块前，先看 `.agent-archive/INDEX.md` 或用 `task-archive` 技能检索历史记录；遇到 `/plan`、跨会话、分阶段或评审任务，在关键节点新建或更新任务归档。
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 核心特性

### 1. 按任务自动读档，不用你主动提

手动记笔记最容易出问题的地方，是隔两天开新会话时忘了去 `@` 旧文档。装上 Plugin 版后，每次开新会话只带入未结束任务的精简摘要，不会把几十条已结案记录全塞进上下文占 Token。只要你在对话里排查、修改、设计或评审某个模块，Agent 会先去查 `.agent-archive/`（包括已完成任务的决策与踩坑），核对完当前现状再动手，不用记路径，也不用每次开头提醒它看旧笔记。

### 2. 平时零打扰，换客户端和语言都通用

单轮问答和改一两行的小修不会触发归档，只有 `/plan`、跨会话、分阶段、多轮评审，或者小改动滚雪球变复杂时才会自动建档。打开没有 `.agent-archive/` 的项目时，`SessionStart` Hook 直接静默返回 `{}`、零 Token 消耗，同时自动过滤 Antigravity 子会话避免无效注入。

归档内容本身是留在工作区本地的纯 Markdown 和 JSON（默认不进版本库，不影响团队项目），今天用 Antigravity 定方案，明天切去 Claude Code、Codex、WorkBuddy 或 Cursor 照样能接上。模板、索引、诊断和 Hook 内置 10 种语言（`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`），并支持在 `config.json` 中自定义扩展。

### 3. 自带检查与修复，兼顾目标、待办与已完成归档

让 AI 随手写 Markdown 笔记，过一阵子容易冒出断链、临时目录路径、状态忘改或格式写乱的问题。`checkpoint` 每次保存都会顺手校验，`doctor` 则负责全库检查：

- 完整区分**长期目标（`--type goal`）**、**待办任务（`--status todo`）**、活跃执行任务与已完成归档：目标与待办不触发停滞告警，`INDEX.md` 自动汇总活跃目标下的子任务完成进度；支持用 `checkpoint --decision / --ruled-out / --finding` 一条命令记录关键决策、已排除尝试与中间结论，并通过 `recall` 按模块跨任务检索；标记 `done` 时若 `TASK.md` 仍留有未勾选的 `- [ ]` 条目或记录偏简略，会给出非阻断提醒。
- 查出损坏的 `config.json` / `meta.json`、失效链接或反斜杠相对路径、正文残留的 `/tmp` / `%TEMP%` 与本机绝对路径（自动跳过代码块），以及 Markdown 语法规范问题（可在 `config.json` 用 `"markdown_lint": false` 关闭）。
- 检出 `evidence/` 中未引用或过大的证据文件、超过阈值未更新的停滞任务（默认 7 天）、任务已完结但会话仍标为“活跃中”的残留记录、正文提及但未登记到 `meta.refs` 的单号，以及所有有效子任务已完成、可评估关闭的活跃目标。
- 支持用 `doctor --fix` 自动修复缺失标题和残留活跃会话（可先 `--dry-run` 预览，按需加 `--prune-orphaned-evidence` 清理未引用证据）；配合 `list`、`stats` 和 `INDEX.md` 按月 `<details>` 折叠，任务攒多了也不乱。

## 安装方式

只需 Python 3.8+，不装任何第三方包。两种安装方式共用同一套核心脚本。

不想手动配置的话，直接把这个 GitHub 仓库链接发给你正在用的 Agent，让它照着 README 帮你装完整 Plugin 版就行。

### 方式 A：安装完整 Plugin（推荐，开场自动提醒活跃任务）

不用改业务项目里的文件，装完后每次新开会话都会自动检查工作区里有没有 `.agent-archive/`：

- **有归档**：自动带入活跃目标（最多 3 条，附子任务进度）、未结束任务（最多 8 条）、待办/已完成/已关闭计数及异常目录提醒，支持在 Git/SVN/Hg/Perforce/UE 子目录中向上查找和多工作区汇总。在 Claude Code 与 Codex 中还挂载了 `PreCompact` Hook，在上下文压缩前提醒保存（自动排除暂未开工的 `todo` 任务）。
- **没归档**：静默输出 `{}` 退出，不占任何 Token，也不打扰其他项目。

各客户端安装位置：

| 客户端 | 插件放置 / 注册方式 |
| :--- | :--- |
| **Antigravity** | 放到 `~/.gemini/config/plugins/task-archive/` 或 `<项目根>/.agents/plugins/task-archive/`（读取根目录 `plugin.json`、`hooks.json`、`rules/AGENTS.md` 与 `skills/`）。 |
| **Claude Code / WorkBuddy** | 将本仓库添加为插件市场（例如在 Claude Code 中执行 `/plugin marketplace add ichenpipi/task-archive`，再执行 `/plugin install task-archive@task-archive`），或注册 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json`（自动加载 `skills/` 与 `hooks/claude-codex-hooks.json`）。 |
| **Codex** | 将本仓库作为含 `.codex-plugin/plugin.json` 的插件目录安装加载（自动加载 `skills/` 与 `hooks/claude-codex-hooks.json`）。 |
| **Cursor** | 通过 `.cursor-plugin/plugin.json` 安装为 Cursor 插件（自动加载 `skills/` 与 `hooks/cursor-hooks.json`）；也可以只按方式 B 装 Skill，再运行 `setup-rules --target .cursor/rules/task-archive.mdc` 开启常驻规则，有需要再参考下方配置 `.cursor/hooks.json`。 |

手动配置 `.cursor/hooks.json` 示例（Cursor 要求 `"version": 1` 且事件名写为 `"sessionStart"`；macOS/Linux 按需改用 `python3`，Windows 路径请用 `/` 或 `\\`）：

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

### 方式 B：只装 Skill（轻量通用，所有支持 `SKILL.md` 的 Agent 通用）

用 [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) 安装（需要 Node.js 22.20+）：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

或者直接把 `skills/task-archive/`（含 `SKILL.md`、`references/`、`scripts/` 与 `locales/`）复制到对应目录：

| 客户端 | 项目级技能目录 | 全局技能目录 |
| :--- | :--- | :--- |
| Antigravity / Codex / 通用 | `<项目根>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<项目根>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<项目根>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` 完全独立，不依赖外层任何插件清单或 Hook 文件。

### 验证安装

把 `<skill directory>` 换成你安装 `task-archive` 技能的实际目录（macOS/Linux 按需用 `python3`，Windows 可用 `py -3`）：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

装完不用记特殊命令，平时照常用 `/plan`、排查问题或做评审，走到关键节点时 Agent 会自己建档并更新进度。中途想手动存一次档，直接提一句 `task-archive` 就行，也可以在新会话里试一句：

> 开始改这个模块前，先看下 `.agent-archive/` 有没有之前的记录，没有的话帮我建一个任务档案。

## 怎么让新会话主动想起之前的记录？（3 种方式）

1. **Skill 触发词（零配置）**：只要项目里有 `.agent-archive/`，遇到排错、重构、设计方案或评审时优先触发；单轮简单问答不触发。
2. **写入 2 行项目规则（`setup-rules`）**：适合只装 Skill 的用户。首次建档经你同意后，把 2 行带起止标记的提醒写入 `AGENTS.md`、`CLAUDE.md` 或 `.cursor/rules/task-archive.mdc`，后续可随时更新或清理（支持 `--dry-run` 预览、`--gitignore` 忽略归档目录、`--remove` 一键移除）。
3. **`SessionStart` Hook（Antigravity 另自带 2 行常驻规则）**：适合装完整插件的用户，不用改任何项目文件，每次开新会话自动看到未结束任务；Antigravity 还会自动加载内置的 `rules/AGENTS.md`。

## 归档目录结构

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

单个任务目录集中收纳跨会话交接所需的全部材料：

- **`TASK.md`**：交接主文档，记录目标、已核实现状、方案、当前进度、已排除的思路与复现验证命令。
- **`CHANGELOG.md`**：按时间记录每次方案变更、评审修改与决策原因，避免换会话后重踩旧坑。
- **`SESSIONS.md`**：轻量会话索引（支持自动探测宿主会话 ID，拿不到时自动生成可复用的 `YYYYMMDD-<agent>-<6hex>`），不塞完整聊天记录。
- **`evidence/`**：存放验证报告、日志和截图，正文通过相对路径引用，避免临时目录失效后出现死链接。

## CLI 常用命令

| 命令 | 作用 |
| :--- | :--- |
| `init` | 创建 `tasks/YYYYMMDD_<slug>/` 目录（支持 `--type task\|goal` 与 `--status todo\|draft\|...`）、生成初始文档、按需登记首个会话并刷新 `INDEX.md` |
| `search` | 按关键词、`--module`、`--status`、`--type` 或 `--ref` 搜索任务（默认一并检索 `tasks/<id>/legacy/*.md` 中的历史旧文档，加 `--no-legacy` 可跳过） |
| `recall` | 跨全部任务按关键词、`--module`、`--kind decision\|ruled_out\|finding`、`--status` 或 `--task` 检索结构化决策、已排除尝试与关键结论，支持 `--limit` 与 `--json` |
| `checkpoint` | 一条命令同步完成改状态/类型（`--type`）、记录结构化决策/已排除尝试/关键结论（`--decision` / `--ruled-out` / `--finding`）、写变更记录（支持 `--note`）、自动探测并刷新会话摘要、收集证据、同步头部、检查 `done` 未勾选项/简略记录和更新索引 |
| `setup-rules` | 在 `AGENTS.md` / `CLAUDE.md` / `.mdc` 或 `.claude/`、`.github/` 等隐藏规则目录中写入、更新或一键移除带起止标记的 2 行提醒规则 |
| `log-session` | 登记或更新会话记录；新会话接手时加 `--supersede-active` 把旧会话标成“已接替” |
| `log-change` | 向 `CHANGELOG.md` 追加修订或复审记录、合并单号、可选通过 `--kind` 同步写入 `meta.json` 供 `recall` 检索并同步 `TASK.md` 头部 |
| `collect` | 把报告、日志或截图复制到 `evidence/` 并打印相对路径 Markdown 链接 |
| `set-status` | 修改状态和摘要、同步 `TASK.md` 头部、可选关闭活跃会话，并检查链接、Markdown 格式及 `done` 时的未勾选项与简略记录提示 |
| `doctor` | 扫描归档库（可重复传入 `--task` 将检查和修复限定到指定任务），列出 `config.json` / 元数据异常、断链、Markdown 格式问题、未引用或过大的证据文件、停滞任务、未关闭会话、已完结任务的未勾选项及可关闭目标建议（支持 `--fix` / `--dry-run` 自动修复；`--strict` 有问题时退出 1） |
| `index` | 重建 `<root>/INDEX.md`，按活跃目标、进行中、待办、已完成和已放弃/归档分组并标注停滞天数（加 `--save-config` 可把 `--lang`、`--stale-days` 和 `--fold-after` 写入 `config.json`） |
| `list` | 按 `--active`、`--status`、`--type`、`--module`、`--parent`、`--limit` 筛选查看任务与目标进度，支持 `--json` 输出 |
| `stats` | 汇总活跃目标、各状态与停滞任务数、会话数、模块分布及磁盘占用（含 `evidence/` 与 `legacy/`），支持 `--json` |

## 自定义语言文案（`config.json`）

内置语言代码：`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`（`zh-HK`、`zh-Hant`、`ja-JP`、`pt-BR` 等地区标签会自动识别对应语言）。

如需扩展其他语言或自定义文案，可编辑 `.agent-archive/config.json`：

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

`overrides.<lang>` 里没写的字段会沿用对应内置语言的默认文案（自定义语言默认回退为英文）；完整字段列表见 `skills/task-archive/scripts/task_archive.py` 中的 `LOCALES["en"]`。

## 安全与脱敏

除非明确要共享，否则 `.agent-archive/` 不要提交进版本库；写文档或收日志前，先把 API Key、Token、密码、私钥和敏感隐私信息删掉或打码。

## 运行测试

```sh
python -B -m unittest discover -s tests -v
```

## 许可证

MIT License，详见 [LICENSE](../LICENSE)。
