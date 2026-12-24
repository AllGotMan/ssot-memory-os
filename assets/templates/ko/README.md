---
type: index
updated: {{TODAY}}
authority: advisory
---

# SSOT Memory OS 저장소 안내

이 폴더는 {{USER_NAME}}님의 AI 에이전트 장기 기억을 관리하는 **단일 정본(SSOT, Single Source of Truth)** 마크다운 저장소입니다. 처음 방문하셨다면 [00_START_HERE.md](./00_START_HERE.md)를 먼저 읽어 주세요.

## 폴더 구조

- `_core/`: 모든 에이전트가 공통으로 읽는 핵심 규칙(`LOCKED-rules.md`), 정체성(`IDENTITY-common.md`, `SOUL-common.md`), 사용자 프로필(`USER.md`, `PREFERENCES.md`), 인물·그룹 색인(`people/INDEX.md`, `groups/INDEX.md`), **파생 조율본(Derived Alignment)**(`alignment-core.md`)이 들어 있습니다.
- `agents/{{PRIMARY_AGENT}}/`: 주력 에이전트(`{{AGENT_NAME}}`) 전용 `MEMORY.md`, `alignment.md`, 일일 기록(`daily/`), 세부 주제(`topics/`), 목표·열린 일(`goals/`)이 들어 있습니다.

## 연동 구성 요약

- 정본 경로(`mem_root`): `{{MEM_ROOT}}`
- 런타임 경로(`runtime_dir`): `{{RUNTIME_DIR}}`
- 주력 에이전트(`primary_agent`): `{{PRIMARY_AGENT}}`
- 야간 정리 모드: `{{CONSOLIDATION_MODE}}` (`{{NIGHTLY_HOUR}}`)
- 개인 일기 연동(읽기 전용): `{{JOURNALS_LINE}}`
- 교훈 파일 연동(선택): `{{LESSONS_LINE}}`

## 핵심 운영 원칙

1. **권위 사다리(Authority Precedence Ladder)**: 시스템 안전 규칙(0) > 현재 턴의 사용자 최신 지시(1) > 정본 파일(2) > 운영 규칙(3) > 색인(4) > 파생 조율본(5) > 모델 추론(6) 순서를 따릅니다.
2. **LLM 제안, 파이썬 결정(LLM Proposes, Deterministic Python Decides)**: 정본 파일의 일괄 갱신은 반드시 14개 **결정론적 안전 게이트(Deterministic Safety Gates)**(`gate-apply`)를 통과해야 합니다.
3. **주장 출처 추적(Claim Provenance)**: 중요한 사실·선호·결정은 `^clm_YYYYMMDD_NNN` 식별자와 HTML 주석 메타데이터를 함께 보관합니다.
