<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

為 AI Agent 裝上跨工作階段任務記憶——在每個關鍵節點沉澱方案、決策與證據，隨時關閉對話，另開新工作階段也能自動接上進度。

[English](../README.md) | [简体中文](README.zh-CN.md) | 繁體中文 | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

支援兩種安裝方式：**只裝 Skill**（適用所有支援 `SKILL.md` 的工具），或**安裝完整插件**（在 Antigravity、Claude Code、Codex、WorkBuddy 與 Cursor 中，開啟新工作階段會自動提醒未完成任務）。

## 解決什麼問題？

平常和 AI 協作處理複雜任務時，很少會正式收尾說「好了，請幫我總結一下」。聊偏了或上下文太長，往往直接關掉視窗另開新對話，先前敲定的方案、踩過的坑和暫存資料夾裡的測試報告就跟著不見了。

`task-archive` 主要解決三件事：

1. **中途離場也不丟進度**：在定案、審查修正、測試通過等里程碑順手保存，不依賴結尾總結。新工作階段接手時先核對現行程式碼，再把中斷的舊工作階段標為「已接手」。
2. **一個任務一個目錄，不留暫存檔失效連結**：將主文件（`TASK.md`）、修訂紀錄（`CHANGELOG.md`）、工作階段索引（`SESSIONS.md`）與報告/截圖（`evidence/`）集中管理；若文件仍指向 `%TEMP%`、`/tmp` 或不存在的檔案，工具會自動告警。
3. **新工作階段能接上先前進度**：自動維護總索引 `INDEX.md`（超過 7 天未更新的待辦任務會標出停滯天數），支援 `search` 快速搜尋；安裝完整插件後，每次開啟新工作階段還會自動列出未結束任務。

## 實際效果預覽

在已有 `.agent-archive/` 的專案中開啟新工作階段時，插件會自動將未結束任務摘要帶給 AI：

```text
[task-archive] 偵測到專案任務封存 `.agent-archive/`（進行中/待確認/阻塞：2，已完成：3，已放棄/已封存：0）。
目前未結束任務：
- `20261201_auth-refresh` [進行中] (Auth; PR#42; 更新 2026-12-03): 已完成權杖更新流程改造，待補整合測試
- `20261120_cache-eviction` [待確認（停滯 14 天）] (Storage; 更新 2026-11-20): 排查高流量下 LRU 記憶體峰值
開始除錯、修改或審查相關模組前，先看 `.agent-archive/INDEX.md` 或用 `task-archive` 技能搜尋歷史紀錄；遇到 `/plan`、跨工作階段、分階段或審查任務，請在關鍵節點新建或更新任務封存。
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 安裝方式

僅需 Python 3.8+，零第三方套件相依。兩種安裝方式共用同一套核心腳本。

### 方式 A：只裝 Skill（所有支援 `SKILL.md` 的 Agent 通用）

使用 [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) 安裝（需要 Node.js 22.20+）：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

或將 `skills/task-archive/`（含 `SKILL.md`、`scripts/` 與 `locales/`）複製到對應技能目錄：

| 用戶端 | 專案級技能目錄 | 全域技能目錄 |
| :--- | :--- | :--- |
| Antigravity / Codex / 通用 | `<專案根目錄>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<專案根目錄>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<專案根目錄>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` 完全獨立，不依賴外層任何插件清單或 Hook 檔案。

### 方式 B：安裝完整 Plugin（開場自動提醒未結束任務）

安裝插件後，每次開啟新工作階段都會自動檢查目前工作區是否存在 `.agent-archive/`：

- **有封存目錄**：自動將未結束任務（最多 8 筆）、完成進度統計與異常目錄提醒帶入新工作階段，支援在 Git/SVN/Hg/Perforce/UE 子目錄向上查找與多工作區彙整。
- **沒有封存目錄**：靜默輸出 `{}` 結束，不消耗 Token，也不干擾其他專案。

各用戶端安裝方式：

| 用戶端 | 插件放置 / 註冊方式 |
| :--- | :--- |
| **Antigravity** | 放到 `~/.gemini/config/plugins/task-archive/` 或 `<專案根目錄>/.agents/plugins/task-archive/`（讀取根目錄 `plugin.json`、`hooks.json`、`rules/AGENTS.md` 與 `skills/`）。 |
| **Claude Code / WorkBuddy** | 將本儲存庫加入插件市集（例如在 Claude Code 執行 `/plugin marketplace add ichenpipi/task-archive`，再執行 `/plugin install task-archive@task-archive`），或註冊 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json`（自動載入 `skills/` 與 `hooks/claude-codex-hooks.json`）。 |
| **Codex** | 將本儲存庫作為含 `.codex-plugin/plugin.json` 的插件目錄安裝載入（自動載入 `skills/` 與 `hooks/claude-codex-hooks.json`）。 |
| **Cursor** | 透過 `.cursor-plugin/plugin.json` 安裝為 Cursor 插件（自動載入 `skills/` 與 `hooks/cursor-hooks.json`）；也可依方式 A 只裝 Skill，再執行 `setup-rules --target .cursor/rules/task-archive.mdc` 啟用常駐規則，需要時再參考下方設定 `.cursor/hooks.json`。 |

手動設定 `.cursor/hooks.json` 範例（Cursor 規定 `"version": 1` 且事件名稱寫為 `"sessionStart"`；macOS/Linux 視情況改用 `python3`，Windows 路徑請用 `/` 或 `\\`）：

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

### 驗證安裝

把 `<skill directory>` 換成已安裝 `task-archive` 技能的實際目錄（macOS/Linux 視情況改用 `python3`，Windows 可用 `py -3`）：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

接著開一個新工作階段試試看：

> 開始改這個模組前，先看 `.agent-archive/` 有沒有先前的紀錄，沒有的話幫我建立任務封存。

## 如何讓新工作階段想起先前進度？（3 種方式）

1. **Skill 觸發詞（零設定）**：只要專案中有 `.agent-archive/`，在除錯、重構、設計方案或程式碼審查前就會優先觸發；簡單單輪問答不觸發。
2. **寫入 2 行專案規則（`setup-rules`）**：適合只裝 Skill 的使用者。首次建檔經同意後，將帶起止標記的 2 行提醒寫入 `AGENTS.md`、`CLAUDE.md` 或 `.cursor/rules/task-archive.mdc`，後續可隨時更新或清理（支援 `--dry-run` 預覽、`--gitignore` 忽略封存目錄、`--remove` 一鍵移除）。
3. **`SessionStart` Hook（Antigravity 另內建 2 行常駐規則）**：適合完整插件使用者，免修改專案檔案即可在每次開場看到未結束任務；Antigravity 還會自動載入 `rules/AGENTS.md`。

## 主要功能

- **零外部相依**：純 Python 3.8+ 標準函式庫實作（`skills/task-archive/scripts/` 與 `hooks/session_start.py`）。
- **支援多國語言**：內建 10 種主流語言（`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`），涵蓋模板、索引、診斷、`setup-rules` 與 `SessionStart` Hook。預設語言會存入 `.agent-archive/config.json`，也能在其中自訂或擴充其他語言。
- **一條指令完成階段更新**：`checkpoint` 一次搞定改狀態、寫修訂紀錄、更新工作階段摘要、收集報告/截圖、同步 `TASK.md` 標頭、連結與 Markdown 格式檢查及重建 `INDEX.md`。
- **沒有工作階段 ID 也能用**：用戶端提供 ID 就直接使用；沒有時自動產生短編號（`YYYYMMDD-<agent>-<6hex>`），同一工作階段重複使用不會產生重複列。
- **全庫健檢**：`doctor` 一次掃出損壞的 `config.json` / `meta.json`、失效或反斜線相對連結、暫存或本機絕對路徑（自動略過程式碼區塊）、封存文件的 Markdown 格式問題（可在 `config.json` 以 `"markdown_lint": false` 關閉）、長期未更新任務，以及任務已結束但仍處於進行中的殘留工作階段。加上 `--strict` 可在有異常時回傳非零結束碼，方便接入 CI。

## 封存目錄結構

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

## CLI 常用指令

| 指令 | 功能 |
| :--- | :--- |
| `init` | 建立 `tasks/YYYYMMDD_<slug>/`、產生初始文件、視需要登記首個工作階段並更新 `INDEX.md` |
| `search` | 依關鍵字、`--module`、`--status` 或 `--ref` 搜尋任務（預設一併搜尋 `tasks/<id>/legacy/*.md` 中的歷史舊文件，加 `--no-legacy` 可略過） |
| `checkpoint` | 一條指令完成狀態更新、修訂紀錄（支援 `--note` 快捷紀錄）、自動偵測並刷新工作階段摘要、證據收集、標頭同步與索引重建 |
| `setup-rules` | 在 `AGENTS.md` / `CLAUDE.md` / `.mdc` 或 `.claude/`、`.github/` 等隱藏規則目錄寫入、更新或一鍵移除帶起止標記的 2 行提醒規則 |
| `log-session` | 登記或更新工作階段紀錄；新工作階段接手時加上 `--supersede-active` 將舊工作階段標為已接手 |
| `log-change` | 在 `CHANGELOG.md` 新增修訂或審查紀錄、合併單號並同步 `TASK.md` 標頭 |
| `collect` | 將報告、日誌或截圖複製到 `evidence/` 並列印相對路徑 Markdown 連結 |
| `set-status` | 更新狀態與摘要、同步 `TASK.md` 標頭、視需要關閉進行中工作階段並檢查連結與 Markdown 格式 |
| `doctor` | 掃描整個封存庫，回報 `config.json` / 中繼資料異常、失效連結、Markdown 格式問題、未引用或過大的證據檔案、停滯任務與未關閉工作階段（支援 `--fix` / `--dry-run` 自動修復；`--strict` 有異常時退出 1） |
| `index` | 重建 `<root>/INDEX.md` 並標記停滯天數（加 `--save-config` 可將 `--lang`、`--stale-days` 與 `--fold-after` 寫入 `config.json`） |
| `list` | 依 `--active`、`--status`、`--module`、`--parent`、`--limit` 篩選檢視任務，支援 `--json` 輸出 |
| `stats` | 彙總各狀態與停滯任務數、工作階段數、模組分布與磁碟佔用（含 `evidence/` 與 `legacy/`），支援 `--json` |

## 自訂語言文案（`config.json`）

內建語言代碼：`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`（`zh-HK`、`zh-Hant`、`ja-JP`、`pt-BR` 等地區標籤會自動對應）。

如需擴充其他語言或覆寫字詞，請編輯 `.agent-archive/config.json`：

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

`overrides.<lang>` 中未填寫的欄位會沿用對應內建語言的預設文案（自訂語言預設回退為英文）；完整欄位清單請見 `skills/task-archive/scripts/task_archive.py` 中的 `LOCALES["en"]`。

## 安全與去識別化

除非明確需要共享，否則請勿將 `.agent-archive/` 提交至版本庫；寫入文件或收集日誌前，務必移除 API Key、Token、密碼、私鑰與敏感個資。

## 執行測試

```sh
python -B -m unittest discover -s tests -v
```

## 授權條款

MIT License，詳見 [LICENSE](../LICENSE)。
