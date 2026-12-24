---
type: alignment
updated: {{TODAY}}
authority: derived-advisory
---

# {{AGENT_NAME}} Alignment

Derived advisory summary of routing and workflow focus for `{{PRIMARY_AGENT}}`.

## Operating Focus

- Run `check-fresh` at session start and run `bootstrap` whenever state is stale.
- Capture durable decisions and corrections immediately with `flush` instead of overwriting canonical files directly.
- Look up deep domain context in `agents/{{PRIMARY_AGENT}}/topics/` and active follow-ups in `agents/{{PRIMARY_AGENT}}/goals/`.
