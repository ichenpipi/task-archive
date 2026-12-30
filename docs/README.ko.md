<!-- markdownlint-disable-next-line MD041 -->
<div align="center">

<img src="../assets/logo.svg" alt="task-archive logo" width="88" height="88">

# task-archive

AI 에이전트를 위한 세션 간 작업 메모리: 주요 마일스톤마다 계획, 의사결정, 증적을 저장해 언제 닫고 새 채팅을 열어도 바로 이어갈 수 있습니다.

[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | 한국어 | [Español](README.es.md) | [Français](README.fr.md) | [Deutsch](README.de.md) | [Português](README.pt.md) | [Русский](README.ru.md)

[![Tests](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml/badge.svg)](https://github.com/ichenpipi/task-archive/actions/workflows/test.yml)
[![Python 3.8+](https://img.shields.io/badge/python-3.8%2B%20%7C%20zero%20deps-blue.svg)](https://www.python.org/)
[![Languages](https://img.shields.io/badge/languages-10-teal.svg)](../README.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](../LICENSE)

</div>

설치 방식은 두 가지입니다. **전체 Plugin** (권장: Antigravity, Claude Code, Codex, WorkBuddy, Cursor에서 새 세션 시작 시 진행 중인 작업을 자동 알림) 또는 **단독 Agent Skill** (`SKILL.md`를 지원하는 모든 Agent 공용)로 설치할 수 있습니다.

## 기본 컨텍스트 압축과 Memory만으로 부족한 이유

AI 에이전트와 복잡한 작업을 진행하다 보면 대화가 길어져 방향이 흐트러지거나 다른 급한 업무가 끼어들곤 합니다. 대부분 마무리 요약을 요청하지 않은 채 탭을 닫고 새 채팅을 엽니다. 그러면 합의했던 계획과 확인한 제약 조건, 임시 폴더의 검증 리포트가 끊기고, 다음 세션에서 어제 이미 배제한 방식을 그대로 다시 시도하게 됩니다.

클라이언트 기본 기능은 각자 담당하는 층위가 다릅니다.

- **컨텍스트 압축 (`Compact`)**: 긴 회의록에 가깝습니다. 바뀐 파일 목록은 남더라도 왜 특정 방안을 버렸는지, 어떤 제약 때문에 막혔는지 같은 핵심 맥락이 빠지기 쉽습니다.
- **전역 Memory**: 응답 언어와 스타일 같은 프로젝트 공통 개인 취향에는 맞지만, 개별 작업의 단계별 계획, 의존 관계, 검증 스크린샷을 담기에는 적합하지 않습니다.
- **내장 Plan / Artifact 패널**: 단일 세션이나 단일 클라이언트에 묶여 있어 채팅을 바꾸거나 Antigravity에서 Claude Code, Codex, Cursor로 이동하면 맥락이 이어지지 않습니다.

> **핵심 원칙: 모든 턴을 언제든 멈출 수 있는 마지막 턴처럼 다룹니다.**

`task-archive`는 게임의 자동 저장(Checkpoint)처럼 동작합니다. 대화 끝에 요약하길 기대하는 대신 계획 합의, 리뷰 반영, 검증 통과, 막다른 길 확인 같은 마일스톤마다 작업 공간의 `.agent-archive/`에 진행 상황과 결정을 기록합니다.

![기존 세션과 task-archive 마일스톤 자동 저장 비교](../assets/workflow-compare.png)

## 세션 간 자동 인수인계 흐름

1. **진행 중 자동 생성 및 체크포인트**: `/plan`이나 다단계 작업 중 Agent가 `.agent-archive/tasks/YYYYMMDD_<slug>/` 폴더를 만들고, 목표·제약·단계를 `TASK.md`에, 계획 수정과 배제 이유를 `CHANGELOG.md`에, 검증 리포트나 스크린샷을 `evidence/`에 저장합니다.
2. **맥락이 흐려지면 바로 세션 종료**: 대화가 길어져 산만해지거나 다른 일로 넘어가야 할 때 억지로 요약을 시키지 않고 그냥 닫아도 됩니다. 직전 마일스톤은 이미 디스크에 남아 있습니다.
3. **다음 세션(또는 다른 클라이언트)에서 자동 복원**: 다음 날 같은 작업 공간을 열면 클라이언트를 바꿨더라도 Plugin의 `SessionStart`가 미완료 작업 요약을 자동 주입합니다. 아카이브 경로를 언급하지 않고 관련 모듈만 이야기해도 Agent가 `TASK.md`와 `CHANGELOG.md`를 읽고 최신 파일·버전 상태를 확인한 뒤, 중단된 이전 세션을 `superseded`로 표시하고 이어서 진행합니다.

![아카이브 구조와 SessionStart 자동 리콜](../assets/session-handoff-preview.png)

`.agent-archive/`가 있는 프로젝트에서 새 세션을 열면 Plugin이 아래 요약을 자동으로 추가합니다:

```text
[task-archive] 프로젝트 아카이브 `.agent-archive/` 감지됨 (활성 목표: 1, 진행 중/초안/차단됨: 2, 할 일: 1, 완료: 3, 중단됨/보관됨: 0).
현재 활성 목표:
- `20261201_auth-v2` [진행 중] (1/3 완료 (진행 중 1, 할 일 1); Auth; 업데이트 2026-12-03): 인증 체계 v2 업그레이드 완료
미완료 작업:
- `20261201_auth-refresh` [진행 중] (Auth; PR#42; 업데이트 2026-12-03): 토큰 갱신 흐름 구현 완료, 통합 테스트 대기
- `20261120_cache-eviction` [초안 (14일 정체)] (Storage; 업데이트 2026-11-20): 버스트 부하 시 LRU 메모리 급증 원인 분석
관련 모듈을 디버깅, 수정 또는 리뷰하기 전에 `.agent-archive/INDEX.md`를 확인하거나 `task-archive` 스킬로 이전 기록을 검색하고, `/plan`·다단계·리뷰 작업은 각 마일스톤마다 작업 아카이브를 생성하거나 업데이트하세요.
Skill: `<plugin-dir>/skills/task-archive/SKILL.md` | CLI: `<plugin-dir>/skills/task-archive/scripts/task_archive.py`
```

## 핵심 기능

### 1. 따로 언급하지 않아도 작업 단위로 자동 리콜

수동 노트는 며칠 뒤 새 채팅에서 `@`로 불러오는 것을 잊는 순간 무용지물이 됩니다. Plugin 버전은 세션 시작 시 완료된 수십 건을 모두 넣지 않고 미완료 작업 요약만 가볍게 주입해 토큰을 아낍니다. 특정 모듈을 디버깅·수정·설계·리뷰하기 시작하면 Agent가 먼저 `.agent-archive/`(완료된 작업의 과거 의사결정 포함)를 조회하고 최신 상태를 검증한 뒤 진행합니다.

### 2. 평소엔 조용하고, 클라이언트와 언어를 넘어 동작

단발성 질문이나 한두 줄 수정에는 개입하지 않으며, `/plan`, 다단계 작업, 리뷰 반복, 또는 작은 수정이 커질 때만 자동으로 기록합니다. `.agent-archive/`가 없는 프로젝트에서는 `SessionStart` Hook이 `{}`만 반환하고 조용히 종료해 토큰 소모가 0이며, Antigravity 서브에이전트도 자동으로 걸러냅니다.

아카이브는 작업 공간 로컬의 순수 Markdown과 JSON(기본적으로 버전 관리 제외)이므로 오늘 Antigravity에서 세운 계획을 내일 Claude Code, Codex, WorkBuddy, Cursor에서 그대로 이어갈 수 있습니다. 템플릿·인덱스·진단·Hook은 10개 언어(`en`, `zh`, `zh-tw`, `ja`, `ko`, `es`, `fr`, `de`, `pt`, `ru`)를 기본 지원하며 `config.json`에서 사용자 정의할 수 있습니다.

### 3. 목표, 할 일, 완료 아카이브까지 아우르는 내장 점검과 자동 복구

AI가 자유롭게 작성한 Markdown 노트는 금세 깨진 링크, 임시 경로, 방치된 상태, 흐트러진 서식이 쌓입니다. `checkpoint`는 저장할 때마다 가볍게 검증하고, `doctor`가 전체 아카이브를 점검합니다.

- **장기 목표(`--type goal`)**, **할 일 작업(`--status todo`)**, 활성 진행 작업, 완료 아카이브를 명확히 구분합니다. 목표와 할 일은 정체 경고 대상에서 제외되며 `INDEX.md`가 활성 목표의 하위 작업 진행 현황을 자동 집계합니다. `checkpoint --decision / --ruled-out / --finding` 한 줄 명령으로 핵심 결정, 배제된 시도, 중간 결론을 기록하고 `recall`로 모듈별 기록을 작업 전반에서 조회할 수 있습니다. `done`으로 변경할 때 `TASK.md`에 체크되지 않은 `- [ ]` 항목이 남아 있거나 기록이 간략한 경우 작업을 막지 않고 알림을 표시합니다.
- 손상된 `config.json` / `meta.json`, 깨진 링크나 역슬래시 상대 경로, `/tmp` / `%TEMP%` 및 로컬 절대 경로(코드 블록 제외), Markdown 서식 위반(`config.json`의 `"markdown_lint": false`로 비활성화 가능)을 탐지합니다.
- `evidence/`의 미참조·대용량 파일, 기준일(기본 7일) 이상 멈춘 작업, 종료된 작업에 남은 활성 세션, `TASK.md` 본문에 언급됐지만 `meta.refs`에서 빠진 참조 번호, 그리고 유효한 하위 작업이 모두 완료되어 종료를 검토할 수 있는 활성 목표를 찾아냅니다.
- `doctor --fix`로 누락된 제목과 남아 있는 활성 세션을 자동 복구할 수 있으며(`--dry-run` 미리보기 및 선택적 `--prune-orphaned-evidence`로 미참조 증적 정리 지원), `list`, `stats`, `INDEX.md` 월별 `<details>` 접기 기능으로 작업이 쌓여도 깔끔하게 관리합니다.

## 설치 방법

Python 3.8+만 있으면 되며 외부 패키지는 필요 없습니다. 두 설치 방식 모두 동일한 핵심 스크립트를 사용합니다.

직접 설정하기 번거롭다면 이 GitHub 저장소 링크를 사용 중인 Agent에 붙여 넣고 README를 참고해 전체 Plugin 버전을 설치해 달라고 요청하면 됩니다.

### 방법 A: 전체 Plugin 설치 (권장, `SessionStart` 자동 알림 추가)

플러그인을 설치하면 매 새 세션 시작 시 `.agent-archive/` 존재 여부를 자동으로 확인합니다.

- **아카이브 있음**: 활성 목표(최대 3건, 하위 작업 진행 현황 포함), 미완료 작업(최대 8건), 할 일/완료/종료 건수, 손상된 디렉터리 경고를 시작 컨텍스트에 자동 주입하며, Git/SVN/Hg/Perforce/UE 하위 디렉터리 상위 탐색과 멀티 루트 워크스페이스를 지원합니다. Claude Code와 Codex에서는 `PreCompact` Hook도 연결되어 컨텍스트 압축 전에 저장을 알립니다(아직 시작하지 않은 `todo` 작업은 자동 제외).
- **아카이브 없음**: `{}`만 반환하고 조용히 종료하여 토큰을 소비하지 않습니다.

클라이언트별 설정:

| 클라이언트 | 플러그인 설정 |
| :--- | :--- |
| **Antigravity** | 저장소를 `~/.gemini/config/plugins/task-archive/` 또는 `<repo>/.agents/plugins/task-archive/`에 배치(루트 `plugin.json`, `hooks.json`, `rules/AGENTS.md`, `skills/` 사용). |
| **Claude Code / WorkBuddy** | 플러그인 마켓플레이스로 추가(예: Claude Code에서 `/plugin marketplace add ichenpipi/task-archive` 후 `/plugin install task-archive@task-archive`)하거나 `.claude-plugin/marketplace.json` / `.claude-plugin/plugin.json` 등록(`skills/` 및 `hooks/claude-codex-hooks.json` 로드). |
| **Codex** | `.codex-plugin/plugin.json`이 포함된 플러그인 디렉터리로 설치(`skills/` 및 `hooks/claude-codex-hooks.json` 로드). |
| **Cursor** | `.cursor-plugin/plugin.json`으로 Cursor 플러그인을 설치(`skills/` 및 `hooks/cursor-hooks.json` 자동 로드)하거나, 방법 B로 Skill을 설치한 뒤 `setup-rules --target .cursor/rules/task-archive.mdc`로 상시 규칙을 켜고 필요 시 아래 `.cursor/hooks.json`을 추가하세요. |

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

### 방법 B: Skill만 설치 (경량, `SKILL.md`를 지원하는 모든 Agent 공용)

[Agent Skills CLI](https://github.com/vercel-labs/skills#install-a-skill)(Node.js 22.20+)로 설치:

```sh
npx skills add https://github.com/ichenpipi/task-archive --skill task-archive
```

또는 `skills/task-archive/`(`SKILL.md`, `references/`, `scripts/`, `locales/`)를 클라이언트의 스킬 폴더에 복사하세요.

| 클라이언트 | 프로젝트 스킬 경로 | 전역 스킬 경로 |
| :--- | :--- | :--- |
| Antigravity / Codex / 범용 | `<repo>/.agents/skills/task-archive/` | `~/.agents/skills/task-archive/` |
| Claude Code | `<repo>/.claude/skills/task-archive/` | `~/.claude/skills/task-archive/` |
| Cursor | `<repo>/.cursor/skills/task-archive/` | `~/.cursor/skills/task-archive/` |

`skills/task-archive/`는 완전히 독립적이며 외부 플러그인이나 훅 파일에 의존하지 않습니다.

### 설치 확인

`<skill directory>`를 설치된 `task-archive` 스킬 폴더로 바꾸고, 환경에 따라 `python` 대신 `python3` 또는 `py -3`을 사용하세요:

```sh
python -B "<skill directory>/scripts/task_archive.py" --help
```

설치 후 CLI 옵션을 외울 필요는 없습니다. 평소처럼 `/plan`, 디버깅, 리뷰를 진행하면 마일스톤마다 Agent가 자동으로 기록합니다. 중간에 직접 저장하고 싶다면 `task-archive`를 언급하거나 새 세션에서 아래처럼 요청해 보세요:

> 이 모듈을 수정하기 전에 `.agent-archive/`에 이전 기록이 있는지 확인하고, 없으면 작업 아카이브를 만들어 줘.

## 새 세션이 과거 작업을 기억하는 방법 (3가지)

1. **Skill 트리거(설정 불필요)**: `.agent-archive/`가 있는 프로젝트에서 디버깅, 리팩터링, 설계, 코드 리뷰 시작 전에 우선 트리거되며 단순 단발 질문은 무시합니다.
2. **2줄 프로젝트 규칙(`setup-rules`)**: Skill 단독 사용자에게 적합합니다. 동의 후 HTML 주석 마커로 감싼 2줄 알림 규칙을 `AGENTS.md`, `CLAUDE.md`, `.cursor/rules/task-archive.mdc`에 추가합니다(`--dry-run`, `--gitignore`, `--remove` 지원).
3. **`SessionStart` 훅(Antigravity는 2줄 규칙 기본 포함)**: 전체 Plugin 사용자용으로 프로젝트 파일을 건드리지 않고 매 세션 시작 시 미완료 작업을 보여주며, Antigravity에서는 내장 `rules/AGENTS.md`도 자동 로드됩니다.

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

각 작업 폴더에 세션 인계에 필요한 모든 자료를 한데 모읍니다:

- **`TASK.md`**: 목표, 확인된 현황, 계획, 진행 상태, 배제한 접근, 검증 명령을 담은 메인 문서.
- **`CHANGELOG.md`**: 계획 변경, 리뷰 반영, 의사결정 이유를 시간순으로 기록해 같은 실수 반복을 방지.
- **`SESSIONS.md`**: 참여 세션 경량 인덱스(호스트 환경 변수에서 자동 감지, 없으면 재사용 가능한 `YYYYMMDD-<agent>-<6hex>` 생성). 전체 채팅 로그는 넣지 않습니다.
- **`evidence/`**: 검증 리포트, 로그, 스크린샷을 상대 경로로 보관해 임시 폴더 정리 후에도 링크가 깨지지 않도록 유지.

## CLI 명령어

| 명령어 | 설명 |
| :--- | :--- |
| `init` | `tasks/YYYYMMDD_<slug>/` 생성(`--type task\|goal` 및 `--status todo\|draft\|...` 지원), 초기 문서 작성, 필요 시 첫 세션 등록, `INDEX.md` 갱신 |
| `search` | 키워드, `--module`, `--status`, `--type`, `--ref`로 작업 검색(`--no-legacy`를 주지 않으면 `tasks/<id>/legacy/*.md` 마이그레이션 읽기 전용 문서 포함) |
| `recall` | 전체 작업을 대상으로 키워드, `--module`, `--kind decision\|ruled_out\|finding`, `--status` 또는 `--task`로 구조화된 결정, 배제된 시도, 핵심 결론을 조회 (`--limit` 및 `--json` 지원) |
| `checkpoint` | 상태/유형(`--type`), 구조화된 결정/배제된 시도/핵심 결론(`--decision` / `--ruled-out` / `--finding`), 변경 이력(`--note` 지원), 자동 감지된 세션 요약, 증적 파일, `TASK.md` 헤더, `done` 시 미체크 항목/간략 기록 확인, `INDEX.md`를 한 번에 업데이트 |
| `setup-rules` | `AGENTS.md`, `CLAUDE.md`, `.mdc` 또는 숨김 규칙 폴더(`.claude/`, `.github/`, `.codex/`, `.agents/`)에 관리형 2줄 리콜 규칙 추가·갱신·삭제 |
| `log-session` | 세션 행 추가 또는 업데이트(인수인계 시 `--supersede-active`로 이전 활성 세션 교체) |
| `log-change` | `CHANGELOG.md`에 변경/리뷰 항목 추가, 참조 병합, 필요 시 `--kind`로 `meta.json`에 동기화하여 `recall` 검색 대상으로 등록하고 `TASK.md` 헤더 동기화 |
| `collect` | 리포트, 로그, 스크린샷을 `evidence/`로 복사하고 상대 Markdown 링크 출력 |
| `set-status` | 상태와 요약 업데이트, `TASK.md` 헤더 동기화, 선택적 활성 세션 종료, 링크 및 Markdown 서식 검사, `done` 시 미체크 항목과 간략 기록 알림 확인 |
| `doctor` | 아카이브를 감사하여(`--task`를 반복 지정해 검사와 복구를 특정 작업으로 한정 가능) `config.json`/메타데이터 오류, 링크 위험, Markdown 서식, 미참조/대용량 증적, 정체 작업, 미종료 세션, 완료 작업의 미체크 항목 및 종료 가능한 목표 제안 보고 (`--fix` / `--dry-run` 안전 복구, `--strict`는 오류 시 종료 코드 1) |
| `index` | `<root>/INDEX.md`를 활성 목표, 진행 중, 할 일, 완료, 중단/보관 그룹으로 재생성하고 정체 일수 표시 (`--save-config`로 `--lang` / `--stale-days` / `--fold-after`를 `config.json`에 저장) |
| `list` | `--active`, `--status`, `--type`, `--module`, `--parent`, `--limit` 필터로 작업 및 목표 진행 현황 조회 (`--json` 지원) |
| `stats` | 활성 목표, 각 상태·정체/오류 작업 수, 세션 수, 모듈 분포 및 디스크 사용량(`evidence/`, `legacy/`) 요약 (`--json` 지원) |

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
