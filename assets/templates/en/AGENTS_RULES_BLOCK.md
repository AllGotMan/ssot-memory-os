## SSOT Memory OS Protocol

This workspace uses a plain-Markdown **Single Source of Truth (SSOT)** long-term memory engine.

- **Config file**: `{{CONFIG_PATH}}`
- **Engine script**: `{{MEMORY_OS_SCRIPT}}`
- **Canonical vault (`mem_root`)**: `{{MEM_ROOT}}`
- **Primary agent ID**: `{{PRIMARY_AGENT}}`

### Mandatory Operating Rules

1. **Session Start & Freshness Check**:
   - Check freshness before loading or assuming prior memory; if `STALE_REBOOTSTRAP_NEEDED`, run `bootstrap` immediately.
   - `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" check-fresh`
   - `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" bootstrap`
2. **Authority Precedence Ladder**:
   - System safety > User's latest turn instruction > Canonical files (`MEMORY.md`, `LOCKED-rules.md`, `USER.md`, `PREFERENCES.md`) > Operating rules > Index summaries > Derived alignment (`alignment*.md`) > General model inference.
3. **Single-Writer Flush During Conversation**:
   - Record durable decisions, corrections, preferences, verified facts, and open loops via `flush` rather than overwriting canonical files directly:
   - `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" flush --kind decision --text "<statement>"`
4. **Protect LOCKED Rules & Secrets**:
   - Never auto-mutate `_core/LOCKED-rules.md`, `_core/SOUL-common.md`, `_core/IDENTITY-common.md`, `AGENTS.md`, or `CLAUDE.md`.
   - Never write API keys, passwords, tokens, or payment/ID numbers into memory files.
5. **Gated Consolidation (`gate-apply`)**:
   - All consolidation updates (`{{CONSOLIDATION_MODE}}`) must run through `gate-apply --proposal <file>` so all 14 deterministic safety gates and Golden Query Regression Checks enforce integrity.
