<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

给 AI Agent 装上跨会话任务记忆——在每个关键节点沉淀方案、决策与证据，随时关掉会话，另开新对话也能自动接上进度。

[English](../README.md) | 简体中文 | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

支持两种安装方式：**只装 Skill**（适用于所有支持 `SKILL.md` 的 Agent），或**安装完整插件**（在 Antigravity、Claude Code、Codex、WorkBuddy 和 Cursor 中，开新会话会自动提醒未完成任务）。

## 解决什么问题？

平时和 AI 协作处理复杂任务，很少会正经说一句“好了，帮我总结一下”。聊偏了或者上下文太长，通常直接关掉另开新会话，前面定好的方案、踩过的坑和临时目录里的测试报告就跟着丢了。

`task-archive` 主要解决三件事：

1. **中途关掉也不丢进度**：在定方案、改方案、跑完验证这些关键节点顺手存下来，不依赖收尾总结。新会话接手时先核对最新代码，再把中断的旧会话标为“已接替”。
2. **一个任务一个目录，不留临时目录死链接**：把主方案（`TASK.md`）、修订记录（`CHANGELOG.md`）、会话索引（`SESSIONS.md`）和验证报告/截图（`evidence/`）收进同一个目录；如果正文还残留 `%TEMP%`、`/tmp` 或找不到的文件，工具会自动告警。
3. **新会话能接上之前的记录**：自动维护总索引 `INDEX.md`（超过 7 天没更新的待办任务会标出停滞天数），支持 `search` 快速检索；安装插件版后，每次开新会话还会自动列出当前未结束的任务。

## 实际效果预览

在已有 `.agent-archive/` 的项目里新开会话时，插件会自动把未结束任务摘要带给 AI：

```text
[task-archive] 检测到项目任务归档 `.agent-archive/`（进行中/待确认/阻塞：2，已完成：3，已放弃/已归档：0）。
当前未结束任务：
- `20261201_auth-refresh` [进行中] (Auth; PR#42; 更新 2026-12-03): 已完成刷新流程改造，待补集成测试
- `20261120_cache-eviction` [待确认（停滞 14 天）] (Storage; 更新 2026-11-20): 排查突发流量下 LRU 内存尖刺
开始排查、修改或评审相关模块前，先看 `.agent-archive/INDEX.md` 或用 `task-archive` 技能检索历史记录；遇到 `/plan`、跨会话、分阶段或评审任务，在关键节点新建或更新任务归档。
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 安装方式

只需 Python 3.8+，不装任何第三方包。两种安装方式共用同一套核心脚本。

### 方式 A：只装 Skill（所有支持 `SKILL.md` 的 Agent 通用）

用 [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) 安装（需要 Node.js 22.20+）：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

或者直接把 `skills/task-archive/`（含 `SKILL.md`、`scripts/` 与 `locales/`）复制到对应目录：

| 客户端 | 项目级技能目录 | 全局技能目录 |
| :--- | :--- | :--- |
| Antigravity / Codex / 通用 | `<项目根>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<项目根>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<项目根>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` 完全独立，不依赖外层任何插件清单或 Hook 文件。

### 方式 B：安装完整 Plugin（开场自动提醒活跃任务）

装完插件后，每次新开会话都会自动看一眼当前工作区有没有 `.agent-archive/`：

- **有归档**：自动把未结束任务（最多 8 条）、完成进度统计以及异常目录提醒带入新会话，支持在 Git/SVN/Hg/Perforce/UE 子目录中向上查找和多工作区汇总。
- **没归档**：静默输出 `{}` 退出，不占任何 Token，也不打扰其他项目。

各客户端安装位置：

| 客户端 | 插件放置 / 注册方式 |
| :--- | :--- |
| **Antigravity** | 放到 `~/.gemini/config/plugins/task-archive/` 或 `<项目根>/.agents/plugins/task-archive/`（读取根目录 `plugin.json`、`hooks.json`、`rules/AGENTS.md` 与 `skills/`）。 |
| **Claude Code / WorkBuddy** | 将本仓库添加为插件市场（例如在 Claude Code 中执行 `/plugin marketplace add ichenpipi/task-archive`，再执行 `/plugin install task-archive@task-archive`），或注册 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json`（自动加载 `skills/` 与 `hooks/claude-codex-hooks.json`）。 |
| **Codex** | 将本仓库作为含 `.codex-plugin/plugin.json` 的插件目录安装加载（自动加载 `skills/` 与 `hooks/claude-codex-hooks.json`）。 |
| **Cursor** | 通过 `.cursor-plugin/plugin.json` 安装为 Cursor 插件（自动加载 `skills/` 与 `hooks/cursor-hooks.json`）；也可以只按方式 A 装 Skill，再运行 `setup-rules --target .cursor/rules/task-archive.mdc` 开启常驻规则，有需要再参考下方配置 `.cursor/hooks.json`。 |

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

### 验证安装

把 `<skill directory>` 换成你安装 `task-archive` 技能的实际目录（macOS/Linux 按需用 `python3`，Windows 可用 `py -3`）：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

然后开一个新会话试一句：

> 开始改这个模块前，先看下 `.agent-archive/` 有没有之前的记录，没有的话帮我建一个任务档案。

## 怎么让新会话主动想起之前的记录？（3 种方式）

1. **Skill 触发词（零配置）**：只要项目里有 `.agent-archive/`，遇到排错、重构、设计方案或代码评审时优先触发；单轮简单问答不触发。
2. **写入 2 行项目规则（`setup-rules`）**：适合只装 Skill 的用户。首次建档经你同意后，把 2 行带起止标记的提醒写入 `AGENTS.md`、`CLAUDE.md` 或 `.cursor/rules/task-archive.mdc`，后续可随时更新或清理（支持 `--dry-run` 预览、`--gitignore` 忽略归档目录、`--remove` 一键移除）。
3. **`SessionStart` Hook（Antigravity 另自带 2 行常驻规则）**：适合装完整插件的用户，不用改任何项目文件，每次开新会话自动看到未结束任务；Antigravity 还会自动加载内置的 `rules/AGENTS.md`。

## 主要功能

- **零依赖**：纯 Python 3.8+ 标准库实现（`skills/task-archive/scripts/` 与 `hooks/session_start.py`）。
- **跟着你的语言走**：内置 10 种主流语言（`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`），覆盖文档模板、索引、诊断、`setup-rules` 与 `SessionStart` Hook。首次指定后自动记进 `.agent-archive/config.json`，也能在里面自定义或扩展其他语言。
- **一条命令记完一个阶段**：`checkpoint` 一次搞定改状态、记变更、刷新会话摘要、收集报告/截图、同步 `TASK.md` 顶部状态、查断链与 Markdown 格式规范和更新 `INDEX.md`。
- **拿不到会话 ID 也能用**：客户端给了会话 ID 就直接用；没给时自动生成短编号（`YYYYMMDD-<agent>-<6hex>`），同一会话复用不会重复刷行。
- **全库体检**：`doctor` 一次扫出损坏的 `config.json` / `meta.json`、断链或反斜杠相对路径、临时目录或本机绝对路径（自动跳过代码块）、归档文档的 Markdown 格式问题（可在 `config.json` 中用 `"markdown_lint": false` 关闭）、长期未更新的活跃任务，以及任务已结束但还标着“活跃中”的残留会话。加 `--strict` 可在查出问题时返回非零退出码，方便接入 CI。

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

## CLI 常用命令

| 命令 | 作用 |
| :--- | :--- |
| `init` | 创建 `tasks/YYYYMMDD_<slug>/` 目录、生成初始文档、按需登记首个会话并刷新 `INDEX.md` |
| `search` | 按关键词、`--module`、`--status` 或 `--ref` 搜索任务（默认一并检索 `tasks/<id>/legacy/*.md` 中的历史旧文档，加 `--no-legacy` 可跳过） |
| `checkpoint` | 一条命令同步完成改状态、写变更记录（支持 `--note` 快捷记录）、自动探测并刷新会话摘要、收集证据、同步头部和更新索引 |
| `setup-rules` | 在 `AGENTS.md` / `CLAUDE.md` / `.mdc` 或 `.claude/`、`.github/` 等隐藏规则目录中写入、更新或一键移除带起止标记的 2 行提醒规则 |
| `log-session` | 登记或更新会话记录；新会话接手时加 `--supersede-active` 把旧会话标成“已接替” |
| `log-change` | 向 `CHANGELOG.md` 追加修订或复审记录、合并单号并同步 `TASK.md` 头部 |
| `collect` | 把报告、日志或截图复制到 `evidence/` 并打印相对路径 Markdown 链接 |
| `set-status` | 修改状态和摘要、同步 `TASK.md` 头部、可选关闭活跃会话并检查链接与 Markdown 格式 |
| `doctor` | 扫描整个归档库，列出 `config.json` / 元数据异常、断链、Markdown 格式问题、未引用或过大的证据文件、停滞任务和未关闭会话（支持 `--fix` / `--dry-run` 自动修复；`--strict` 有问题时退出 1） |
| `index` | 重建 `<root>/INDEX.md` 并标注停滞天数（加 `--save-config` 可把 `--lang`、`--stale-days` 和 `--fold-after` 写入 `config.json`） |
| `list` | 按 `--active`、`--status`、`--module`、`--parent`、`--limit` 筛选查看任务，支持 `--json` 输出 |
| `stats` | 汇总各状态与停滞任务数、会话数、模块分布及磁盘占用（含 `evidence/` 与 `legacy/`），支持 `--json` |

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
