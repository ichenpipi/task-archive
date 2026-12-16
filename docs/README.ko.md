<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

AI 에이전트를 위한 세션 간 작업 메모리 — 주요 마일스톤마다 계획, 의사결정, 증적을 저장해 언제 닫고 새 채팅을 열어도 바로 이어갈 수 있습니다.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | 한국어 | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

`task-archive`는 계획, 변경 이력, 세션 포인터, 테스트 증적을 마일스톤마다 `.agent-archive/`에 저장합니다. **단독 Agent Skill**로 설치하거나 **전체 Plugin**(Antigravity, Claude Code, Codex, WorkBuddy, Cursor에서 세션 시작 시 자동 알림 지원)으로 설치할 수 있습니다.

## 왜 필요한가요?

실제 AI 세션은 "마무리 요약해 줘"로 깔끔하게 끝나는 경우가 드뭅니다. 컨텍스트가 길어지거나 우선순위가 바뀌면 탭을 닫고 새 대화를 시작하게 되고, 그사이 정리한 계획, 이미 배제한 시도, 임시 폴더의 테스트 리포트가 함께 사라집니다.

`task-archive`는 세 가지 일상적인 불편을 해결합니다.

1. **중간에 멈춰도 맥락 유지**: 종료 시점 요약을 기다리지 않고 계획 합의, 리뷰 반영, 테스트 통과 같은 실제 마일스톤에서 바로 기록합니다. 새 세션이 이어받을 때는 실제 코드를 먼저 확인한 뒤 이전 활성 세션을 `superseded`로 표시합니다.
2. **작업별 단일 폴더, 깨진 임시 링크 방지**: 작업 명세(`TASK.md`), 변경 이력(`CHANGELOG.md`), 세션 목록(`SESSIONS.md`), 리포트·스크린샷(`evidence/`)을 한 폴더에 보관하고 `%TEMP%`, `/tmp`, 깨진 상대 경로가 남아 있으면 경고합니다.
3. **새 세션이 과거 작업을 기억**: 루트 `INDEX.md`를 자동 유지(`draft` / `in_progress` 작업이 7일 이상 업데이트되지 않으면 정체 일수 표시)하고 빠른 `search` 명령을 제공합니다. 플러그인 설치 시 세션 시작마다 미완료 작업 요약을 자동 주입합니다.

## 실제 동작 예시

`.agent-archive/`가 있는 프로젝트에서 새 세션을 열면 플러그인이 아래 요약을 자동으로 주입합니다:

```text
[task-archive] 프로젝트 아카이브 `.agent-archive/` 감지됨 (진행 중/초안/차단됨: 2, 완료: 3, 중단됨/보관됨: 0).
미완료 작업:
- `20261201_auth-refresh` [진행 중] (Auth; PR#42; 업데이트 2026-12-03): 토큰 갱신 흐름 구현 완료, 통합 테스트 대기
- `20261120_cache-eviction` [초안 (14일 정체)] (Storage; 업데이트 2026-11-20): 버스트 부하 시 LRU 메모리 급증 원인 분석
관련 모듈을 디버깅, 수정 또는 리뷰하기 전에 `.agent-archive/INDEX.md`를 확인하거나 `task-archive` 스킬로 이전 기록을 검색하고, `/plan`·다단계·리뷰 작업은 각 마일스톤마다 작업 아카이브를 생성하거나 업데이트하세요.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 설치 방법

Python 3.8+만 있으면 되며 외부 패키지는 필요 없습니다. 두 설치 방식 모두 동일한 핵심 스크립트를 사용합니다.

### 방법 A: Skill만 설치 (`SKILL.md`를 지원하는 모든 Agent 공용)

[Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill)(Node.js 22.20+)로 설치:

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

또는 `skills/task-archive/`(`SKILL.md`, `scripts/`, `locales/`)를 클라이언트의 스킬 폴더에 복사하세요.

| 클라이언트 | 프로젝트 스킬 경로 | 전역 스킬 경로 |
| :--- | :--- | :--- |
| Antigravity / Codex / 범용 | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/`는 완전히 독립적이며 외부 플러그인이나 훅 파일에 의존하지 않습니다.

### 방법 B: 전체 Plugin 설치 (`SessionStart` 자동 알림 추가)

플러그인을 설치하면 매 새 세션 시작 시 `.agent-archive/` 존재 여부를 자동으로 확인합니다.

- **아카이브 있음**: 간결한 요약(미완료 작업 최대 8건 + 완료/종료 건수 + 손상된 작업 폴더 경고)을 시작 컨텍스트에 주입하며, Git/SVN/Hg/Perforce/UE 하위 디렉터리 상위 탐색과 멀티 루트 워크스페이스를 지원합니다.
- **아카이브 없음**: `{}`만 반환하고 조용히 종료하여 토큰을 소비하지 않습니다.

클라이언트별 설정:

| 클라이언트 | 플러그인 설정 |
| :--- | :--- |
| **Antigravity** | 저장소를 `~/.gemini/config/plugins/task-archive/` 또는 `<repo>/.agents/plugins/task-archive/`에 배치(루트 `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skills/` 사용). |
| **Claude Code / WorkBuddy** | 플러그인 마켓플레이스로 추가(예: Claude Code에서 `/plugin marketplace add ichenpipi/task-archive` 후 `/plugin install task-archive@task-archive`)하거나 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` 등록(`skills/` 및 `hooks/claude-codex-hooks.json` 로드). |
| **Codex** | `.codex-plugin/plugin.json`이 포함된 플러그인 디렉터리로 설치(`skills/` 및 `hooks/claude-codex-hooks.json` 로드). |
| **Cursor** | `.cursor-plugin/plugin.json`으로 Cursor 플러그인을 설치(`skills/` 및 `hooks/cursor-hooks.json` 자동 로드)하거나, 방법 A로 Skill을 설치한 뒤 `setup-rules --target .cursor/rules/task-archive.mdc`로 상시 규칙을 켜고 필요 시 아래 `.cursor/hooks.json`을 추가하세요. |

선택적 `.cursor/hooks.json` 예시 (Cursor는 `"version": 1`과 카멜케이스 `"sessionStart"`가 필요합니다; macOS/Linux는 필요 시 `python3`, Windows JSON 경로는 `/` 또는 `\\` 사용):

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

### 설치 확인

`<skill directory>`를 설치된 `task-archive` 스킬 폴더로 바꾸고, 환경에 따라 `python` 대신 `python3` 또는 `py -3`을 사용하세요:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

그다음 새 세션에서 이렇게 입력해 보세요:

> 이 모듈을 수정하기 전에 `.agent-archive/`에 이전 기록이 있는지 확인하고, 없으면 작업 아카이브를 만들어 줘.

## 새 세션이 과거 작업을 기억하는 방법 (3가지)

1. **Skill 트리거(설정 불필요)**: `.agent-archive/`가 있는 프로젝트에서 디버깅, 리팩터링, 설계, 코드 리뷰 시작 전에 우선 트리거되며 단순 단발 질문은 무시합니다.
2. **2줄 프로젝트 규칙(`setup-rules`)**: Skill 단독 사용자에게 적합합니다. 동의 후 HTML 주석 마커로 감싼 2줄 알림 규칙을 `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/task-archive.mdc`에 추가합니다(`--dry-run`, `--gitignore`, `--remove` 지원).
3. **`SessionStart` 훅(Antigravity는 2줄 규칙 기본 포함)**: 전체 Plugin 사용자용으로 프로젝트 파일을 건드리지 않고 매 세션 시작 시 미완료 작업을 보여주며, Antigravity에서는 내장 `rules/AGENTS.md`도 자동 로드됩니다.

## 주요 기능

- **외부 의존성 없음**: 순수 Python 3.8+ 표준 라이브러리 구현(`skills/task-archive/scripts/`, `hooks/session_start.py`).
- **다국어 지원**: 10개 주요 언어(`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`)를 기본 내장해 템플릿, 인덱스, 진단, `setup-rules`, `SessionStart` 훅 전반에 일관 적용합니다. 기본 언어는 `.agent-archive/config.json`에 저장되며 다른 언어의 커스텀 오버라이드도 지원합니다.
- **한 번의 명령으로 마일스톤 기록**: `checkpoint` 하나로 상태 변경, `CHANGELOG.md` 추가, `SESSIONS.md` 갱신, `evidence/` 파일 수집, `TASK.md` 헤더 동기화, 링크 및 Markdown 서식 검사, `INDEX.md` 재생성을 모두 처리합니다.
- **호스트 세션 ID가 없어도 동작**: 클라이언트가 세션 ID를 제공하면 그대로 쓰고, 없으면 짧은 폴백 ID(`YYYYMMDD-<agent>-<6hex>`)를 자동 생성해 같은 세션 내에서 재사용합니다.
- **전체 아카이브 건강 진단**: `doctor`(`--strict` 옵션으로 문제 발견 시 종료 코드 1 반환)가 잘못된 `config.json` / `meta.json`, 깨진 링크 및 백슬래시 상대 경로, 임시/로컬 절대 경로(코드 펜스 제외), Markdown 서식 오류(`config.json`에서 `"markdown_lint": false`로 비활성화 가능), 정체된 작업, 종료된 작업에 남아 있는 활성 세션을 한 번에 찾아냅니다.

## 아카이브 구조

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

## CLI 명령어

| 명령어 | 설명 |
| :--- | :--- |
| `init` | `tasks/YYYYMMDD_<slug>/` 생성, 초기 문서 작성, 필요 시 첫 세션 등록, `INDEX.md` 갱신 |
| `search` | 키워드, `--module`, `--status`, `--ref`로 작업 검색(`--no-legacy`를 주지 않으면 `tasks/<id>/legacy/*.md` 마이그레이션 읽기 전용 문서 포함) |
| `checkpoint` | 상태, 변경 이력(`--note` 간편 기록 지원), 자동 감지된 세션 요약, 증적 파일, `TASK.md` 헤더, `INDEX.md`를 한 번에 업데이트 |
| `setup-rules` | `AGENTS.md`, `CLAUDE.md`, `.mdc` 또는 숨김 규칙 폴더(`.claude/`, `.github/`, `.codex/`, `.agents/`)에 관리형 2줄 리콜 규칙 추가·갱신·삭제 |
| `log-session` | 세션 행 추가 또는 업데이트(인수인계 시 `--supersede-active`로 이전 활성 세션 교체) |
| `log-change` | `CHANGELOG.md`에 변경/리뷰 항목 추가, 참조 병합 및 `TASK.md` 헤더 동기화 |
| `collect` | 리포트, 로그, 스크린샷을 `evidence/`로 복사하고 상대 Markdown 링크 출력 |
| `set-status` | 상태와 요약 업데이트, `TASK.md` 헤더 동기화, 선택적 활성 세션 종료 및 링크·Markdown 서식 검사 |
| `doctor` | 아카이브 전체를 감사하여 `config.json`/메타데이터 오류, 링크 위험, Markdown 서식, 미참조/대용량 증적, 정체 작업, 미종료 세션 보고 (`--fix` / `--dry-run` 안전 복구, `--strict`는 오류 시 종료 코드 1) |
| `index` | `<root>/INDEX.md` 재생성 및 정체 일수 표시 (`--save-config`로 `--lang` / `--stale-days` / `--fold-after`를 `config.json`에 저장) |
| `list` | `--active`, `--status`, `--module`, `--parent`, `--limit` 필터로 작업 목록 조회 (`--json` 지원) |
| `stats` | 작업 수, 정체/오류 수, 세션 수, 모듈 분포 및 디스크 사용량(`evidence/`, `legacy/`) 요약 (`--json` 지원) |

## 커스텀 언어 라벨 (`config.json`)

내장 언어 코드: `en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru` (`ko-KR`, `zh-HK`, `pt-BR` 같은 지역 태그는 자동 정규화됩니다).

다른 언어를 추가하거나 라벨을 바꾸려면 `.agent-archive/config.json`을 수정하세요:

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

`overrides.<lang>`에서 생략된 키는 내장 언어의 기본 번역을 유지하며, 커스텀 언어인 경우에만 영어 기본값으로 폴백됩니다. 전체 키 목록은 `skills/task-archive/scripts/task_archive.py`의 `LOCALES["en"]`을 참고하세요.

## 보안 및 민감 정보 제거

명시적으로 공유할 목적이 아니라면 `.agent-archive/`를 버전 관리(Git 등)에 커밋하지 마세요. 문서를 작성하거나 로그를 수집하기 전에 API 키, 토큰, 비밀번호, 개인 키, 민감한 개인정보를 반드시 제거하세요.

## 테스트 실행

```sh
python -B -m unittest discover -s tests -v
```

## 라이선스

MIT License. 자세한 내용은 [LICENSE](../LICENSE)를 확인하세요.
