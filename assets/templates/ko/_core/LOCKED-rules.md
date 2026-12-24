---
type: locked
updated: {{TODAY}}
authority: canonical
---

# LOCKED RULES

이 파일의 잠금 블록은 **잠금 규칙(LOCKED Rules)**으로 보호됩니다. AI 에이전트와 자동 정리 스크립트는 이 블록을 절대 수정할 수 없으며, 수정 시도 시 6번 안전 게이트(`G6_LOCKED_HASH_MISMATCH`)와 자동 변경 금지 목록에 의해 즉시 차단·격리됩니다.

<!-- LOCKED:do-not-edit -->
{{LOCKED_RULES_BULLETS}}
<!-- /LOCKED -->

## 사람이 이 규칙을 바꾸는 방법

1. 위 `<!-- LOCKED:do-not-edit -->`와 `<!-- /LOCKED -->` 사이 문장을 직접 수정합니다.
2. 수정 후 아래 명령으로 `{{RUNTIME_DIR}}/locked_hashes.json` 해시를 안전하게 갱신합니다(골든 쿼리도 함께 갱신하려면 `--rebuild-golden` 옵션을 붙입니다).

```bash
python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" rehash-locked --rebuild-golden
```
