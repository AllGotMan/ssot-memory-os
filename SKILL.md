---
name: ssot-memory-os
description: Install and configure a Sync-Safe Markdown Single Source of Truth (SSOT) long-term memory system for AI agents through a guided plain-language interview, pre-write confirmation table, 14-gate Python safety engine, and 5-part live self-test. Use when setting up durable cross-session memory in OpenBot, Claude Code, Codex CLI, Cursor, Antigravity, or other CLI agents. (비개발자 친화 인터뷰와 14개 결정론적 안전 게이트로 마크다운 단일 정본 장기 기억 시스템을 설치합니다.)
example-prompt: "Set up a Sync-Safe Markdown SSOT long-term memory system for my AI agents, explain it in plain language first, and guide me step by step. / 내 AI 에이전트들이 쓸 마크다운 단일 정본(SSOT) 장기 기억 시스템을 쉬운 설명과 함께 단계별로 설치해 줘."
---

# SSOT Memory OS Installer (`ssot-memory-os`)

This skill guides any user (including non-technical users) to install a plain-Markdown **Single Source of Truth (SSOT)** long-term memory system backed by a zero-dependency Python safety-gate engine (`scripts/memory_os.py`).

## Reference Documents (Read Before Acting)

- Read [./references/interview-and-platform-guide.md](./references/interview-and-platform-guide.md) before starting **Phase 1** for the exact 5-line plain-language overview scripts (KO/EN), the 5-6 smart-default interview questions, the pre-write confirmation table template, and platform hookup steps (OpenBot, Claude Code, Codex CLI, Cursor, Antigravity).
- Read [./references/architecture-and-gates.md](./references/architecture-and-gates.md) whenever explaining the 14 **Deterministic Safety Gates** (`G1` through `G14`), the **Authority Precedence Ladder**, **Sync-Safe Split**, `rehash-locked`, or troubleshooting `memory_os.py` subcommands.

## Strict Safety Invariants

1. **Zero writes before approval**: Never create folders, write templates, edit `AGENTS.md`/`CLAUDE.md`, delete legacy memories, or schedule routines/cron jobs until the user explicitly approves the Phase 3 confirmation table.
2. **Overwrite protection**: `install_memory_os.py install` refuses to overwrite an already-installed `mem_root` (exit `2`). Use `--upgrade` only when adding missing templates after backing up existing canonical files; use `memory_os.py rehash-locked` after manual edits to `_core/LOCKED-rules.md`.
3. **Zero secrets in memory**: Never store API keys, passwords, tokens, or payment/ID numbers inside Markdown files or install spec JSONs.
4. **Read-only personal journals**: If the user links a personal Daily Journal folder, configure it strictly read-only with the 7-rule emotional venting filter.
5. **Language matching**: Conduct the entire interview and install templates in the user's chat language (`ko` or `en`). In Korean prose, include helpful English terms in parentheses for core architectural concepts without over-annotating everyday nouns, and use complete sentences without em-dashes.

## 4-Phase Guided Workflow

### Phase 1: Plain-Language Overview & Read-Only Environment Scan (`scan-env`)

1. Deliver a friendly **5-line plain-language overview** using everyday analogies (notebook for humans, separate workbench for backups/queues, rule-based gatekeeper instead of blind AI overwrites) from `./references/interview-and-platform-guide.md`.
2. Run the read-only environment scanner to pre-fill smart defaults without modifying any file:

```bash
python "<skill_dir>/scripts/install_memory_os.py" scan-env --workspace "<cwd>"
```

3. Note the detected OS, Python version, existing instruction files (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`), and whether cloud-sync folders (Obsidian, iCloud, Google Drive, OneDrive, Dropbox) were found.

### Phase 2: Smart-Default Interview (5-6 Questions)

Ask concise questions (at most 3 options each, with option 1 marked as Recommended) using your platform's question UI (such as `ask_user`) or compact numbered choices:

1. **Canonical Markdown folder (`mem_root`)**: Where should human-readable memory notes live? (Default from `scan-env`, e.g., `ssot_memory`.)
2. **Sync-Safe Split (`runtime_dir`)**: If `mem_root` is inside cloud sync (Obsidian Sync, iCloud, Drive, OneDrive, Dropbox), place mechanical ledgers (`inbox/`, `archive/`, `quarantine/`, `logs/`, `claims/`) in a local non-synced folder (`runtime_dir`). Never set `runtime_dir` equal to `mem_root` or as a parent directory of `mem_root`.
3. **Agent topology & legacy memory plan**: Choose `primary_agent` ID (default `main`), single vs multi-agent (optional shared `lessons.md`), and whether to keep, export-backup, or later clean up legacy platform memories.
4. **Nightly consolidation mode**:
   - `auto-gated` (recommended): agent routine/session may submit proposals to `gate-apply`, applying automatically only if all 14 safety gates pass; OS scheduler helper runs local `drain` and `audit-health`.
   - `proposal-only`: `gate-apply` rejects automatic writes unless `--approved` is passed after human review; OS scheduler helper runs local `drain` and `audit-health`.
   - `manual`: no OS scheduler helper scripts generated; `gate-apply` requires `--approved`.
5. **Optional read-only Daily Journal folder**: Link a personal journal directory with the 7-rule emotional venting filter, or skip (default: skip).
6. **Optional initial seed profile (skippable)**: Call-name, 1-line role, and 1-3 immutable `LOCKED` rules. Offer a clean "Use smart defaults and skip" option.

### Phase 3: Pre-Write Confirmation Gate (Hard Stop)

Present a clear summary table before writing a single byte:

- Canonical Markdown root (`mem_root`) and Runtime ledger root (`runtime_dir`)
- Language (`ko` or `en`), Primary agent ID (`primary_agent`), Consolidation mode & local hour
- Exact files to create or update (including whether `AGENTS.md`/`CLAUDE.md` will be backed up byte-for-byte and updated inside `<!-- SSOT-MEMORY-OS:START -->` markers)
- Legacy memory plan (confirm nothing is deleted automatically)
- Scheduler plan (explain clearly: OS scheduler helpers run local `drain` and `audit-health` only and are not auto-registered; canonical synthesis and `gate-apply` are run by an agent routine or session)

Wait for explicit user approval. If the user edits any choice, update the table and confirm again.

### Phase 4: Deterministic Install, 5-Part Self-Test & Platform Hookup

1. Write the approved install specification JSON to a temporary path (or `<runtime_dir>/install_spec.json` after approval) and run deterministic installation:

```bash
python "<skill_dir>/scripts/install_memory_os.py" install --spec "<spec.json>"
```

2. Run the 5-part live self-test against the newly installed configuration:

```bash
python "<skill_dir>/scripts/install_memory_os.py" self-test --config "<runtime_dir>/memory_os.config.json"
```

Verify that all 5 checks pass (`freshness_and_health`, `locked_hash_integrity`, `golden_regression_pass`, `gate_tamper_defense`, `secret_leak_defense`) and confirm zero test artifacts remain.

3. Complete platform hookup according to `./references/interview-and-platform-guide.md`:
   - **OpenBot**: Confirm the rules snippet is wired into the workspace `AGENTS.md`, optionally guide setting up a nightly OpenBot routine (`create_routine`) only if the user approved scheduling, and guide safe backup-before-cleanup of native platform memories (never delete without separate explicit confirmation).
   - **Claude Code / Codex CLI / Cursor / Antigravity / generic CLI**: Verify the marker-bounded rules block in `CLAUDE.md` / `AGENTS.md` / `.cursorrules`, and point to the generated inert scheduler scripts (`<runtime_dir>/bin/schedule_nightly_windows.ps1` and `schedule_nightly_unix.sh`, omitted in `manual` mode).
4. Close with a concise summary pointing the user to `<mem_root>/00_START_HERE.md`, the `self-test` pass result, the `rehash-locked` command for future manual rule updates, and the one-line rollback command.
