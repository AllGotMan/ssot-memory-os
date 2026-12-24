---
type: guide
updated: {{TODAY}}
authority: advisory
---

# 여기부터 시작하세요 (00_START_HERE)

축하합니다. 이제 {{USER_NAME}}님의 AI 장기 기억이 평범한 마크다운 문서로 정리되어 **단일 정본(SSOT, Single Source of Truth)** 폴더에 안전하게 저장되었습니다.

## 1. 이 시스템이 하는 일 (쉬운 비유)

- **장기 기억 서랍 (`{{MEM_ROOT}}`)**: 사람이 직접 열어 읽고 고칠 수 있는 공책입니다. 클라우드 동기화(Obsidian Sync, iCloud, Google Drive 등)로 여러 기기에서 편하게 열람할 수 있습니다.
- **기계용 작업대 (`{{RUNTIME_DIR}}`)**: 백업, 대기열, 감사 로그, 안전 검증 기록을 두는 별도 서랍입니다. **동기화 안전 분리(Sync-Safe Split)** 덕분에 클라우드 파일 충돌이 나지 않습니다.
- **안전 문지기 (`memory_os.py`)**: AI가 기억을 수정하자고 제안하면, 파이썬 코드가 14가지 **결정론적 안전 게이트(Deterministic Safety Gates)**로 검사합니다. 문제가 있으면 적용하지 않거나 자동으로 이전 상태로 되돌립니다.

## 2. 내가 자주 열어볼 핵심 파일 4개

1. `_core/LOCKED-rules.md`: AI가 절대 건드릴 수 없는 **잠금 규칙(LOCKED Rules)**입니다. 사람이 직접 수정한 뒤 `rehash-locked` 명령으로 해시를 갱신합니다.
2. `_core/USER.md` 및 `_core/PREFERENCES.md`: {{USER_NAME}}님의 기본 정보와 선호하는 말투·작업 방식을 적어 두는 곳입니다.
3. `agents/{{PRIMARY_AGENT}}/MEMORY.md`: AI가 실제로 기억하는 핵심 선호·사실 목록과 세부 주제 파일 링크입니다.
4. `agents/{{PRIMARY_AGENT}}/goals/`: 진행 중인 목표와 후속 확인 항목(Open Loops)을 관리하는 폴더입니다.

## 3. 일상에서 이렇게 사용하세요

- **기억에 남기고 싶을 때**: 대화 중에 "이 결정 기억해 줘" 또는 "앞으로는 이렇게 해 줘"라고 말하면 에이전트가 일일 기록(`daily/`)에 남기고 대기열(`inbox/`)에 적재합니다.
- **직접 고치고 싶을 때**: 마크다운 파일을 메모장이나 옵시디언에서 바로 수정하셔도 됩니다. 다음 세션에서 지문 변화가 자동 감지되어 최신 내용을 불러옵니다.
- **야간 정리 모드**: 현재 설정은 `{{CONSOLIDATION_MODE}}` (권장 시각: 매일 `{{NIGHTLY_HOUR}}`)입니다. OS 스케줄러 도우미는 대기열 정리(`drain`)와 상태 점검(`audit-health`)을 수행하며, 정본 수정안 합성과 `gate-apply` 반영은 에이전트 루틴 또는 에이전트 세션이 담당합니다.
- **사고 복구**: 원치 않는 변경이 생겼다면 아래 명령 한 줄로 직전 백업으로 복구할 수 있습니다.

```bash
python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" rollback --backup latest
```

## 4. 자주 쓰는 진단 명령

- 상태 점검: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" audit-health`
- 기억 검색: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" search --query "검색어"`
- **골든 쿼리 회귀 검증(Golden Query Regression Check)**: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" golden-check`
- 잠금 해시 재계산(규칙 수동 수정 후): `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" rehash-locked --rebuild-golden`
