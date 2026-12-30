<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

為 AI Agent 裝上跨工作階段任務記憶：在每個關鍵節點存下方案、決策和證據，隨時關閉對話，另開新工作階段也能自動接上進度。

[English](../README.md) | [简体中文](README.zh-CN.md) | 繁體中文 | [日本語](README.ja.md) | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

支援兩種安裝方式：**安裝完整外掛（Plugin）**（推薦，在 Antigravity、Claude Code、Codex、WorkBuddy 與 Cursor 中，開啟新工作階段會自動帶入未完成任務），或**只裝 Skill**（適用所有支援 `SKILL.md` 的 Agent）。

## 為什麼內建壓縮與 Memory 還不夠？

用 Agent 推進複雜任務時，常遇到上下文越聊越長、輸出開始跑偏，或臨時插進其他事項。多數時候不會特意停下來請 AI 寫總結，順手把舊工作階段擱在一旁另開新對話，前面花幾十分鐘釐清的方案、限制條件與暫存資料夾裡的驗證報告就全斷了線。更麻煩的是重複踩坑：上一個工作階段已排除的死胡同或剛被打回的做法，換個對話 AI 又原封不動再走一次。

用戶端內建功能各有適用範圍：

- **上下文壓縮（Compact）**：像長會議的紀要，壓完後改過哪些檔案大致還在，但為什麼放棄某個方案、踩過什麼底層限制，這類細節很容易遺失。
- **全域 Memory**：適合記跨專案的個人偏好（如回覆語言、排版習慣），不適合塞單一任務的分階段計畫、相依關係與驗證截圖。
- **內建 Plan / Artifact 面板**：多半綁在單一工作階段或單一用戶端，一換對話，或從 Antigravity 切到 Codex、Claude Code、Cursor，上下文還是接不上。

> **核心理念：把每一輪對話都當成隨時可能停下的最後一輪。**

`task-archive` 的做法類似遊戲裡的自動存檔（Checkpoint）：不指望聊完再總結，只要走到關鍵節點（定完方案、改完評審、跑過驗證，或排除了走不通的思路），AI 就順手把進度與結論寫進工作區本機的 `.agent-archive/` 目錄。

![傳統工作階段與 task-archive 關鍵節點自動存檔對比](../assets/workflow-compare.png)

## 一次真實的跨工作階段接力

1. **推進中自動建檔與存檔**：在 `/plan` 或多階段任務裡，Agent 會自動在 `.agent-archive/tasks/YYYYMMDD_<slug>/` 下建檔，把目標、限制與實施步驟記進 `TASK.md`，把方案修訂與排除原因記到 `CHANGELOG.md`，並將暫存資料夾的驗證報告或截圖收進 `evidence/`。
2. **聊偏或切事時直接關閉對話**：上下文拉長跑偏或需要切換任務時，不必強行拉回，也不必刻意要求總結，直接擱置即可，上一個里程碑已經落盤。
3. **新工作階段（甚至換用戶端）自動讀檔**：隔天開啟專案，就算換了另一個用戶端，只要裝了 Plugin 版，開啟新工作階段時 `SessionStart` 就會帶入未結束任務摘要。照平常習慣直接聊相關模組，不用提封存路徑，Agent 會自行讀完 `TASK.md` 與 `CHANGELOG.md`，先對照最新工作區檔案與版本狀態核實進度，將中斷的舊工作階段標為「已接替」再接著做。

![任務封存目錄結構與新工作階段自動讀檔效果](../assets/session-handoff-preview.png)

在已有 `.agent-archive/` 的專案中開啟新工作階段時，外掛實際注入的摘要如下：

```text
[task-archive] 偵測到專案任務封存 `.agent-archive/`（活躍目標：1，進行中/待確認/阻塞：2，待辦：1，已完成：3，已放棄/已封存：0）。
目前活躍目標：
- `20261201_auth-v2` [進行中] (1/3 已完成（進行中 1，待辦 1）; Auth; 更新 2026-12-03): 完成驗證體系 v2 升級
目前未結束任務：
- `20261201_auth-refresh` [進行中] (Auth; PR#42; 更新 2026-12-03): 已完成權杖更新流程改造，待補整合測試
- `20261120_cache-eviction` [待確認（停滯 14 天）] (Storage; 更新 2026-11-20): 排查高流量下 LRU 記憶體峰值
開始除錯、修改或審查相關模組前，先看 `.agent-archive/INDEX.md` 或用 `task-archive` 技能搜尋歷史紀錄；遇到 `/plan`、跨工作階段、分階段或審查任務，請在關鍵節點新建或更新任務封存。
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 核心特性

### 1. 依任務自動讀檔，不用主動提醒

手動記筆記最常出問題的地方，是隔兩天開新工作階段時忘了 `@` 舊文件。裝上 Plugin 版後，每次開新工作階段只帶入未結束任務的精簡摘要，不會把數十條已結案紀錄全塞進上下文佔用 Token。只要你在對話中排查、修改、設計或評審某個模組，Agent 會先查 `.agent-archive/`（含已完成任務的決策與踩坑），核對現況後再動手。

### 2. 平時零打擾，跨用戶端與語言通用

單輪問答與改一兩行的小修不會觸發封存，只有 `/plan`、跨工作階段、分階段、多輪評審，或小改動滾雪球變複雜時才會自動建檔。開啟沒有 `.agent-archive/` 的專案時，`SessionStart` Hook 靜默回傳 `{}`、零 Token 消耗，並自動過濾 Antigravity 子工作階段避免無效注入。

封存內容是留在工作區本機的純 Markdown 與 JSON（預設不進版本庫），今天用 Antigravity 定方案，明天切到 Claude Code、Codex、WorkBuddy 或 Cursor 照樣接得上。模板、索引、診斷與 Hook 內建 10 種語言（`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`），並支援在 `config.json` 中自訂擴充。

### 3. 內建檢查與修復，兼顧目標、待辦與已完成封存

讓 AI 隨手寫 Markdown 筆記，過一陣子容易冒出失效連結、暫存目錄路徑、狀態忘改或格式寫亂的問題。`checkpoint` 每次儲存都會順手驗證，`doctor` 則負責全庫檢查：

- 完整區分**長期目標（`--type goal`）**、**待辦任務（`--status todo`）**、活躍執行任務與已完成封存：目標與待辦不會觸發停滯告警，`INDEX.md` 會自動彙總活躍目標下的子任務完成進度；支援以 `checkpoint --decision / --ruled-out / --finding` 一條指令記錄關鍵決策、已排除嘗試與中間結論，並透過 `recall` 依模組跨任務檢索；標記 `done` 時若 `TASK.md` 仍留有未勾選的 `- [ ]` 項目或紀錄偏簡略，會給出非阻斷提醒。
- 查出損壞的 `config.json` / `meta.json`、失效連結或反斜線相對路徑、正文殘留的 `/tmp` / `%TEMP%` 與本機絕對路徑（自動略過程式碼區塊），以及 Markdown 語法規範問題（可在 `config.json` 用 `"markdown_lint": false` 關閉）。
- 檢出 `evidence/` 中未引用或過大的證據檔、超過門檻未更新的停滯任務（預設 7 天）、任務已結案但工作階段仍標為「進行中」的殘留紀錄、正文提及但未登記到 `meta.refs` 的單號，以及所有有效子任務已完成、可評估關閉的活躍目標。
- 支援用 `doctor --fix` 自動修復缺少的標題與殘留的進行中工作階段（可先 `--dry-run` 預覽，按需加 `--prune-orphaned-evidence` 清理未引用證據）；搭配 `list`、`stats` 與 `INDEX.md` 按月 `<details>` 折疊，任務累積多了也不亂。

## 安裝方式

僅需 Python 3.8+，零第三方套件相依。兩種安裝方式共用同一套核心腳本。

不想手動設定的話，直接把這個 GitHub 倉庫連結貼給你正在用的 Agent，請它照著 README 幫你裝完整 Plugin 版即可。

### 方式 A：安裝完整 Plugin（推薦，開場自動提醒未結束任務）

安裝插件後，每次開啟新工作階段都會自動檢查目前工作區是否存在 `.agent-archive/`：

- **有封存目錄**：自動帶入活躍目標（最多 3 筆，附子任務進度）、未結束任務（最多 8 筆）、待辦/已完成/已關閉計數及異常目錄提醒，支援在 Git/SVN/Hg/Perforce/UE 子目錄向上查找與多工作區彙整。在 Claude Code 與 Codex 中也掛載了 `PreCompact` Hook，在上下文壓縮前提醒儲存（自動排除尚未開工的 `todo` 任務）。
- **沒有封存目錄**：靜默輸出 `{}` 結束，不消耗 Token，也不干擾其他專案。

各用戶端安裝方式：

| 用戶端 | 插件放置 / 註冊方式 |
| :--- | :--- |
| **Antigravity** | 放到 `~/.gemini/config/plugins/task-archive/` 或 `<專案根目錄>/.agents/plugins/task-archive/`（讀取根目錄 `plugin.json`、`hooks.json`、`rules/AGENTS.md` 與 `skills/`）。 |
| **Claude Code / WorkBuddy** | 將本儲存庫加入插件市集（例如在 Claude Code 執行 `/plugin marketplace add ichenpipi/task-archive`，再執行 `/plugin install task-archive@task-archive`），或註冊 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json`（自動載入 `skills/` 與 `hooks/claude-codex-hooks.json`）。 |
| **Codex** | 將本儲存庫作為含 `.codex-plugin/plugin.json` 的插件目錄安裝載入（自動載入 `skills/` 與 `hooks/claude-codex-hooks.json`）。 |
| **Cursor** | 透過 `.cursor-plugin/plugin.json` 安裝為 Cursor 插件（自動載入 `skills/` 與 `hooks/cursor-hooks.json`）；也可依方式 B 只裝 Skill，再執行 `setup-rules --target .cursor/rules/task-archive.mdc` 啟用常駐規則，需要時再參考下方設定 `.cursor/hooks.json`。 |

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

### 方式 B：只裝 Skill（輕量通用，所有支援 `SKILL.md` 的 Agent 通用）

使用 [Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill) 安裝（需要 Node.js 22.20+）：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

或將 `skills/task-archive/`（含 `SKILL.md`、`references/`、`scripts/` 與 `locales/`）複製到對應技能目錄：

| 用戶端 | 專案級技能目錄 | 全域技能目錄 |
| :--- | :--- | :--- |
| Antigravity / Codex / 通用 | `<專案根目錄>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<專案根目錄>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<專案根目錄>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` 完全獨立，不依賴外層任何插件清單或 Hook 檔案。

### 驗證安裝

把 `<skill directory>` 換成已安裝 `task-archive` 技能的實際目錄（macOS/Linux 視情況改用 `python3`，Windows 可用 `py -3`）：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

裝完不用背指令，平時照常用 `/plan` 討論方案、排查問題或做評審，走到關鍵節點時 Agent 會自動建檔並更新進度；中途想手動存檔，順口提一句 `task-archive` 或在新工作階段試一句：

> 開始改這個模組前，先看 `.agent-archive/` 有沒有先前的紀錄，沒有的話幫我建立任務封存。

## 如何讓新工作階段想起先前進度？（3 種方式）

1. **Skill 觸發詞（零設定）**：只要專案中有 `.agent-archive/`，在除錯、重構、設計方案或程式碼審查前就會優先觸發；簡單單輪問答不觸發。
2. **寫入 2 行專案規則（`setup-rules`）**：適合只裝 Skill 的使用者。首次建檔經同意後，將帶起止標記的 2 行提醒寫入 `AGENTS.md`、`CLAUDE.md` 或 `.cursor/rules/task-archive.mdc`，後續可隨時更新或清理（支援 `--dry-run` 預覽、`--gitignore` 忽略封存目錄、`--remove` 一鍵移除）。
3. **`SessionStart` Hook（Antigravity 另內建 2 行常駐規則）**：適合完整插件使用者，免修改專案檔案即可在每次開場看到未結束任務；Antigravity 還會自動載入 `rules/AGENTS.md`。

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

單一任務目錄集中收納跨工作階段交接所需的全部資料：

- **`TASK.md`**：交接主文件，記錄目標、已核實現況、方案、目前進度、已排除思路與驗證指令。
- **`CHANGELOG.md`**：依時間記錄每次方案變更、評審修改與決策原因，避免換工作階段後重踩舊坑。
- **`SESSIONS.md`**：輕量工作階段索引（支援自動偵測宿主工作階段 ID，取不到時自動產生可重複使用的 `YYYYMMDD-<agent>-<6hex>`），不塞完整對話紀錄。
- **`evidence/`**：存放驗證報告、日誌與截圖，正文透過相對路徑引用，避免暫存目錄失效後出現斷鏈。

## CLI 常用指令

| 指令 | 功能 |
| :--- | :--- |
| `init` | 建立 `tasks/YYYYMMDD_<slug>/` 目錄（支援 `--type task\|goal` 與 `--status todo\|draft\|...`）、產生初始文件、視需要登記首個工作階段並更新 `INDEX.md` |
| `search` | 依關鍵字、`--module`、`--status`、`--type` 或 `--ref` 搜尋任務（預設一併搜尋 `tasks/<id>/legacy/*.md` 中的歷史舊文件，加 `--no-legacy` 可略過） |
| `recall` | 跨全部任務依關鍵字、`--module`、`--kind decision\|ruled_out\|finding`、`--status` 或 `--task` 檢索結構化決策、已排除嘗試與關鍵結論，支援 `--limit` 與 `--json` |
| `checkpoint` | 一條指令同步完成修改狀態/類型（`--type`）、記錄結構化決策/已排除嘗試/關鍵結論（`--decision` / `--ruled-out` / `--finding`）、寫入修訂紀錄（支援 `--note`）、自動偵測並刷新工作階段摘要、收集證據、同步標頭、檢查 `done` 未勾選項目/簡略紀錄與更新索引 |
| `setup-rules` | 在 `AGENTS.md` / `CLAUDE.md` / `.mdc` 或 `.claude/`、`.github/` 等隱藏規則目錄寫入、更新或一鍵移除帶起止標記的 2 行提醒規則 |
| `log-session` | 登記或更新工作階段紀錄；新工作階段接手時加上 `--supersede-active` 將舊工作階段標為已接手 |
| `log-change` | 在 `CHANGELOG.md` 新增修訂或審查紀錄、合併單號、視需要透過 `--kind` 同步寫入 `meta.json` 供 `recall` 檢索，並同步 `TASK.md` 標頭 |
| `collect` | 將報告、日誌或截圖複製到 `evidence/` 並列印相對路徑 Markdown 連結 |
| `set-status` | 修改狀態與摘要、同步 `TASK.md` 標頭、視需要關閉進行中工作階段，並檢查連結、Markdown 格式及 `done` 時的未勾選項目與簡略紀錄提示 |
| `doctor` | 掃描封存庫（可重複傳入 `--task` 將檢查與修復限定到指定任務），列出 `config.json` / 中繼資料異常、失效連結、Markdown 格式問題、未引用或過大的證據檔案、停滯任務、未關閉工作階段、已完結任務的未勾選項目及可關閉目標建議（支援 `--fix` / `--dry-run` 自動修復；`--strict` 有異常時退出 1） |
| `index` | 重建 `<root>/INDEX.md`，依活躍目標、進行中、待辦、已完成與已放棄/封存分組並標記停滯天數（加 `--save-config` 可將 `--lang`、`--stale-days` 與 `--fold-after` 寫入 `config.json`） |
| `list` | 依 `--active`、`--status`、`--type`、`--module`、`--parent`、`--limit` 篩選檢視任務與目標進度，支援 `--json` 輸出 |
| `stats` | 彙總活躍目標、各狀態與停滯任務數、工作階段數、模組分布與磁碟佔用（含 `evidence/` 與 `legacy/`），支援 `--json` |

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
