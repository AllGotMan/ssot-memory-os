# SSOT Memory OS (`ssot-memory-os`)

[English](./README.md) | [한국어 (Korean)](./README.ko.md)

**A zero-dependency, Sync-Safe Markdown Single Source of Truth (SSOT) long-term memory system and universal Agent Skill for OpenBot, Claude Code, Codex CLI, Cursor, Antigravity, and CLI agents.**

Core design principle: **"LLM proposes, deterministic Python decides."**

## Why SSOT Memory OS?

Most AI memory systems either trap your context inside opaque cloud databases or let LLMs overwrite Markdown files directly until facts silently drift or cloud sync creates conflict copies. **SSOT Memory OS** solves both problems:

- **Plain Markdown You Own**: Every durable preference, fact, person card, goal, and locked rule lives in readable UTF-8 LF Markdown files.
- **Sync-Safe Split**: Human notes stay in `<mem_root>` (safe inside Obsidian Sync, iCloud, Google Drive, OneDrive, or Dropbox), while high-churn mechanical ledgers (`inbox/`, `archive/`, `quarantine/`, `logs/`, `claims/`) stay in a local `<runtime_dir>` outside cloud sync (or inside an isolated hidden `.memory_runtime` subfolder in local-only mode).
- **14 Deterministic Safety Gates (`G1` to `G14`)**: Every bulk update passes through pure Python standard-library validation, canonical path normalization, automatic backups, post-write hash verification, **Golden Query Regression Checks**, automatic rollback, and a 3-consecutive-day **Circuit Breaker**.
- **Guided Non-Technical Installer**: Ships as a bilingual (`en` + `ko`) Agent Skill with a 5-line plain-language overview, read-only environment scanner (`scan-env`), 5-6 smart-default questions, pre-write confirmation gate, overwrite-safe `--upgrade`, and 5-part live `self-test`.

## System Architecture

```mermaid
flowchart LR
    User["User & Daily Chat"] --> Flush["Single-Writer flush"]
    Flush --> Daily["Canonical Daily Log (mem_root/agents/{id}/daily)"]
    Flush --> Inbox["Local Inbox Queue (runtime_dir/inbox/*.jsonl)"]
    Inbox --> Sched["OS Scheduler Helper: drain & audit-health"]
    Inbox --> Agent["Agent Routine / Session: Synthesize Proposal JSON"]
    Agent --> Gates["14 Deterministic Safety Gates (gate-apply)"]
    Gates -->|"All 14 Pass + Golden Check OK"| Vault["Canonical Markdown SSOT (mem_root)"]
    Gates -->|"Any Gate Fails"| Rollback["Quarantine + Auto Rollback (runtime_dir/archive)"]
```

> **Role Split**: Optional OS scheduler helper scripts (`schedule_nightly_windows.ps1` / `schedule_nightly_unix.sh`) perform local queue maintenance (`drain`) and `audit-health`. Canonical proposal synthesis and `gate-apply` execution are performed by an agent routine (such as an OpenBot routine) or an agent session. In `proposal-only` and `manual` modes, `gate-apply` requires `--approved` after human review.

## 4-Phase Guided Installation Flow

```mermaid
flowchart TD
    P1["Phase 1: 5-Line Plain Overview + Read-Only scan-env"] --> P2["Phase 2: 5-6 Smart-Default Interview Questions"]
    P2 --> P3["Phase 3: Pre-Write Confirmation Table (Hard Stop)"]
    P3 -->|"User Approves"| P4["Phase 4: Deterministic install + 5-Part self-test + Platform Hookup"]
    P3 -->|"User Edits"| P2
```

## Comparison with Ad-Hoc AI Memory

| Capability | Plain `MEMORY.md` Only | Cloud Black-Box Memory | SSOT Memory OS |
|---|---|---|---|
| Human-readable local Markdown files | ✓ | x | ✓ |
| Conflict-free cloud sync (Sync-Safe Split) | x | ✓ | ✓ |
| Immutable SHA-256 `LOCKED` rules guard | x | x | ✓ |
| 14 deterministic safety gates + auto rollback | x | x | ✓ |
| Golden query regression verification | x | x | ✓ |
| Zero external packages (Python 3.10+ stdlib) | ✓ | x | ✓ |
| Cross-platform (OpenBot, Claude Code, Codex, Cursor) | Partial | x | ✓ |

## 14 Deterministic Safety Gates Overview

| Gate | Protection |
|---|---|
| `G1` | Proposal JSON schema validation, strict canonical path checks (blocks `.`, `..`, `//`, trailing `.`/space, case bypasses), forbidden auto-mutate guard (`LOCKED-rules.md`, `SOUL-common.md`, `IDENTITY-common.md`, `AGENTS.md`, `CLAUDE.md`) |
| `G2` | Size delta limit (`+-20%` on `MEMORY.md`, `+-30%` on other files) |
| `G3` | Bullet deletion ratio limit (`<= 20%` per pass) |
| `G4` | Global batch caps (`replace <= 5`, `insert <= 15`, `replace + expire <= 6`) |
| `G5` | Required section headings guard (supports both English and Korean templates) |
| `G6` | LF-normalized SHA-256 verification of `<!-- LOCKED:do-not-edit -->` blocks on any tracked file |
| `G7` | Numeric & ISO date token preservation (unexplained drops blocked) |
| `G8` | Mandatory `source_ref` evidence pointers in `change_log` |
| `G9` | Claim provenance JSON validity & active `supersedes` target check |
| `G10` | Secret & PII pattern blocker (API keys, tokens, national IDs, 16-digit cards) |
| `G11` | `people/INDEX.md` relation consistency against canonical person frontmatter |
| `G12` | Valid non-empty UTF-8 Markdown with heading |
| `G13` | Timestamped archive manifest backup, atomic `os.replace` write, post-write SHA-256 verify |
| `G14` | Post-write Golden Query Regression Check + automatic full rollback + 3-consecutive-day Circuit Breaker |

## Installation by Platform

### 1. OpenBot
1. Copy or install this folder (`ssot-memory-os`) into your OpenBot local skills directory.
2. Start a chat and ask: *"Set up SSOT Memory OS for my workspace and explain it in plain language first."*
3. Follow the 4-phase guided interview and review `<mem_root>/00_START_HERE.md`.

### 2. Claude Code / Codex CLI / Antigravity
1. Clone this repository into your skills folder (for example `~/.agents/skills/ssot-memory-os` or `.claude/skills/ssot-memory-os`).
2. Invoke the skill or run the deterministic CLI directly:

```bash
# 1. Read-only environment scan
python scripts/install_memory_os.py scan-env --workspace .

# 2. Install from your approved spec JSON (add --upgrade only to preserve existing vault files)
python scripts/install_memory_os.py install --spec install_spec.json

# 3. Verify with the 5-part live self-test
python scripts/install_memory_os.py self-test --config "<runtime_dir>/memory_os.config.json"

# 4. After editing _core/LOCKED-rules.md manually, refresh hashes and golden queries
python "<runtime_dir>/bin/memory_os.py" --config "<runtime_dir>/memory_os.config.json" rehash-locked --rebuild-golden
```

3. Set `instruction_file` to `CLAUDE.md` or `AGENTS.md` with `append_to_instruction_file: true` for byte-exact backup, strict UTF-8 preservation, and idempotent marker-bounded injection (`<!-- SSOT-MEMORY-OS:START -->`).

### 3. Cursor
1. Run `install_memory_os.py install` with `instruction_file` set to `.cursorrules` (or copy `<runtime_dir>/AGENTS_RULES_SNIPPET.md` into `.cursor/rules/`).
2. Optional nightly maintenance (`drain` + `audit-health`): review and run `<runtime_dir>/bin/schedule_nightly_windows.ps1` (Windows) or `schedule_nightly_unix.sh` (macOS/Linux). Canonical proposal synthesis and `gate-apply` are run by an agent routine or session.

## Running Tests & Zero-PII Hygiene Check

```bash
PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v
python scripts/verify_zero_pii.py --root .
```

## License

Released under the [MIT License](./LICENSE).
