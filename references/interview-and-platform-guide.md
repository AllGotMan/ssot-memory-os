# Interview Script & Cross-Platform Hookup Guide

Use this reference during **Phase 1 through Phase 4** of `SKILL.md`. Match the user's language (`ko` or `en`).

## 1. Phase 1: 5-Line Plain-Language Overview Scripts

### Korean Overview (5줄 쉬운 설명)
1. **내 눈에 보이는 마크다운 공책**: AI가 기억하는 내용을 숨겨진 DB가 아니라 평범한 마크다운 문서 폴더(**단일 정본(SSOT, Single Source of Truth)**)에 정리해 드립니다.
2. **동기화 충돌 없는 2단 분리**: 사람이 읽는 공책과 기계용 백업·대기열 폴더를 따로 두는 **동기화 안전 분리(Sync-Safe Split)** 덕분에 옵시디언이나 클라우드 동기화에서도 충돌이 나지 않습니다.
3. **14가지 파이썬 안전 문지기**: AI가 기억을 정리하자고 제안해도 파이썬 코드가 14가지 **결정론적 안전 게이트(Deterministic Safety Gates)**로 검사하고, 문제가 있으면 자동으로 되돌립니다.
4. **절대 규칙과 비밀 정보 보호**: 사용자가 잠근 **잠금 규칙(LOCKED Rules)**은 AI가 절대 고치지 못하며, API 키·비밀번호·카드번호 유출도 자동 차단됩니다.
5. **승인 전에는 아무 파일도 안 만듭니다**: 먼저 현재 환경을 읽기 전용으로만 살펴본 뒤, 5~6개 간단한 질문과 최종 설계표 승인을 거쳐 안전하게 설치합니다.

### English Overview (5 Plain Lines)
1. **A Plain Markdown Notebook You Own**: Instead of hiding memories inside a black-box database, everything lives in readable Markdown files as your **Single Source of Truth (SSOT)**.
2. **Conflict-Free Cloud Sync**: A **Sync-Safe Split** keeps human notes separate from mechanical queues, backups, and logs so Obsidian Sync, iCloud, Drive, OneDrive, or Dropbox never collide.
3. **14 Deterministic Safety Gates**: AI can propose memory updates, while zero-dependency Python code enforces 14 rules, creates backups, and automatically rolls back any broken edit.
4. **Locked Rules & Secret Protection**: Immutable **LOCKED Rules** cannot be edited by AI, and API keys, passwords, or payment numbers are blocked automatically.
5. **Zero Writes Before Your Approval**: We start with a read-only environment scan, ask 5-6 quick questions with smart defaults, and show a full plan table before creating a single file.

## 2. Phase 2: Smart-Default Interview (5-6 Questions)

Keep every question concise (at most 3 options, option 1 marked Recommended). Pre-fill defaults from `install_memory_os.py scan-env --workspace "<cwd>"`.

### Q1. Canonical Markdown Folder (`mem_root`)
- **KO**: AI 장기 기억 공책(`mem_root`)을 어느 폴더에 만들까요?
  1. (권장) `scan-env`가 찾은 기본 경로 (`<suggested_mem_root>`, 기본 폴더명 `ssot_memory`)
  2. 현재 작업 폴더 안 `<cwd>/ssot_memory`
  3. 직접 원하는 경로 입력
- **EN**: Where should your canonical Markdown memory vault (`mem_root`) live?
  1. (Recommended) Auto-detected default (`<suggested_mem_root>`, folder `ssot_memory`)
  2. Inside current workspace (`<cwd>/ssot_memory`)
  3. Custom folder path

### Q2. Sync-Safe Split (`runtime_dir`)
- **KO**: 클라우드 동기화(Obsidian Sync, iCloud, Google Drive, OneDrive, Dropbox)를 쓰시나요? 동기화 폴더 밖의 로컬 폴더에 기계용 작업대(`runtime_dir`)를 분리해 두면 충돌을 막을 수 있습니다. (`runtime_dir`는 `mem_root`와 같거나 `mem_root`의 상위 폴더로 설정할 수 없습니다.)
  1. (권장) 동기화 안전 분리 적용 (`<suggested_runtime_dir>`)
  2. 클라우드 동기화 안 씀: `<mem_root>/.memory_runtime`에 격리 보관 (검색·골든 검사에서 자동 제외됨)
  3. 직접 원하는 런타임 경로 입력
- **EN**: Will `mem_root` sync via cloud (Obsidian Sync, iCloud, Drive, OneDrive, Dropbox)? Keeping mechanical ledgers (`runtime_dir`) outside cloud sync prevents conflict files. (`runtime_dir` must never equal `mem_root` or be a parent directory of `mem_root`.)
  1. (Recommended) Sync-Safe Split (`<suggested_runtime_dir>`)
  2. Local only (no cloud sync): store inside `<mem_root>/.memory_runtime` (automatically excluded from vault search and golden checks)
  3. Custom runtime path

### Q3. Agent Topology & Legacy Memories
- **KO**: 에이전트 구성과 기존 플랫폼 내장 기억(예: OpenBot 기본 메모리)은 어떻게 처리할까요?
  1. (권장) 단일 주력 에이전트(`primary_agent: "main"`), 기존 기억은 유지한 채 백업·이관 안내만 받기
  2. 멀티 에이전트·하네스 구성 (공유 `lessons.md` 경로 연결)
  3. 에이전트 ID 직접 지정 (예: `assistant`, `studio`, `ops`)
- **EN**: How should we configure agent topology and any existing built-in memories?
  1. (Recommended) Single primary agent (`primary_agent: "main"`), keep existing memories untouched and show migration guide
  2. Multi-agent / harness setup (link a shared `lessons.md` file)
  3. Custom primary agent ID (e.g., `assistant`, `studio`, `ops`)

### Q4. Nightly Consolidation Mode
- **KO**: 야간 정리 방식을 골라 주세요. 참고: OS 스케줄러 도우미는 로컬 대기열 정리(`drain`)와 상태 점검(`audit-health`)을 수행하며, 정본 수정안 합성과 `gate-apply` 반영은 에이전트 루틴(OpenBot 루틴 등) 또는 에이전트 세션이 수행합니다.
  1. (권장) `auto-gated`: 에이전트 루틴·세션이 만든 수정안이 14개 안전 게이트를 통과하면 자동 반영, 실패 시 자동 롤백 (권장 시각 `03:00`)
  2. `proposal-only`: 수정안 초안만 만들고 사람이 검토 후 `--approved` 옵션으로 승인해야 `gate-apply` 반영 허용
  3. `manual`: OS 스케줄러 도우미 미생성, 필요할 때만 수동 실행 (`gate-apply --approved` 필수)
- **EN**: Choose your nightly consolidation mode. Note: OS scheduler helpers run local queue maintenance (`drain`) and `audit-health`, while canonical proposal synthesis and `gate-apply` are performed by an agent routine (e.g., OpenBot routine) or an agent session.
  1. (Recommended) `auto-gated`: agent routine/session proposals apply automatically when all 14 safety gates pass, with auto-rollback (`03:00` local)
  2. `proposal-only`: proposals require explicit human review (`gate-apply --approved`) before any write is allowed
  3. `manual`: skip OS scheduler helper scripts; run manually on demand (`gate-apply --approved` required)

### Q5. Optional Read-Only Personal Daily Journal
- **KO**: 개인 일기 폴더를 읽기 전용으로 연결해 명시적 표시(`결정:`, `선호:`, `규칙:` 등)만 추출할까요? (**감정 토로 차단 필터(Emotional Venting Filter)**가 자동 적용됩니다.)
  1. (권장) 지금은 건너뛰기 (나중에 `memory_os.config.json`에서 언제든 연결 가능)
  2. 일기 폴더 경로 지정 (읽기 전용, 감정 기록 차단)
- **EN**: Optionally link a personal Daily Journal folder in read-only mode (extracts only explicit `Decision:`, `Preference:`, `Rule:` markers while blocking emotional venting)?
  1. (Recommended) Skip for now (can be added later in `memory_os.config.json`)
  2. Link a personal journal folder (strictly read-only)

### Q6. Optional Initial Seed Profile (Skippable)
- **KO**: 초기 프로필(호칭, 한 줄 역할, 절대 지킬 `LOCKED` 규칙 1~3개)을 지금 넣을까요?
  1. (권장) 스마트 기본값으로 바로 설치하고, 나중에 `00_START_HERE.md`를 보며 직접 수정하기
  2. 호칭·역할·잠금 규칙을 지금 입력해서 반영하기
- **EN**: Would you like to seed your call-name, 1-line role, and 1-3 immutable `LOCKED` rules right now?
  1. (Recommended) Use smart defaults now and customize later via `00_START_HERE.md`
  2. Enter custom call-name, role, and `LOCKED` rules now

## 3. Phase 3: Pre-Write Confirmation Table Template

Always show this exact table before running `install_memory_os.py install`:

| Item / 항목 | Planned Value / 예정 설정 |
|---|---|
| Language / 언어 | `ko` or `en` |
| Canonical Vault (`mem_root`) | `<resolved_mem_root>` |
| Runtime Workbench (`runtime_dir`) | `<resolved_runtime_dir>` |
| Primary Agent ID | `<primary_agent>` |
| Consolidation Mode & Hour | `<consolidation_mode>` (`<nightly_hour_local>`) |
| Daily Journal (Read-Only) | `<journals_dir or None>` |
| Lessons File (Optional) | `<lessons_file or None>` |
| Instruction File Hookup | `<AGENTS.md / CLAUDE.md or None (byte-exact backup before UTF-8 marker insert)>` |
| Legacy Memories | Untouched (no automatic deletion) |
| Scheduler Helpers | `drain` + `audit-health` inert helper scripts in `<runtime_dir>/bin/` (omitted in `manual` mode; not auto-registered). Canonical synthesis and `gate-apply` run via agent routine/session. |

Ask explicitly for confirmation before writing any file.

## 4. Phase 4: Platform Hookup Guides

### A. OpenBot
1. **Workspace Rules (`AGENTS.md`)**: If approved, `install` backs up existing `AGENTS.md` byte-for-byte into `<runtime_dir>/archive/`, validates strict UTF-8, preserves original line endings (`CRLF`/`LF`), and injects the marker-bounded block (`<!-- SSOT-MEMORY-OS:START --> ... <!-- SSOT-MEMORY-OS:END -->`).
2. **Optional Nightly Routine**: Never create a routine without user approval. If the user asks to activate nightly consolidation in OpenBot, create a daily routine at `nightly_hour_local` that runs:
   - `python "<runtime_dir>/bin/memory_os.py" --config "<runtime_dir>/memory_os.config.json" drain`
   - `python "<runtime_dir>/bin/memory_os.py" --config "<runtime_dir>/memory_os.config.json" audit-health`
   - In `auto-gated` mode, the agent routine synthesizes drained items into a proposal JSON and submits it via `gate-apply --proposal <file>`. In `proposal-only` mode, the routine generates the proposal and reports it for human approval (`gate-apply --proposal <file> --approved`).
3. **Native Memory Backup & Cleanup (Safe Migration)**:
   - First list existing OpenBot memories (`list_memories`) and export a read-only backup snapshot under `<runtime_dir>/archive/legacy_native_memories_<date>.json` before proposing any cleanup.
   - Keep essential cross-task pointer memories (e.g., pointing to `memory_os.config.json`) and ask for explicit user confirmation before removing duplicate stale native memories.

### B. Claude Code / Codex CLI / Antigravity / Generic CLI Agents
1. **Instruction File**: Point `instruction_file` to `CLAUDE.md` (Claude Code) or `AGENTS.md` (Codex CLI, Antigravity, generic CLI) with `append_to_instruction_file: true`. Re-running with `--upgrade` backs up existing canonical files first, preserves user-edited canonical files, and updates the marker block idempotently without duplicating text.
2. **OS Scheduler (Optional Manual Activation for `drain` + `audit-health`)**:
   - Windows: Review and run `<runtime_dir>/bin/schedule_nightly_windows.ps1` in PowerShell (registers a daily `drain` + `audit-health` task).
   - macOS / Linux: Review and run `bash "<runtime_dir>/bin/schedule_nightly_unix.sh"` (idempotently registers a single `# SSOTMemoryOS_Nightly` cron entry for `drain` + `audit-health`).
   - Canonical proposal synthesis and `gate-apply` remain under the agent session (or an external agent runner), passing `--approved` in `proposal-only` or `manual` mode.

### C. Cursor
1. Set `instruction_file` to `.cursorrules` (or copy `<runtime_dir>/AGENTS_RULES_SNIPPET.md` into `.cursor/rules/ssot-memory-os.mdc`).
2. Remind the user they can run `memory_os.py search`, `audit-health`, `rehash-locked --rebuild-golden`, and `rollback` directly from the integrated terminal.
