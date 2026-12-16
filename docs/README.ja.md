<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

AI エージェントにセッションをまたぐタスク記憶を——節目ごとに計画・意思決定・証跡を保存し、いつでも閉じて新しいセッションからそのまま再開できます。

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | 日本語 | [한국어](README.ko.md) | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive` は計画、変更履歴、セッションポインタ、テスト証跡をマイルストーンごとに `.agent-archive/` へ保存します。**単体 Agent Skill** としても、**フル Plugin**（Antigravity、Claude Code、Codex、WorkBuddy、Cursor でのセッション開始時自動リマインド付き）としても導入できます。

## 解決する課題

実際の AI セッションでは「完了したので要約してください」と綺麗に終わることは稀です。コンテキストが逸れたり優先順位が変わったりするとタブを閉じて新しいチャットを開き、途中の設計、却下した案、一時フォルダのテスト結果が失われがちです。

`task-archive` は次の 3 点を解決します。

1. **途中で離脱しても文脈を失わない**：終了時の要約を待たず、設計合意・レビュー対応・テスト通過といった節目で保存します。新しいセッションで再開すると現行コードを確認したうえで、前のアクティブセッションを自動的に `superseded` に更新します。
2. **タスクごとに 1 フォルダ、一時リンク切れを防止**：仕様書（`TASK.md`）、変更履歴（`CHANGELOG.md`）、セッション一覧（`SESSIONS.md`）、レポート・スクリーンショット（`evidence/`）をひとまとめにし、`%TEMP%` や `/tmp`、存在しないリンクが残っていれば警告します。
3. **新しいセッションが過去の作業を思い出す**：ルートに `INDEX.md` を自動生成（`draft` / `in_progress` のタスクが 7 日以上更新されていない場合に滞留日数を表示）し、高速な `search` コマンドを提供。プラグイン導入時はセッション開始時に自動で未完了タスクを通知します。

## 動作イメージ

`.agent-archive/` を含むプロジェクトで新しいセッションを開くと、プラグインが次のサマリーを自動注入します：

```text
[task-archive] プロジェクトアーカイブ `.agent-archive/` を検出しました（進行中/下書き/ブロック中：2、完了：3、中止/アーカイブ済み：0）。
未完了タスク：
- `20261201_auth-refresh` [進行中] (Auth; PR#42; 更新 2026-12-03): トークン更新フロー実装済み、結合テスト待ち
- `20261120_cache-eviction` [下書き（14 日滞留）] (Storage; 更新 2026-11-20): バースト負荷時の LRU メモリ急増を調査
関連モジュールの調査・修正・レビュー前に `.agent-archive/INDEX.md` を確認するか `task-archive` スキルで過去記録を検索し、`/plan` や複数段階・レビュー作業では各マイルストーンでタスクアーカイブを作成または更新してください。
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## インストール

Python 3.8+ のみで動作し、外部パッケージは不要です。どちらの導入方法でも同じコアスクリプトを使用します。

### 方法 A：Skill のみ（`SKILL.md` 対応のすべての Agent で利用可能）

[Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill)（Node.js 22.20+）でインストール：

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

または `skills/task-archive/`（`SKILL.md`、`scripts/`、`locales/`）をお使いのクライアントのスキルディレクトリへコピーします。

| クライアント | プロジェクト単位のスキルパス | グローバルスキルパス |
| :--- | :--- | :--- |
| Antigravity / Codex / 汎用 | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/` は完全に自己完結しており、外側のプラグインやフックファイルに依存しません。

### 方法 B：フル Plugin（`SessionStart` 自動リマインド付き）

プラグインを導入すると、新しいセッション開始時に `.agent-archive/` の有無を自動チェックします。

- **アーカイブあり**：未完了タスクの簡潔なサマリー（最大 8 件＋完了・終了件数＋破損ディレクトリ警告）をコンテキストへ自動注入。Git/SVN/Hg/Perforce/UE サブディレクトリからの上位探索やマルチルートワークスペースにも対応します。
- **アーカイブなし**：`{}` を返して静かに終了し、トークンを消費しません。

各クライアントへの導入方法：

| クライアント | プラグイン設定 |
| :--- | :--- |
| **Antigravity** | リポジトリを `~/.gemini/config/plugins/task-archive/` または `<repo>/.agents/plugins/task-archive/` に配置（ルートの `plugin.json`、`hooks.json`、`rules/AGENTS.md`、`skills/` を読み込み）。 |
| **Claude Code / WorkBuddy** | プラグインマーケットプレイスとして追加（例：Claude Code で `/plugin marketplace add ichenpipi/task-archive` → `/plugin install task-archive@task-archive`）、または `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` を登録（`skills/` と `hooks/claude-codex-hooks.json` を読み込み）。 |
| **Codex** | `.codex-plugin/plugin.json` を含むプラグインディレクトリとしてインストール（`skills/` と `hooks/claude-codex-hooks.json` を読み込み）。 |
| **Cursor** | `.cursor-plugin/plugin.json` で Cursor プラグインとして導入（`skills/` と `hooks/cursor-hooks.json` を自動読み込み）、または方法 A で Skill を導入後に `setup-rules --target .cursor/rules/task-archive.mdc` で常時ルールを有効化し、必要に応じて下の `.cursor/hooks.json` を追加します。 |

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

### 動作確認

`<skill directory>` をインストール先の `task-archive` スキルディレクトリに置き換え、環境に応じて `python` を `python3` または `py -3` に変えて実行してください：

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

その後、新しいセッションで次のように試してください：

> このモジュールを修正する前に `.agent-archive/` の過去記録を確認し、なければタスクアーカイブを作成してください。

## 新しいセッションが過去作業を思い出す仕組み（3 通り）

1. **Skill トリガー（設定不要）**：`.agent-archive/` があるリポジトリでデバッグ・リファクタリング・設計・レビューを始める前に自動トリガーし、単発の簡単な質問は無視します。
2. **2 行のプロジェクトルール（`setup-rules`）**：Skill 単体利用に最適。初回承認後に HTML コメントマーカー付きの 2 行ルールを `AGENTS.md`、`CLAUDE.md`、`.cursor/rules/task-archive.mdc` へ追加（`--dry-run`、`--gitignore`、`--remove` 対応）。
3. **`SessionStart` フック（Antigravity は 2 行ルールも同梱）**：フル Plugin 向け。プロジェクトファイルを一切編集せずにセッション開始時へ未完了タスクを表示し、Antigravity では `rules/AGENTS.md` も自動適用されます。

## 主な機能

- **依存ゼロ**：Python 3.8+ 標準ライブラリのみで実装（`skills/task-archive/scripts/` と `hooks/session_start.py`）。
- **多言語対応**：10 言語（`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`）を標準内蔵し、テンプレート・索引・診断・`setup-rules`・`SessionStart` フックを一貫してローカライズ。`.agent-archive/config.json` でデフォルト保存および他言語のカスタム上書きも可能です。
- **1 コマンドでマイルストーン更新**：`checkpoint` 1 回でステータス変更、`CHANGELOG.md` 追記、`SESSIONS.md` 更新、`evidence/` 収集、`TASK.md` ヘッダ同期、リンクおよび Markdown 形式検査、`INDEX.md` 再生成をまとめて実行します。
- **ホストのセッション ID 不要でも動作**：クライアントから ID を取得できればそのまま使い、取得できない場合は短縮 ID（`YYYYMMDD-<agent>-<6hex>`）を自動発行して同一セッション内で再利用できます。
- **アーカイブ全体の健全性診断**：`doctor`（`--strict` で問題検出時に終了コード 1）で不正な `config.json` / `meta.json`、リンク切れやバックスラッシュ相対パス、一時パスやローカル絶対パス（コードブロック除外）、Markdown 形式エラー（`config.json` の `"markdown_lint": false` で無効化可能）、滞留タスク、クローズ済みタスクに残るアクティブセッションを一括検出します。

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

## CLI コマンド一覧

| コマンド | 概要 |
| :--- | :--- |
| `init` | `tasks/YYYYMMDD_<slug>/` を作成し、初期ドキュメント生成・必要に応じた初回セッション登録・`INDEX.md` 更新を実行 |
| `search` | キーワード、`--module`、`--status`、`--ref` でタスク検索（`--no-legacy` 指定時を除き `tasks/<id>/legacy/*.md` の移行済み読み取り専用ノートも対象） |
| `checkpoint` | ステータス、変更履歴（`--note` 簡易指定対応）、自動検出セッション要約、証跡ファイル、`TASK.md` ヘッダ、`INDEX.md` を 1 回で更新 |
| `setup-rules` | `AGENTS.md` / `CLAUDE.md` / `.mdc` や `.claude/`・`.github/` などの隠しルール配下に管理対象の 2 行リマインドルールを追加・更新・削除 |
| `log-session` | セッション行を追加・更新。引き継ぎ時は `--supersede-active` で旧アクティブセッションを自動置換 |
| `log-change` | `CHANGELOG.md` に変更・レビュー記録を追記し、チケット参照を統合して `TASK.md` ヘッダを同期 |
| `collect` | レポート・ログ・スクリーンショットを `evidence/` にコピーし、相対 Markdown リンクを出力 |
| `set-status` | ステータスと要約を更新し、`TASK.md` ヘッダ同期・任意のセッション終了・リンクおよび Markdown 形式検査を実行 |
| `doctor` | アーカイブ全体を検査し、`config.json` / メタデータ異常・リンク問題・Markdown 形式・未参照/大容量証跡・滞留タスク・未終了セッションを検出（`--fix` / `--dry-run` で安全修復、`--strict` で異常時終了コード 1） |
| `index` | `<root>/INDEX.md` を再生成し滞留日数を付与（`--save-config` で `--lang` / `--stale-days` / `--fold-after` を `config.json` に保存） |
| `list` | `--active`、`--status`、`--module`、`--parent`、`--limit` でタスクを一覧表示（`--json` 対応） |
| `stats` | タスク件数・滞留/異常数・セッション数・モジュール分布・ディスク使用量（`evidence/` と `legacy/`）を集計（`--json` 対応） |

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
