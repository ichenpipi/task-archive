<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

AI エージェントにセッションをまたぐタスク記憶を。節目ごとに計画・意思決定・証跡を保存し、いつでも閉じて新しいセッションからそのまま再開できます。

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | 日本語 | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

導入方法は 2 通りあります。**フル Plugin**（推奨：Antigravity、Claude Code、Codex、WorkBuddy、Cursor でセッション開始時に未完了タスクを自動リマインド）または**単体 Agent Skill**（`SKILL.md` 対応のすべての Agent で利用可能）としてインストールできます。

## 組み込みの要約圧縮や Memory だけでは足りない理由

AI エージェントと複数ステップの作業を進めていると、会話が長くなって出力が逸れたり、別の優先タスクが割り込んだりします。多くの場合、きれいにまとめを頼む前にタブを閉じて新しいチャットを開きます。すると合意した計画や洗い出した制約、一時フォルダの検証レポートが途切れ、次のセッションで昨日却下したアプローチを同じようにやり直してしまいます。

クライアント標準機能にはそれぞれの役割と限界があります：

- **コンテキスト圧縮（Compact）**：長い会議の議事録に近く、変更ファイルは残っても「なぜ別案を却下したのか」「どの制約で詰まったのか」といった理由が抜け落ちがちです。
- **グローバル Memory**：応答言語やスタイルなどプロジェクト横断の好みには向きますが、個別タスクの段階的計画・依存関係・検証スクリーンショットを置く場所ではありません。
- **内蔵の Plan / Artifact パネル**：単一セッションや単一クライアントに閉じており、別チャットや別クライアント（Antigravity から Claude Code / Codex / Cursor へ）へ移ると引き継げません。

> **核となる考え方：すべてのターンを「いつ止まってもよい最後のターン」として扱う。**

`task-archive` はゲームのオートセーブ（Checkpoint）のように動きます。会話の最後にまとめるのを期待せず、計画合意・レビュー反映・検証通過・行き詰まりの切り分けといった節目ごとにワークスペース内の `.agent-archive/` へ進捗と結論を保存します。

![従来セッションと task-archive マイルストーン自動保存の比較](../assets/workflow-compare.png)

## セッションをまたぐ引き継ぎの流れ

1. **進めながら自動で起票・保存**：`/plan` や複数段階の作業では、Agent が `.agent-archive/tasks/YYYYMMDD_<slug>/` を作成し、目標・制約・手順を `TASK.md` に、方針変更と却下理由を `CHANGELOG.md` に、検証レポートやスクリーンショットを `evidence/` にまとめます。
2. **会話が逸れたらそのまま閉じてよい**：コンテキストが重くなったり別件へ移ったりしても、無理に要約させずセッションを閉じられます。直前のマイルストーンはすでにディスク上にあります。
3. **次のセッション（別クライアントでも）自動読込**：翌日ワークスペースを開けば、別のクライアントに切り替えていても Plugin の `SessionStart` が未完了タスクの概要を自動注入します。パスを指定せず関連モジュールを尋ねるだけで、Agent が `TASK.md` と `CHANGELOG.md` を読み、最新ファイルと VCS 状態を確認したうえで旧セッションを「引き継ぎ済み（`superseded`）」にして作業を再開します。

![アーカイブ構成と SessionStart 自動リマインド](../assets/session-handoff-preview.png)

`.agent-archive/` が存在するプロジェクトで新規セッションを開くと、Plugin は次の要約を自動挿入します：

```text
[task-archive] プロジェクトアーカイブ `.agent-archive/` を検出しました（アクティブ目標：1、進行中/下書き/ブロック中：2、未着手：1、完了：3、中止/アーカイブ済み：0）。
現在のアクティブ目標：
- `20261201_auth-v2` [進行中] (1/3 完了（進行中 1、未着手 1）; Auth; 更新 2026-12-03): 認証基盤 v2 への移行を完了
未完了タスク：
- `20261201_auth-refresh` [進行中] (Auth; PR#42; 更新 2026-12-03): トークン更新フロー実装済み、結合テスト待ち
- `20261120_cache-eviction` [下書き（14 日滞留）] (Storage; 更新 2026-11-20): バースト負荷時の LRU メモリ急増を調査
関連モジュールの調査・修正・レビュー前に `.agent-archive/INDEX.md` を確認するか `task-archive` スキルで過去記録を検索し、`/plan` や複数段階・レビュー作業では各マイルストーンでタスクアーカイブを作成または更新してください。
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 主な特徴

### 1. 手動で `@` 指定しなくても、タスク単位で自動読込

手動メモは数日後に `@` で参照し忘れた瞬間に使われなくなります。Plugin 版では新規セッション開始時に未完了タスクの簡潔な一覧だけを注入し、完了済みタスクでコンテキストを圧迫しません。関連モジュールの調査・修正・設計・レビューを始めると、Agent が自ら `.agent-archive/`（完了済みタスクの過去判断を含む）を確認し、最新状態と照合してから着手します。

### 2. 普段は静かで、クライアントも言語もまたいで使える

単発の質問や数行の微修正では発動せず、`/plan`、複数段階の作業、レビュー往復、あるいは小さな修正が膨らんだときだけ記録します。`.agent-archive/` がないプロジェクトでは `SessionStart` Hook が `{}` を返して静かに終了し、トークン消費はゼロです。Antigravity のサブエージェントも自動で除外します。

アーカイブ本体はワークスペースローカルのプレーンな Markdown と JSON（既定ではバージョン管理対象外）なので、今日 Antigravity で立てた計画を明日 Claude Code、Codex、WorkBuddy、Cursor でそのまま続けられます。テンプレート・索引・診断・Hook は 10 言語（`en`、`zh`、`zh-tw`、`ja`、`ko`、`es`、`fr`、`de`、`pt`、`ru`）を標準搭載し、`config.json` で独自拡張もできます。

### 3. 組み込みの健全性チェックと自動修復（目標・未着手・完了アーカイブに対応）

AI に任せきりの Markdown メモは、リンク切れ・一時パス残留・未更新ステータス・書式崩れが溜まりがちです。`checkpoint` は毎回の更新時に軽量チェックを走らせ、`doctor` がアーカイブ全体を監査します：

- **長期目標（`--type goal`）**、**未着手タスク（`--status todo`）**、進行中タスク、完了アーカイブを明確に区別します。目標と未着手タスクは滞留警告の対象外となり、`INDEX.md` がアクティブ目標配下のサブタスク進捗を自動集計します。`checkpoint --decision / --ruled-out / --finding` の 1 コマンドで重要な決定、却下した試行、中間結論を記録でき、`recall` でモジュール別にタスク横断で呼び出せます。`done` に更新する際、`TASK.md` に未チェックの `- [ ]` 項目が残っている場合や記録が簡略すぎる場合は、処理を止めずに注意喚起します。
- 破損した `config.json` / `meta.json`、リンク切れやバックスラッシュ相対パス、`/tmp` / `%TEMP%` やローカル絶対パス（コードフェンス内は除外）、Markdown 書式違反（`config.json` の `"markdown_lint": false` で無効化可）を検出します。
- `evidence/` の未参照ファイルや大容量ファイル、停滞しきい値（既定 7 日）を超えた未更新タスク、完了済みなのにアクティブなセッションが残るタスク、`TASK.md` 本文にあって `meta.refs` に未登録の参照番号、そして有効なサブタスクがすべて完了しクローズを検討できるアクティブ目標を洗い出します。
- `doctor --fix` で欠落した見出しや残存アクティブセッションを安全に修復でき（`--dry-run` プレビューや任意の `--prune-orphaned-evidence` による未参照証跡の削除に対応）、`list`、`stats`、`INDEX.md` の月別 `<details>` 折りたたみにより長期運用でも見通しを保てます。

## インストール

Python 3.8+ のみで動作し、外部パッケージは不要です。どちらの導入方法でも同じコアスクリプトを使用します。

手動設定を省きたい場合は、この GitHub リポジトリ URL を普段使っている Agent に貼り付け、README に沿ってフル Plugin 版をインストールするよう頼むだけで構いません。

### 方法 A：フル Plugin（推奨：`SessionStart` 自動リマインド付き）

プラグインを導入すると、新しいセッション開始時に `.agent-archive/` の有無を自動チェックします。

- **アーカイブあり**：アクティブ目標（最大 3 件、サブタスク進捗付き）、未完了タスク（最大 8 件）、未着手/完了/終了済みの件数、異常ディレクトリ警告をコンテキストへ自動注入し、Git/SVN/Hg/Perforce/UE サブディレクトリからの上位探索やマルチルートワークスペースにも対応します。Claude Code と Codex では `PreCompact` Hook も組み込まれており、コンテキスト圧縮前に保存をリマインドします（未着手の `todo` タスクは自動除外）。
- **アーカイブなし**：`{}` を返して静かに終了し、トークンを消費しません。

各クライアントへの導入方法：

| クライアント | プラグイン設定 |
| :--- | :--- |
| **Antigravity** | リポジトリを `~/.gemini/config/plugins/task-archive/` または `<repo>/.agents/plugins/task-archive/` に配置（ルートの `plugin.json`、`hooks.json`、`rules/AGENTS.md`、`skills/` を読み込み）。 |
| **Claude Code / WorkBuddy** | プラグインマーケットプレイスとして追加（例：Claude Code で `/plugin marketplace add ichenpipi/task-archive` → `/plugin install task-archive@task-archive`）、または `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` を登録（`skills/` と `hooks/claude-codex-hooks.json` を読み込み）。 |
| **Codex** | `.codex-plugin/plugin.json` を含むプラグインディレクトリとしてインストール（`skills/` と `hooks/claude-codex-hooks.json` を読み込み）。 |
| **Cursor** | `.cursor-plugin/plugin.json` で Cursor プラグインとして導入（`skills/` と `hooks/cursor-hooks.json` を自動読み込み）、または方法 B で Skill を導入後に `setup-rules --target .cursor/rules/task-archive.mdc` で常時ルールを有効化し、必要に応じて下の `.cursor/hooks.json` を追加します。 |

任意の `.cursor/hooks.json` 例（Cursor では `"version": 1` とキャメルケース `"sessionStart"` が必須；macOS/Linux は必要に応じて `python3`、Windows の JSON パスは `/` または `\\` を使用）：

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

### 方法 B：Skill のみ（軽量・`SKILL.md` 対応のすべての Agent で利用可能）

[Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill)（Node.js 22.20+）でインストール：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

または `skills/task-archive/`（`SKILL.md`、`references/`、`scripts/`、`locales/`）をお使いのクライアントのスキルディレクトリへコピーします。

| クライアント | プロジェクト単位のスキルパス | グローバルスキルパス |
| :--- | :--- | :--- |
| Antigravity / Codex / 汎用 | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` は完全に自己完結しており、外側のプラグインやフックファイルに依存しません。

### 動作確認

`<skill directory>` をインストール先の `task-archive` スキルディレクトリに置き換え、環境に応じて `python` を `python3` または `py -3` に変えて実行してください：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

導入後に CLI オプションを暗記する必要はありません。普段通り `/plan` や調査・レビューを進めるだけで節目ごとに自動保存されます。途中で手動保存したいときは `task-archive` と伝えるか、新しいセッションで次のように試してください：

> このモジュールを修正する前に `.agent-archive/` の過去記録を確認し、なければタスクアーカイブを作成してください。

## 新しいセッションが過去作業を思い出す仕組み（3 通り）

1. **Skill トリガー（設定不要）**：`.agent-archive/` があるリポジトリでデバッグ・リファクタリング・設計・レビューを始める前に自動トリガーし、単発の簡単な質問は無視します。
2. **2 行のプロジェクトルール（`setup-rules`）**：Skill 単体利用に最適。初回承認後に HTML コメントマーカー付きの 2 行ルールを `AGENTS.md`、`CLAUDE.md`、`.cursor/rules/task-archive.mdc` へ追加（`--dry-run`、`--gitignore`、`--remove` 対応）。
3. **`SessionStart` フック（Antigravity は 2 行ルールも同梱）**：フル Plugin 向け。プロジェクトファイルを一切編集せずにセッション開始時へ未完了タスクを表示し、Antigravity では `rules/AGENTS.md` も自動適用されます。

## ディレクトリ構成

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

各タスクフォルダに、新規セッションからの引き継ぎに必要な情報をひとまとめにします：

- **`TASK.md`**：目標、確認済みの現状、計画、進捗、却下した案、検証コマンドをまとめるメイン文書。
- **`CHANGELOG.md`**：計画の修正、レビュー対応、意思決定の理由を時系列で記録し、同じ落とし穴の再踏みを防ぎます。
- **`SESSIONS.md`**：参加セッションの軽量索引（ホスト環境変数から自動検出、未取得時は再利用可能な `YYYYMMDD-<agent>-<6hex>` を生成）。会話全文は詰め込みません。
- **`evidence/`**：検証レポート、ログ、スクリーンショットを相対パスで保管し、一時フォルダ消去後のリンク切れを防ぎます。

## CLI コマンド一覧

| コマンド | 概要 |
| :--- | :--- |
| `init` | `tasks/YYYYMMDD_<slug>/` を作成し（`--type task\|goal`、`--status todo\|draft\|...` 対応）、初期ドキュメント生成・必要に応じた初回セッション登録・`INDEX.md` 更新を実行 |
| `search` | キーワード、`--module`、`--status`、`--type`、`--ref` でタスク検索（`--no-legacy` 指定時を除き `tasks/<id>/legacy/*.md` の移行済み読み取り専用ノートも対象） |
| `recall` | 全タスクを横断してキーワード、`--module`、`--kind decision\|ruled_out\|finding`、`--status`、または `--task` で構造化された決定、却下した試行、重要な結論を呼び出し（`--limit` と `--json` 対応） |
| `checkpoint` | ステータス/種別（`--type`）、構造化された決定/却下した試行/重要な結論（`--decision` / `--ruled-out` / `--finding`）、変更履歴（`--note` 対応）、自動検出セッション要約、証跡ファイル、`TASK.md` ヘッダ、`done` 時の未チェック項目/簡略記録の確認、`INDEX.md` を 1 回で更新 |
| `setup-rules` | `AGENTS.md` / `CLAUDE.md` / `.mdc` や `.claude/`・`.github/` などの隠しルール配下に管理対象の 2 行リマインドルールを追加・更新・削除 |
| `log-session` | セッション行を追加・更新。引き継ぎ時は `--supersede-active` で旧アクティブセッションを自動置換 |
| `log-change` | `CHANGELOG.md` に変更/レビュー記録を追記し、チケット参照を統合して、必要に応じて `--kind` で `meta.json` にも同期保存し（`recall` 検索対象）、`TASK.md` ヘッダを同期 |
| `collect` | レポート・ログ・スクリーンショットを `evidence/` にコピーし、相対 Markdown リンクを出力 |
| `set-status` | ステータスと要約を更新し、`TASK.md` ヘッダ同期、任意のセッション終了、リンクおよび Markdown 形式検査、`done` 時の未チェック項目と簡略記録の注意喚起を実行 |
| `doctor` | アーカイブを検査し（`--task` を複数回指定して検査と修復の対象タスクを限定可能）、`config.json` / メタデータ異常・リンク問題・Markdown 形式・未参照/大容量証跡・滞留タスク・未終了セッション・完了タスクの未チェック項目・クローズ可能な目標提案を検出（`--fix` / `--dry-run` で安全修復、`--strict` で異常時終了コード 1） |
| `index` | `<root>/INDEX.md` を再生成し、アクティブ目標・進行中・未着手・完了・中止/アーカイブ済みごとに分類して滞留日数を付与（`--save-config` で `--lang` / `--stale-days` / `--fold-after` を `config.json` に保存） |
| `list` | `--active`、`--status`、`--type`、`--module`、`--parent`、`--limit` でタスクと目標進捗を一覧表示（`--json` 対応） |
| `stats` | アクティブ目標・各ステータス/滞留/異常タスク数・セッション数・モジュール分布・ディスク使用量（`evidence/` と `legacy/`）を集計（`--json` 対応） |

## カスタム言語ラベル（`config.json`）

組み込み言語コード：`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`（`ja-JP`, `zh-HK`, `pt-BR` などの地域タグは自動正規化されます）。

他の言語を追加したりラベルを上書きするには `.agent-archive/config.json` を編集します：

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

`overrides.<lang>` で省略されたキーは、組み込み言語ではその言語のデフォルト訳を維持し、カスタム言語では英語デフォルトにフォールバックします。上書き可能な全キーは `skills/task-archive/scripts/task_archive.py` 内の `LOCALES["en"]` を参照してください。

## セキュリティと機密情報の除外

明示的に共有したい場合を除き、`.agent-archive/` はバージョン管理（Git など）に含めないでください。ドキュメント記述やログ収集の前には必ず API キー、トークン、パスワード、秘密鍵、個人情報を削除・マスクしてください。

## テスト実行

```sh
python -B -m unittest discover -s tests -v
```

## ライセンス

MIT License。詳細は [LICENSE](../LICENSE) を参照してください。
