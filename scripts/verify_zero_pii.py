#!/usr/bin/env python3
"""Generic Zero-PII & Publication Hygiene Verifier for SSOT Memory OS packages.

This script contains ZERO private names or hardcoded user blocklists.
Use --blocklist-file <path> to supply an optional private blocklist stored outside the repository.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

TEXT_EXTENSIONS = {
    ".md",
    ".py",
    ".json",
    ".txt",
    ".sh",
    ".ps1",
    ".yml",
    ".yaml",
    ".toml",
    ".ini",
    ".cfg",
}
TEXT_BASENAMES = {"LICENSE", ".gitignore", "Dockerfile", "Makefile"}

SECRET_REGEXES = [
    ("openai_like_key", re.compile(r"sk-[A-Za-z0-9\-_]{20,}")),
    ("google_api_key", re.compile(r"AIza[0-9A-Za-z\-_]{30,}")),
    ("github_classic_token", re.compile(r"ghp_[A-Za-z0-9]{30,}")),
    ("github_pat_token", re.compile(r"github_pat_[A-Za-z0-9_]{30,}")),
    ("slack_token", re.compile(r"xox[baprs]-[A-Za-z0-9\-]{15,}")),
    ("korean_rrn", re.compile(r"\b\d{6}-[1-4]\d{6}\b")),
    ("payment_card_16", re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")),
]

LOCAL_PATH_REGEXES = [
    ("windows_user_path", re.compile(r"[A-Za-z]:\\Users\\(?!<|YOUR_|username|example|alice|bob)[A-Za-z0-9._-]+", re.IGNORECASE)),
    ("windows_user_path_fwd", re.compile(r"[A-Za-z]:/Users/(?!<|YOUR_|username|example|alice|bob)[A-Za-z0-9._-]+", re.IGNORECASE)),
    ("macos_user_path", re.compile(r"(?<![A-Za-z0-9_])/Users/(?!<|YOUR_|username|example|alice|bob)[A-Za-z0-9._-]+")),
    ("linux_home_path", re.compile(r"(?<![A-Za-z0-9_])/home/(?!<|YOUR_|username|example|alice|bob)[A-Za-z0-9._-]+")),
    ("windows_drive_path", re.compile(r"\b[D-Z]:\\(?!<|YOUR_|path\\|example\\)[A-Za-z0-9._-]+", re.IGNORECASE)),
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ALLOWED_EMAIL_DOMAINS = ("@example.com", "@example.org", "@users.noreply.github.com")

KOREAN_NO_EMDASH_PATHS = {
    "README.ko.md",
    "SKILL.md",
    "references/architecture-and-gates.md",
    "references/interview-and-platform-guide.md",
}


def is_text_candidate(path: pathlib.Path) -> bool:
    if path.name in TEXT_BASENAMES:
        return True
    return path.suffix.lower() in TEXT_EXTENSIONS


def load_blocklist(path_str: str) -> list[str]:
    if not path_str:
        return []
    p = pathlib.Path(path_str)
    if not p.exists():
        raise FileNotFoundError(f"Blocklist file not found: {p}")
    return [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#")]


def verify_directory(root: pathlib.Path, blocklist: list[str] | None = None) -> dict[str, object]:
    findings: list[str] = []
    blocklist = blocklist or []
    files_checked = 0

    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if ".git" in p.parts:
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        if "__pycache__" in p.parts or p.suffix.lower() in (".pyc", ".pyo"):
            findings.append(f"bytecode_artifact [{rel}]")
            continue
        if not is_text_candidate(p):
            continue

        files_checked += 1
        try:
            text = p.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            findings.append(f"non_utf8 [{rel}]: {exc}")
            continue

        for name, pat in SECRET_REGEXES:
            for m in pat.finditer(text):
                findings.append(f"secret_pattern:{name} [{rel}]: {m.group(0)[:24]}...")

        for name, pat in LOCAL_PATH_REGEXES:
            for m in pat.finditer(text):
                findings.append(f"local_path:{name} [{rel}]: {m.group(0)}")

        for m in EMAIL_RE.finditer(text):
            email = m.group(0).lower()
            if not any(email.endswith(dom) for dom in ALLOWED_EMAIL_DOMAINS):
                findings.append(f"real_email [{rel}]: {email}")

        if rel in KOREAN_NO_EMDASH_PATHS or rel.startswith("assets/templates/ko/"):
            if "\u2014" in text:
                findings.append(f"korean_em_dash [{rel}]")

        low = text.lower()
        for term in blocklist:
            if term.lower() in low:
                findings.append(f"blocklist_hit [{rel}]: '{term}'")

    return {
        "passed": len(findings) == 0,
        "root": str(root),
        "files_checked": files_checked,
        "findings": findings,
    }


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Generic Zero-PII & hygiene verifier")
    parser.add_argument("--root", required=True, help="Directory to audit")
    parser.add_argument("--blocklist-file", default="", help="Optional external newline-delimited blocklist file")
    args = parser.parse_args()

    root = pathlib.Path(args.root).resolve()
    if not root.exists():
        print(json.dumps({"passed": False, "error": f"Root not found: {root}"}, ensure_ascii=False))
        return 2

    try:
        extra_blocklist = load_blocklist(args.blocklist_file)
    except FileNotFoundError as exc:
        print(json.dumps({"passed": False, "error": str(exc)}, ensure_ascii=False))
        return 2

    res = verify_directory(root, extra_blocklist)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
