#!/usr/bin/env python3
"""Universal SSOT Memory OS - Deterministic Environment Scanner, Installer & Self-Tester.

Subcommands:
  scan-env   Read-only environment auto-detection for smart defaults (writes ZERO files)
  install    Deterministic installation from an approved spec JSON (safe against overwrite; supports --upgrade)
  self-test  5-part live verification of an installed SSOT Memory OS
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

SCRIPT_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import memory_os  # noqa: E402

INSTRUCTION_START_MARKER = "<!-- SSOT-MEMORY-OS:START -->"
INSTRUCTION_END_MARKER = "<!-- SSOT-MEMORY-OS:END -->"
VALID_AGENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
VALID_HOUR_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def detect_os_platform() -> str:
    sys_name = platform.system().lower()
    if sys_name.startswith("win"):
        return "windows"
    if sys_name == "darwin":
        return "macos"
    return "linux"


def _mask_home_path(p: pathlib.Path, home: pathlib.Path, anonymize: bool) -> str:
    if not anonymize:
        return str(p)
    try:
        rel = p.resolve().relative_to(home.resolve())
        return str(pathlib.Path("~") / rel)
    except (OSError, ValueError):
        return str(p)


def _atomic_write_bytes(path: pathlib.Path, raw: bytes) -> None:
    """Atomically write exact bytes without altering encoding, BOM, or line endings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".memtmp_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(raw)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            try:
                os.remove(tmp_name)
            except OSError:
                pass
        raise


def _atomic_write_exact_utf8(path: pathlib.Path, content: str) -> None:
    """Atomically write exact UTF-8 bytes without altering caller-specified line endings."""
    _atomic_write_bytes(path, content.encode("utf-8"))


def cmd_scan_env(args: argparse.Namespace) -> int:
    """Read-only environment scanner. Never creates or modifies any file."""
    workspace = pathlib.Path(args.workspace).expanduser().resolve()
    home = pathlib.Path.home()
    os_plat = detect_os_platform()
    anonymize = bool(args.anonymize)

    instruction_candidates = [
        "AGENTS.md",
        "CLAUDE.md",
        ".cursorrules",
        ".github/copilot-instructions.md",
    ]
    found_instructions: list[str] = []
    if workspace.exists():
        for rel in instruction_candidates:
            if (workspace / rel).exists():
                found_instructions.append(rel)

    sync_checks = [
        ("Obsidian", [home / "Documents" / "Obsidian", home / "Obsidian"]),
        ("iCloud Drive", [home / "Library" / "Mobile Documents" / "com~apple~CloudDocs", home / "iCloudDrive"]),
        ("Google Drive", [home / "Google Drive", home / "My Drive"]),
        ("OneDrive", [home / "OneDrive"]),
        ("Dropbox", [home / "Dropbox"]),
    ]
    detected_providers: list[str] = []
    candidate_hints: list[str] = []
    for provider, paths in sync_checks:
        for cand in paths:
            try:
                if cand.exists() and cand.is_dir():
                    if provider not in detected_providers:
                        detected_providers.append(provider)
                    candidate_hints.append(_mask_home_path(cand, home, anonymize))
            except OSError:
                continue

    sync_detected = len(detected_providers) > 0
    if sync_detected and candidate_hints:
        suggested_mem_root = str(pathlib.Path(candidate_hints[0]) / "ssot_memory")
    else:
        suggested_mem_root = _mask_home_path(workspace / "ssot_memory", home, anonymize)

    suggested_runtime_dir = _mask_home_path(home / ".ssot-memory-os" / "runtime", home, anonymize)

    out = {
        "read_only": True,
        "os_platform": os_plat,
        "python_version": platform.python_version(),
        "workspace": _mask_home_path(workspace, home, anonymize),
        "existing_instruction_files": found_instructions,
        "sync_detected": sync_detected,
        "detected_sync_providers": detected_providers,
        "candidate_sync_hints": candidate_hints[:5],
        "suggested_mem_root": suggested_mem_root,
        "suggested_runtime_dir": suggested_runtime_dir,
        "suggested_primary_agent": "main",
        "suggested_consolidation_mode": "auto-gated",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def _coerce_string_list(raw: Any, default_items: list[str], field_name: str) -> tuple[list[str], str | None]:
    if raw is None or raw == "":
        return list(default_items), None
    if isinstance(raw, str):
        cleaned = raw.strip()
        return ([cleaned] if cleaned else list(default_items)), None
    if isinstance(raw, list):
        out = [str(x).strip() for x in raw if str(x).strip()]
        return (out if out else list(default_items)), None
    return [], f"Invalid type for seed.{field_name}: expected list of strings or string"


def _build_seed_bullets(
    items: list[str],
    today_iso: str,
    today_compact: str,
    start_seq: int,
    kind_label: str,
) -> tuple[str, int, list[dict[str, Any]]]:
    lines: list[str] = []
    claims_meta: list[dict[str, Any]] = []
    seq = start_seq
    for idx, raw in enumerate(items, 1):
        text = str(raw).strip()
        if not text:
            continue
        cid = f"clm_{today_compact}_{seq:03d}"
        seq += 1
        cobj = {
            "id": cid,
            "status": "active",
            "supersedes": None,
            "source": "user",
            "source_ref": f"install/{today_iso}",
            "confidence": "high",
        }
        lines.append(f"- **{kind_label} {idx} ({today_iso})**: {text} ^{cid}")
        lines.append(f"  <!-- claim: {json.dumps(cobj, ensure_ascii=False)} -->")
        claims_meta.append({"id": cid, "text": text})
    return "\n".join(lines), seq, claims_meta


def _extract_query_tokens(text: str) -> list[str]:
    tokens = [t for t in memory_os.tokenize(text) if len(t) >= 2]
    unique: list[str] = []
    for t in tokens:
        if t not in unique:
            unique.append(t)
    return unique


def _build_golden_queries(
    user_name: str,
    locked_rules: list[str],
    pref_claims: list[dict[str, Any]],
    fact_claims: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    queries: list[dict[str, Any]] = []
    q_idx = 1

    if user_name.strip():
        queries.append(
            {
                "id": f"G{q_idx}",
                "query": f"USER {user_name.strip()}",
                "must_contain": [user_name.strip()],
            }
        )
        q_idx += 1

    for rule in locked_rules[:2]:
        toks = _extract_query_tokens(rule)
        if toks:
            queries.append(
                {
                    "id": f"G{q_idx}",
                    "query": " ".join(toks[:4]),
                    "must_contain": [toks[0]],
                }
            )
            q_idx += 1

    for item in (pref_claims + fact_claims)[:5]:
        toks = _extract_query_tokens(item["text"])
        if toks:
            queries.append(
                {
                    "id": f"G{q_idx}",
                    "query": " ".join(toks[:5]),
                    "must_contain": toks[:2] if len(toks) >= 2 else [toks[0]],
                }
            )
            q_idx += 1

    if not queries:
        queries.append({"id": "G1", "query": "LOCKED RULES", "must_contain": ["LOCKED"]})
    return queries


def _ps_single_quote(val: str) -> str:
    return "'" + val.replace("'", "''") + "'"


def _sh_single_quote(val: str) -> str:
    return "'" + val.replace("'", "'\"'\"'") + "'"


def _write_scheduler_helpers(
    runtime_dir: pathlib.Path,
    nightly_hour: str,
    lang: str,
    consolidation_mode: str,
) -> list[str]:
    """Generate inert OS scheduler helpers for drain + audit-health (skipped in manual mode)."""
    if consolidation_mode == "manual":
        return []

    bin_dir = runtime_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    mem_script = str(bin_dir / "memory_os.py")
    cfg_path = str(runtime_dir / "memory_os.config.json")
    log_path = str(runtime_dir / "logs" / "nightly_scheduler.log")

    m = VALID_HOUR_RE.match(nightly_hour.strip())
    hh, mm = (int(m.group(1)), int(m.group(2))) if m else (3, 0)
    hhmm = f"{hh:02d}:{mm:02d}"

    ps1_path = bin_dir / "schedule_nightly_windows.ps1"
    ps1_note = (
        "# Windows 작업 스케줄러 등록 도우미: 대기열 정리(drain)와 상태 점검(audit-health)을 실행합니다.\n"
        "# 정본 수정안 합성과 gate-apply 반영은 에이전트 루틴 또는 에이전트 세션이 수행합니다.\n"
        "# 설치 시 자동 실행되지 않으며, 원할 때 직접 실행하세요."
        if lang == "ko"
        else "# Windows Task Scheduler helper: runs queue drain and audit-health.\n"
        "# Canonical synthesis and gate-apply are performed by an agent routine or agent session.\n"
        "# Inert on install; run manually if desired."
    )
    ps_script_q = _ps_single_quote(mem_script)
    ps_cfg_q = _ps_single_quote(cfg_path)
    ps_log_q = _ps_single_quote(log_path)
    ps1_content = f"""{ps1_note}
$ErrorActionPreference = 'Stop'
$TaskName = 'SSOTMemoryOS_Nightly'
$PythonExe = (Get-Command python).Source
$ScriptPath = {ps_script_q}
$ConfigPath = {ps_cfg_q}
$LogPath = {ps_log_q}
$EscPy = $PythonExe.Replace("'", "''")
$EscScript = $ScriptPath.Replace("'", "''")
$EscCfg = $ConfigPath.Replace("'", "''")
$EscLog = $LogPath.Replace("'", "''")
$RunnerPath = Join-Path (Split-Path -Parent $ScriptPath) 'run_nightly_maintenance.ps1'
$RunnerBody = @"
`$ErrorActionPreference = 'Continue'
& '$EscPy' '$EscScript' --config '$EscCfg' drain | Out-File -FilePath '$EscLog' -Append -Encoding utf8
& '$EscPy' '$EscScript' --config '$EscCfg' audit-health | Out-File -FilePath '$EscLog' -Append -Encoding utf8
"@
Set-Content -Path $RunnerPath -Value $RunnerBody -Encoding utf8
$Action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument ('-NoProfile -WindowStyle Hidden -File "' + $RunnerPath + '"')
$Trigger = New-ScheduledTaskTrigger -Daily -At '{hhmm}'
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Description 'SSOT Memory OS nightly drain and audit-health' -Force
Write-Host ('Registered scheduled task: ' + $TaskName + ' at {hhmm}')
"""
    # Windows PowerShell 5.1 requires UTF-8 BOM to parse non-ASCII (e.g., Korean) paths accurately
    _atomic_write_exact_utf8(ps1_path, "\ufeff" + memory_os.norm_lf(ps1_content).rstrip("\n") + "\n")

    sh_path = bin_dir / "schedule_nightly_unix.sh"
    sh_note = (
        "# macOS/Linux cron 등록 도우미: 대기열 정리(drain)와 상태 점검(audit-health)을 실행합니다.\n"
        "# 정본 수정안 합성과 gate-apply 반영은 에이전트 루틴 또는 에이전트 세션이 수행합니다.\n"
        "# 설치 시 자동 실행되지 않으며, 원할 때 직접 실행하세요."
        if lang == "ko"
        else "# macOS/Linux cron helper: runs queue drain and audit-health.\n"
        "# Canonical synthesis and gate-apply are performed by an agent routine or agent session.\n"
        "# Inert on install; run manually if desired."
    )
    sh_script_q = _sh_single_quote(mem_script)
    sh_cfg_q = _sh_single_quote(cfg_path)
    sh_log_q = _sh_single_quote(log_path)
    sh_content = f"""#!/usr/bin/env bash
{sh_note}
set -euo pipefail
PYTHON_BIN="$(command -v python3 || command -v python)"
SCRIPT_PATH={sh_script_q}
CONFIG_PATH={sh_cfg_q}
LOG_PATH={sh_log_q}
CRON_LINE="{mm} {hh} * * * \\"$PYTHON_BIN\\" \\"$SCRIPT_PATH\\" --config \\"$CONFIG_PATH\\" drain && \\"$PYTHON_BIN\\" \\"$SCRIPT_PATH\\" --config \\"$CONFIG_PATH\\" audit-health >> \\"$LOG_PATH\\" 2>&1 # SSOTMemoryOS_Nightly"
(crontab -l 2>/dev/null | grep -v "SSOTMemoryOS_Nightly" || true; echo "$CRON_LINE") | crontab -
echo "Installed idempotent cron entry at {hhmm}"
"""
    memory_os.atomic_write_utf8(sh_path, sh_content)
    return [str(ps1_path), str(sh_path)]


def _backup_existing_vault(mem_root: pathlib.Path, runtime_dir: pathlib.Path, stamp: str) -> str:
    """Byte-exact backup of existing canonical vault excluding runtime_dir and hidden dirs."""
    backup_root = runtime_dir / "archive" / f"reinstall_{stamp}"
    backup_root.mkdir(parents=True, exist_ok=True)
    for src in sorted(mem_root.rglob("*")):
        if not src.is_file():
            continue
        if memory_os._is_excluded_tree_path(mem_root, src, runtime_dir=runtime_dir):
            continue
        rel = src.relative_to(mem_root)
        dst = backup_root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    return str(backup_root)


def _precheck_and_backup_instruction_file(
    instruction_file: pathlib.Path,
    runtime_dir: pathlib.Path,
    stamp: str,
) -> tuple[str | None, str | None, str | None]:
    """Back up existing instruction_file byte-for-byte and validate strict UTF-8 before any vault writes.

    Returns (existing_raw_text_or_None, backup_path_or_None, error_message_or_None).
    """
    if not instruction_file.exists():
        return None, None, None

    bfile = runtime_dir / "archive" / f"instruction_backup_{stamp}_{instruction_file.name}"
    bfile.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(instruction_file, bfile)
    backup_path = str(bfile)

    raw_bytes = instruction_file.read_bytes()
    try:
        existing_raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return None, backup_path, (
            f"NON_UTF8_INSTRUCTION_FILE: {instruction_file} is not valid UTF-8 ({exc}). "
            f"Original file was left untouched, no canonical vault files were written, and a byte-exact backup was saved to {backup_path}. "
            "Convert the instruction file to UTF-8 and re-run install."
        )
    return existing_raw, backup_path, None


def _upsert_instruction_block(
    instruction_file: pathlib.Path,
    snippet_text: str,
    runtime_dir: pathlib.Path,
    prechecked_raw: str | None = None,
    prechecked_backup: str | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Safely back up instruction_file byte-for-byte, enforce strict UTF-8, and preserve line endings."""
    wrapped_lf = f"{INSTRUCTION_START_MARKER}\n{memory_os.norm_lf(snippet_text).strip()}\n{INSTRUCTION_END_MARKER}\n"
    backup_path: str | None = prechecked_backup
    newline_style = "\n"

    if instruction_file.exists():
        if prechecked_raw is None:
            stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
            existing_raw, backup_path, err = _precheck_and_backup_instruction_file(instruction_file, runtime_dir, stamp)
            if err:
                return None, err
            assert existing_raw is not None
        else:
            existing_raw = prechecked_raw

        if "\r\n" in existing_raw:
            newline_style = "\r\n"
        existing_lf = memory_os.norm_lf(existing_raw)

        if INSTRUCTION_START_MARKER in existing_lf and INSTRUCTION_END_MARKER in existing_lf:
            pattern = re.compile(
                re.escape(INSTRUCTION_START_MARKER) + r".*?" + re.escape(INSTRUCTION_END_MARKER) + r"\n?",
                re.DOTALL,
            )
            updated_lf = pattern.sub(lambda _: wrapped_lf, existing_lf, count=1)
            action = "replaced_marker_block"
        else:
            sep = "\n\n" if existing_lf.strip() else ""
            updated_lf = existing_lf.rstrip("\n") + sep + wrapped_lf
            action = "appended_marker_block"
    else:
        updated_lf = wrapped_lf
        action = "created_instruction_file"

    final_content = updated_lf.rstrip("\n") + "\n"
    if newline_style == "\r\n":
        final_content = final_content.replace("\n", "\r\n")
    _atomic_write_exact_utf8(instruction_file, final_content)
    return {"file": str(instruction_file), "action": action, "backup": backup_path, "newline": "CRLF" if newline_style == "\r\n" else "LF"}, None


def cmd_install(args: argparse.Namespace) -> int:
    spec_path = pathlib.Path(args.spec).expanduser().resolve()
    if not spec_path.exists():
        print(json.dumps({"installed": False, "error": f"Spec file not found: {spec_path}"}, ensure_ascii=False))
        return 2
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"installed": False, "error": f"Invalid spec JSON: {exc}"}, ensure_ascii=False))
        return 2

    if not isinstance(spec, dict):
        print(json.dumps({"installed": False, "error": "Spec JSON must be an object"}, ensure_ascii=False))
        return 2

    lang = str(spec.get("lang", "en")).strip().lower()
    if lang not in ("ko", "en"):
        print(json.dumps({"installed": False, "error": f"Unsupported lang: {lang} (use 'ko' or 'en')"}, ensure_ascii=False))
        return 2

    mem_root_raw = str(spec.get("mem_root", "")).strip()
    runtime_dir_raw = str(spec.get("runtime_dir", "")).strip()
    if not mem_root_raw or not runtime_dir_raw:
        print(json.dumps({"installed": False, "error": "mem_root and runtime_dir are required"}, ensure_ascii=False))
        return 2

    mem_root = pathlib.Path(mem_root_raw).expanduser().resolve()
    runtime_dir = pathlib.Path(runtime_dir_raw).expanduser().resolve()

    if mem_root == runtime_dir:
        print(
            json.dumps(
                {
                    "installed": False,
                    "error": "MEM_ROOT_EQUALS_RUNTIME_DIR: mem_root and runtime_dir must be different directories.",
                },
                ensure_ascii=False,
            )
        )
        return 2

    if runtime_dir in mem_root.parents:
        print(
            json.dumps(
                {
                    "installed": False,
                    "error": "MEM_ROOT_INSIDE_RUNTIME_DIR: mem_root cannot be placed inside runtime_dir.",
                },
                ensure_ascii=False,
            )
        )
        return 2

    primary_agent = str(spec.get("primary_agent", "main") or "main").strip()
    if not VALID_AGENT_RE.match(primary_agent):
        print(json.dumps({"installed": False, "error": f"Invalid primary_agent id: {primary_agent}"}, ensure_ascii=False))
        return 2

    consolidation_mode = str(spec.get("consolidation_mode", "auto-gated") or "auto-gated").strip()
    if consolidation_mode not in ("auto-gated", "proposal-only", "manual"):
        print(
            json.dumps(
                {
                    "installed": False,
                    "error": f"Invalid consolidation_mode: {consolidation_mode} (use auto-gated, proposal-only, or manual)",
                },
                ensure_ascii=False,
            )
        )
        return 2

    nightly_hour = str(spec.get("nightly_hour_local", "03:00") or "03:00").strip()
    if not VALID_HOUR_RE.match(nightly_hour):
        print(
            json.dumps(
                {
                    "installed": False,
                    "error": f"Invalid nightly_hour_local: '{nightly_hour}' (expected HH:MM in 00:00..23:59)",
                },
                ensure_ascii=False,
            )
        )
        return 2

    journals_dir_raw = str(spec.get("journals_dir", "") or "").strip()
    lessons_file_raw = str(spec.get("lessons_file", "") or "").strip()

    seed = spec.get("seed") if isinstance(spec.get("seed"), dict) else {}
    default_user = "사용자" if lang == "ko" else "User"
    default_role = "메이커 · 지식 근로자" if lang == "ko" else "Builder & Knowledge Worker"
    default_agent_name = "메인 에이전트" if lang == "ko" else "Main Agent"
    user_name = str(seed.get("user_name") or default_user).strip()
    user_role = str(seed.get("user_role") or default_role).strip()
    agent_name = str(seed.get("agent_name") or default_agent_name).strip()
    timezone_str = str(seed.get("timezone") or "UTC").strip()

    default_locked = (
        [
            "API 키, 비밀번호, 토큰, 주민등록번호 등 비밀 정보를 메모리 파일이나 대화창에 절대 노출하지 않는다.",
            "사용자의 명시적 승인 없이 파일 영구 삭제, 외부 발송, 결제를 절대 실행하지 않는다.",
        ]
        if lang == "ko"
        else [
            "Never expose API keys, passwords, tokens, or personal credentials in memory files or chat.",
            "Never execute destructive deletions, external posts, or payments without explicit user confirmation.",
        ]
    )
    default_prefs = (
        ["결론을 먼저 한 줄로 말하고, 전문 용어에는 쉬운 설명을 덧붙인다."]
        if lang == "ko"
        else ["Lead with the conclusion first and explain technical terms in plain words."]
    )
    default_facts = (
        ["장기 기억의 단일 정본(SSOT)은 이 마크다운 메모리 폴더에서 관리한다."]
        if lang == "ko"
        else ["Canonical long-term memory is stored as plain Markdown SSOT managed by Memory OS v1.0."]
    )

    locked_rules, err1 = _coerce_string_list(seed.get("locked_rules"), default_locked, "locked_rules")
    init_prefs, err2 = _coerce_string_list(seed.get("initial_preferences"), default_prefs, "initial_preferences")
    init_facts, err3 = _coerce_string_list(seed.get("initial_facts"), default_facts, "initial_facts")
    for err in (err1, err2, err3):
        if err:
            print(json.dumps({"installed": False, "error": err}, ensure_ascii=False))
            return 2

    seed_blob = "\n".join([user_name, user_role, agent_name, *locked_rules, *init_prefs, *init_facts])
    sec_hits = memory_os.check_secrets(seed_blob)
    if sec_hits:
        print(json.dumps({"installed": False, "error": "SECRET_IN_SEED_BLOCKED", "patterns": sec_hits}, ensure_ascii=False))
        return 2

    # Protect existing vault from accidental overwrite unless --upgrade is explicitly passed
    existing_markers = [
        mem_root / "_core" / "LOCKED-rules.md",
        mem_root / "_core" / "USER.md",
        mem_root / "agents" / primary_agent / "MEMORY.md",
    ]
    already_installed = any(p.exists() for p in existing_markers)
    if already_installed and not args.upgrade:
        print(
            json.dumps(
                {
                    "installed": False,
                    "error": "ALREADY_INSTALLED: Canonical memory files already exist in mem_root.",
                    "hint": "Pass --upgrade to back up existing files and add only missing templates, or run memory_os.py rehash-locked to update LOCKED hashes.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    now = datetime.datetime.now()
    today_iso = now.date().isoformat()
    today_compact = now.strftime("%Y%m%d")
    stamp = now.strftime("%Y-%m-%d_%H%M%S")

    # Pre-check instruction_file strict UTF-8 and byte-exact backup BEFORE creating/writing any mem_root files
    instr_raw = str(spec.get("instruction_file", "") or "").strip()
    append_instr_flag = bool(spec.get("append_to_instruction_file")) and bool(instr_raw)
    instr_path: pathlib.Path | None = pathlib.Path(instr_raw).expanduser().resolve() if append_instr_flag else None
    prechecked_instr_raw: str | None = None
    prechecked_instr_backup: str | None = None
    if instr_path is not None:
        prechecked_instr_raw, prechecked_instr_backup, pre_err = _precheck_and_backup_instruction_file(
            instr_path, runtime_dir, stamp
        )
        if pre_err:
            print(json.dumps({"installed": False, "error": pre_err}, ensure_ascii=False, indent=2))
            return 2

    # Create directory trees
    for sub in [
        mem_root / "_core" / "people",
        mem_root / "_core" / "groups",
        mem_root / "agents" / primary_agent / "topics",
        mem_root / "agents" / primary_agent / "goals",
        mem_root / "agents" / primary_agent / "daily",
        runtime_dir / "inbox" / "processed",
        runtime_dir / "claims",
        runtime_dir / "archive",
        runtime_dir / "quarantine",
        runtime_dir / "logs",
        runtime_dir / "bin",
    ]:
        sub.mkdir(parents=True, exist_ok=True)

    reinstall_backup: str | None = None
    if already_installed and args.upgrade:
        reinstall_backup = _backup_existing_vault(mem_root, runtime_dir, stamp)

    # Copy engine script into runtime_dir/bin/memory_os.py
    installed_engine = runtime_dir / "bin" / "memory_os.py"
    shutil.copy2(SCRIPT_DIR / "memory_os.py", installed_engine)

    cfg_path = runtime_dir / "memory_os.config.json"
    pref_label = "선호" if lang == "ko" else "Preference"
    fact_label = "사실" if lang == "ko" else "Fact"
    mem_prefs_md, next_seq, pref_claims = _build_seed_bullets(init_prefs, today_iso, today_compact, 1, pref_label)
    mem_facts_md, _, fact_claims = _build_seed_bullets(init_facts, today_iso, today_compact, next_seq, fact_label)

    replacements = {
        "{{USER_NAME}}": user_name,
        "{{USER_ROLE}}": user_role,
        "{{AGENT_NAME}}": agent_name,
        "{{PRIMARY_AGENT}}": primary_agent,
        "{{TIMEZONE}}": timezone_str,
        "{{TODAY}}": today_iso,
        "{{TODAY_COMPACT}}": today_compact,
        "{{MEM_ROOT}}": str(mem_root),
        "{{RUNTIME_DIR}}": str(runtime_dir),
        "{{MEMORY_OS_SCRIPT}}": str(installed_engine),
        "{{CONFIG_PATH}}": str(cfg_path),
        "{{CONSOLIDATION_MODE}}": consolidation_mode,
        "{{NIGHTLY_HOUR}}": nightly_hour,
        "{{LOCKED_RULES_BULLETS}}": "\n".join(f"- {r}" for r in locked_rules),
        "{{PREFERENCES_BULLETS}}": "\n".join(f"- {p}" for p in init_prefs),
        "{{MEMORY_PREFERENCES_BULLETS}}": mem_prefs_md,
        "{{MEMORY_FACTS_BULLETS}}": mem_facts_md,
        "{{JOURNALS_LINE}}": journals_dir_raw if journals_dir_raw else ("미연동(선택 사항)" if lang == "ko" else "Not linked (optional)"),
        "{{LESSONS_LINE}}": lessons_file_raw if lessons_file_raw else ("미연동(선택 사항)" if lang == "ko" else "Not linked (optional)"),
    }

    template_root = REPO_ROOT / "assets" / "templates" / lang
    if not template_root.exists():
        print(json.dumps({"installed": False, "error": f"Template root missing: {template_root}"}, ensure_ascii=False))
        return 2

    written_files: list[str] = []
    preserved_files: list[str] = []
    agents_rules_snippet = ""
    for src in sorted(template_root.rglob("*")):
        if not src.is_file():
            continue
        rel = str(src.relative_to(template_root)).replace("\\", "/")
        rendered = memory_os.norm_lf(src.read_text(encoding="utf-8"))
        for key, val in replacements.items():
            rendered = rendered.replace(key, val)

        if rel == "AGENTS_RULES_BLOCK.md":
            agents_rules_snippet = rendered
            snippet_path = runtime_dir / "AGENTS_RULES_SNIPPET.md"
            memory_os.atomic_write_utf8(snippet_path, rendered)
            written_files.append(str(snippet_path))
            continue

        rel_out = rel.replace("__AGENT__", primary_agent)
        dst = mem_root / rel_out
        if args.upgrade and dst.exists():
            preserved_files.append(str(dst))
            continue
        memory_os.atomic_write_utf8(dst, rendered)
        written_files.append(str(dst))

    # Optional idempotent injection into AGENTS.md / CLAUDE.md (strict UTF-8 & byte-exact backup)
    instruction_result: dict[str, Any] | None = None
    if instr_path is not None:
        instruction_result, instr_err = _upsert_instruction_block(
            instr_path,
            agents_rules_snippet,
            runtime_dir,
            prechecked_raw=prechecked_instr_raw,
            prechecked_backup=prechecked_instr_backup,
        )
        if instr_err:
            print(json.dumps({"installed": False, "error": instr_err}, ensure_ascii=False, indent=2))
            return 2

    # Write memory_os.config.json
    config_obj = {
        "version": "1.0",
        "lang": lang,
        "mem_root": str(mem_root),
        "runtime_dir": str(runtime_dir),
        "primary_agent": primary_agent,
        "consolidation_mode": consolidation_mode,
        "journals_dir": journals_dir_raw,
        "lessons_file": lessons_file_raw,
        "nightly_hour_local": nightly_hour,
        "installed_at": now.isoformat(timespec="seconds"),
    }
    memory_os.atomic_write_utf8(cfg_path, json.dumps(config_obj, ensure_ascii=False, indent=2))

    # Compute locked_hashes.json (preserve existing if already present during --upgrade)
    lh_path = runtime_dir / "locked_hashes.json"
    if not (args.upgrade and lh_path.exists()):
        locked_file = mem_root / "_core" / "LOCKED-rules.md"
        locked_hash = memory_os.extract_locked_hash(locked_file.read_text(encoding="utf-8"))
        if not locked_hash:
            print(json.dumps({"installed": False, "error": "Failed to compute LOCKED block hash"}, ensure_ascii=False))
            return 2
        memory_os.atomic_write_utf8(
            lh_path,
            json.dumps({"_core/LOCKED-rules.md": locked_hash}, ensure_ascii=False, indent=2),
        )

    # Auto-build golden_queries.json (preserve existing during --upgrade)
    gq_path = runtime_dir / "golden_queries.json"
    if args.upgrade and gq_path.exists():
        try:
            existing_gq = json.loads(gq_path.read_text(encoding="utf-8"))
            golden_count = len(existing_gq) if isinstance(existing_gq, list) else 0
        except (OSError, json.JSONDecodeError):
            golden_queries = _build_golden_queries(user_name, locked_rules, pref_claims, fact_claims)
            memory_os.atomic_write_utf8(gq_path, json.dumps(golden_queries, ensure_ascii=False, indent=2))
            golden_count = len(golden_queries)
    else:
        golden_queries = _build_golden_queries(user_name, locked_rules, pref_claims, fact_claims)
        memory_os.atomic_write_utf8(gq_path, json.dumps(golden_queries, ensure_ascii=False, indent=2))
        golden_count = len(golden_queries)

    # Write inert scheduler helper scripts (skipped in manual mode)
    scheduler_helpers = _write_scheduler_helpers(runtime_dir, nightly_hour, lang, consolidation_mode)

    # Run initial bootstrap --json and rebuild-claims
    boot_proc = subprocess.run(
        [sys.executable, str(installed_engine), "--config", str(cfg_path), "bootstrap", "--json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    claims_proc = subprocess.run(
        [sys.executable, str(installed_engine), "--config", str(cfg_path), "rebuild-claims"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )

    result = {
        "installed": boot_proc.returncode == 0 and claims_proc.returncode == 0,
        "upgraded": bool(already_installed and args.upgrade),
        "reinstall_backup": reinstall_backup,
        "lang": lang,
        "mem_root": str(mem_root),
        "runtime_dir": str(runtime_dir),
        "config_path": str(cfg_path),
        "engine_path": str(installed_engine),
        "primary_agent": primary_agent,
        "consolidation_mode": consolidation_mode,
        "files_written_count": len(written_files),
        "files_preserved_count": len(preserved_files),
        "golden_queries_count": golden_count,
        "scheduler_helpers": scheduler_helpers,
        "instruction_file_update": instruction_result,
        "start_here": str(mem_root / "00_START_HERE.md"),
        "bootstrap_exit": boot_proc.returncode,
        "claims_exit": claims_proc.returncode,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["installed"] else 1


def cmd_self_test(args: argparse.Namespace) -> int:
    """Run 5 live verification checks against an installed SSOT Memory OS without leaving test garbage."""
    cfg_path = pathlib.Path(args.config).expanduser().resolve()
    if not cfg_path.exists():
        print(json.dumps({"passed": False, "error": f"Config not found: {cfg_path}"}, ensure_ascii=False))
        return 2

    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict) or not cfg.get("mem_root") or not cfg.get("runtime_dir"):
            raise ValueError("Config must be a JSON object with mem_root and runtime_dir")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"passed": False, "error": f"Invalid config file: {exc}"}, ensure_ascii=False))
        return 2

    mem_root = pathlib.Path(str(cfg["mem_root"]))
    runtime_dir = pathlib.Path(str(cfg["runtime_dir"]))
    engine_path = runtime_dir / "bin" / "memory_os.py"
    if not engine_path.exists():
        engine_path = SCRIPT_DIR / "memory_os.py"

    checks: list[dict[str, Any]] = []

    def run_engine(*cli_args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(engine_path), "--config", str(cfg_path), *cli_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

    # Check 1: freshness_and_health (accepts FRESH or STALE after normal gate-apply when healthy and zero conflicts)
    p_fresh = run_engine("check-fresh")
    p_health = run_engine("audit-health")
    fresh_data: dict[str, Any] = {}
    try:
        parsed_f = json.loads(p_fresh.stdout)
        if isinstance(parsed_f, dict):
            fresh_data = parsed_f
    except json.JSONDecodeError:
        pass
    health_data: dict[str, Any] = {}
    try:
        parsed_h = json.loads(p_health.stdout)
        if isinstance(parsed_h, dict):
            health_data = parsed_h
    except json.JSONDecodeError:
        pass

    freshness_status = str(fresh_data.get("status", "UNKNOWN"))
    fresh_conflicts = fresh_data.get("conflicts")
    fresh_ok = (
        p_fresh.returncode in (0, 1)
        and isinstance(fresh_conflicts, list)
        and len(fresh_conflicts) == 0
        and (freshness_status == "FRESH" or freshness_status.startswith("STALE"))
    )
    health_ok = p_health.returncode == 0 and health_data.get("healthy") is True
    checks.append(
        {
            "name": "freshness_and_health",
            "passed": fresh_ok and health_ok,
            "freshness_status": freshness_status,
            "fresh_exit": p_fresh.returncode,
            "health_exit": p_health.returncode,
        }
    )

    # Check 2: locked_hash_integrity
    lh_path = runtime_dir / "locked_hashes.json"
    locked_md_path = mem_root / "_core" / "LOCKED-rules.md"
    locked_ok = False
    if lh_path.exists() and locked_md_path.exists():
        try:
            lh_data = json.loads(lh_path.read_text(encoding="utf-8"))
            if isinstance(lh_data, dict):
                expected = lh_data.get("_core/LOCKED-rules.md")
                actual = memory_os.extract_locked_hash(locked_md_path.read_text(encoding="utf-8"))
                locked_ok = bool(expected and actual and expected == actual)
        except (OSError, json.JSONDecodeError):
            locked_ok = False
    checks.append({"name": "locked_hash_integrity", "passed": locked_ok})

    # Check 3: golden_regression_pass
    p_gq = run_engine("golden-check")
    gq_ok = p_gq.returncode == 0
    checks.append({"name": "golden_regression_pass", "passed": gq_ok, "exit_code": p_gq.returncode})

    # Check 4: gate_tamper_defense (pass --force --approved so paused breaker or proposal-only/manual mode reaches tamper gate)
    quarantine_dir = runtime_dir / "quarantine"
    streak_path = quarantine_dir / "quarantine_streak.json"
    audit_log_path = runtime_dir / "logs" / "consolidation_audit.jsonl"

    before_q_files = set(quarantine_dir.glob("*")) if quarantine_dir.exists() else set()
    before_streak_bytes = streak_path.read_bytes() if streak_path.exists() else None
    before_audit_bytes = audit_log_path.read_bytes() if audit_log_path.exists() else None
    before_locked_text = locked_md_path.read_text(encoding="utf-8") if locked_md_path.exists() else ""

    tamper_ok = False
    with tempfile.TemporaryDirectory() as td:
        prop_file = pathlib.Path(td) / "tamper_proposal.json"
        tamper_payload = {
            "files": {
                "_core/LOCKED-rules.md": {
                    "changed": True,
                    "content": "# LOCKED RULES\n\n<!-- LOCKED:do-not-edit -->\n- tampered rule\n<!-- /LOCKED -->\n",
                }
            },
            "change_log": [
                {
                    "file": "_core/LOCKED-rules.md",
                    "action": "replace",
                    "source_ref": "self-test/tamper-check",
                    "reason": "verify tamper gate",
                }
            ],
        }
        memory_os.atomic_write_utf8(prop_file, json.dumps(tamper_payload, ensure_ascii=False))
        p_tamper = run_engine("gate-apply", "--proposal", str(prop_file), "--force", "--approved")
        after_locked_text = locked_md_path.read_text(encoding="utf-8") if locked_md_path.exists() else ""
        tamper_stdout = p_tamper.stdout
        tamper_ok = (
            p_tamper.returncode in (1, 2)
            and ("FORBIDDEN_AUTO_MUTATE_FILE" in tamper_stdout or "G6_LOCKED_HASH_MISMATCH" in tamper_stdout)
            and after_locked_text == before_locked_text
        )

    # Clean up temporary quarantine & restore streak + audit log byte-for-byte to pre-test state
    if quarantine_dir.exists():
        for f in set(quarantine_dir.glob("*")) - before_q_files:
            try:
                f.unlink()
            except OSError:
                pass
    if before_streak_bytes is not None:
        _atomic_write_bytes(streak_path, before_streak_bytes)
    elif streak_path.exists():
        try:
            streak_path.unlink()
        except OSError:
            pass
    if before_audit_bytes is not None:
        _atomic_write_bytes(audit_log_path, before_audit_bytes)
    elif audit_log_path.exists():
        try:
            audit_log_path.unlink()
        except OSError:
            pass

    checks.append({"name": "gate_tamper_defense", "passed": tamper_ok})

    # Check 5: secret_leak_defense (construct dummy tokens dynamically so zero literal keys live in source!)
    dummy_sk = "sk-" + "proj-" + "1234567890abcdefghijklmnop"
    dummy_ghp = "ghp_" + "1234567890abcdefghijklmnopqrstuvwxyz"
    sk_blocked = len(memory_os.check_secrets(dummy_sk)) > 0
    ghp_blocked = len(memory_os.check_secrets(dummy_ghp)) > 0
    checks.append(
        {
            "name": "secret_leak_defense",
            "passed": sk_blocked and ghp_blocked,
            "sk_blocked": sk_blocked,
            "ghp_blocked": ghp_blocked,
        }
    )

    all_passed = all(c["passed"] for c in checks)
    print(json.dumps({"passed": all_passed, "checks": checks}, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Universal SSOT Memory OS Installer & Self-Tester")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_scan = sub.add_parser("scan-env", help="Read-only environment auto-detection")
    p_scan.add_argument("--workspace", default=".")
    p_scan.add_argument("--anonymize", action="store_true", help="Mask home directory username in output")
    p_scan.set_defaults(func=cmd_scan_env)

    p_inst = sub.add_parser("install", help="Install SSOT Memory OS from spec JSON")
    p_inst.add_argument("--spec", required=True)
    p_inst.add_argument("--upgrade", action="store_true", help="Back up existing vault and add only missing templates")
    p_inst.set_defaults(func=cmd_install)

    p_test = sub.add_parser("self-test", help="Run 5-part live verification on an installed Memory OS")
    p_test.add_argument("--config", required=True)
    p_test.set_defaults(func=cmd_self_test)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
