---
type: index
updated: {{TODAY}}
authority: advisory
---

# SSOT Memory OS Vault

This folder is the canonical Markdown **Single Source of Truth (SSOT)** for {{USER_NAME}}'s AI agents. New here? Read [00_START_HERE.md](./00_START_HERE.md) first.

## Folder Map

- `_core/`: Shared canonical files across agents (`LOCKED-rules.md`, `IDENTITY-common.md`, `SOUL-common.md`, `USER.md`, `PREFERENCES.md`), one-line indices (`people/INDEX.md`, `groups/INDEX.md`), and **Derived Alignment** (`alignment-core.md`).
- `agents/{{PRIMARY_AGENT}}/`: Primary agent (`{{AGENT_NAME}}`) memory (`MEMORY.md`), derived alignment (`alignment.md`), daily logs (`daily/`), topic files (`topics/`), and active goals (`goals/`).

## Active Configuration Summary

- Canonical root (`mem_root`): `{{MEM_ROOT}}`
- Runtime directory (`runtime_dir`): `{{RUNTIME_DIR}}`
- Primary agent (`primary_agent`): `{{PRIMARY_AGENT}}`
- Consolidation mode: `{{CONSOLIDATION_MODE}}` (`{{NIGHTLY_HOUR}}`)
- Optional read-only daily journals: `{{JOURNALS_LINE}}`
- Optional lessons file: `{{LESSONS_LINE}}`

## Core Operating Principles

1. **Authority Precedence Ladder**: System safety (0) > User's latest turn instruction (1) > Canonical files (2) > Concrete operating rules (3) > Index files (4) > Derived alignment (5) > Model inference (6).
2. **LLM Proposes, Deterministic Python Decides**: All bulk consolidation edits pass through `gate-apply` with 14 deterministic safety gates, automatic backups, and rollback on failure.
3. **Claim Provenance**: Durable preferences, decisions, and facts carry `^clm_YYYYMMDD_NNN` IDs and inline HTML comment metadata.
