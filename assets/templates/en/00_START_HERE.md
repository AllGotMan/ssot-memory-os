---
type: guide
updated: {{TODAY}}
authority: advisory
---

# Start Here (00_START_HERE)

Welcome, {{USER_NAME}}. Your AI long-term memory is now set up as plain, human-readable Markdown inside your **Single Source of Truth (SSOT)** vault.

## 1. How This System Works (In Plain Words)

- **Your Memory Notebook (`{{MEM_ROOT}}`)**: Plain Markdown files you can open, read, and edit anytime in Obsidian, VS Code, or any text editor. Safe to sync across devices with Obsidian Sync, iCloud, Google Drive, OneDrive, or Dropbox.
- **The Mechanical Workbench (`{{RUNTIME_DIR}}`)**: Kept outside cloud sync via **Sync-Safe Split**. Stores inbox queues, backups, claim registries, quarantine reports, and audit logs so cloud sync never causes file conflicts.
- **The Safety Gatekeeper (`memory_os.py`)**: Follows "LLM proposes, deterministic Python decides." Before any automated memory update lands, 14 **Deterministic Safety Gates** inspect the diff, create a timestamped backup, verify hashes, and automatically roll back if anything breaks.

## 2. Four Files You May Open Most Often

1. `_core/LOCKED-rules.md`: Immutable **LOCKED Rules** that AI agents and nightly jobs can never alter. After editing them manually, run `rehash-locked`.
2. `_core/USER.md` and `_core/PREFERENCES.md`: Your stable profile and preferred tone/workflow rules.
3. `agents/{{PRIMARY_AGENT}}/MEMORY.md`: Core active preferences, verified facts, and links to detail topic files.
4. `agents/{{PRIMARY_AGENT}}/goals/`: Active goals and open loops with due/follow-up dates.

## 3. Everyday Usage

- **Save a decision during chat**: Say "Remember this decision" or "Always follow this rule from now on." Your agent runs `flush` to append a claim-tracked line into `daily/` and enqueue it in `inbox/`.
- **Edit files directly**: You are always in charge. Edit any Markdown file manually; on the next session, `check-fresh` detects the fingerprint change and reloads the latest canonical truth.
- **Nightly consolidation**: Configured for `{{CONSOLIDATION_MODE}}` (recommended local time: `{{NIGHTLY_HOUR}}`). OS scheduler helpers run local queue maintenance (`drain`) and `audit-health`, while canonical proposal synthesis and `gate-apply` are run by an agent routine or agent session.
- **One-command rollback**: Undo the most recent automated change anytime:

```bash
python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" rollback --backup latest
```

## 4. Helpful Diagnostic Commands

- Health check: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" audit-health`
- Local search: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" search --query "keyword"`
- Golden regression check: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" golden-check`
- Refresh LOCKED hash after manual edit: `python "{{MEMORY_OS_SCRIPT}}" --config "{{CONFIG_PATH}}" rehash-locked --rebuild-golden`
