# Architecture & 14 Deterministic Safety Gates

This reference explains the core design of **SSOT Memory OS** (`scripts/memory_os.py`) in both English and Korean terminology so agents can answer architectural questions accurately.

## 1. Core Architectural Pillars

### Single Source of Truth (SSOT) / 단일 정본
- Every durable memory lives in plain UTF-8 LF Markdown files under `<mem_root>`.
- Humans can inspect, search, version-control, or edit any note with standard tools (Obsidian, VS Code, any text editor).
- There is no proprietary vector database lock-in; structured claim metadata sits unobtrusively inside HTML comments (`<!-- claim: {...} -->`) right below each bullet.

### Sync-Safe Split / 동기화 안전 분리
- Cloud sync engines (Obsidian Sync, iCloud Drive, Google Drive, OneDrive, Dropbox) frequently produce conflict duplicates when background daemons append rapidly to JSONL queues, state files, or backup folders.
- SSOT Memory OS splits storage cleanly into two roots:
  - **`<mem_root>` (Human-facing canonical Markdown)**: Low-frequency, atomic UTF-8 LF writes (`os.replace`), safe inside cloud sync.
  - **`<runtime_dir>` (Mechanical runtime ledgers)**: Stored locally outside cloud sync (or inside a hidden subfolder such as `<mem_root>/.memory_runtime` in local-only mode; never equal to `<mem_root>` and never a parent of `<mem_root>`). All vault scanners (`search`, `rebuild-claims`, `scan_conflicts`) strictly exclude `runtime_dir` and dot-prefixed hidden directories (`.memory_runtime`, `.git`, `.obsidian`) so backups never pollute search or golden checks.

### Authority Precedence Ladder / 권위 사다리
Whenever two instructions or memory notes disagree, agents resolve priority from `0` (highest) down to `6` (lowest):

```text
0. System / Developer safety & permission instructions
1. User's latest explicit instruction in this turn
2. Canonical files (MEMORY.md, people/*.md, topics/*.md, LOCKED-rules.md) [authority="canonical"]
3. Concrete operating rules (AGENTS.md / CLAUDE.md > SOUL-common.md general traits)
4. Index one-line summaries (people/INDEX.md, groups/INDEX.md) [authority="index"]
5. Derived alignment synthesis (alignment-core.md, alignment.md) [authority="derived-advisory"]
6. General model inference / training priors
```

### Cold-Start Re-synthesis & Claim Provenance / 콜드 스타트 재합성 및 주장 출처 추적
- **Claim Provenance**: `flush` is the single claim-ID issuer (`clm_YYYYMMDD_NNN`). Every promoted bullet records `id`, `status` (`active` or `superseded`), `supersedes`, `source`, `source_ref`, and `confidence`.
- **Superseded Exclusion**: `search` excludes `status: "superseded"` items by default so outdated facts do not pollute answers unless `--include-superseded` is explicitly requested.
- **Cold-Start Re-synthesis**: Derived files (`alignment-core.md`, `alignment.md`) are advisory summaries regenerated from canonical files, never treated as primary truth.

## 2. Config Resolution Order (`memory_os.py`)

`scripts/memory_os.py` resolves configuration deterministically in this exact order:
1. `--config <path>` CLI flag
2. `MEMORY_OS_CONFIG` environment variable
3. `./memory_os.config.json` in the current working directory
4. `<script_dir>/../memory_os.config.json` (so `<runtime_dir>/bin/memory_os.py` works with zero extra flags)
5. Explicit CLI overrides (`--mem-root`, `--runtime-dir`, `--journals-dir`, `--lessons-file`, `--primary-agent`)

If neither a config file nor both `--mem-root` and `--runtime-dir` are supplied, or if the config JSON is malformed or not an object, the CLI exits cleanly with status code `2` and a JSON error message.

## 3. All 12 Deterministic CLI Subcommands

| Subcommand | Purpose | Mutates `<mem_root>`? |
|---|---|---|
| `bootstrap` | Loads precedence ladder, active goals, severity-prioritized lessons, core canonical files, and writes `<runtime_dir>/state.json` fingerprint | No |
| `check-fresh` | Fast check comparing live core fingerprint, date rollover, 6-hour TTL, and sync-conflict files (`0` = FRESH, `1` = STALE) | No |
| `flush` | Single claim-ID issuer: validates agent ID, blocks secrets, appends claim bullet to `agents/{agent}/daily/YYYY-MM-DD.md`, enqueues JSONL row in `<runtime_dir>/inbox/` | Daily log only |
| `drain` | Deduplicates `inbox/*.jsonl` by `claim_id`, archives lines to `inbox/processed/`, clears active queue, rebuilds `claims/registry.jsonl` | No |
| `rebuild-claims` | Reconstructs `<runtime_dir>/claims/registry.jsonl` from canonical HTML claim comments (excluding `runtime_dir` and dot-hidden folders) | No |
| `search` | Layer-, recency-, and status-weighted local Markdown search (`limit >= 1`, excludes superseded claims and runtime backups by default) | No |
| `daily-journal-extract` | Read-only 7-rule emotional venting filter scanning recent personal journal entries for explicit KO/EN markers | No |
| `golden-check` | Runs `<runtime_dir>/golden_queries.json` regression checks against canonical files | No |
| `gate-apply` | Enforces consolidation mode (`--approved` required for `proposal-only`/`manual`), all 14 safety gates (`G1` through `G14`), backup, atomic write, post-verify, rollback | Gated only |
| `rollback` | Restores canonical files from `<runtime_dir>/archive/<stamp>` or `latest` and rebuilds claims | Yes (restore) |
| `rehash-locked` | Recomputes `<runtime_dir>/locked_hashes.json` after intentional human edits to `LOCKED` blocks (`--rebuild-golden` also refreshes `golden_queries.json`) | No |
| `audit-health` | Checks sync conflicts, broken goal YAML, byte budgets, demotion candidates, locked hashes, claim errors, and golden queries | No |

## 4. The 14 Deterministic Safety Gates (`G1` to `G14`)

Core principle: **"LLM proposes, deterministic Python decides."**

| Gate | Name | Deterministic Rule Enforced |
|---|---|---|
| `G1` | Schema & Canonical Path Safety | Proposal must be valid JSON with `files` dict and `change_log` list. Strictly rejects `.`, `..`, empty segments (`//`), hidden dot segments, drive colons, leading/trailing Unicode whitespace (`U+3000`, spaces, tabs), and trailing dots. Canonicalizes via `resolve()` + `os.path.normcase` before checking forbidden auto-mutate files (`_core/LOCKED-rules.md`, `_core/SOUL-common.md`, `_core/IDENTITY-common.md`, `AGENTS.md`, `CLAUDE.md`). |
| `G2` | Size Delta Cap | Blocks abrupt truncation or bloat: max `+-20%` byte delta on `MEMORY.md`, `+-30%` on other files (when original > 200 bytes). |
| `G3` | Bullet Deletion Cap | Rejects removing more than `20%` of existing bullets in a single pass (when `>= 5` bullets exist, excluding derived `alignment*.md`). |
| `G4` | Global Mutation Caps | Limits a single consolidation batch to `replace <= 5`, `insert <= 15`, and `replace + expire <= 6` to block `insert+expire` cap bypasses. |
| `G5` | Required Headings | Verifies required canonical headings remain intact using normalized path keys (accepts either Korean or English headings for `_core/alignment-core.md`). |
| `G6` | LOCKED Hash Integrity | Requires a valid non-empty `locked_hashes.json` (stops with exit `2` `INVALID_LOCKED_HASHES` if missing or corrupted). Computes LF-normalized SHA-256 of `<!-- LOCKED:do-not-edit -->...<!-- /LOCKED -->` and matches against `locked_hashes.json` for any tracked file (even non-forbidden topic files). |
| `G7` | Numeric & Date Preservation | Detects any removed numbers, amounts, or ISO dates (`YYYY-MM-DD`) and blocks unless explicitly accounted for in `change_log`. |
| `G8` | Evidence Pointer Guard | Every `insert` or `replace` action in `change_log` must specify a non-empty `source_ref`. |
| `G9` | Claim Provenance Integrity | Validates claim JSON syntax and verifies that any `supersedes` ID refers to a real active claim. |
| `G10` | Secret & PII Blocker | Scans the entire proposal payload for API keys (`sk-`, `AIza`, `ghp_`, `github_pat_`, `xox*`), credential assignments, national IDs, and 16-digit card numbers. |
| `G11` | People Relation Sync | Ensures `_core/people/INDEX.md` relation labels stay consistent with canonical `_core/people/*.md` frontmatter `relation` values. |
| `G12` | Valid Markdown Guard | Rejects empty output or files missing valid UTF-8 Markdown headings. |
| `G13` | Backup, Atomic Write & Post-Verify | Snapshots original files into `archive/<stamp>/manifest.json` with SHA-256 hashes, writes via same-directory temp file + `os.replace`, and re-reads SHA-256 hashes. |
| `G14` | Golden Regression & Circuit Breaker | Runs `golden-check` post-write; on any failure, performs automatic full rollback from backup, logs quarantine, and pauses auto-apply only after 3 strictly consecutive calendar days of quarantine (`(today - last_date).days == 1`; non-consecutive gaps reset the counter to `1`). |

## 5. Consolidation Modes & Role Split

- **OS scheduler helpers** (`schedule_nightly_windows.ps1`, `schedule_nightly_unix.sh`, generated for `auto-gated` and `proposal-only` modes) run local queue maintenance (`drain`) and `audit-health`.
- **Canonical synthesis & `gate-apply`** are performed by an agent routine (such as an OpenBot routine) or an interactive agent session that reads drained items, drafts a proposal JSON, and submits it to `gate-apply`.
- **`auto-gated`**: `gate-apply` applies proposals automatically when all 14 gates pass.
- **`proposal-only`**: `gate-apply` blocks automatic application (exit `2`) unless `--approved` is passed after human review.
- **`manual`**: No OS scheduler helpers are generated, and `gate-apply` requires `--approved`.
- **`--force` flag scope**: `--force` bypasses only a paused **Circuit Breaker** state; it never replaces `--approved` in `proposal-only` or `manual` modes.

## 6. Read-Only Daily Journal 7-Rule Emotional Venting Filter

When a user optionally links a personal Daily Journal folder:
1. Strictly read-only access: `memory_os.py` never edits or moves personal journal files.
2. Recent window only (default `days=2`).
3. Explicit marker requirement: only lines starting with explicit KO markers (`결정:`, `선호:`, `약속:`, `기억:`, `규칙:`) or EN markers (`Decision:`, `Preference:`, `Commitment:`, `Remember:`, `Rule:`) are considered.
4. Emotional venting exclusion: Korean emotional stopwords and English word-boundary regexes (`\brant\b`, `\bfrustrated\b`, etc., so words like `grant`, `restaurant`, or `warranty` are never false-blocked) drop venting lines and increment `filtered_out_emotional`.
5. Marker + emotion conflict rule: even if an explicit marker is present, emotional stopwords still block extraction.
6. Candidate-only output: extracted items are returned as review candidates, never auto-written into `MEMORY.md`.
7. Complete opt-in: disabled cleanly when `journals_dir` is empty.
