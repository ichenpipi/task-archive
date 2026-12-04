<img src="../assets/logo.svg" alt="task-archive logo" width="72" height="72">

# task-archive

[English](../README.md) | 简体中文 | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

给 AI 编程会话做任务归档的工具：做到关键节点就写盘，随时中断、另开新会话也能直接接上。

支持两种安装方式：**只装纯 Skill**（通用所有支持 `SKILL.md` 的 Agent），或**安装完整 Plugin**（在 Antigravity、Claude Code、Codex、WorkBuddy 中额外获得开场自动提醒）。

## 解决什么问题？

日常和 AI 写代码时，很少会客气地说一句“结束了，请帮我做个总结”——聊偏了、上下文变长了，通常直接关掉另开一个新会话。前面定好的方案、排掉的坑、临时目录里的测试报告很容易一起丢失。

`task-archive` 主要解决三件事：

1. **随时中断也不丢现场**：不等结束才归档，而是在出方案、改方案、跑完验证等关键节点顺手写盘。新会话接手时先核对当前代码，再把上一个中断的会话标成“已接替”。
2. **一个任务一个目录，不留临时目录死链接**：把主方案（`TASK.md`）、修订记录（`CHANGELOG.md`）、会话索引（`SESSIONS.md`）和验证报告/截图（`evidence/`）收进同一个目录；如果正文还残留 `%TEMP%`、`/tmp` 或找不到的文件，工具会自动告警。
3. **新会话能想起之前的记录**：自动维护总索引 `INDEX.md`（`draft` / `in_progress` 任务满 7 天未更新会标出停滞天数）、提供快速 `search` 检索；装了插件版还会在每个新会话开场自动展示当前进行中的任务。

## 实际效果预览

在包含 `.agent-archive/` 的项目中打开新会话时，插件会自动注入一段精简摘要：

```text
[task-archive] 检测到项目任务归档 `.agent-archive/`（进行中/待确认/阻塞：2，已完成：3，已放弃/已归档：0）。
当前未结束任务：
- `20261201_auth-refresh` [进行中] (Auth; PR#42; 更新 2026-12-03): 已完成刷新流程改造，待补集成测试
- `20261120_cache-eviction` [待确认（停滞 14 天）] (Storage; 更新 2026-11-20): 排查突发流量下 LRU 内存尖刺
开始排查、修改或评审相关模块前，先看 `.agent-archive/INDEX.md` 或用 `task-archive` 技能检索历史记录；跨会话/分阶段任务用 `task-archive` 在关键节点更新进度。
```

## 安装方式

只需 Python 3.8+，不装任何第三方包。两种安装方式共用同一套核心脚本。

### 方式 A：只装 Skill（所有支持 `SKILL.md` 的 Agent 通用）

用 [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) 安装（需要 Node.js 22.20+）：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

或者直接把 `skills/task-archive/`（含 `SKILL.md`、`scripts/task_archive.py` 与 `locales/`）复制到对应目录：

| 客户端 | 项目级技能目录 | 全局技能目录 |
| :--- | :--- | :--- |
| Antigravity / Codex / 通用 | `<项目根>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<项目根>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<项目根>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` 完全独立，不依赖外层任何插件清单或 Hook 文件。

### 方式 B：安装完整 Plugin（开场自动提醒活跃任务）

装完插件后，每次新开会话都会自动看一眼当前工作区有没有 `.agent-archive/`：

- **有归档**：把当前未结束任务（最多 8 条）和已完成/已关闭任务统计带进新会话上下文，支持 Git 子目录向上查找与多工作区汇总。
- **没归档**：静默输出 `{}` 退出，不占任何 Token，也不打扰其他项目。

各客户端安装位置：

| 客户端 | 插件放置 / 注册方式 |
| :--- | :--- |
| **Antigravity** | 放到 `~/.gemini/config/plugins/task-archive/` 或 `<项目根>/.agents/plugins/task-archive/`（读取根目录 `plugin.json`、`hooks.json`、`rules/AGENTS.md` 与 `skills/`）。 |
| **Claude Code / WorkBuddy** | 将本仓库添加为插件市场（例如在 Claude Code 中执行 `/plugin marketplace add ichenpipi/task-archive`，再执行 `/plugin install task-archive@task-archive`），或注册 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json`（自动加载 `skills/` 与 `hooks/claude-codex-hooks.json`）。 |
| **Codex** | 将本仓库作为含 `.codex-plugin/plugin.json` 的插件目录安装加载（自动加载 `skills/` 与 `hooks/claude-codex-hooks.json`）。 |
| **Cursor** | 支持通过 `.cursor-plugin/plugin.json` 安装为 Cursor 插件（自动加载 `skills/` 与 `hooks/cursor-hooks.json`）；也可按方式 A 安装 Skill 后运行 `python -B "<skill directory>/scripts/task_archive.py" setup-rules --target .cursor/rules/task-archive.mdc`（`<skill directory>` 为已安装的 `task-archive` 技能目录；macOS/Linux 按需用 `python3`）启用常驻规则，并按下方示例可选配置 `.cursor/hooks.json`。 |

可选的 `.cursor/hooks.json` 示例（Cursor 要求 `"version": 1` 且事件名为小驼峰 `"sessionStart"`）：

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

macOS / Linux 按需将 `python` 替换为 `python3`：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

然后开一个新会话试一句：

> 开始改这个模块前，先看下 `.agent-archive/` 有没有之前的记录，没有的话帮我建一个任务档案。

## 怎么让新会话主动想起之前的记录？（3 种方式）

1. **Skill 触发词（零配置）**：只要项目里有 `.agent-archive/`，遇到排错、重构、设计方案或代码评审时优先触发；单轮简单问答不触发。
2. **引导写入 2 行项目规则（`setup-rules`）**：适合只装 Skill 的用户。首次建档时经你同意，把 2 行带起止标记的提醒写进 `AGENTS.md`、`CLAUDE.md` 或 `.cursor/rules/task-archive.mdc`（方便后续更新或清理，支持 `--dry-run` 预览、`--gitignore` 忽略归档目录、`--remove` 一键移除）。
3. **`SessionStart` Hook（Antigravity 另自带 2 行常驻规则）**：适合装完整 Plugin 的用户，无需改动任何项目文件，每次开新会话自动看到未结束任务；Antigravity 还会自动加载插件内置的 `rules/AGENTS.md`。

## 主要功能

- **零依赖**：纯 Python 3.8+ 标准库实现（`skills/task-archive/scripts/task_archive.py` 与 `hooks/session_start.py`）。
- **跟着你的语言走**：内置 10 种主流语言（`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`），覆盖文档模板、索引、诊断、`setup-rules` 与 `SessionStart` Hook；首次指定后自动记进 `.agent-archive/config.json`，并支持自定义扩展其他语言文案。
- **一条命令记完一个阶段**：`checkpoint` 一次搞定改状态、记变更、刷新会话摘要、收集报告/截图、同步 `TASK.md` 顶部状态、查断链和更新 `INDEX.md`。
- **拿不到会话 ID 也能用**：客户端给了会话 ID 就直接用；没给时自动生成短编号（`YYYYMMDD-<agent>-<6hex>`），同一会话复用不会重复刷行。
- **全库体检**：`doctor` 一次扫出损坏的 `meta.json`、断链、临时目录或本机绝对路径（自动跳过代码块）、长期未更新的活跃任务，以及任务已结束但还标着“活跃中”的残留会话。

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
| `search` | 按关键词、`--module`、`--status` 或 `--ref` 搜索任务（默认同时扫描可选的 `tasks/<id>/legacy/*.md` 只读历史迁移文档，可加 `--no-legacy` 跳过） |
| `checkpoint` | 一条命令同步完成改状态、写变更记录、刷新会话摘要、收集证据、同步头部和更新索引 |
| `setup-rules` | 在 `AGENTS.md` / `CLAUDE.md` / `.mdc` 中写入、更新或一键移除受托管的 2 行提醒规则 |
| `log-session` | 登记或更新会话记录；新会话接手时加 `--supersede-active` 把旧会话标成“已接替” |
| `log-change` | 向 `CHANGELOG.md` 追加修订或复审记录、合并单号并同步 `TASK.md` 头部 |
| `collect` | 把报告、日志或截图复制到 `evidence/` 并打印相对路径 Markdown 链接 |
| `set-status` | 修改状态和摘要、同步 `TASK.md` 头部、可选关闭活跃会话并检查链接 |
| `doctor` | 扫描整个归档库，列出元数据异常、断链、停滞任务和未关闭会话 |
| `index` | 重建 `<root>/INDEX.md` 并标注停滞天数 |

## 自定义语言文案（`config.json`）

内置语言代码：`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`（`zh-HK`、`zh-Hant`、`ja-JP`、`pt-BR` 等地区标签会自动归一化）。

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

`overrides.<lang>` 中未填写的键会保留对应内置语言的默认文案（自定义语言则回退为英文默认值）；完整可覆写键名见 `skills/task-archive/scripts/task_archive.py` 中的 `LOCALES["en"]`。

## 安全与脱敏

除非明确要共享，否则 `.agent-archive/` 不要提交进版本库；写文档或收日志前，先把 API Key、Token、密码、私钥和敏感隐私信息删掉或打码。

## 运行测试

```sh
python -B -m unittest discover -s tests -v
```

## 许可证

MIT License，详见 [LICENSE](../LICENSE)。
