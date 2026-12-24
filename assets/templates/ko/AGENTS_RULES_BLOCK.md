## SSOT Memory OS 운영 규칙 (단일 정본 메모리 프로토콜)

이 작업공간은 평문 마크다운 기반 **단일 정본(SSOT, Single Source of Truth)** 장기 기억 시스템을 사용합니다.

- **설정 파일**: `{{CONFIG_PATH}}`
- **엔진 스크립트**: `{{MEMORY_OS_SCRIPT}}`
- **정본 폴더(`mem_root`)**: `{{MEM_ROOT}}`
- **주력 에이전트 ID**: `{{PRIMARY_AGENT}}`

### 필수 실행 절차

1. **세션 시작 및 신선도 확인(Freshness Check)**:
   - 작업 시작 전 아래 명령으로 상태 신선도를 확인하고, `STALE_REBOOTSTRAP_NEEDED`가 나오면 즉시 `bootstrap`을 실행해 최신 정본을 불러옵니다.
   - `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" check-fresh`
   - `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" bootstrap`
2. **권위 사다리(Authority Precedence Ladder) 준수**:
   - 시스템 안전 규칙 > 현재 턴의 사용자 지시 > 정본 파일(`MEMORY.md`, `LOCKED-rules.md`, `USER.md`, `PREFERENCES.md`) > 운영 규칙 > 색인(`INDEX.md`) > 파생 조율본(`alignment*.md`) > 모델 일반 추론 순서를 따릅니다.
3. **대화 중 중요 결정 즉시 기록(Single-Writer Flush)**:
   - 새로운 결정, 수정, 선호, 중요한 사실, 후속 확인 항목이 생기면 정본을 임의로 덮어쓰지 말고 `flush` 명령으로 기록합니다.
   - `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" flush --kind decision --text "<기록할 내용>"`
4. **잠금 규칙(LOCKED Rules) 및 비밀 정보 보호**:
   - `_core/LOCKED-rules.md`, `_core/SOUL-common.md`, `_core/IDENTITY-common.md`, `AGENTS.md`, `CLAUDE.md`를 자동 정리 과정에서 절대 수정하지 않습니다.
   - API 키, 비밀번호, 토큰, 주민등록번호, 카드번호를 메모리 파일에 절대 기록하지 않습니다.
5. **정본 반영은 안전 게이트 경유(`gate-apply`)**:
   - 야간 정리(`{{CONSOLIDATION_MODE}}`)나 정본 일괄 갱신은 반드시 `gate-apply --proposal <파일>`을 통해 14개 **결정론적 안전 게이트(Deterministic Safety Gates)**와 **골든 쿼리 회귀 검증(Golden Query Regression Check)**을 통과한 뒤에만 반영합니다.
