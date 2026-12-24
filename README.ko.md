# SSOT Memory OS (`ssot-memory-os`)

[English](./README.md) | [한국어 (Korean)](./README.ko.md)

**외부 라이브러리 없이 Python 3.10+ 표준 라이브러리만으로 동작하는 동기화 안전 마크다운 단일 정본(SSOT, Single Source of Truth) 장기 기억 시스템이자 범용 에이전트 스킬입니다.**

핵심 원칙: **"AI가 제안하고, 결정론적 파이썬 코드가 결정한다 (LLM Proposes, Deterministic Python Decides)."**

## 왜 SSOT Memory OS인가요?

기존 AI 장기 기억 도구는 폐쇄형 클라우드 데이터베이스 안에 기억을 가두어 사용자가 직접 고치기 어렵거나, 반대로 AI가 마크다운 파일을 마음대로 덮어쓰다가 중요한 사실을 지워 버리고 클라우드 동기화 충돌을 일으키는 문제가 잦았습니다. **SSOT Memory OS**는 다음 네 가지 장치로 이 문제를 해결합니다.

- **사람이 소유하는 평문 마크다운 단일 정본(SSOT, Single Source of Truth)**: 모든 선호, 사실, 인물 카드, 목표, 절대 규칙이 일반 마크다운 문서로 저장됩니다. 옵시디언, VS Code, 메모장 등 어떤 도구로도 읽고 수정할 수 있습니다.
- **동기화 안전 분리(Sync-Safe Split)**: 사람이 읽고 편집하는 정본 폴더(`<mem_root>`)와 대기열·백업·감사 로그가 쌓이는 기계용 작업대(`<runtime_dir>`)를 분리합니다. Obsidian Sync, iCloud, Google Drive, OneDrive, Dropbox를 써도 동기화 충돌 파일이 생기지 않습니다. 로컬 전용 모드(`<mem_root>/.memory_runtime`)에서도 백업 폴더는 검색과 검증 대상에서 자동 격리됩니다.
- **14개 결정론적 안전 게이트(Deterministic Safety Gates)**: AI가 만든 수정안은 `G1`부터 `G14`까지 14가지 규칙 검사, 정준 경로 검증, 사전 백업, 원자적 교체, **골든 쿼리 회귀 검증(Golden Query Regression Check)**을 모두 통과해야 반영됩니다. 하나라도 어기면 자동 롤백하고, 달력 기준 3일 연속 격리 시 **서킷 브레이커(Circuit Breaker)**가 자동 갱신을 일시 정지합니다.
- **비개발자 친화 4단계 설치 인터뷰**: 한·영 이중 언어(`ko` + `en`)를 지원하며, 5줄 쉬운 비유 설명과 읽기 전용 환경 스캔(`scan-env`), 스마트 기본값 인터뷰(5~6문항), 파일 생성 전 승인 표 확인, 덮어쓰기 방지 `--upgrade`, 5종 라이브 자가 진단(`self-test`)까지 단계별로 안내합니다.

## 전체 작동 구조

```mermaid
flowchart LR
    User["사용자 대화 및 결정"] --> Flush["단일 기록 창구 (flush)"]
    Flush --> Daily["일일 정본 기록 (mem_root/agents/{id}/daily)"]
    Flush --> Inbox["로컬 대기열 (runtime_dir/inbox/*.jsonl)"]
    Inbox --> Sched["OS 스케줄러 도우미: drain 및 audit-health"]
    Inbox --> Agent["에이전트 루틴 / 세션: 정본 수정안 JSON 합성"]
    Agent --> Gates["14개 결정론적 안전 게이트 (gate-apply)"]
    Gates -->|"14개 통과 + 골든 쿼리 합격"| Vault["마크다운 단일 정본 (mem_root)"]
    Gates -->|"1개라도 위반"| Rollback["격리 및 자동 롤백 (runtime_dir/archive)"]
```

> **역할 구분**: OS 스케줄러 도우미 스크립트(`schedule_nightly_windows.ps1`, `schedule_nightly_unix.sh`)는 로컬 대기열 정리(`drain`)와 상태 점검(`audit-health`)을 수행합니다. 정본 수정안 합성과 `gate-apply` 반영은 에이전트 루틴(OpenBot 루틴 등) 또는 에이전트 세션이 수행합니다. `proposal-only`와 `manual` 모드에서는 사람 검토 후 `--approved` 옵션을 붙여야 `gate-apply` 반영이 허용됩니다.

## 4단계 안내 설치 흐름

```mermaid
flowchart TD
    P1["1단계: 5줄 쉬운 비유 설명 + 읽기 전용 scan-env"] --> P2["2단계: 스마트 기본값 5~6문항 인터뷰"]
    P2 --> P3["3단계: 파일 생성 전 설치 설계표 승인 게이트"]
    P3 -->|"사용자 승인"| P4["4단계: 결정론적 설치 + 5종 self-test + 플랫폼 연결"]
    P3 -->|"항목 수정 요청"| P2
```

## 기존 메모리 방식과 비교

| 기능 비교 | 단순 `MEMORY.md` 직접 편집 | 클라우드 폐쇄형 메모리 | SSOT Memory OS |
|---|---|---|---|
| 사람이 직접 열람·편집하는 마크다운 | ✓ | x | ✓ |
| 클라우드 동기화 충돌 방지(동기화 안전 분리) | x | ✓ | ✓ |
| SHA-256 기반 **잠금 규칙(LOCKED Rules)** 보호 | x | x | ✓ |
| 14개 **결정론적 안전 게이트** 및 자동 롤백 | x | x | ✓ |
| **골든 쿼리 회귀 검증**으로 사실 증발 차단 | x | x | ✓ |
| 외부 패키지 의존성 없음 (Python 3.10+ 표준) | ✓ | x | ✓ |
| 범용 플랫폼 지원 (OpenBot, Claude Code, Codex, Cursor) | 일부 지원 | x | ✓ |

## 핵심 보호 메커니즘 요약

- **권위 사다리(Authority Precedence Ladder)**: 시스템 안전 규칙(0) > 현재 턴의 사용자 최신 지시(1) > 정본 파일(2) > 운영 규칙(3) > 색인 파일(4) > **파생 조율본(Derived Alignment)**(5) > 모델 일반 추론(6) 순서로 충돌을 해결합니다.
- **주장 출처 추적(Claim Provenance)**: 모든 핵심 항목은 `^clm_YYYYMMDD_NNN` ID와 출처·상태 메타데이터를 HTML 주석으로 보존하며, 대체된 과거 기억(`superseded`)은 기본 검색에서 자동 제외됩니다.
- **콜드 스타트 재합성(Cold-Start Re-synthesis)**: 요약 파일(`alignment-core.md`, `alignment.md`)은 참고용 파생본으로만 취급하며 언제든 정본에서 다시 합성합니다.
- **감정 토로 차단 필터(Emotional Venting Filter)**: 개인 일기 폴더를 선택 연동할 때 읽기 전용으로만 접근하며, 명시적 표시(`결정:`, `선호:`, `규칙:` 등)가 있더라도 일시적 감정 토로 문장은 장기 기억 후보에서 자동 제외합니다. 영문 금지어는 단어 경계 기준으로 검사해 `grant`, `restaurant`, `warranty` 같은 정상 단어를 오차단하지 않습니다.

## 14개 안전 게이트 (`G1` ~ `G14`) 한눈에 보기

| 게이트 | 차단하는 위험 |
|---|---|
| `G1` | 제안 JSON 형식 오류, `.`·`..`·`//`·끝 점/공백·대소문자 우회 경로, 자동 수정 금지 핵심 파일(`LOCKED-rules.md`, `SOUL-common.md`, `IDENTITY-common.md`, `AGENTS.md`, `CLAUDE.md`) 변조 |
| `G2` | 파일 크기 급변 (`MEMORY.md` `+-20%`, 기타 파일 `+-30%` 초과) |
| `G3` | 기존 항목 대량 삭제 (기존 5개 이상 시 1회 `20%` 초과 삭제 차단) |
| `G4` | 일괄 변경량 초과 (`replace <= 5`, `insert <= 15`, `replace + expire <= 6`) |
| `G5` | 필수 섹션 제목 누락 (한국어·영어 템플릿 제목 모두 지원) |
| `G6` | 잠금 추적 대상 파일 내 `<!-- LOCKED:do-not-edit -->` 블록 LF 정규화 SHA-256 해시 불일치 |
| `G7` | 숫자·금액·날짜(`YYYY-MM-DD`) 토큰의 설명 없는 누락 |
| `G8` | `change_log`의 `insert`/`replace` 항목에서 출처(`source_ref`) 누락 |
| `G9` | Claim 주석 JSON 깨짐 또는 존재하지 않는 `supersedes` 대상 지정 |
| `G10` | API 키, 토큰, 비밀번호, 주민등록번호, 16자리 카드번호 유출 |
| `G11` | `people/INDEX.md`와 개별 인물 파일 프런트매터 `relation` 불일치 |
| `G12` | 빈 파일 또는 마크다운 제목 없는 비정상 출력 |
| `G13` | `archive/<시각>/manifest.json` 사전 백업, 원자적 저장(`os.replace`), 저장 직후 해시 재검증 |
| `G14` | **골든 쿼리 회귀 검증** 실패 시 전체 자동 롤백 및 달력 기준 3일 연속 격리 시 **서킷 브레이커** 발동 |

## 플랫폼별 설치 방법

### 1. OpenBot
1. 이 폴더(`ssot-memory-os`)를 OpenBot 로컬 스킬 디렉토리에 설치합니다.
2. 대화창에 다음과 같이 요청합니다: *"내 작업공간에 SSOT Memory OS를 설치해 줘. 먼저 쉬운 말로 설명하고 단계별로 안내해 줘."*
3. 4단계 인터뷰와 설치 설계표 승인을 마치면 생성된 `<mem_root>/00_START_HERE.md`를 열어 바로 사용할 수 있습니다.

### 2. Claude Code / Codex CLI / Antigravity
1. 저장소를 스킬 경로(예: `~/.agents/skills/ssot-memory-os` 또는 `.claude/skills/ssot-memory-os`)에 복사합니다.
2. 에이전트에게 스킬 실행을 요청하거나 아래 CLI를 직접 실행합니다.

```bash
# 1. 읽기 전용 환경 스캔
python scripts/install_memory_os.py scan-env --workspace .

# 2. 승인된 스펙 JSON으로 결정론적 설치 (기존 폴더 보강 시에만 --upgrade 사용)
python scripts/install_memory_os.py install --spec install_spec.json

# 3. 5종 라이브 자가 진단
python scripts/install_memory_os.py self-test --config "<runtime_dir>/memory_os.config.json"

# 4. _core/LOCKED-rules.md를 사람이 직접 수정한 뒤 해시 및 골든 쿼리 갱신
python "<runtime_dir>/bin/memory_os.py" --config "<runtime_dir>/memory_os.config.json" rehash-locked --rebuild-golden
```

3. 스펙에서 `instruction_file`을 `CLAUDE.md` 또는 `AGENTS.md`로 지정하고 `append_to_instruction_file: true`로 두면 기존 파일을 바이트 원본 그대로 백업하고 엄격한 UTF-8 확인 및 원본 줄바꿈 보존 후 `<!-- SSOT-MEMORY-OS:START -->` 마커 블록으로 멱등 삽입합니다.

### 3. Cursor
1. `instruction_file`을 `.cursorrules`로 지정해 설치하거나, `<runtime_dir>/AGENTS_RULES_SNIPPET.md` 내용을 `.cursor/rules/` 규칙 파일에 복사합니다.
2. 야간 대기열 정리(`drain`)와 상태 점검(`audit-health`) 자동 실행이 필요하면 `<runtime_dir>/bin/schedule_nightly_windows.ps1` (Windows) 또는 `schedule_nightly_unix.sh` (macOS/Linux)를 검토한 뒤 직접 실행해 등록할 수 있습니다. 정본 수정안 합성과 `gate-apply` 반영은 에이전트 루틴 또는 에이전트 세션이 담당합니다.

## 테스트 및 Zero-PII 검증 실행

```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
python scripts/verify_zero_pii.py --root .
```

## 라이선스

본 프로젝트는 [MIT License](./LICENSE)로 배포됩니다.
