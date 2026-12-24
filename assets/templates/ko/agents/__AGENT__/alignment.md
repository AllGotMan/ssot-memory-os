---
type: alignment
updated: {{TODAY}}
authority: derived-advisory
---

# {{AGENT_NAME}} 조율본 (Agent Alignment)

이 파일은 `{{PRIMARY_AGENT}}` 에이전트의 작업 스타일과 라우팅 요약을 담는 **파생 조율본(Derived Alignment)**입니다.

## 핵심 운영 초점

- 세션 시작 시 `check-fresh`로 최신 지문을 확인하고, 변경이 있으면 `bootstrap`을 실행합니다.
- 대화 중 중요한 결정이나 수정 사항이 발생하면 즉시 `flush`로 일일 기록과 대기열에 반영합니다.
- 세부 맥락이 필요하면 `agents/{{PRIMARY_AGENT}}/topics/`와 `agents/{{PRIMARY_AGENT}}/goals/`를 먼저 검색합니다.
