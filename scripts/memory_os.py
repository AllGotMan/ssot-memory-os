#!/usr/bin/env python3
"""Universal SSOT Memory OS v1.0 - Deterministic Python Memory & Safety-Gate Engine.

Architecture:
- Canonical human-readable Markdown SSOT: <mem_root>
- Mechanical runtime ledgers (Sync-Safe Split outside cloud sync): <runtime_dir>
- Core principle: "LLM proposes, deterministic Python decides."

Commands:
  bootstrap              Assemble core context + live goals snapshot + severity lessons + conflict check
  check-fresh            Fast fingerprint + 6h / date rollover staleness check
  flush                  Single claim-ID issuer; atomic daily append + inbox queue enqueue
  drain                  Drain inbox/*.jsonl (dedupe by claim_id) -> processed/ + rebuild claims
  rebuild-claims         Rebuild claims/registry.jsonl from canonical HTML comment metadata
  search                 Layer/recency/status-weighted local search (excludes superseded by default)
  daily-journal-extract  Read-only 7-rule emotional venting filter over personal daily journals
  golden-check           Run regression test queries against canonical files
  gate-apply             Enforce 14 deterministic safety gates, backup, atomic write, post-verify, rollback
  rollback               Restore canonical files from timestamped archive backup
  rehash-locked          Recompute locked_hashes.json (and optionally rebuild golden_queries.json) after human edit
  audit-health           Check budgets, demotion candidates, YAML health, conflicts, lock hashes
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
from typing import Any

# Regex patterns
CLAIM_COMMENT_RE = re.compile(r"<!--\s*claim:\s*(\{.*?\})\s*-->")
LOCKED_BLOCK_RE = re.compile(r"<!--\s*LOCKED:do-not-edit\s*-->.*?<!--\s*/LOCKED\s*-->", re.DOTALL)
VALID_AGENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")
NUM_TOKEN_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}|"
    r"\d[\d,]*(?:\.\d+)?(?:\s*(?:원|만원|억|USD|EUR|KRW|%|KB|MB|GB|TB|일|개월|년|주|시간|분|초|days?|weeks?|months?|years?|hours?|mins?|sec|WPM|LUFS|dBFS|px|개|건|명|줄))?",
    re.IGNORECASE,
)

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9\-_]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{30,}"),
    re.compile(r"ghp_[A-Za-z0-9]{30,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{15,}"),
    re.compile(r"(?i)(?:password|passwd|api[_-]?key|secret[_-]?token|bearer)\s*[:=]\s*['\"]?[A-Za-z0-9_\-\.]{12,}"),
    re.compile(r"\b\d{6}-[1-4]\d{6}\b"),
    re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
]

# Bilingual explicit markers and emotional venting stopwords for read-only journal extraction
JOURNAL_EXPLICIT_MARKERS = (
    "결정:",
    "선호:",
    "약속:",
    "기억:",
    "규칙:",
    "결정 :",
    "선호 :",
    "약속 :",
    "기억 :",
    "규칙 :",
    "decision:",
    "preference:",
    "commitment:",
    "remember:",
    "rule:",
    "decision :",
    "preference :",
    "commitment :",
    "remember :",
    "rule :",
)

KO_EMOTION_STOPWORDS = (
    "한심",
    "짜증",
    "화났",
    "열받",
    "우울",
    "불안",
    "속상",
    "툴툴",
    "섭섭",
    "힘들",
    "지쳐",
    "피곤",
    "슬프",
    "억울",
    "분노",
    "미치겠",
)

EN_EMOTION_TERMS = (
    "venting",
    "frustrated",
    "furious",
    "angry",
    "annoyed",
    "exhausted",
    "depressed",
    "anxious",
    "overwhelmed",
    "hate myself",
    "stressed out",
    "burned out",
    "burnt out",
    "rant",
    "ranting",
)

EN_EMOTION_PATTERNS = [
    re.compile(r"\b" + re.escape(term) + r"\b", re.IGNORECASE) for term in EN_EMOTION_TERMS
]

PRECEDENCE_LADDER = """[Authority Precedence Ladder (0 wins over 6)]
0. System / Developer safety & permission instructions
1. User's latest explicit instruction in this turn
2. Canonical files (MEMORY.md, people/*.md, topics/*.md, LOCKED-rules.md) [authority="canonical"]
3. Operating rules (AGENTS.md / CLAUDE.md concrete rules > SOUL-common.md general traits)
4. Index one-line summaries (people/INDEX, groups/INDEX) [authority="index"]
5. Derived alignment synthesis (alignment-core.md, alignment.md) [authority="derived-advisory"]
6. Model inference / general knowledge"""

FORBIDDEN_AUTO_MUTATE = {
    "_core/LOCKED-rules.md",
    "_core/SOUL-common.md",
    "_core/IDENTITY-common.md",
    "AGENTS.md",
    "CLAUDE.md",
}


def _norm_rel_key(rel: str) -> str:
    """Case- and slash-normalized key safe across case-insensitive and POSIX filesystems."""
    return os.path.normcase(rel.replace("\\", "/")).replace("\\", "/").lower()


FORBIDDEN_AUTO_MUTATE_KEYS = {_norm_rel_key(p) for p in FORBIDDEN_AUTO_MUTATE}


def get_core_boot_files(primary_agent: str) -> list[tuple[str, str]]:
    return [
        ("_core/LOCKED-rules.md", "canonical"),
        ("_core/IDENTITY-common.md", "canonical"),
        ("_core/SOUL-common.md", "canonical"),
        ("_core/USER.md", "canonical"),
        ("_core/PREFERENCES.md", "canonical"),
        (f"agents/{primary_agent}/MEMORY.md", "canonical"),
        ("_core/people/INDEX.md", "index"),
        ("_core/groups/INDEX.md", "index"),
        ("_core/alignment-core.md", "derived-advisory"),
        (f"agents/{primary_agent}/alignment.md", "derived-advisory"),
    ]


def get_required_section_options(primary_agent: str) -> dict[str, list[list[str]]]:
    """Return allowed heading sets per canonical file (supports both Korean and English templates)."""
    raw_map = {
        f"agents/{primary_agent}/MEMORY.md": [["## Preferences", "## Facts", "## Detail Files"]],
        "_core/PREFERENCES.md": [["# PREFERENCES"]],
        "_core/USER.md": [["# USER"]],
        "_core/LOCKED-rules.md": [["# LOCKED RULES"]],
        "_core/people/INDEX.md": [["# People Index"]],
        "_core/groups/INDEX.md": [["# Groups Index"]],
        "_core/alignment-core.md": [
            ["## 사용자 이해와 행동 방식", "## 경계"],
            ["## User Understanding & Operating Style", "## Boundaries"],
        ],
        f"agents/{primary_agent}/alignment.md": [["# "]],
    }
    return {_norm_rel_key(k): v for k, v in raw_map.items()}


def norm_lf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def sha256_lf(text: str) -> str:
    return hashlib.sha256(norm_lf(text).encode("utf-8")).hexdigest()


def atomic_write_utf8(path: pathlib.Path, content: str) -> None:
    """Write UTF-8 LF without BOM via same-directory temp file and os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = norm_lf(content).rstrip("\n") + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".memtmp_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(normalized)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            try:
                os.remove(tmp_name)
            except OSError:
                pass
        raise


def safe_parse_iso_date(raw: str) -> datetime.date | None:
    if not raw or not isinstance(raw, str):
        return None
    val = raw.strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", val):
        return None
    try:
        return datetime.date.fromisoformat(val)
    except (ValueError, TypeError):
        return None


def safe_parse_iso_datetime(raw: str) -> datetime.datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return datetime.datetime.fromisoformat(raw.strip())
    except (ValueError, TypeError):
        return None


def safe_parse_int(raw: Any, default: int) -> tuple[int, bool]:
    if raw is None or raw == "":
        return default, True
    try:
        return int(str(raw).strip()), True
    except (ValueError, TypeError):
        return default, False


def parse_simple_frontmatter(text: str) -> tuple[dict[str, str], str, str | None]:
    """Minimal zero-dependency YAML frontmatter parser with line-level fault tolerance."""
    s = norm_lf(text)
    if not s.startswith("---\n"):
        return {}, s, None
    end = s.find("\n---\n", 4)
    if end < 0:
        return {}, s, "unclosed_frontmatter"
    raw_yaml = s[4:end]
    body = s[end + 5 :]
    meta: dict[str, str] = {}
    for line in raw_yaml.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("- "):
            continue
        if ":" not in stripped:
            return meta, body, f"malformed_yaml_line: {stripped[:60]}"
        k, v = stripped.split(":", 1)
        v = v.split("#", 1)[0].strip().strip('"').strip("'")
        meta[k.strip()] = v
    return meta, body, None


def canonicalize_rel_path(
    mem_root: pathlib.Path,
    rel_raw: str,
    runtime_dir: pathlib.Path | None = None,
) -> tuple[str | None, str | None]:
    """Strictly validate and canonicalize a relative path inside mem_root.

    Rejects:
    - Empty strings, leading/trailing slashes, empty segments ('//')
    - '.' or '..' segments
    - Drive prefixes (':') or NUL characters
    - Leading/trailing whitespace (including Unicode spaces such as U+3000) or trailing dots on any segment
    - Paths escaping mem_root or targeting runtime_dir / hidden dot-directories
    """
    if not isinstance(rel_raw, str) or not rel_raw:
        return None, "empty_path"
    if "\x00" in rel_raw:
        return None, "nul_in_path"

    unified = rel_raw.replace("\\", "/")
    if unified.startswith("/") or unified.endswith("/"):
        return None, "leading_or_trailing_slash"
    if ":" in unified:
        return None, "drive_or_colon_not_allowed"

    raw_segments = unified.split("/")
    for seg in raw_segments:
        if not seg:
            return None, "empty_segment"
        if seg in (".", ".."):
            return None, "dot_segment_not_allowed"
        if seg != seg.strip() or seg.endswith("."):
            return None, "whitespace_or_trailing_dot_not_allowed"
        if seg.startswith("."):
            return None, "hidden_dot_segment_not_allowed"

    posix_rel = pathlib.PurePosixPath(*raw_segments)
    try:
        resolved_root = mem_root.resolve()
        resolved_target = (resolved_root / pathlib.Path(*posix_rel.parts)).resolve()
        canonical_rel = resolved_target.relative_to(resolved_root).as_posix()
    except (OSError, ValueError):
        return None, "path_traversal_outside_mem_root"

    if runtime_dir is not None:
        try:
            resolved_rt = runtime_dir.resolve()
            if resolved_target == resolved_rt or resolved_rt in resolved_target.parents:
                return None, "target_inside_runtime_dir"
        except OSError:
            pass

    return canonical_rel, None


def _is_excluded_tree_path(
    mem_root: pathlib.Path,
    path: pathlib.Path,
    runtime_dir: pathlib.Path | None = None,
    allow_dot_filename: bool = False,
) -> bool:
    """Exclude runtime_dir subtrees and hidden dot-directories (.memory_runtime, .git, .obsidian, etc.)."""
    try:
        rel_parts = path.relative_to(mem_root).parts
    except ValueError:
        return True

    check_parts = rel_parts[:-1] if allow_dot_filename else rel_parts
    if any(part.startswith(".") for part in check_parts):
        return True

    if runtime_dir is not None:
        try:
            resolved_rt = runtime_dir.resolve()
            resolved_p = path.resolve()
            if resolved_p == resolved_rt or resolved_rt in resolved_p.parents:
                return True
        except OSError:
            pass
    return False


def compute_core_fingerprint(mem_root: pathlib.Path, primary_agent: str = "main") -> str:
    h = hashlib.sha256()
    for rel, _ in get_core_boot_files(primary_agent):
        p = mem_root / rel
        h.update(rel.encode("utf-8"))
        if p.exists():
            h.update(norm_lf(p.read_text(encoding="utf-8", errors="replace")).encode("utf-8"))
        else:
            h.update(b"<MISSING>")
    return h.hexdigest()[:16]


def scan_conflicts(mem_root: pathlib.Path, runtime_dir: pathlib.Path | None = None) -> list[str]:
    hits: list[str] = []
    if not mem_root.exists():
        return hits
    for p in mem_root.rglob("*"):
        if not p.is_file():
            continue
        if _is_excluded_tree_path(mem_root, p, runtime_dir=runtime_dir, allow_dot_filename=True):
            continue
        low = p.name.lower()
        if "conflict" in low or "충돌" in p.name or p.name.startswith(".memtmp_"):
            hits.append(str(p.relative_to(mem_root)).replace("\\", "/"))
    return sorted(hits)


def scan_goals(
    mem_root: pathlib.Path,
    today_str: str,
    primary_agent: str = "main",
) -> tuple[list[dict[str, Any]], list[str]]:
    goals_dir = mem_root / "agents" / primary_agent / "goals"
    items: list[dict[str, Any]] = []
    broken: list[str] = []
    today_date = safe_parse_iso_date(today_str) or datetime.date.today()
    if not goals_dir.exists():
        return items, broken

    for p in sorted(goals_dir.glob("*.md")):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            meta, body, err = parse_simple_frontmatter(text)
            if err:
                broken.append(f"{p.name}: {err}")
                continue
            title = p.stem
            for line in body.splitlines():
                if line.strip().startswith("# "):
                    title = line.strip()[2:].strip()
                    break
            status = meta.get("status", "active")
            if status in ("done", "expired"):
                continue

            due_raw = meta.get("due", "")
            follow_up_raw = meta.get("follow_up", "")
            last_nudged_raw = meta.get("last_nudged", "")
            attention = meta.get("attention", "normal")

            due_date = safe_parse_iso_date(due_raw) if due_raw else None
            if due_raw and due_date is None:
                broken.append(f"{p.name}: invalid_due_date({due_raw})")
            follow_up_date = safe_parse_iso_date(follow_up_raw) if follow_up_raw else None
            if follow_up_raw and follow_up_date is None:
                broken.append(f"{p.name}: invalid_follow_up_date({follow_up_raw})")
            if last_nudged_raw and safe_parse_iso_date(last_nudged_raw) is None:
                broken.append(f"{p.name}: invalid_last_nudged_date({last_nudged_raw})")

            cooldown_days, cooldown_ok = safe_parse_int(meta.get("nudge_cooldown_days", "3"), 3)
            if not cooldown_ok or cooldown_days < 0:
                broken.append(f"{p.name}: invalid_nudge_cooldown_days({meta.get('nudge_cooldown_days')})")
                cooldown_days = 3

            due_now = bool(follow_up_date is not None and follow_up_date <= today_date)
            sort_date = (
                follow_up_date.isoformat()
                if follow_up_date is not None
                else (due_date.isoformat() if due_date is not None else "9999-12-31")
            )
            items.append(
                {
                    "file": str(p.relative_to(mem_root)).replace("\\", "/"),
                    "title": title,
                    "type": meta.get("type", "goal"),
                    "status": status,
                    "due": due_date.isoformat() if due_date is not None else "",
                    "follow_up": follow_up_date.isoformat() if follow_up_date is not None else "",
                    "due_now": due_now,
                    "attention": attention,
                    "last_nudged": last_nudged_raw if safe_parse_iso_date(last_nudged_raw) else "",
                    "cooldown_days": cooldown_days,
                    "owner": meta.get("owner", primary_agent),
                    "_sort_date": sort_date,
                }
            )
        except (OSError, ValueError, TypeError) as exc:
            broken.append(f"{p.name}: {exc}")

    priority = {"blocked": 0, "needs-decision": 1, "normal": 2}
    items.sort(key=lambda x: (0 if x["due_now"] else 1, priority.get(x["attention"], 2), x["_sort_date"]))
    for it in items:
        it.pop("_sort_date", None)
    return items, broken


def load_priority_lessons(lessons_path: pathlib.Path | None, limit: int = 12) -> list[str]:
    """Load severity-tagged lessons first, then newest active lessons."""
    if lessons_path is None or not str(lessons_path).strip() or not lessons_path.exists():
        return []
    try:
        text = norm_lf(lessons_path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []
    active_block = text.split("## Retired", 1)[0]
    lines = [ln.strip() for ln in active_block.splitlines() if ln.strip().startswith("- ")]
    high_sev = [
        ln
        for ln in lines
        if any(tag in ln.lower() for tag in ("[critical]", "[high]", "severity:high", "severity:critical"))
    ]
    others = [ln for ln in lines if ln not in high_sev]
    selected = (high_sev + others[-max(0, limit - len(high_sev)) :])[:limit]
    return selected


def count_pending_inbox(runtime_dir: pathlib.Path) -> dict[str, int]:
    inbox_dir = runtime_dir / "inbox"
    counts: dict[str, int] = {}
    if not inbox_dir.exists():
        return counts
    for p in sorted(inbox_dir.glob("*.jsonl")):
        try:
            n = sum(1 for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip())
            if n > 0:
                counts[p.name] = n
        except OSError:
            continue
    return counts


def _is_daily_rel(rel: str) -> bool:
    parts = rel.split("/")
    return len(parts) >= 4 and parts[0] == "agents" and parts[2] == "daily"


def extract_claims_from_tree(
    mem_root: pathlib.Path,
    runtime_dir: pathlib.Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    claims: list[dict[str, Any]] = []
    errors: list[str] = []
    seen_ids: dict[str, str] = {}
    if not mem_root.exists():
        return claims, errors
    for p in sorted(mem_root.rglob("*.md")):
        if _is_excluded_tree_path(mem_root, p, runtime_dir=runtime_dir):
            continue
        rel = str(p.relative_to(mem_root)).replace("\\", "/")
        if rel.startswith("references/"):
            continue
        lines = norm_lf(p.read_text(encoding="utf-8", errors="replace")).splitlines()
        for idx, line in enumerate(lines):
            m = CLAIM_COMMENT_RE.search(line)
            if not m:
                continue
            try:
                obj = json.loads(m.group(1))
            except json.JSONDecodeError as exc:
                errors.append(f"{rel}:L{idx+1} invalid claim JSON: {exc}")
                continue
            if not isinstance(obj, dict):
                errors.append(f"{rel}:L{idx+1} claim JSON must be an object")
                continue
            cid = obj.get("id")
            if not cid:
                errors.append(f"{rel}:L{idx+1} missing claim id")
                continue
            stmt = lines[idx - 1].strip() if idx > 0 else ""
            if cid in seen_ids and not (_is_daily_rel(rel) or _is_daily_rel(seen_ids[cid])):
                errors.append(f"duplicate claim id {cid} in {seen_ids[cid]} and {rel}")
            seen_ids[cid] = rel
            claims.append(
                {
                    "id": cid,
                    "statement": stmt[:300],
                    "file": rel,
                    "line": idx,
                    "status": obj.get("status", "active"),
                    "supersedes": obj.get("supersedes"),
                    "superseded_by": obj.get("superseded_by"),
                    "source": obj.get("source", "unknown"),
                    "source_ref": obj.get("source_ref", ""),
                    "confidence": obj.get("confidence", "high"),
                }
            )
    return claims, errors


def rebuild_claims_registry(mem_root: pathlib.Path, runtime_dir: pathlib.Path) -> dict[str, Any]:
    claims, errors = extract_claims_from_tree(mem_root, runtime_dir=runtime_dir)
    by_id: dict[str, dict[str, Any]] = {}
    for c in claims:
        cid = c["id"]
        if cid not in by_id or _is_daily_rel(by_id[cid]["file"]):
            by_id[cid] = c
    reg_path = runtime_dir / "claims" / "registry.jsonl"
    reg_path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(by_id.values(), key=lambda x: x["id"])
    lines = [json.dumps(row, ensure_ascii=False) for row in ordered]
    atomic_write_utf8(reg_path, "\n".join(lines) if lines else "")
    return {"total_claims": len(ordered), "errors": errors, "registry_path": str(reg_path)}


def next_claim_id(mem_root: pathlib.Path, runtime_dir: pathlib.Path, today_compact: str) -> str:
    prefix = f"clm_{today_compact}_"
    max_seq = 0
    claims, _ = extract_claims_from_tree(mem_root, runtime_dir=runtime_dir)
    for c in claims:
        cid = str(c.get("id", ""))
        if cid.startswith(prefix):
            val, ok = safe_parse_int(cid[len(prefix) :], 0)
            if ok:
                max_seq = max(max_seq, val)
    inbox_dir = runtime_dir / "inbox"
    if inbox_dir.exists():
        for p in inbox_dir.glob("*.jsonl"):
            try:
                raw_lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            for ln in raw_lines:
                if not ln.strip():
                    continue
                try:
                    cid = str(json.loads(ln).get("claim_id", ""))
                    if cid.startswith(prefix):
                        val, ok = safe_parse_int(cid[len(prefix) :], 0)
                        if ok:
                            max_seq = max(max_seq, val)
                except (json.JSONDecodeError, ValueError, TypeError, AttributeError):
                    pass
    return f"{prefix}{max_seq + 1:03d}"


def tokenize(text: str) -> list[str]:
    raw = re.findall(r"[A-Za-z0-9가-힣_,.\-@/]+", text)
    out = []
    for tok in raw:
        cleaned = tok.strip(",.-/")
        if len(cleaned) >= 2:
            out.append(cleaned.lower())
    return out


def search_memory(
    mem_root: pathlib.Path,
    query: str,
    include_superseded: bool = False,
    limit: int = 8,
    runtime_dir: pathlib.Path | None = None,
) -> list[dict[str, Any]]:
    safe_limit = max(1, int(limit))
    q_tokens = tokenize(query)
    if not q_tokens or not mem_root.exists():
        return []
    today = datetime.date.today()
    results: list[dict[str, Any]] = []

    layer_weights = {
        "MEMORY.md": 1.5,
        "PREFERENCES.md": 1.5,
        "LOCKED-rules.md": 1.5,
        "USER.md": 1.4,
        "people": 1.3,
        "groups": 1.3,
        "topics": 1.2,
        "goals": 1.2,
        "daily": 1.0,
        "alignment": 0.9,
    }

    for p in sorted(mem_root.rglob("*.md")):
        if _is_excluded_tree_path(mem_root, p, runtime_dir=runtime_dir):
            continue
        rel = str(p.relative_to(mem_root)).replace("\\", "/")
        if rel in ("README.md", "00_START_HERE.md") or rel.startswith("references/"):
            continue
        raw = norm_lf(p.read_text(encoding="utf-8", errors="replace"))
        meta, body, _ = parse_simple_frontmatter(raw)
        lines = body.splitlines()

        weight = 1.0
        for key, w in layer_weights.items():
            if key in rel:
                weight = w
                break

        half_life = 30.0 if ("daily/" in rel or "goals/" in rel) else 180.0
        updated_date = safe_parse_iso_date(meta.get("updated", ""))
        recency = 1.0
        if updated_date is not None:
            try:
                age = max(0, (today - updated_date).days)
                recency = 0.6 + 0.4 * (0.5 ** (age / half_life))
            except (ValueError, OverflowError, TypeError):
                recency = 1.0

        section = ""
        i = 0
        while i < len(lines):
            ln = lines[i]
            if ln.strip().startswith("#"):
                section = ln.strip()
                i += 1
                continue
            if not ln.strip() or CLAIM_COMMENT_RE.search(ln):
                i += 1
                continue

            claim_meta: dict[str, Any] = {}
            if i + 1 < len(lines):
                cm = CLAIM_COMMENT_RE.search(lines[i + 1])
                if cm:
                    try:
                        parsed = json.loads(cm.group(1))
                        if isinstance(parsed, dict):
                            claim_meta = parsed
                    except json.JSONDecodeError:
                        pass

            status = claim_meta.get("status", "active")
            if status == "superseded" and not include_superseded:
                i += 1
                continue

            chunk_text = f"{section} {ln}"
            c_tokens = set(tokenize(chunk_text))
            low_chunk = chunk_text.lower()
            matched = 0.0
            for qt in q_tokens:
                if qt in c_tokens:
                    matched += 1.0
                elif qt in low_chunk:
                    matched += 0.7
            if matched > 0:
                status_mult = 0.3 if status == "superseded" else 1.0
                score = (matched / len(q_tokens)) * weight * recency * status_mult
                results.append(
                    {
                        "score": round(score, 4),
                        "file": rel,
                        "section": section,
                        "line": i + 1,
                        "status": status,
                        "claim_id": claim_meta.get("id"),
                        "text": ln.strip(),
                    }
                )
            i += 1

    results.sort(key=lambda x: (-x["score"], x["file"], x["line"]))
    return results[:safe_limit]


def run_golden_check(mem_root: pathlib.Path, runtime_dir: pathlib.Path) -> dict[str, Any]:
    gq_path = runtime_dir / "golden_queries.json"
    if not gq_path.exists():
        return {"passed": False, "error": "golden_queries.json missing"}
    try:
        queries = json.loads(gq_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"passed": False, "error": f"golden_queries.json unreadable: {exc}"}
    if not isinstance(queries, list) or not queries:
        return {"passed": False, "error": "golden_queries.json must be a non-empty list"}

    failed: list[dict[str, Any]] = []
    for item in queries:
        if not isinstance(item, dict):
            failed.append({"id": None, "query": None, "missing": ["invalid_query_item"]})
            continue
        hits = search_memory(
            mem_root,
            str(item.get("query", "")),
            include_superseded=False,
            limit=6,
            runtime_dir=runtime_dir,
        )
        combined = " ".join(h["text"] + " " + h["section"] + " " + h["file"] for h in hits).lower()
        missing = [tok for tok in item.get("must_contain", []) if str(tok).lower() not in combined]
        if missing:
            failed.append({"id": item.get("id"), "query": item.get("query"), "missing": missing})
    return {
        "passed": len(failed) == 0,
        "total": len(queries),
        "passed_count": len(queries) - len(failed),
        "failed": failed,
    }


def _contains_emotional_venting(text: str) -> bool:
    low = text.lower()
    if any(sw in low for sw in KO_EMOTION_STOPWORDS):
        return True
    return any(pat.search(text) for pat in EN_EMOTION_PATTERNS)


def extract_daily_journals(journals_dir: pathlib.Path | None, days: int = 2) -> dict[str, Any]:
    """Read-only 7-rule emotional venting filter over personal daily journals (KO & EN)."""
    if journals_dir is None or not str(journals_dir).strip() or not journals_dir.exists():
        return {
            "files_scanned": 0,
            "scanned_names": [],
            "explicit_candidates": [],
            "filtered_out_emotional": 0,
            "policy": "READ_ONLY | explicit markers only | emotional venting strictly blocked",
        }

    safe_days = max(1, min(365, days))
    cutoff = datetime.datetime.now() - datetime.timedelta(days=safe_days)
    recent_files: list[tuple[float, pathlib.Path]] = []
    for p in journals_dir.glob("*.md"):
        try:
            mtime = p.stat().st_mtime
            dt = datetime.datetime.fromtimestamp(mtime)
            if dt >= cutoff:
                recent_files.append((mtime, p))
        except (OSError, ValueError, OverflowError, TypeError):
            continue
    recent_files.sort(key=lambda pair: pair[0], reverse=True)
    files = [p for _, p in recent_files]

    explicit: list[dict[str, str]] = []
    emotional_blocked = 0
    for p in files:
        try:
            text = norm_lf(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        for idx, ln in enumerate(text.splitlines(), 1):
            stripped = ln.strip().lstrip("-* ").strip()
            if not stripped:
                continue
            low = stripped.lower()
            has_marker = any(low.startswith(m) for m in JOURNAL_EXPLICIT_MARKERS)
            has_emotion = _contains_emotional_venting(stripped)
            if has_marker:
                if has_emotion:
                    emotional_blocked += 1
                    continue
                explicit.append({"file": p.name, "line": str(idx), "candidate": stripped[:240]})
            elif has_emotion:
                emotional_blocked += 1
    return {
        "files_scanned": len(files),
        "scanned_names": [p.name for p in files],
        "explicit_candidates": explicit,
        "filtered_out_emotional": emotional_blocked,
        "policy": "READ_ONLY | explicit markers only | emotional venting strictly blocked",
    }


def extract_locked_hash(text: str) -> str | None:
    m = LOCKED_BLOCK_RE.search(norm_lf(text))
    if not m:
        return None
    return sha256_lf(m.group(0))


def check_secrets(text: str) -> list[str]:
    hits: list[str] = []
    for pat in SECRET_PATTERNS:
        if pat.search(text):
            hits.append(pat.pattern[:40])
    return hits


def parse_people_relations(mem_root: pathlib.Path) -> dict[str, str]:
    rels: dict[str, str] = {}
    people_dir = mem_root / "_core" / "people"
    if not people_dir.exists():
        return rels
    for p in people_dir.glob("*.md"):
        if p.name.upper() == "INDEX.MD":
            continue
        try:
            meta, _, _ = parse_simple_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        if "relation" in meta and meta["relation"]:
            rels[f"_core/people/{p.name}"] = meta["relation"]
    return rels


def _extract_unique_tokens(text: str) -> list[str]:
    out: list[str] = []
    for tok in tokenize(text):
        if tok not in out:
            out.append(tok)
    return out


def rebuild_golden_queries_from_vault(mem_root: pathlib.Path, primary_agent: str) -> list[dict[str, Any]]:
    """Build golden_queries.json from USER.md, LOCKED-rules.md, and active bullets in MEMORY.md."""
    queries: list[dict[str, Any]] = []
    q_idx = 1

    user_file = mem_root / "_core" / "USER.md"
    if user_file.exists():
        for ln in norm_lf(user_file.read_text(encoding="utf-8", errors="replace")).splitlines():
            if ln.strip().startswith("- **") and ":" in ln:
                val = ln.split(":", 1)[1].strip()
                toks = _extract_unique_tokens(val)
                if toks:
                    queries.append({"id": f"G{q_idx}", "query": f"USER {toks[0]}", "must_contain": [toks[0]]})
                    q_idx += 1
                    break

    locked_file = mem_root / "_core" / "LOCKED-rules.md"
    if locked_file.exists():
        m = LOCKED_BLOCK_RE.search(norm_lf(locked_file.read_text(encoding="utf-8", errors="replace")))
        if m:
            rule_lines = [ln.strip()[2:].strip() for ln in m.group(0).splitlines() if ln.strip().startswith("- ")]
            for rule in rule_lines[:2]:
                toks = _extract_unique_tokens(rule)
                if toks:
                    queries.append({"id": f"G{q_idx}", "query": " ".join(toks[:4]), "must_contain": [toks[0]]})
                    q_idx += 1

    mem_file = mem_root / "agents" / primary_agent / "MEMORY.md"
    if mem_file.exists():
        lines = norm_lf(mem_file.read_text(encoding="utf-8", errors="replace")).splitlines()
        section = ""
        added = 0
        for idx, ln in enumerate(lines):
            if ln.startswith("## "):
                section = ln.strip()
                continue
            if section not in ("## Preferences", "## Facts"):
                continue
            if not ln.strip().startswith("- "):
                continue
            status = "active"
            if idx + 1 < len(lines):
                cm = CLAIM_COMMENT_RE.search(lines[idx + 1])
                if cm:
                    try:
                        status = str(json.loads(cm.group(1)).get("status", "active"))
                    except json.JSONDecodeError:
                        pass
            if status == "superseded":
                continue
            body_txt = re.sub(r"\^clm_[0-9_]+", "", ln.strip()[2:]).strip()
            if ":" in body_txt:
                body_txt = body_txt.split(":", 1)[1].strip()
            toks = _extract_unique_tokens(body_txt)
            if toks:
                queries.append(
                    {
                        "id": f"G{q_idx}",
                        "query": " ".join(toks[:5]),
                        "must_contain": toks[:2] if len(toks) >= 2 else [toks[0]],
                    }
                )
                q_idx += 1
                added += 1
                if added >= 5:
                    break

    if not queries:
        queries.append({"id": "G1", "query": "LOCKED RULES", "must_contain": ["LOCKED"]})
    return queries


def cmd_bootstrap(args: argparse.Namespace) -> int:
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    primary_agent = args.primary_agent
    agent_id = args.agent or primary_agent
    if not VALID_AGENT_RE.match(agent_id):
        print(json.dumps({"ok": False, "error": f"Invalid agent id: {agent_id}"}, ensure_ascii=False))
        return 2

    today_str = datetime.date.today().isoformat()
    now_iso = datetime.datetime.now().isoformat(timespec="seconds")

    conflicts = scan_conflicts(mem_root, runtime_dir=runtime_dir)
    goals, broken_goals = scan_goals(mem_root, today_str, primary_agent=primary_agent)
    lessons_path = pathlib.Path(args.lessons_file) if args.lessons_file else None
    lessons = load_priority_lessons(lessons_path, limit=12)
    pending_inbox = count_pending_inbox(runtime_dir)
    fp = compute_core_fingerprint(mem_root, primary_agent=primary_agent)

    state_path = runtime_dir / "state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_utf8(
        state_path,
        json.dumps(
            {
                "fingerprint": fp,
                "loaded_at": now_iso,
                "date": today_str,
                "agent": agent_id,
                "primary_agent": primary_agent,
            },
            ensure_ascii=False,
            indent=2,
        ),
    )

    if args.json:
        out = {
            "fingerprint": fp,
            "loaded_at": now_iso,
            "primary_agent": primary_agent,
            "conflicts": conflicts,
            "broken_goals": broken_goals,
            "pending_inbox": pending_inbox,
            "goals": goals,
            "lessons_count": len(lessons),
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    print(f"=== SSOT MEMORY OS BOOTSTRAP ({now_iso} | agent={primary_agent} | fp={fp}) ===")
    if conflicts:
        print(f"!!! SYNC CONFLICT WARNING: {conflicts} !!!")
    if broken_goals:
        print(f"!!! BROKEN GOAL YAML WARNING: {broken_goals} !!!")
    if pending_inbox:
        print(f"[INBOX QUEUE PENDING]: {pending_inbox}")
    print(PRECEDENCE_LADDER)
    print()

    print('<goals_snapshot authority="canonical-state">')
    if not goals:
        print("(no active goals or open loops)")
    else:
        for g in goals:
            flag = " [DUE_NOW]" if g["due_now"] else ""
            print(
                f"- [{g['type']}|{g['status']}|{g['attention']}]{flag} {g['title']} "
                f"(due:{g['due'] or '-'}, follow_up:{g['follow_up'] or '-'}) -> {g['file']}"
            )
    print("</goals_snapshot>\n")

    print('<harness_lessons authority="canonical-lessons">')
    for ln in lessons:
        print(ln)
    print("</harness_lessons>\n")

    for rel, auth in get_core_boot_files(primary_agent):
        p = mem_root / rel
        if not p.exists():
            print(f'<file path="{rel}" authority="{auth}" status="MISSING" />')
            continue
        content = norm_lf(p.read_text(encoding="utf-8", errors="replace")).strip()
        print(f'<file path="{rel}" authority="{auth}">')
        print(content)
        print("</file>\n")
    return 0


def cmd_check_fresh(args: argparse.Namespace) -> int:
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    primary_agent = args.primary_agent
    state_path = runtime_dir / "state.json"
    now = datetime.datetime.now()
    today_str = now.date().isoformat()
    live_fp = compute_core_fingerprint(mem_root, primary_agent=primary_agent)
    conflicts = scan_conflicts(mem_root, runtime_dir=runtime_dir)

    reasons: list[str] = []
    if conflicts:
        reasons.append(f"sync_conflicts:{len(conflicts)}")
    if not state_path.exists():
        reasons.append("never_bootstrapped")
    else:
        try:
            st = json.loads(state_path.read_text(encoding="utf-8"))
            if not isinstance(st, dict):
                reasons.append("state_unreadable")
            else:
                if st.get("fingerprint") != live_fp:
                    reasons.append("fingerprint_changed")
                if st.get("date") != today_str:
                    reasons.append("date_changed")
                loaded_at = safe_parse_iso_datetime(st.get("loaded_at", ""))
                if loaded_at is None:
                    reasons.append("loaded_at_unreadable")
                elif (now - loaded_at).total_seconds() > 6 * 3600:
                    reasons.append("older_than_6h")
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            reasons.append("state_unreadable")

    status = "FRESH" if not reasons else "STALE_REBOOTSTRAP_NEEDED"
    print(
        json.dumps(
            {
                "status": status,
                "live_fingerprint": live_fp,
                "reasons": reasons,
                "conflicts": conflicts,
            },
            ensure_ascii=False,
        )
    )
    return 0 if status == "FRESH" else 1


def cmd_flush(args: argparse.Namespace) -> int:
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    primary_agent = args.primary_agent
    agent_id = args.agent or primary_agent
    if not VALID_AGENT_RE.match(agent_id):
        print(json.dumps({"flushed": False, "error": f"INVALID_AGENT_ID: {agent_id}"}, ensure_ascii=False))
        return 2

    target = args.target or f"agents/{primary_agent}/MEMORY.md"
    now = datetime.datetime.now()
    today_iso = now.date().isoformat()
    today_compact = now.strftime("%Y%m%d")

    secret_hits = check_secrets(args.text)
    if secret_hits:
        print(json.dumps({"flushed": False, "error": "SECRET_BLOCKED", "patterns": secret_hits}, ensure_ascii=False))
        return 2

    cid = next_claim_id(mem_root, runtime_dir, today_compact)
    daily_file = mem_root / "agents" / agent_id / "daily" / f"{today_iso}.md"
    if not daily_file.exists():
        atomic_write_utf8(
            daily_file,
            f"---\ntype: daily\nupdated: {today_iso}\nauthority: canonical\n---\n\n# {today_iso} ({agent_id} Daily Log)\n",
        )

    claim_obj = {
        "id": cid,
        "status": "active",
        "supersedes": args.supersedes or None,
        "source": args.source,
        "source_ref": args.source_ref or f"daily/{today_iso}",
        "confidence": args.confidence,
    }
    entry = (
        f"\n- **[{args.kind}] ({today_iso})**: {args.text.strip()} ^{cid}\n"
        f"  <!-- claim: {json.dumps(claim_obj, ensure_ascii=False)} -->\n"
    )
    existing = norm_lf(daily_file.read_text(encoding="utf-8", errors="replace")).rstrip("\n")
    atomic_write_utf8(daily_file, existing + "\n" + entry)

    inbox_file = runtime_dir / "inbox" / f"{agent_id}.jsonl"
    inbox_file.parent.mkdir(parents=True, exist_ok=True)
    queue_row = {
        "ts": now.isoformat(timespec="seconds"),
        "agent": agent_id,
        "claim_id": cid,
        "op": f"flush_{args.kind}",
        "target": target,
        "text": args.text.strip(),
        "supersedes": args.supersedes or None,
        "source_ref": claim_obj["source_ref"],
    }
    with inbox_file.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(queue_row, ensure_ascii=False) + "\n")

    reg = rebuild_claims_registry(mem_root, runtime_dir)
    print(
        json.dumps(
            {
                "flushed": True,
                "claim_id": cid,
                "daily_file": str(daily_file),
                "inbox_file": str(inbox_file),
                "total_claims": reg["total_claims"],
            },
            ensure_ascii=False,
        )
    )
    return 0


def cmd_drain(args: argparse.Namespace) -> int:
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    inbox_dir = runtime_dir / "inbox"
    processed_dir = inbox_dir / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    today_iso = datetime.date.today().isoformat()
    seen_ids: set[str] = set()
    drained: list[dict[str, Any]] = []
    dupes = 0

    for p in sorted(inbox_dir.glob("*.jsonl")):
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        if not lines:
            continue
        for ln in lines:
            try:
                row = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            cid = row.get("claim_id")
            if cid and cid in seen_ids:
                dupes += 1
                continue
            if cid:
                seen_ids.add(cid)
            drained.append(row)
        proc_file = processed_dir / f"{today_iso}_{p.name}"
        with proc_file.open("a", encoding="utf-8", newline="\n") as fh:
            for ln in lines:
                fh.write(ln + "\n")
        atomic_write_utf8(p, "")

    reg = rebuild_claims_registry(mem_root, runtime_dir)
    print(
        json.dumps(
            {
                "drained_count": len(drained),
                "duplicates_skipped": dupes,
                "total_claims": reg["total_claims"],
                "claim_errors": reg["errors"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _check_required_sections(canon_key: str, new_content: str, primary_agent: str) -> list[str]:
    options_map = get_required_section_options(primary_agent)
    options = options_map.get(canon_key)
    if not options:
        return []
    for candidate_headings in options:
        if all(h in new_content for h in candidate_headings):
            return []
    expected_desc = " OR ".join(" + ".join(opt) for opt in options)
    return [f"G5_MISSING_SECTION:{expected_desc}"]


def cmd_rehash_locked(args: argparse.Namespace) -> int:
    """Recompute locked_hashes.json (and optionally golden_queries.json) after intentional human edits."""
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    primary_agent = args.primary_agent

    lh_path = runtime_dir / "locked_hashes.json"
    warnings: list[str] = []
    tracked_by_key: dict[str, str] = {_norm_rel_key("_core/LOCKED-rules.md"): "_core/LOCKED-rules.md"}

    if lh_path.exists():
        try:
            existing = json.loads(lh_path.read_text(encoding="utf-8"))
            if isinstance(existing, dict) and existing:
                for rel in existing:
                    if isinstance(rel, str) and rel.strip():
                        tracked_by_key.setdefault(_norm_rel_key(rel), rel)
            else:
                warnings.append(
                    "Existing locked_hashes.json was empty or not a JSON object; rebuilt by scanning all canonical Markdown files containing LOCKED blocks."
                )
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(
                f"Existing locked_hashes.json was corrupted ({exc}); rebuilt by scanning all canonical Markdown files containing LOCKED blocks."
            )

    # Scan entire canonical vault (excluding runtime_dir and hidden dot-directories) for any LOCKED blocks
    if mem_root.exists():
        for p in sorted(mem_root.rglob("*.md")):
            if _is_excluded_tree_path(mem_root, p, runtime_dir=runtime_dir):
                continue
            rel = str(p.relative_to(mem_root)).replace("\\", "/")
            if rel.startswith("references/"):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if extract_locked_hash(text):
                tracked_by_key.setdefault(_norm_rel_key(rel), rel)

    new_hashes: dict[str, str] = {}
    for rel in tracked_by_key.values():
        canon_rel, err = canonicalize_rel_path(mem_root, rel, runtime_dir=runtime_dir)
        if err or not canon_rel:
            continue
        p = mem_root / canon_rel
        if not p.exists():
            if _norm_rel_key(canon_rel) == _norm_rel_key("_core/LOCKED-rules.md"):
                print(json.dumps({"ok": False, "error": f"Missing required file: {canon_rel}"}, ensure_ascii=False))
                return 2
            continue
        lh = extract_locked_hash(p.read_text(encoding="utf-8", errors="replace"))
        if not lh:
            if _norm_rel_key(canon_rel) == _norm_rel_key("_core/LOCKED-rules.md"):
                print(json.dumps({"ok": False, "error": "Missing <!-- LOCKED:do-not-edit --> block in _core/LOCKED-rules.md"}, ensure_ascii=False))
                return 2
            continue
        new_hashes[canon_rel] = lh

    atomic_write_utf8(lh_path, json.dumps(new_hashes, ensure_ascii=False, indent=2))

    golden_count: int | None = None
    if args.rebuild_golden:
        gq = rebuild_golden_queries_from_vault(mem_root, primary_agent)
        atomic_write_utf8(runtime_dir / "golden_queries.json", json.dumps(gq, ensure_ascii=False, indent=2))
        golden_count = len(gq)

    out: dict[str, Any] = {
        "ok": True,
        "rehashed_files": sorted(new_hashes.keys()),
        "locked_hashes_path": str(lh_path),
        "golden_queries_rebuilt": bool(args.rebuild_golden),
        "golden_queries_count": golden_count,
    }
    if warnings:
        out["warning"] = "; ".join(warnings)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def cmd_gate_apply(args: argparse.Namespace) -> int:
    """Enforce all 14 deterministic safety gates, backup, atomic commit, post-verify, and auto-rollback."""
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    primary_agent = args.primary_agent
    consolidation_mode = getattr(args, "consolidation_mode", "auto-gated")
    proposal_path = pathlib.Path(args.proposal)
    now = datetime.datetime.now()
    stamp = now.strftime("%Y-%m-%d_%H%M%S")
    today_date = now.date()
    today_iso = today_date.isoformat()

    # Enforce consolidation_mode when running in proposal-only or manual mode
    # (--force bypasses only a paused circuit breaker, never human approval --approved)
    if consolidation_mode in ("proposal-only", "manual") and not args.approved:
        print(
            json.dumps(
                {
                    "status": "REJECTED_MODE_REQUIRES_APPROVAL",
                    "consolidation_mode": consolidation_mode,
                    "hint": "Review the proposal and re-run with --approved to apply.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2

    streak_path = runtime_dir / "quarantine" / "quarantine_streak.json"
    streak_data: dict[str, Any] = {"consecutive_days": 0, "last_quarantine_date": None, "paused": False}
    if streak_path.exists():
        try:
            loaded = json.loads(streak_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                streak_data.update(loaded)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            pass
    if streak_data.get("paused") and not args.force:
        print(json.dumps({"status": "PAUSED_CIRCUIT_BREAKER", "streak": streak_data}, ensure_ascii=False, indent=2))
        return 3

    # G1: Schema validation
    try:
        proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "REJECTED_G1_JSON", "error": str(exc)}, ensure_ascii=False))
        return 2

    if not isinstance(proposal, dict) or not isinstance(proposal.get("files"), dict) or not isinstance(proposal.get("change_log"), list):
        print(json.dumps({"status": "REJECTED_G1_SCHEMA", "error": "files dict and change_log list required"}, ensure_ascii=False))
        return 2

    change_log = proposal["change_log"]
    # G4: Global replace/insert caps + insert+expire bypass guard
    replace_count = sum(1 for c in change_log if isinstance(c, dict) and c.get("action") == "replace")
    insert_count = sum(1 for c in change_log if isinstance(c, dict) and c.get("action") == "insert")
    expire_count = sum(1 for c in change_log if isinstance(c, dict) and c.get("action") == "expire")
    if replace_count > 5 or insert_count > 15 or (replace_count + expire_count > 6):
        qfile = runtime_dir / "quarantine" / f"{stamp}_global_G4.json"
        atomic_write_utf8(
            qfile,
            json.dumps(
                {
                    "reason": "G4_CAP_EXCEEDED",
                    "replace": replace_count,
                    "insert": insert_count,
                    "expire": expire_count,
                    "proposal": proposal,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        print(json.dumps({"status": "QUARANTINED_GLOBAL_G4", "quarantine_file": str(qfile)}, ensure_ascii=False))
        return 2

    # G8: Evidence pointer check on change_log
    missing_src = [
        c for c in change_log if isinstance(c, dict) and c.get("action") in ("insert", "replace") and not c.get("source_ref")
    ]
    if missing_src:
        qfile = runtime_dir / "quarantine" / f"{stamp}_global_G8.json"
        atomic_write_utf8(qfile, json.dumps({"reason": "G8_MISSING_SOURCE_REF", "items": missing_src}, ensure_ascii=False, indent=2))
        print(json.dumps({"status": "QUARANTINED_GLOBAL_G8", "quarantine_file": str(qfile)}, ensure_ascii=False))
        return 2

    # G10: Global secret scan across entire proposal
    raw_prop_str = json.dumps(proposal, ensure_ascii=False)
    sec_hits = check_secrets(raw_prop_str)
    if sec_hits:
        qfile = runtime_dir / "quarantine" / f"{stamp}_global_G10_SECRET.json"
        atomic_write_utf8(qfile, json.dumps({"reason": "G10_SECRET_DETECTED", "patterns": sec_hits}, ensure_ascii=False, indent=2))
        print(json.dumps({"status": "QUARANTINED_GLOBAL_G10_SECRET", "patterns": sec_hits}, ensure_ascii=False))
        return 2

    locked_hashes_path = runtime_dir / "locked_hashes.json"
    locked_hashes_by_key: dict[str, str] = {}
    if not locked_hashes_path.exists():
        print(
            json.dumps(
                {
                    "status": "INVALID_LOCKED_HASHES",
                    "error": f"locked_hashes.json is missing: {locked_hashes_path}",
                    "hint": "Verify canonical LOCKED blocks and run 'memory_os.py rehash-locked' first.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    try:
        loaded_lh = json.loads(locked_hashes_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(
            json.dumps(
                {
                    "status": "INVALID_LOCKED_HASHES",
                    "error": f"Failed to parse locked_hashes.json: {exc}",
                    "hint": "Verify canonical LOCKED blocks and run 'memory_os.py rehash-locked' first.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    if not isinstance(loaded_lh, dict) or not loaded_lh:
        print(
            json.dumps(
                {
                    "status": "INVALID_LOCKED_HASHES",
                    "error": "locked_hashes.json must be a non-empty JSON object mapping relative paths to SHA-256 hashes.",
                    "hint": "Verify canonical LOCKED blocks and run 'memory_os.py rehash-locked' first.",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2
    for lk, lv in loaded_lh.items():
        if not isinstance(lk, str) or not isinstance(lv, str) or not lk.strip() or not lv.strip():
            print(
                json.dumps(
                    {
                        "status": "INVALID_LOCKED_HASHES",
                        "error": "locked_hashes.json contains invalid non-string or empty entries.",
                        "hint": "Verify canonical LOCKED blocks and run 'memory_os.py rehash-locked' first.",
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 2
        locked_hashes_by_key[_norm_rel_key(lk)] = lv

    people_rels = parse_people_relations(mem_root)
    existing_claims, _ = extract_claims_from_tree(mem_root, runtime_dir=runtime_dir)
    active_claim_ids = {c["id"] for c in existing_claims if c["status"] == "active"}

    approved_files: dict[str, str] = {}
    quarantined_files: dict[str, list[str]] = {}
    seen_canon_keys: set[str] = set()

    for rel, spec in proposal["files"].items():
        if not isinstance(spec, dict) or not spec.get("changed"):
            continue
        new_content = norm_lf(str(spec.get("content", "")))
        reasons: list[str] = []

        canon_rel, path_err = canonicalize_rel_path(mem_root, str(rel), runtime_dir=runtime_dir)
        if path_err or not canon_rel:
            quarantined_files[str(rel)] = [f"G1_INVALID_PATH:{path_err or 'invalid'}"]
            continue

        canon_key = _norm_rel_key(canon_rel)
        if canon_key in seen_canon_keys:
            quarantined_files[str(rel)] = ["G1_DUPLICATE_CANONICAL_TARGET"]
            continue
        seen_canon_keys.add(canon_key)

        if canon_key in FORBIDDEN_AUTO_MUTATE_KEYS:
            reasons.append("FORBIDDEN_AUTO_MUTATE_FILE")

        target_path = mem_root / canon_rel
        old_content = norm_lf(target_path.read_text(encoding="utf-8", errors="replace")) if target_path.exists() else ""

        # G2: Size delta (+-20% for MEMORY.md, +-30% for others when existing > 200 bytes)
        old_bytes = len(old_content.encode("utf-8"))
        if old_bytes > 200:
            new_bytes = len(new_content.encode("utf-8"))
            delta = abs(new_bytes - old_bytes) / old_bytes
            cap = 0.20 if canon_key.endswith("memory.md") else 0.30
            if delta > cap:
                reasons.append(f"G2_SIZE_DELTA:{delta:.2%}>{cap:.0%}")

        # G3: Bullet deletion ratio <= 20%
        old_bullets = [ln.strip() for ln in old_content.splitlines() if ln.strip().startswith("- ")]
        new_bullets = [ln.strip() for ln in new_content.splitlines() if ln.strip().startswith("- ")]
        if len(old_bullets) >= 5:
            kept = sum(1 for b in old_bullets if b in new_bullets)
            removed_ratio = (len(old_bullets) - kept) / len(old_bullets)
            if removed_ratio > 0.20 and not canon_key.endswith("alignment.md") and not canon_key.endswith("alignment-core.md"):
                reasons.append(f"G3_BULLET_REMOVAL:{removed_ratio:.2%}>20%")

        # G5: Required sections (KO or EN headings)
        reasons.extend(_check_required_sections(canon_key, new_content, primary_agent))

        # G6: LOCKED hash protection (LF-normalized, works on any locked-tracked file)
        if canon_key in locked_hashes_by_key:
            new_lh = extract_locked_hash(new_content)
            if new_lh != locked_hashes_by_key[canon_key]:
                reasons.append("G6_LOCKED_HASH_MISMATCH")

        # G7: Numeric/date token preservation
        if old_content and "alignment" not in canon_key:
            old_nums = set(NUM_TOKEN_RE.findall(old_content))
            new_nums = set(NUM_TOKEN_RE.findall(new_content))
            dropped_nums = old_nums - new_nums
            cl_blob = json.dumps(change_log, ensure_ascii=False)
            unexplained = [n for n in dropped_nums if n and n not in cl_blob]
            if unexplained:
                reasons.append(f"G7_NUMERIC_TOKEN_LOSS:{sorted(unexplained)[:5]}")

        # G9: Claim provenance integrity
        for m in CLAIM_COMMENT_RE.finditer(new_content):
            try:
                cobj = json.loads(m.group(1))
                sup = cobj.get("supersedes")
                if sup and sup not in active_claim_ids:
                    reasons.append(f"G9_INVALID_SUPERSEDES:{sup}")
            except (json.JSONDecodeError, AttributeError):
                reasons.append("G9_MALFORMED_CLAIM_JSON")

        # G11: people/INDEX relation verification against canonical person frontmatter
        if canon_key == _norm_rel_key("_core/people/INDEX.md"):
            for person_rel, expected_rel in people_rels.items():
                for ln in new_content.splitlines():
                    if person_rel.lower() in ln.lower() and expected_rel not in ln:
                        reasons.append(f"G11_RELATION_MISMATCH:{person_rel}!={expected_rel}")

        # G12: Valid non-empty UTF-8 Markdown
        if not new_content.strip() or "#" not in new_content:
            reasons.append("G12_INVALID_MARKDOWN")

        if reasons:
            quarantined_files[canon_rel] = reasons
        else:
            approved_files[canon_rel] = new_content

    # G13: Backup + atomic apply + post-verify + G14 Golden Query Regression Gate
    backup_dir = runtime_dir / "archive" / stamp
    applied_list: list[str] = []
    rolled_back = False
    rollback_reason = ""

    if approved_files:
        backup_dir.mkdir(parents=True, exist_ok=True)
        manifest: dict[str, Any] = {"timestamp": stamp, "files": {}}
        for rel_norm in approved_files:
            src = mem_root / rel_norm
            b_dst = backup_dir / rel_norm
            b_dst.parent.mkdir(parents=True, exist_ok=True)
            if src.exists():
                orig_text = norm_lf(src.read_text(encoding="utf-8", errors="replace"))
                atomic_write_utf8(b_dst, orig_text)
                manifest["files"][rel_norm] = {"existed": True, "sha256": sha256_lf(orig_text)}
            else:
                manifest["files"][rel_norm] = {"existed": False, "sha256": None}
        atomic_write_utf8(backup_dir / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))

        for rel_norm, new_content in approved_files.items():
            atomic_write_utf8(mem_root / rel_norm, new_content)
            applied_list.append(rel_norm)

        post_ok = True
        for rel_norm, new_content in approved_files.items():
            re_read = norm_lf((mem_root / rel_norm).read_text(encoding="utf-8", errors="replace"))
            if sha256_lf(re_read) != sha256_lf(new_content.rstrip("\n") + "\n"):
                post_ok = False
                rollback_reason = f"G13_POST_VERIFY_HASH_FAIL:{rel_norm}"
                break

        if post_ok and not args.skip_golden:
            gq = run_golden_check(mem_root, runtime_dir)
            if not gq["passed"]:
                post_ok = False
                fail_detail = gq.get("failed", gq.get("error"))
                if isinstance(fail_detail, list):
                    fail_detail = fail_detail[:3]
                rollback_reason = f"G14_GOLDEN_REGRESSION_FAIL:{fail_detail}"

        if not post_ok:
            for rel_norm, info in manifest["files"].items():
                dst = mem_root / rel_norm
                if info["existed"]:
                    shutil.copy2(backup_dir / rel_norm, dst)
                elif dst.exists():
                    dst.unlink()
            rolled_back = True
            applied_list = []

    if quarantined_files or rolled_back:
        qfile = runtime_dir / "quarantine" / f"{stamp}_quarantine.json"
        atomic_write_utf8(
            qfile,
            json.dumps(
                {
                    "timestamp": stamp,
                    "quarantined_files": quarantined_files,
                    "rolled_back": rolled_back,
                    "rollback_reason": rollback_reason,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
        # Circuit breaker: increment ONLY when last_quarantine_date was strictly yesterday
        last_date = safe_parse_iso_date(str(streak_data.get("last_quarantine_date") or ""))
        prev_days, _ = safe_parse_int(streak_data.get("consecutive_days", 0), 0)
        if last_date == today_date:
            streak_data["consecutive_days"] = max(1, prev_days)
        elif last_date is not None and (today_date - last_date).days == 1:
            streak_data["consecutive_days"] = prev_days + 1
        else:
            streak_data["consecutive_days"] = 1
        streak_data["last_quarantine_date"] = today_iso
        streak_data["paused"] = streak_data["consecutive_days"] >= 3
        atomic_write_utf8(streak_path, json.dumps(streak_data, ensure_ascii=False, indent=2))
    else:
        streak_data = {"consecutive_days": 0, "last_quarantine_date": None, "paused": False}
        atomic_write_utf8(streak_path, json.dumps(streak_data, ensure_ascii=False, indent=2))

    reg = rebuild_claims_registry(mem_root, runtime_dir)
    log_row = {
        "timestamp": stamp,
        "applied": applied_list,
        "quarantined": quarantined_files,
        "rolled_back": rolled_back,
        "rollback_reason": rollback_reason,
        "backup_dir": str(backup_dir) if approved_files else None,
        "change_log_count": len(change_log),
        "demotion_candidates": proposal.get("demotion_candidates", []),
        "total_claims": reg["total_claims"],
    }
    log_file = runtime_dir / "logs" / "consolidation_audit.jsonl"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(log_row, ensure_ascii=False) + "\n")

    print(json.dumps(log_row, ensure_ascii=False, indent=2))
    return 1 if (rolled_back or quarantined_files) else 0


def cmd_rollback(args: argparse.Namespace) -> int:
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    archive_dir = runtime_dir / "archive"
    if not archive_dir.exists():
        print(json.dumps({"rolled_back": False, "error": "archive directory missing"}, ensure_ascii=False))
        return 2
    if args.backup == "latest":
        dirs = sorted([d for d in archive_dir.iterdir() if d.is_dir() and (d / "manifest.json").exists()])
        if not dirs:
            print(json.dumps({"rolled_back": False, "error": "no backup found"}, ensure_ascii=False))
            return 2
        bdir = dirs[-1]
    else:
        bdir = archive_dir / args.backup
    manifest_path = bdir / "manifest.json"
    if not manifest_path.exists():
        print(json.dumps({"rolled_back": False, "error": f"manifest not found in {bdir}"}, ensure_ascii=False))
        return 2
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("manifest must be a JSON object")
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"rolled_back": False, "error": f"invalid manifest: {exc}"}, ensure_ascii=False))
        return 2

    restored: list[str] = []
    for rel_norm, info in manifest.get("files", {}).items():
        canon_rel, err = canonicalize_rel_path(mem_root, str(rel_norm), runtime_dir=runtime_dir)
        if err or not canon_rel or not isinstance(info, dict):
            continue
        dst = mem_root / canon_rel
        if info.get("existed"):
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bdir / canon_rel, dst)
            restored.append(canon_rel)
        elif dst.exists():
            dst.unlink()
            restored.append(f"removed:{canon_rel}")
    rebuild_claims_registry(mem_root, runtime_dir)
    print(json.dumps({"rolled_back": True, "backup": bdir.name, "restored": restored}, ensure_ascii=False, indent=2))
    return 0


def cmd_audit_health(args: argparse.Namespace) -> int:
    mem_root = pathlib.Path(args.mem_root)
    runtime_dir = pathlib.Path(args.runtime_dir)
    primary_agent = args.primary_agent
    today_str = datetime.date.today().isoformat()
    conflicts = scan_conflicts(mem_root, runtime_dir=runtime_dir)
    goals, broken_goals = scan_goals(mem_root, today_str, primary_agent=primary_agent)
    gq = run_golden_check(mem_root, runtime_dir)
    reg = rebuild_claims_registry(mem_root, runtime_dir)

    budgets = {
        "_core/IDENTITY-common.md": 1024,
        "_core/SOUL-common.md": 2560,
        "_core/USER.md": 3584,
        "_core/PREFERENCES.md": 6144,
        "_core/LOCKED-rules.md": 4096,
        "_core/alignment-core.md": 12288,
        f"agents/{primary_agent}/MEMORY.md": 15360,
        f"agents/{primary_agent}/alignment.md": 12288,
        "_core/people/INDEX.md": 6144,
        "_core/groups/INDEX.md": 4096,
    }
    sizes: dict[str, dict[str, Any]] = {}
    over_budget: list[str] = []
    for rel, cap in budgets.items():
        p = mem_root / rel
        sz = p.stat().st_size if p.exists() else 0
        sizes[rel] = {"bytes": sz, "cap": cap, "ok": sz <= cap}
        if sz > cap:
            over_budget.append(rel)

    locked_ok = True
    lh_path = runtime_dir / "locked_hashes.json"
    if lh_path.exists():
        try:
            expected = json.loads(lh_path.read_text(encoding="utf-8"))
            if not isinstance(expected, dict) or not expected:
                locked_ok = False
            else:
                for rel, h in expected.items():
                    if not isinstance(rel, str) or not isinstance(h, str):
                        locked_ok = False
                        break
                    p = mem_root / rel
                    if not p.exists() or extract_locked_hash(p.read_text(encoding="utf-8", errors="replace")) != h:
                        locked_ok = False
        except (OSError, json.JSONDecodeError, TypeError):
            locked_ok = False
    else:
        locked_ok = False

    demotion_candidates: list[str] = []
    mem_file = mem_root / "agents" / primary_agent / "MEMORY.md"
    if mem_file.exists():
        sec = ""
        sec_counts: dict[str, int] = {}
        for ln in norm_lf(mem_file.read_text(encoding="utf-8", errors="replace")).splitlines():
            if ln.startswith("## "):
                sec = ln.strip()
                sec_counts[sec] = 0
            elif ln.strip().startswith("- "):
                sec_counts[sec] = sec_counts.get(sec, 0) + 1
                if len(ln) > 420:
                    demotion_candidates.append(f"long_bullet({len(ln)} chars) in {sec}: {ln[:60]}")
        for s, cnt in sec_counts.items():
            if cnt > 15:
                demotion_candidates.append(f"large_section({cnt}>15) {s}")

    report = {
        "healthy": (not conflicts and not broken_goals and gq["passed"] and locked_ok and not reg["errors"]),
        "primary_agent": primary_agent,
        "fingerprint": compute_core_fingerprint(mem_root, primary_agent=primary_agent),
        "conflicts": conflicts,
        "broken_goals": broken_goals,
        "active_goals": len(goals),
        "locked_hash_ok": locked_ok,
        "golden_check": gq,
        "claims_total": reg["total_claims"],
        "claim_errors": reg["errors"],
        "over_budget": over_budget,
        "demotion_candidates": demotion_candidates,
        "pending_inbox": count_pending_inbox(runtime_dir),
        "core_total_bytes": sum(v["bytes"] for v in sizes.values()),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["healthy"] else 1


def resolve_runtime_config(args: argparse.Namespace) -> tuple[dict[str, str], str | None]:
    """Resolve configuration in strict precedence order:
    1) --config <path>
    2) MEMORY_OS_CONFIG env var
    3) ./memory_os.config.json in CWD
    4) <script_dir>/../memory_os.config.json
    5) Explicit CLI flags override config values.
    """
    candidates: list[pathlib.Path] = []
    if args.config:
        candidates.append(pathlib.Path(args.config))
    elif os.environ.get("MEMORY_OS_CONFIG"):
        candidates.append(pathlib.Path(os.environ["MEMORY_OS_CONFIG"]))
    else:
        cwd_cfg = pathlib.Path.cwd() / "memory_os.config.json"
        if cwd_cfg.exists():
            candidates.append(cwd_cfg)
        parent_cfg = pathlib.Path(__file__).resolve().parent.parent / "memory_os.config.json"
        if parent_cfg.exists():
            candidates.append(parent_cfg)

    cfg: dict[str, Any] = {}
    if args.config:
        p = pathlib.Path(args.config)
        if not p.exists():
            return {}, f"Config file not found: {p}"
        try:
            loaded = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                return {}, f"Config file must be a JSON object: {p}"
            cfg = loaded
        except (OSError, json.JSONDecodeError) as exc:
            return {}, f"Failed to parse config file {p}: {exc}"
    else:
        for cand in candidates:
            if cand.exists():
                try:
                    loaded = json.loads(cand.read_text(encoding="utf-8"))
                    if not isinstance(loaded, dict):
                        return {}, f"Config file must be a JSON object: {cand}"
                    cfg = loaded
                    break
                except (OSError, json.JSONDecodeError) as exc:
                    return {}, f"Failed to parse config file {cand}: {exc}"

    primary_agent = args.primary_agent or str(cfg.get("primary_agent", "") or "main")
    if not VALID_AGENT_RE.match(primary_agent):
        return {}, f"Invalid primary_agent id: {primary_agent}"

    resolved = {
        "mem_root": args.mem_root or str(cfg.get("mem_root", "") or ""),
        "runtime_dir": args.runtime_dir or str(cfg.get("runtime_dir", "") or ""),
        "journals_dir": args.journals_dir if args.journals_dir is not None else str(cfg.get("journals_dir", "") or ""),
        "lessons_file": args.lessons_file if args.lessons_file is not None else str(cfg.get("lessons_file", "") or ""),
        "primary_agent": primary_agent,
        "consolidation_mode": str(cfg.get("consolidation_mode", "") or "auto-gated"),
    }

    if not resolved["mem_root"] or not resolved["runtime_dir"]:
        return {}, (
            "Missing mem_root or runtime_dir. Supply --config <memory_os.config.json>, "
            "set MEMORY_OS_CONFIG, pass --mem-root and --runtime-dir, or run install_memory_os.py install first."
        )
    return resolved, None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Universal SSOT Memory OS v1.0 deterministic CLI")
    parser.add_argument("--config", default="", help="Path to memory_os.config.json")
    parser.add_argument("--mem-root", default="", help="Canonical Markdown SSOT root directory")
    parser.add_argument("--runtime-dir", default="", help="Runtime ledger directory (outside cloud sync)")
    parser.add_argument("--journals-dir", default=None, help="Optional read-only daily journals directory")
    parser.add_argument("--lessons-file", default=None, help="Optional lessons.md file path")
    parser.add_argument("--primary-agent", default="", help="Primary agent ID (default: main)")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_boot = sub.add_parser("bootstrap")
    p_boot.add_argument("--agent", default="")
    p_boot.add_argument("--json", action="store_true")
    p_boot.set_defaults(func=cmd_bootstrap)

    p_fresh = sub.add_parser("check-fresh")
    p_fresh.set_defaults(func=cmd_check_fresh)

    p_flush = sub.add_parser("flush")
    p_flush.add_argument("--agent", default="")
    p_flush.add_argument(
        "--kind",
        default="decision",
        choices=["decision", "correction", "preference", "fact", "open_loop", "topic_switch"],
    )
    p_flush.add_argument("--text", required=True)
    p_flush.add_argument("--target", default="")
    p_flush.add_argument("--supersedes", default="")
    p_flush.add_argument("--source", default="user")
    p_flush.add_argument("--source-ref", default="")
    p_flush.add_argument("--confidence", default="high")
    p_flush.set_defaults(func=cmd_flush)

    p_drain = sub.add_parser("drain")
    p_drain.set_defaults(func=cmd_drain)

    p_rc = sub.add_parser("rebuild-claims")
    p_rc.set_defaults(
        func=lambda a: (
            print(
                json.dumps(
                    rebuild_claims_registry(pathlib.Path(a.mem_root), pathlib.Path(a.runtime_dir)),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            or 0
        )
    )

    p_search = sub.add_parser("search")
    p_search.add_argument("--query", required=True)
    p_search.add_argument("--include-superseded", action="store_true")
    p_search.add_argument("--limit", type=int, default=8)
    p_search.set_defaults(
        func=lambda a: (
            print(
                json.dumps(
                    search_memory(
                        pathlib.Path(a.mem_root),
                        a.query,
                        a.include_superseded,
                        max(1, a.limit),
                        runtime_dir=pathlib.Path(a.runtime_dir),
                    ),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            or 0
        )
    )

    p_je = sub.add_parser("daily-journal-extract")
    p_je.add_argument("--days", type=int, default=2)
    p_je.set_defaults(
        func=lambda a: (
            print(
                json.dumps(
                    extract_daily_journals(pathlib.Path(a.journals_dir) if a.journals_dir else None, a.days),
                    ensure_ascii=False,
                    indent=2,
                )
            )
            or 0
        )
    )

    p_gq = sub.add_parser("golden-check")
    p_gq.set_defaults(
        func=lambda a: (
            lambda r: (print(json.dumps(r, ensure_ascii=False, indent=2)), 0 if r["passed"] else 1)[1]
        )(run_golden_check(pathlib.Path(a.mem_root), pathlib.Path(a.runtime_dir)))
    )

    p_ga = sub.add_parser("gate-apply")
    p_ga.add_argument("--proposal", required=True)
    p_ga.add_argument("--approved", action="store_true", help="Explicit human approval for proposal-only or manual modes")
    p_ga.add_argument(
        "--force",
        action="store_true",
        help="Bypass circuit-breaker pause only (does not bypass --approved in proposal-only or manual modes)",
    )
    p_ga.add_argument("--skip-golden", action="store_true")
    p_ga.set_defaults(func=cmd_gate_apply)

    p_rb = sub.add_parser("rollback")
    p_rb.add_argument("--backup", default="latest")
    p_rb.set_defaults(func=cmd_rollback)

    p_rehash = sub.add_parser("rehash-locked", help="Recompute locked_hashes.json after manual human edit")
    p_rehash.add_argument("--rebuild-golden", action="store_true", help="Also rebuild golden_queries.json from canonical files")
    p_rehash.set_defaults(func=cmd_rehash_locked)

    p_ah = sub.add_parser("audit-health")
    p_ah.set_defaults(func=cmd_audit_health)

    args = parser.parse_args()
    resolved, err = resolve_runtime_config(args)
    if err:
        print(json.dumps({"ok": False, "error": err}, ensure_ascii=False, indent=2))
        return 2

    args.mem_root = resolved["mem_root"]
    args.runtime_dir = resolved["runtime_dir"]
    args.journals_dir = resolved["journals_dir"]
    args.lessons_file = resolved["lessons_file"]
    args.primary_agent = resolved["primary_agent"]
    args.consolidation_mode = resolved["consolidation_mode"]
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
