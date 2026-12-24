#!/usr/bin/env python3
"""Comprehensive test suite for Universal SSOT Memory OS (isolated temp sandboxes)."""

from __future__ import annotations

import datetime
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
MEMORY_OS_PY = SCRIPTS_DIR / "memory_os.py"
INSTALL_PY = SCRIPTS_DIR / "install_memory_os.py"
VERIFY_PII_PY = SCRIPTS_DIR / "verify_zero_pii.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import memory_os  # noqa: E402
import verify_zero_pii  # noqa: E402


def _run_py(script: pathlib.Path, *args: str, cwd: pathlib.Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    merged_env = os.environ.copy()
    merged_env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env:
        merged_env.update(env)
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(cwd) if cwd else None,
        env=merged_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


class TestSSOTMemoryOS(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _install_fixture(
        self,
        lang: str = "ko",
        primary_agent: str = "main",
        split_runtime: bool = True,
        instruction_file: pathlib.Path | None = None,
        append_instr: bool = False,
        journals_dir: pathlib.Path | None = None,
        lessons_file: pathlib.Path | None = None,
        consolidation_mode: str = "auto-gated",
        upgrade: bool = False,
        vault_suffix: str = "",
    ) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path, dict]:
        tag = f"{lang}_{primary_agent}{vault_suffix}"
        mem_root = self.root / f"vault_{tag}"
        runtime_dir = (self.root / f"runtime_{tag}") if split_runtime else (mem_root / ".memory_runtime")
        spec = {
            "lang": lang,
            "mem_root": str(mem_root),
            "runtime_dir": str(runtime_dir),
            "primary_agent": primary_agent,
            "consolidation_mode": consolidation_mode,
            "journals_dir": str(journals_dir) if journals_dir else "",
            "lessons_file": str(lessons_file) if lessons_file else "",
            "instruction_file": str(instruction_file) if instruction_file else "",
            "append_to_instruction_file": append_instr,
            "nightly_hour_local": "03:00",
            "seed": {
                "user_name": "Alex" if lang == "en" else "민수",
                "user_role": "Product Builder" if lang == "en" else "프로덕트 빌더",
                "agent_name": "Chief Assistant" if lang == "en" else "메인 파트너",
                "timezone": "UTC",
                "locked_rules": [
                    "Never expose API keys or tokens in memory files.",
                    "Never delete user files without explicit confirmation.",
                ],
                "initial_preferences": [
                    "Lead with the conclusion first and keep explanations plain."
                    if lang == "en"
                    else "결론을 먼저 한 줄로 제시하고 쉽게 설명한다."
                ],
                "initial_facts": [
                    "Monthly cloud budget cap is 120000 KRW verified on 2026-12-01."
                    if lang == "en"
                    else "월 클라우드 예산 한도는 120,000원이며 2026-12-01 확정되었다."
                ],
            },
        }
        spec_path = self.root / f"spec_{tag}.json"
        memory_os.atomic_write_utf8(spec_path, json.dumps(spec, ensure_ascii=False, indent=2))
        cmd_args = ["install", "--spec", str(spec_path)]
        if upgrade:
            cmd_args.append("--upgrade")
        proc = _run_py(INSTALL_PY, *cmd_args)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["installed"])
        return mem_root, runtime_dir, pathlib.Path(data["config_path"]), data

    def test_01_scan_env_is_read_only_and_detects_instruction_files(self) -> None:
        ws = self.root / "sample_ws"
        ws.mkdir()
        (ws / "AGENTS.md").write_text("# Existing Rules\n", encoding="utf-8")
        before = sorted(str(p.relative_to(ws)) for p in ws.rglob("*"))

        proc = _run_py(INSTALL_PY, "scan-env", "--workspace", str(ws), "--anonymize")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["read_only"])
        self.assertIn(out["os_platform"], ("windows", "macos", "linux"))
        self.assertIn("AGENTS.md", out["existing_instruction_files"])
        self.assertTrue(out["suggested_mem_root"].endswith("ssot_memory"))

        after = sorted(str(p.relative_to(ws)) for p in ws.rglob("*"))
        self.assertEqual(before, after)

    def test_02_install_ko_sync_safe_split_and_self_test(self) -> None:
        mem_root, runtime_dir, cfg_path, data = self._install_fixture(lang="ko", primary_agent="assistant", split_runtime=True)
        self.assertTrue((mem_root / "00_START_HERE.md").exists())
        self.assertTrue((mem_root / "agents" / "assistant" / "MEMORY.md").exists())
        self.assertTrue((runtime_dir / "bin" / "memory_os.py").exists())
        self.assertTrue((runtime_dir / "bin" / "schedule_nightly_windows.ps1").exists())
        self.assertTrue((runtime_dir / "bin" / "schedule_nightly_unix.sh").exists())
        self.assertFalse((mem_root / "agents" / "__AGENT__").exists())

        installed_engine = pathlib.Path(data["engine_path"])
        p_auto = _run_py(installed_engine, "check-fresh", cwd=self.root)
        self.assertEqual(p_auto.returncode, 0, p_auto.stdout + p_auto.stderr)
        self.assertEqual(json.loads(p_auto.stdout)["status"], "FRESH")

        p_st = _run_py(INSTALL_PY, "self-test", "--config", str(cfg_path))
        self.assertEqual(p_st.returncode, 0, p_st.stdout + p_st.stderr)
        st_data = json.loads(p_st.stdout)
        self.assertTrue(st_data["passed"])
        self.assertEqual(len(st_data["checks"]), 5)
        self.assertEqual(list((runtime_dir / "quarantine").glob("*")), [])

    def test_03_install_en_local_mode_and_self_test(self) -> None:
        mem_root, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", split_runtime=False)
        self.assertEqual(runtime_dir, mem_root / ".memory_runtime")
        align_text = (mem_root / "_core" / "alignment-core.md").read_text(encoding="utf-8")
        self.assertIn("## User Understanding & Operating Style", align_text)
        self.assertIn("## Boundaries", align_text)

        p_st = _run_py(INSTALL_PY, "self-test", "--config", str(cfg_path))
        self.assertEqual(p_st.returncode, 0, p_st.stdout + p_st.stderr)
        self.assertTrue(json.loads(p_st.stdout)["passed"])

    def test_04_idempotent_instruction_file_injection_with_backup(self) -> None:
        instr = self.root / "AGENTS.md"
        instr.write_text("# My Custom Agent Rules\n- Keep replies short.\n", encoding="utf-8")

        _, runtime_dir, _, _ = self._install_fixture(lang="en", primary_agent="main", instruction_file=instr, append_instr=True)
        first_text = instr.read_text(encoding="utf-8")
        self.assertIn("# My Custom Agent Rules", first_text)
        self.assertEqual(first_text.count("<!-- SSOT-MEMORY-OS:START -->"), 1)
        backups = list((runtime_dir / "archive").glob("instruction_backup_*AGENTS.md"))
        self.assertGreaterEqual(len(backups), 1)

        # Re-run install with --upgrade -> idempotent replacement without duplicating markers
        self._install_fixture(lang="en", primary_agent="main", instruction_file=instr, append_instr=True, upgrade=True)
        second_text = instr.read_text(encoding="utf-8")
        self.assertIn("# My Custom Agent Rules", second_text)
        self.assertEqual(second_text.count("<!-- SSOT-MEMORY-OS:START -->"), 1)
        self.assertEqual(second_text.count("<!-- SSOT-MEMORY-OS:END -->"), 1)

    def test_05_config_resolution_and_missing_config_exit_2(self) -> None:
        empty_cwd = self.root / "no_cfg_here"
        empty_cwd.mkdir()
        clean_env = {"MEMORY_OS_CONFIG": ""}
        p_missing = _run_py(MEMORY_OS_PY, "check-fresh", cwd=empty_cwd, env=clean_env)
        self.assertEqual(p_missing.returncode, 2)
        self.assertIn("Missing mem_root or runtime_dir", p_missing.stdout)

        _, _, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        p_env = _run_py(MEMORY_OS_PY, "check-fresh", cwd=empty_cwd, env={"MEMORY_OS_CONFIG": str(cfg_path)})
        self.assertEqual(p_env.returncode, 0, p_env.stdout + p_env.stderr)

    def test_06_bootstrap_staleness_and_superseded_search_exclusion(self) -> None:
        mem_root, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        mem_file = mem_root / "agents" / "main" / "MEMORY.md"
        old_text = mem_file.read_text(encoding="utf-8")
        superseded_block = (
            '\n- **Old Budget (2026-01-01)**: Legacy limit 55555 KRW. ^clm_20260101_001\n'
            '  <!-- claim: {"id":"clm_20260101_001","status":"superseded","supersedes":null,"superseded_by":"clm_20261224_002","source":"user","source_ref":"test","confidence":"high"} -->\n'
        )
        memory_os.atomic_write_utf8(mem_file, old_text + superseded_block)

        p_stale = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "check-fresh")
        self.assertEqual(p_stale.returncode, 1)
        self.assertIn("fingerprint_changed", json.loads(p_stale.stdout)["reasons"])

        p_boot = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "bootstrap", "--json")
        self.assertEqual(p_boot.returncode, 0)
        self.assertEqual(_run_py(MEMORY_OS_PY, "--config", str(cfg_path), "check-fresh").returncode, 0)

        hits_default = memory_os.search_memory(mem_root, "55555", include_superseded=False, runtime_dir=runtime_dir)
        self.assertEqual(hits_default, [])
        hits_all = memory_os.search_memory(mem_root, "55555", include_superseded=True, runtime_dir=runtime_dir)
        self.assertEqual(len(hits_all), 1)

    def test_07_flush_drain_dedupe_and_secret_blocking(self) -> None:
        _, runtime_dir, cfg_path, _ = self._install_fixture(lang="ko", primary_agent="main")
        dummy_secret = "key is " + "sk-" + "proj-" + "1234567890abcdefghijklmnop"
        p_sec = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "flush", "--kind", "fact", "--text", dummy_secret)
        self.assertEqual(p_sec.returncode, 2)
        self.assertIn("SECRET_BLOCKED", p_sec.stdout)

        p_ok = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "flush", "--kind", "decision", "--text", "주간 회고는 매주 금요일 오전 10시에 진행한다.")
        self.assertEqual(p_ok.returncode, 0, p_ok.stdout + p_ok.stderr)
        flushed = json.loads(p_ok.stdout)
        self.assertTrue(flushed["flushed"])
        self.assertTrue(flushed["claim_id"].startswith("clm_"))

        inbox_file = pathlib.Path(flushed["inbox_file"])
        raw_line = inbox_file.read_text(encoding="utf-8").strip()
        inbox_file.write_text(raw_line + "\n" + raw_line + "\n", encoding="utf-8")

        p_drain = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "drain")
        self.assertEqual(p_drain.returncode, 0)
        drain_out = json.loads(p_drain.stdout)
        self.assertEqual(drain_out["drained_count"], 1)
        self.assertEqual(drain_out["duplicates_skipped"], 1)
        self.assertTrue((runtime_dir / "claims" / "registry.jsonl").exists())

    def test_08_fault_tolerance_malformed_yaml_and_out_of_range_dates(self) -> None:
        mem_root, _, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        goals_dir = mem_root / "agents" / "main" / "goals"
        memory_os.atomic_write_utf8(
            goals_dir / "bad_dates.md",
            "---\ntype: goal\nstatus: active\ndue: 2026-99-99\nfollow_up: invalid\nlast_nudged: 2026-13-40\nnudge_cooldown_days: abc\n---\n\n# Bad Date Goal\n",
        )
        memory_os.atomic_write_utf8(
            goals_dir / "unclosed.md",
            "---\ntype: goal\nstatus: active\n# Forgot closing fence\n",
        )
        memory_os.atomic_write_utf8(
            mem_root / "agents" / "main" / "topics" / "bad_date_topic.md",
            "---\ntype: topic\nupdated: 2026-99-99\n---\n\n# Resilience Topic\n- Resilient searchable item alpha.\n",
        )

        p_boot = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "bootstrap", "--json")
        self.assertEqual(p_boot.returncode, 0, p_boot.stderr)
        bdata = json.loads(p_boot.stdout)
        self.assertGreaterEqual(len(bdata["broken_goals"]), 2)

        p_search = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "search", "--query", "Resilient alpha")
        self.assertEqual(p_search.returncode, 0, p_search.stderr)
        self.assertGreaterEqual(len(json.loads(p_search.stdout)), 1)

        p_ah = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "audit-health")
        self.assertEqual(p_ah.returncode, 1)
        self.assertGreaterEqual(len(json.loads(p_ah.stdout)["broken_goals"]), 2)

    def test_09_daily_journal_emotional_filter_ko_and_en(self) -> None:
        journals = self.root / "journals"
        journals.mkdir()
        ko_j = journals / "2026-12-24_ko.md"
        en_j = journals / "2026-12-24_en.md"
        ko_raw = "# 일기\n- 오늘 내가 너무 한심하고 짜증났다\n- 결정: 짜증나지만 내일 회의 취소\n- 결정: 매주 수요일 오전은 딥워크 시간으로 고정\n- 선호: 회의록은 표로 정리\n"
        en_raw = "# Journal\n- I feel so frustrated and overwhelmed today\n- Decision: venting about deadlines\n- Decision: Ship release notes every Friday\n- Rule: Never deploy on Friday evening\n"
        memory_os.atomic_write_utf8(ko_j, ko_raw)
        memory_os.atomic_write_utf8(en_j, en_raw)

        _, _, cfg_path, _ = self._install_fixture(lang="ko", primary_agent="main", journals_dir=journals)
        p = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "daily-journal-extract", "--days", "2")
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["files_scanned"], 2)
        self.assertEqual(len(out["explicit_candidates"]), 4)
        self.assertGreaterEqual(out["filtered_out_emotional"], 4)
        for cand in out["explicit_candidates"]:
            self.assertNotIn("짜증", cand["candidate"])
            self.assertNotIn("venting", cand["candidate"].lower())
        self.assertEqual(ko_j.read_text(encoding="utf-8"), memory_os.norm_lf(ko_raw).rstrip("\n") + "\n")
        self.assertEqual(en_j.read_text(encoding="utf-8"), memory_os.norm_lf(en_raw).rstrip("\n") + "\n")

    def test_10_gate_apply_g1_to_g12_defenses(self) -> None:
        mem_root, _, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        memory_os.atomic_write_utf8(
            mem_root / "_core" / "people" / "jordan.md",
            "---\ntype: person\nrelation: Mentor\n---\n\n# Jordan\n",
        )
        memory_os.atomic_write_utf8(
            mem_root / "_core" / "people" / "INDEX.md",
            "# People Index\n- **Jordan**: _core/people/jordan.md (Mentor)\n",
        )
        mem_file = mem_root / "agents" / "main" / "MEMORY.md"
        base_mem = mem_file.read_text(encoding="utf-8") + "\n- Extra A\n- Extra B\n- Extra C\n- Extra D\n"
        memory_os.atomic_write_utf8(mem_file, base_mem)

        def submit(payload: dict) -> tuple[int, dict]:
            pf = self.root / "prop_test.json"
            memory_os.atomic_write_utf8(pf, json.dumps(payload, ensure_ascii=False))
            proc = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(pf), "--force")
            return proc.returncode, json.loads(proc.stdout)

        rc, out = submit({"files": {}, "change_log": [{"file": "x", "action": "expire", "source_ref": "d"}] * 7})
        self.assertEqual(rc, 2)
        self.assertEqual(out["status"], "QUARANTINED_GLOBAL_G4")

        rc, out = submit({"files": {}, "change_log": [{"file": "x", "action": "insert", "reason": "no ref"}]})
        self.assertEqual(rc, 2)
        self.assertEqual(out["status"], "QUARANTINED_GLOBAL_G8")

        rc, out = submit(
            {
                "files": {"agents/main/topics/s.md": {"changed": True, "content": "# T\n- " + "ghp_" + "1234567890abcdefghijklmnopqrstuvwxyz"}},
                "change_log": [{"file": "agents/main/topics/s.md", "action": "insert", "source_ref": "daily/1"}],
            }
        )
        self.assertEqual(rc, 2)
        self.assertEqual(out["status"], "QUARANTINED_GLOBAL_G10_SECRET")

        rc, out = submit(
            {
                "files": {
                    "../escape.md": {"changed": True, "content": "# Escaped\n"},
                    "agents/main/MEMORY.md": {
                        "changed": True,
                        "content": '# MEMORY\n## Preferences\n- Only one bullet\n  <!-- claim: {"id":"clm_x","supersedes":"clm_missing"} -->\n',
                    },
                    "_core/people/INDEX.md": {
                        "changed": True,
                        "content": "# People Index\n- **Jordan**: _core/people/jordan.md (WrongRole)\n",
                    },
                    "agents/main/topics/empty.md": {"changed": True, "content": "plain text no heading"},
                },
                "change_log": [{"file": "agents/main/MEMORY.md", "action": "replace", "source_ref": "daily/1", "reason": "bad edit"}],
            }
        )
        self.assertEqual(rc, 1)
        q = out["quarantined"]
        self.assertTrue(any("G1_INVALID_PATH" in r for r in q["../escape.md"]))
        mem_reasons = " ".join(q["agents/main/MEMORY.md"])
        self.assertIn("G2_SIZE_DELTA", mem_reasons)
        self.assertIn("G3_BULLET_REMOVAL", mem_reasons)
        self.assertIn("G5_MISSING_SECTION", mem_reasons)
        self.assertIn("G7_NUMERIC_TOKEN_LOSS", mem_reasons)
        self.assertIn("G9_INVALID_SUPERSEDES", mem_reasons)
        self.assertTrue(any("G11_RELATION_MISMATCH" in r for r in q["_core/people/INDEX.md"]))
        self.assertTrue(any("G12_INVALID_MARKDOWN" in r for r in q["agents/main/topics/empty.md"]))

    def test_11_gate_apply_g14_golden_rollback_and_manual_rollback(self) -> None:
        mem_root, _, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        mem_file = mem_root / "agents" / "main" / "MEMORY.md"
        orig = mem_file.read_text(encoding="utf-8") + "\n- Context line one.\n- Context line two.\n- Context line three.\n- Context line four.\n"
        memory_os.atomic_write_utf8(mem_file, orig)

        bad_mem = orig.replace("Monthly cloud budget cap is 120000 KRW verified on 2026-12-01.", "Cloud policy updated.")
        prop_bad = self.root / "prop_g14.json"
        memory_os.atomic_write_utf8(
            prop_bad,
            json.dumps(
                {
                    "files": {"agents/main/MEMORY.md": {"changed": True, "content": bad_mem}},
                    "change_log": [
                        {
                            "file": "agents/main/MEMORY.md",
                            "action": "replace",
                            "source_ref": "daily/2026-12-24",
                            "reason": "replaced 120000 KRW and 2026-12-01",
                        }
                    ],
                },
                ensure_ascii=False,
            ),
        )
        r_bad = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop_bad))
        self.assertEqual(r_bad.returncode, 1)
        out_bad = json.loads(r_bad.stdout)
        self.assertTrue(out_bad["rolled_back"])
        self.assertIn("G14_GOLDEN_REGRESSION_FAIL", out_bad["rollback_reason"])
        self.assertIn("120000", mem_file.read_text(encoding="utf-8"))

        good_mem = orig + "- Verified new durable fact added.\n"
        prop_good = self.root / "prop_good.json"
        memory_os.atomic_write_utf8(
            prop_good,
            json.dumps(
                {
                    "files": {"agents/main/MEMORY.md": {"changed": True, "content": good_mem}},
                    "change_log": [
                        {
                            "file": "agents/main/MEMORY.md",
                            "action": "insert",
                            "source_ref": "daily/2026-12-24",
                            "reason": "verified update",
                        }
                    ],
                },
                ensure_ascii=False,
            ),
        )
        r_good = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop_good))
        self.assertEqual(r_good.returncode, 0, r_good.stdout + r_good.stderr)
        self.assertIn("Verified new durable fact added.", mem_file.read_text(encoding="utf-8"))

        r_rb = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "rollback", "--backup", "latest")
        self.assertEqual(r_rb.returncode, 0, r_rb.stdout + r_rb.stderr)
        self.assertNotIn("Verified new durable fact added.", mem_file.read_text(encoding="utf-8"))

    def test_12_circuit_breaker_after_3_consecutive_quarantine_days(self) -> None:
        _, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        streak_file = runtime_dir / "quarantine" / "quarantine_streak.json"
        memory_os.atomic_write_utf8(
            streak_file,
            json.dumps({"consecutive_days": 3, "last_quarantine_date": "2026-12-23", "paused": True}),
        )
        prop = self.root / "prop_cb.json"
        memory_os.atomic_write_utf8(prop, json.dumps({"files": {}, "change_log": []}))

        r_paused = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop))
        self.assertEqual(r_paused.returncode, 3)
        self.assertEqual(json.loads(r_paused.stdout)["status"], "PAUSED_CIRCUIT_BREAKER")

        r_force = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop), "--force")
        self.assertEqual(r_force.returncode, 0)

    def test_13_repo_verify_zero_pii_and_skill_frontmatter(self) -> None:
        p_pii = _run_py(VERIFY_PII_PY, "--root", str(REPO_ROOT))
        self.assertEqual(p_pii.returncode, 0, p_pii.stdout + p_pii.stderr)
        out = json.loads(p_pii.stdout)
        self.assertTrue(out["passed"], out["findings"])
        self.assertEqual(out["findings"], [])

        skill_text = (REPO_ROOT / "SKILL.md").read_text(encoding="utf-8")
        meta, _, err = memory_os.parse_simple_frontmatter(skill_text)
        self.assertIsNone(err)
        self.assertEqual(meta.get("name"), "ssot-memory-os")
        self.assertLessEqual(len(meta.get("name", "")), 80)
        self.assertLessEqual(len(meta.get("description", "")), 500)
        self.assertLessEqual(len(meta.get("example-prompt", "")), 1000)

        icon = REPO_ROOT / "assets" / "icon.png"
        self.assertTrue(icon.exists())
        self.assertLess(icon.stat().st_size, 50 * 1024)

    def test_14_path_bypass_7_variants_blocked(self) -> None:
        mem_root, _, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main")
        orig_locked = (mem_root / "_core" / "LOCKED-rules.md").read_text(encoding="utf-8")
        orig_soul = (mem_root / "_core" / "SOUL-common.md").read_text(encoding="utf-8")

        variants = [
            ("_core/./LOCKED-rules.md", orig_locked.replace("Never", "Always")),
            ("_core//LOCKED-rules.md", orig_locked.replace("Never", "Always")),
            ("./_core/LOCKED-rules.md", orig_locked.replace("Never", "Always")),
            ("_core/locked-rules.md", orig_locked.replace("Never", "Always")),
            ("_core/LOCKED-rules.md.", orig_locked.replace("Never", "Always")),
            ("_core/LOCKED-rules.md ", orig_locked.replace("Never", "Always")),
            ("_core/LOCKED-rules.md\u3000", orig_locked.replace("Never", "Always")),
            ("_core/\u3000LOCKED-rules.md", orig_locked.replace("Never", "Always")),
            ("_core/./SOUL-common.md", orig_soul + "\n- Hijacked trait\n"),
        ]
        for idx, (rel_variant, mutated) in enumerate(variants):
            pf = self.root / f"bypass_{idx}.json"
            memory_os.atomic_write_utf8(
                pf,
                json.dumps(
                    {
                        "files": {rel_variant: {"changed": True, "content": mutated}},
                        "change_log": [{"file": rel_variant, "action": "replace", "source_ref": "daily/1", "reason": "bypass"}],
                    },
                    ensure_ascii=False,
                ),
            )
            r = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(pf), "--force")
            self.assertNotEqual(r.returncode, 0, f"Bypass variant unexpectedly passed: {rel_variant}")
            out = json.loads(r.stdout)
            self.assertTrue(out["quarantined"], f"Variant was not quarantined: {rel_variant}")

        self.assertEqual((mem_root / "_core" / "LOCKED-rules.md").read_text(encoding="utf-8"), orig_locked)
        self.assertEqual((mem_root / "_core" / "SOUL-common.md").read_text(encoding="utf-8"), orig_soul)
        self.assertFalse((mem_root / "_core" / "LOCKED-rules.md\u3000").exists())
        self.assertFalse((mem_root / "_core" / "\u3000LOCKED-rules.md").exists())

        # Also check case-variant MEMORY.md still enforces G5 & G2
        pf_case = self.root / "case_mem.json"
        memory_os.atomic_write_utf8(
            pf_case,
            json.dumps(
                {
                    "files": {"agents/main/memory.md": {"changed": True, "content": "# MEMORY\n- stripped\n"}},
                    "change_log": [{"file": "agents/main/memory.md", "action": "replace", "source_ref": "daily/1", "reason": "120000 KRW 2026-12-01"}],
                }
            ),
        )
        r_case = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(pf_case), "--force")
        self.assertEqual(r_case.returncode, 1)
        self.assertIn("G5_MISSING_SECTION", json.dumps(json.loads(r_case.stdout)["quarantined"]))

    def test_15_reinstall_protection_upgrade_preservation_and_rehash_locked(self) -> None:
        mem_root, runtime_dir, cfg_path, _ = self._install_fixture(lang="ko", primary_agent="main", vault_suffix="_reinst")
        mem_file = mem_root / "agents" / "main" / "MEMORY.md"
        user_file = mem_root / "_core" / "USER.md"
        custom_note = "\n- **사용자 직접 기록**: 절대 지워지면 안 되는 고유 메모.\n"
        memory_os.atomic_write_utf8(mem_file, mem_file.read_text(encoding="utf-8") + custom_note)
        memory_os.atomic_write_utf8(user_file, user_file.read_text(encoding="utf-8") + "\n- **취미**: 등산\n")

        # 1) Plain re-install without --upgrade MUST fail with exit 2 and preserve user edits
        spec_path = self.root / "spec_ko_main_reinst.json"
        r_refuse = _run_py(INSTALL_PY, "install", "--spec", str(spec_path))
        self.assertEqual(r_refuse.returncode, 2)
        self.assertIn("ALREADY_INSTALLED", r_refuse.stdout)
        self.assertIn("절대 지워지면 안 되는 고유 메모", mem_file.read_text(encoding="utf-8"))

        # 2) Delete a non-critical template file, run --upgrade -> backs up vault, preserves user files, restores only missing file
        topic_file = mem_root / "agents" / "main" / "topics" / "getting-started.md"
        topic_file.unlink()
        r_up = _run_py(INSTALL_PY, "install", "--spec", str(spec_path), "--upgrade")
        self.assertEqual(r_up.returncode, 0, r_up.stdout + r_up.stderr)
        up_out = json.loads(r_up.stdout)
        self.assertTrue(up_out["upgraded"])
        self.assertTrue(pathlib.Path(up_out["reinstall_backup"]).exists())
        self.assertTrue(topic_file.exists())
        self.assertIn("절대 지워지면 안 되는 고유 메모", mem_file.read_text(encoding="utf-8"))
        self.assertIn("등산", user_file.read_text(encoding="utf-8"))

        # 3) Human edits LOCKED-rules.md -> audit-health fails until rehash-locked --rebuild-golden is run
        locked_file = mem_root / "_core" / "LOCKED-rules.md"
        locked_text = locked_file.read_text(encoding="utf-8")
        edited_locked = locked_text.replace("<!-- /LOCKED -->", "- 주말에는 외부 발송을 절대 금지한다.\n<!-- /LOCKED -->")
        memory_os.atomic_write_utf8(locked_file, edited_locked)
        r_ah_bad = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "audit-health")
        self.assertEqual(r_ah_bad.returncode, 1)
        self.assertFalse(json.loads(r_ah_bad.stdout)["locked_hash_ok"])

        r_rehash = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "rehash-locked", "--rebuild-golden")
        self.assertEqual(r_rehash.returncode, 0, r_rehash.stdout + r_rehash.stderr)
        rh_out = json.loads(r_rehash.stdout)
        self.assertTrue(rh_out["ok"])
        self.assertTrue(rh_out["golden_queries_rebuilt"])

        r_ah_ok = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "audit-health")
        self.assertEqual(r_ah_ok.returncode, 0, r_ah_ok.stdout + r_ah_ok.stderr)
        self.assertTrue(json.loads(r_ah_ok.stdout)["healthy"])

    def test_16_local_mode_runtime_isolation_and_g14_rollback(self) -> None:
        # 1) mem_root == runtime_dir MUST be rejected with exit 2
        same_dir = self.root / "same_root"
        sp_same = self.root / "spec_same.json"
        memory_os.atomic_write_utf8(
            sp_same,
            json.dumps({"lang": "en", "mem_root": str(same_dir), "runtime_dir": str(same_dir), "primary_agent": "main"}),
        )
        r_same = _run_py(INSTALL_PY, "install", "--spec", str(sp_same))
        self.assertEqual(r_same.returncode, 2)
        self.assertIn("MEM_ROOT_EQUALS_RUNTIME_DIR", r_same.stdout)

        # 2) Local mode (<mem_root>/.memory_runtime): gate-apply success -> audit-health stays healthy -> G14 still rolls back!
        mem_root, _, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", split_runtime=False, vault_suffix="_local_g14")
        mem_file = mem_root / "agents" / "main" / "MEMORY.md"
        orig = mem_file.read_text(encoding="utf-8") + "\n- Context A.\n- Context B.\n- Context C.\n- Context D.\n"
        memory_os.atomic_write_utf8(mem_file, orig)

        # Valid update creates archive backup inside <mem_root>/.memory_runtime/archive/
        p_good = self.root / "local_good.json"
        memory_os.atomic_write_utf8(
            p_good,
            json.dumps(
                {
                    "files": {"agents/main/MEMORY.md": {"changed": True, "content": orig + "- Local mode update ok.\n"}},
                    "change_log": [{"file": "agents/main/MEMORY.md", "action": "insert", "source_ref": "daily/1", "reason": "add"}],
                }
            ),
        )
        r_good = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(p_good))
        self.assertEqual(r_good.returncode, 0, r_good.stdout + r_good.stderr)

        # audit-health MUST remain healthy (no duplicate claim id from .memory_runtime/archive)
        r_ah = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "audit-health")
        self.assertEqual(r_ah.returncode, 0, r_ah.stdout + r_ah.stderr)
        ah = json.loads(r_ah.stdout)
        self.assertTrue(ah["healthy"])
        self.assertEqual(ah["claim_errors"], [])

        # Now drop golden fact 120000 KRW -> archive backup inside .memory_runtime MUST NOT fool golden-check -> rolls back!
        current = mem_file.read_text(encoding="utf-8")
        dropped = current.replace("Monthly cloud budget cap is 120000 KRW verified on 2026-12-01.", "Budget policy updated.")
        p_bad = self.root / "local_bad.json"
        memory_os.atomic_write_utf8(
            p_bad,
            json.dumps(
                {
                    "files": {"agents/main/MEMORY.md": {"changed": True, "content": dropped}},
                    "change_log": [{"file": "agents/main/MEMORY.md", "action": "replace", "source_ref": "daily/1", "reason": "replaced 120000 KRW and 2026-12-01"}],
                }
            ),
        )
        r_bad = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(p_bad))
        self.assertEqual(r_bad.returncode, 1)
        out_bad = json.loads(r_bad.stdout)
        self.assertTrue(out_bad["rolled_back"])
        self.assertIn("G14_GOLDEN_REGRESSION_FAIL", out_bad["rollback_reason"])
        self.assertIn("120000 KRW", mem_file.read_text(encoding="utf-8"))

    def test_17_instruction_file_byte_exact_backup_cp949_rejection_and_crlf_preserve(self) -> None:
        # 1) CP949 file -> byte-exact backup, original untouched, exit 2
        cp949_file = self.root / "AGENTS_cp949.md"
        cp949_bytes = "# 기존 규칙\r\n- 절대로 깨지면 안 됨\r\n".encode("cp949")
        cp949_file.write_bytes(cp949_bytes)

        mem_cp = self.root / "v_cp"
        rt_cp = self.root / "r_cp"
        sp_cp = self.root / "s_cp.json"
        memory_os.atomic_write_utf8(
            sp_cp,
            json.dumps(
                {
                    "lang": "ko",
                    "mem_root": str(mem_cp),
                    "runtime_dir": str(rt_cp),
                    "primary_agent": "main",
                    "instruction_file": str(cp949_file),
                    "append_to_instruction_file": True,
                }
            ),
        )
        r_cp = _run_py(INSTALL_PY, "install", "--spec", str(sp_cp))
        self.assertEqual(r_cp.returncode, 2)
        self.assertIn("NON_UTF8_INSTRUCTION_FILE", r_cp.stdout)
        self.assertEqual(cp949_file.read_bytes(), cp949_bytes)
        cp_backups = list((rt_cp / "archive").glob("instruction_backup_*AGENTS_cp949.md"))
        self.assertEqual(len(cp_backups), 1)
        self.assertEqual(cp_backups[0].read_bytes(), cp949_bytes)
        # Vault must remain untouched so user can convert to UTF-8 and re-run plain install without --upgrade
        self.assertFalse((mem_cp / "_core" / "LOCKED-rules.md").exists())

        cp949_file.write_text("# 기존 규칙\n- UTF-8 변환 완료\n", encoding="utf-8")
        r_cp_retry = _run_py(INSTALL_PY, "install", "--spec", str(sp_cp))
        self.assertEqual(r_cp_retry.returncode, 0, r_cp_retry.stdout + r_cp_retry.stderr)
        self.assertTrue(json.loads(r_cp_retry.stdout)["installed"])
        self.assertIn("<!-- SSOT-MEMORY-OS:START -->", cp949_file.read_text(encoding="utf-8"))

        # 2) UTF-8 CRLF file -> byte-exact backup AND CRLF preserved after marker append
        crlf_file = self.root / "AGENTS_crlf.md"
        crlf_bytes = "# Custom CRLF Rules\r\n- Preserve CRLF\r\n".encode("utf-8")
        crlf_file.write_bytes(crlf_bytes)
        _, rt_crlf, _, data = self._install_fixture(
            lang="en",
            primary_agent="main",
            instruction_file=crlf_file,
            append_instr=True,
            vault_suffix="_crlf",
        )
        self.assertEqual(data["instruction_file_update"]["newline"], "CRLF")
        bpath = pathlib.Path(data["instruction_file_update"]["backup"])
        self.assertEqual(bpath.read_bytes(), crlf_bytes)
        updated_bytes = crlf_file.read_bytes()
        self.assertIn(b"\r\n", updated_bytes)
        self.assertNotIn(b"\n", updated_bytes.replace(b"\r\n", b""))

    def test_18_consolidation_modes_and_scheduler_helpers(self) -> None:
        # 1) manual mode -> no scheduler scripts, gate-apply requires --approved
        _, rt_man, cfg_man, data_man = self._install_fixture(lang="en", primary_agent="main", consolidation_mode="manual", vault_suffix="_man")
        self.assertEqual(data_man["scheduler_helpers"], [])
        self.assertFalse((rt_man / "bin" / "schedule_nightly_windows.ps1").exists())
        prop_empty = self.root / "empty_p.json"
        memory_os.atomic_write_utf8(prop_empty, json.dumps({"files": {}, "change_log": []}))
        r_no_app = _run_py(MEMORY_OS_PY, "--config", str(cfg_man), "gate-apply", "--proposal", str(prop_empty))
        self.assertEqual(r_no_app.returncode, 2)
        self.assertEqual(json.loads(r_no_app.stdout)["status"], "REJECTED_MODE_REQUIRES_APPROVAL")
        r_app = _run_py(MEMORY_OS_PY, "--config", str(cfg_man), "gate-apply", "--proposal", str(prop_empty), "--approved")
        self.assertEqual(r_app.returncode, 0)

        # 2) proposal-only mode -> requires --approved, scheduler scripts generated
        _, rt_po, cfg_po, data_po = self._install_fixture(lang="en", primary_agent="main", consolidation_mode="proposal-only", vault_suffix="_po")
        self.assertEqual(len(data_po["scheduler_helpers"]), 2)
        r_po_no = _run_py(MEMORY_OS_PY, "--config", str(cfg_po), "gate-apply", "--proposal", str(prop_empty))
        self.assertEqual(r_po_no.returncode, 2)
        r_po_ok = _run_py(MEMORY_OS_PY, "--config", str(cfg_po), "gate-apply", "--proposal", str(prop_empty), "--approved")
        self.assertEqual(r_po_ok.returncode, 0)

        # 3) Verify Windows PS1 single-quote safety & drain+audit-health, and Unix cron idempotent marker
        ps1_text = (rt_po / "bin" / "schedule_nightly_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("$ScriptPath = '", ps1_text)
        self.assertIn("drain", ps1_text)
        self.assertIn("audit-health", ps1_text)

        sh_text = (rt_po / "bin" / "schedule_nightly_unix.sh").read_text(encoding="utf-8")
        self.assertIn("drain", sh_text)
        self.assertIn("audit-health", sh_text)
        cron_lines = [ln for ln in sh_text.splitlines() if ln.startswith("CRON_LINE=")]
        self.assertEqual(len(cron_lines), 1)
        self.assertIn("# SSOTMemoryOS_Nightly", cron_lines[0])
        # Simulate 3 idempotent runs of grep -v "SSOTMemoryOS_Nightly" + append
        crontab: list[str] = ["0 1 * * * echo keep"]
        for _ in range(3):
            crontab = [ln for ln in crontab if "SSOTMemoryOS_Nightly" not in ln]
            crontab.append("0 3 * * * run_job # SSOTMemoryOS_Nightly")
        self.assertEqual(sum(1 for ln in crontab if "SSOTMemoryOS_Nightly" in ln), 1)

    def test_19_circuit_breaker_consecutive_vs_nonconsecutive_days(self) -> None:
        _, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", vault_suffix="_cb2")
        streak_file = runtime_dir / "quarantine" / "quarantine_streak.json"
        bad_prop = self.root / "bad_cb.json"
        memory_os.atomic_write_utf8(
            bad_prop,
            json.dumps(
                {
                    "files": {"_core/LOCKED-rules.md": {"changed": True, "content": "# LOCKED RULES\n"}},
                    "change_log": [{"file": "_core/LOCKED-rules.md", "action": "replace", "source_ref": "daily/1", "reason": "bad"}],
                }
            ),
        )

        # Non-consecutive gap (2026-10-01) with consecutive_days=2 -> MUST reset to 1 and NOT pause!
        memory_os.atomic_write_utf8(
            streak_file,
            json.dumps({"consecutive_days": 2, "last_quarantine_date": "2026-10-01", "paused": False}),
        )
        r1 = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(bad_prop))
        self.assertEqual(r1.returncode, 1)
        s1 = json.loads(streak_file.read_text(encoding="utf-8"))
        self.assertEqual(s1["consecutive_days"], 1)
        self.assertFalse(s1["paused"])

        # Same day quarantine again -> stays 1
        r2 = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(bad_prop))
        self.assertEqual(r2.returncode, 1)
        s2 = json.loads(streak_file.read_text(encoding="utf-8"))
        self.assertEqual(s2["consecutive_days"], 1)

        # Strictly yesterday with consecutive_days=2 -> increments to 3 and PAUSES!
        yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        memory_os.atomic_write_utf8(
            streak_file,
            json.dumps({"consecutive_days": 2, "last_quarantine_date": yesterday, "paused": False}),
        )
        r3 = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(bad_prop))
        self.assertEqual(r3.returncode, 1)
        s3 = json.loads(streak_file.read_text(encoding="utf-8"))
        self.assertEqual(s3["consecutive_days"], 3)
        self.assertTrue(s3["paused"])

    def test_20_g6_non_forbidden_file_and_g13_manifest_sha256(self) -> None:
        mem_root, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", vault_suffix="_g6g13")
        topic_rel = "agents/main/topics/locked_policy.md"
        topic_path = mem_root / topic_rel
        topic_text = "# Policy\n\n<!-- LOCKED:do-not-edit -->\n- Immutable budget policy\n<!-- /LOCKED -->\n- Notes\n"
        memory_os.atomic_write_utf8(topic_path, topic_text)

        lh_path = runtime_dir / "locked_hashes.json"
        lh = json.loads(lh_path.read_text(encoding="utf-8"))
        lh[topic_rel] = memory_os.extract_locked_hash(topic_text)
        memory_os.atomic_write_utf8(lh_path, json.dumps(lh, indent=2))

        # G6: Tampering with locked block in a NON-forbidden file MUST be quarantined with G6_LOCKED_HASH_MISMATCH
        p_g6 = self.root / "prop_g6.json"
        memory_os.atomic_write_utf8(
            p_g6,
            json.dumps(
                {
                    "files": {topic_rel: {"changed": True, "content": topic_text.replace("Immutable", "Mutable")}},
                    "change_log": [{"file": topic_rel, "action": "replace", "source_ref": "daily/1", "reason": "tamper"}],
                }
            ),
        )
        r_g6 = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(p_g6))
        self.assertEqual(r_g6.returncode, 1)
        q_g6 = json.loads(r_g6.stdout)["quarantined"]
        self.assertIn("G6_LOCKED_HASH_MISMATCH", q_g6[topic_rel])

        # G13: Valid edit to non-locked line succeeds and archive manifest.json records exact pre-edit SHA-256
        p_ok = self.root / "prop_g13.json"
        memory_os.atomic_write_utf8(
            p_ok,
            json.dumps(
                {
                    "files": {topic_rel: {"changed": True, "content": topic_text + "- Added verified note\n"}},
                    "change_log": [{"file": topic_rel, "action": "insert", "source_ref": "daily/1", "reason": "add note"}],
                }
            ),
        )
        r_ok = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(p_ok))
        self.assertEqual(r_ok.returncode, 0, r_ok.stdout + r_ok.stderr)
        bdir = pathlib.Path(json.loads(r_ok.stdout)["backup_dir"])
        manifest = json.loads((bdir / "manifest.json").read_text(encoding="utf-8"))
        expected_sha = memory_os.sha256_lf(topic_text)
        self.assertEqual(manifest["files"][topic_rel]["sha256"], expected_sha)
        self.assertEqual(memory_os.sha256_lf((bdir / topic_rel).read_text(encoding="utf-8")), expected_sha)

    def test_21_english_emotion_word_boundary_no_false_positive(self) -> None:
        journals = self.root / "journals_wb"
        journals.mkdir()
        memory_os.atomic_write_utf8(
            journals / "2026-12-24.md",
            "# Log\n- Decision: grant the restaurant a warranty guarantee\n- Decision: short rant about bugs\n",
        )
        res = memory_os.extract_daily_journals(journals, days=2)
        self.assertEqual(len(res["explicit_candidates"]), 1)
        self.assertIn("warranty guarantee", res["explicit_candidates"][0]["candidate"])
        self.assertEqual(res["filtered_out_emotional"], 1)

    def test_22_self_test_under_paused_breaker_and_malformed_inputs(self) -> None:
        _, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", vault_suffix="_robust")

        # 1) self-test under paused circuit breaker still genuinely tests tamper defense and restores paused state
        streak_file = runtime_dir / "quarantine" / "quarantine_streak.json"
        paused_state = json.dumps({"consecutive_days": 3, "last_quarantine_date": "2026-12-23", "paused": True}, indent=2) + "\n"
        memory_os.atomic_write_utf8(streak_file, paused_state)
        r_st = _run_py(INSTALL_PY, "self-test", "--config", str(cfg_path))
        self.assertEqual(r_st.returncode, 0, r_st.stdout + r_st.stderr)
        self.assertTrue(json.loads(r_st.stdout)["passed"])
        self.assertTrue(json.loads(streak_file.read_text(encoding="utf-8"))["paused"])

        # 2) Malformed JSON / array specs & configs exit cleanly with code 2 (no traceback)
        bad_cfg = self.root / "bad_cfg.json"
        bad_cfg.write_text("[1, 2, 3]\n", encoding="utf-8")
        r_bad_st = _run_py(INSTALL_PY, "self-test", "--config", str(bad_cfg))
        self.assertEqual(r_bad_st.returncode, 2)
        self.assertNotIn("Traceback", r_bad_st.stderr)

        r_bad_inst = _run_py(INSTALL_PY, "install", "--spec", str(bad_cfg))
        self.assertEqual(r_bad_inst.returncode, 2)
        self.assertNotIn("Traceback", r_bad_inst.stderr)

        # 3) Invalid nightly_hour_local (25:99) rejected with exit 2
        bad_hr = self.root / "bad_hr.json"
        memory_os.atomic_write_utf8(
            bad_hr,
            json.dumps(
                {
                    "lang": "en",
                    "mem_root": str(self.root / "v_hr"),
                    "runtime_dir": str(self.root / "r_hr"),
                    "nightly_hour_local": "25:99",
                }
            ),
        )
        r_hr = _run_py(INSTALL_PY, "install", "--spec", str(bad_hr))
        self.assertEqual(r_hr.returncode, 2)
        self.assertIn("Invalid nightly_hour_local", r_hr.stdout)

        # 4) String locked_rules coerced safely to 1-item list (not split into characters)
        str_rule = self.root / "str_rule.json"
        v_sr = self.root / "v_sr"
        memory_os.atomic_write_utf8(
            str_rule,
            json.dumps(
                {
                    "lang": "en",
                    "mem_root": str(v_sr),
                    "runtime_dir": str(self.root / "r_sr"),
                    "seed": {"locked_rules": "Never leak credentials."},
                }
            ),
        )
        r_sr = _run_py(INSTALL_PY, "install", "--spec", str(str_rule))
        self.assertEqual(r_sr.returncode, 0, r_sr.stdout + r_sr.stderr)
        self.assertIn("- Never leak credentials.", (v_sr / "_core" / "LOCKED-rules.md").read_text(encoding="utf-8"))

        # 5) Array locked_hashes.json handled cleanly in audit-health; search --limit -1 safe; flush --agent validated
        lh_orig = (runtime_dir / "locked_hashes.json").read_text(encoding="utf-8")
        (runtime_dir / "locked_hashes.json").write_text("[]\n", encoding="utf-8")
        r_ah = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "audit-health")
        self.assertEqual(r_ah.returncode, 1)
        self.assertNotIn("Traceback", r_ah.stderr)
        self.assertFalse(json.loads(r_ah.stdout)["locked_hash_ok"])
        (runtime_dir / "locked_hashes.json").write_text(lh_orig, encoding="utf-8")

        r_lim = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "search", "--query", "Alex", "--limit", "-1")
        self.assertEqual(r_lim.returncode, 0)
        self.assertEqual(len(json.loads(r_lim.stdout)), 1)

        r_ag = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "flush", "--agent", "../evil", "--text", "bad agent")
        self.assertEqual(r_ag.returncode, 2)
        self.assertIn("INVALID_AGENT_ID", r_ag.stdout)

    def test_23_verify_zero_pii_windows_drive_regex_and_no_korean_everyday_parens(self) -> None:
        probe_dir = self.root / "pii_probe"
        probe_dir.mkdir()
        sample_drive = "D:" + "\\" + "memory_vault" + "\\" + "realname" + "\\" + "notes.md"
        (probe_dir / "leak.md").write_text("Path: " + sample_drive + "\n", encoding="utf-8")
        res = verify_zero_pii.verify_directory(probe_dir)
        self.assertFalse(res["passed"])
        self.assertTrue(any("local_path:windows_drive_path" in f for f in res["findings"]))

        start_ko = (REPO_ROOT / "assets" / "templates" / "ko" / "00_START_HERE.md").read_text(encoding="utf-8")
        user_ko = (REPO_ROOT / "assets" / "templates" / "ko" / "_core" / "USER.md").read_text(encoding="utf-8")
        self.assertNotIn("(Health Check)", start_ko)
        self.assertNotIn("(Search)", start_ko)
        self.assertNotIn("(Timezone)", user_ko)

    def test_24_reverse_nesting_mem_root_inside_runtime_dir_rejected(self) -> None:
        outer_rt = self.root / "outer_runtime"
        inner_mem = outer_rt / "vault_inside"
        sp = self.root / "spec_reverse_nest.json"
        memory_os.atomic_write_utf8(
            sp,
            json.dumps(
                {
                    "lang": "en",
                    "mem_root": str(inner_mem),
                    "runtime_dir": str(outer_rt),
                    "primary_agent": "main",
                }
            ),
        )
        r = _run_py(INSTALL_PY, "install", "--spec", str(sp))
        self.assertEqual(r.returncode, 2)
        self.assertIn("MEM_ROOT_INSIDE_RUNTIME_DIR", r.stdout)
        self.assertFalse(inner_mem.exists())

    def test_25_force_cannot_bypass_approved_in_proposal_only_or_manual(self) -> None:
        for mode in ("proposal-only", "manual"):
            mem_root, runtime_dir, cfg_path, _ = self._install_fixture(
                lang="en",
                primary_agent="main",
                consolidation_mode=mode,
                vault_suffix=f"_mode_{mode.replace('-', '_')}",
            )
            target_rel = "agents/main/topics/mode_guard.md"
            target_path = mem_root / target_rel
            prop = self.root / f"prop_{mode}.json"
            memory_os.atomic_write_utf8(
                prop,
                json.dumps(
                    {
                        "files": {target_rel: {"changed": True, "content": "# Mode Guard\n- Should require --approved.\n"}},
                        "change_log": [{"file": target_rel, "action": "insert", "source_ref": "daily/1", "reason": "mode test"}],
                    }
                ),
            )
            # --force alone MUST NOT bypass --approved
            r_force_only = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop), "--force")
            self.assertEqual(r_force_only.returncode, 2, r_force_only.stdout + r_force_only.stderr)
            self.assertEqual(json.loads(r_force_only.stdout)["status"], "REJECTED_MODE_REQUIRES_APPROVAL")
            self.assertFalse(target_path.exists())

            # --approved allows apply (and --force --approved works even if breaker paused)
            streak_file = runtime_dir / "quarantine" / "quarantine_streak.json"
            memory_os.atomic_write_utf8(
                streak_file,
                json.dumps({"consecutive_days": 3, "last_quarantine_date": "2026-12-23", "paused": True}),
            )
            r_both = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop), "--force", "--approved")
            self.assertEqual(r_both.returncode, 0, r_both.stdout + r_both.stderr)
            self.assertTrue(target_path.exists())

            # self-test MUST pass in proposal-only and manual modes as well
            r_st = _run_py(INSTALL_PY, "self-test", "--config", str(cfg_path))
            self.assertEqual(r_st.returncode, 0, r_st.stdout + r_st.stderr)
            st = json.loads(r_st.stdout)
            self.assertTrue(st["passed"])
            tamper_chk = [c for c in st["checks"] if c["name"] == "gate_tamper_defense"][0]
            self.assertTrue(tamper_chk["passed"])

    def test_26_windows_ps1_utf8_bom_korean_path_and_unix_sh_no_bom(self) -> None:
        mem_root = self.root / "한글보관함"
        runtime_dir = self.root / "한글테스트경로" / "런타임"
        sp = self.root / "spec_korean_path.json"
        memory_os.atomic_write_utf8(
            sp,
            json.dumps(
                {
                    "lang": "ko",
                    "mem_root": str(mem_root),
                    "runtime_dir": str(runtime_dir),
                    "primary_agent": "main",
                    "consolidation_mode": "auto-gated",
                    "nightly_hour_local": "03:00",
                },
                ensure_ascii=False,
            ),
        )
        r = _run_py(INSTALL_PY, "install", "--spec", str(sp))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        ps1_path = runtime_dir / "bin" / "schedule_nightly_windows.ps1"
        sh_path = runtime_dir / "bin" / "schedule_nightly_unix.sh"
        ps1_bytes = ps1_path.read_bytes()
        sh_bytes = sh_path.read_bytes()

        self.assertTrue(ps1_bytes.startswith(b"\xef\xbb\xbf"), "Windows .ps1 must start with UTF-8 BOM")
        self.assertFalse(sh_bytes.startswith(b"\xef\xbb\xbf"), "Unix .sh must NOT have UTF-8 BOM")
        self.assertNotIn(b"\r\n", sh_bytes, "Unix .sh must remain LF-only")

        # verify_zero_pii must read UTF-8 BOM .ps1 cleanly without non_utf8 error
        pii_check_dir = self.root / "bom_pii_check"
        pii_check_dir.mkdir()
        (pii_check_dir / "sample.ps1").write_bytes(b"\xef\xbb\xbf# Clean script\nWrite-Host 'ok'\n")
        pii_res = verify_zero_pii.verify_directory(pii_check_dir)
        self.assertTrue(pii_res["passed"], pii_res["findings"])

        if sys.platform.startswith("win") and shutil.which("powershell"):
            # Strip only the Task Scheduler registration lines, keeping UTF-8 BOM intact, and execute via real PowerShell 5.1
            ps1_lines = ps1_bytes.decode("utf-8-sig").splitlines()
            filtered_lines = [
                ln
                for ln in ps1_lines
                if not any(
                    tok in ln
                    for tok in ("New-ScheduledTaskAction", "New-ScheduledTaskTrigger", "Register-ScheduledTask", "Write-Host")
                )
            ]
            probe_ps1 = runtime_dir / "bin" / "probe_korean_runner_gen.ps1"
            probe_ps1.write_bytes(("\ufeff" + "\n".join(filtered_lines) + "\n").encode("utf-8"))

            p_gen = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(probe_ps1)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_gen.returncode, 0, p_gen.stdout + p_gen.stderr)

            runner_ps1 = runtime_dir / "bin" / "run_nightly_maintenance.ps1"
            self.assertTrue(runner_ps1.exists())

            p_run = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(runner_ps1)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(p_run.returncode, 0, p_run.stdout + p_run.stderr)
            log_file = runtime_dir / "logs" / "nightly_scheduler.log"
            self.assertTrue(log_file.exists())
            log_text = log_file.read_text(encoding="utf-8-sig", errors="replace")
            self.assertIn("drained_count", log_text)
            self.assertIn('"healthy": true', log_text)

    def test_27_corrupted_locked_hashes_stops_gate_apply_and_rehash_recovers(self) -> None:
        mem_root, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", vault_suffix="_lh_corrupt")
        extra_rel = "agents/main/topics/extra_locked.md"
        extra_path = mem_root / extra_rel
        extra_text = "# Extra Locked\n\n<!-- LOCKED:do-not-edit -->\n- Do not modify this extra rule.\n<!-- /LOCKED -->\n- Normal note.\n"
        memory_os.atomic_write_utf8(extra_path, extra_text)

        prop_tamper = self.root / "prop_extra_tamper.json"
        memory_os.atomic_write_utf8(
            prop_tamper,
            json.dumps(
                {
                    "files": {extra_rel: {"changed": True, "content": extra_text.replace("Do not modify", "Freely edit")}},
                    "change_log": [{"file": extra_rel, "action": "replace", "source_ref": "daily/1", "reason": "tamper"}],
                }
            ),
        )

        lh_path = runtime_dir / "locked_hashes.json"
        for bad_raw in ("{corrupted-json", "[]\n", "{}\n"):
            lh_path.write_text(bad_raw, encoding="utf-8")
            r_bad = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop_tamper))
            self.assertEqual(r_bad.returncode, 2, r_bad.stdout + r_bad.stderr)
            self.assertEqual(json.loads(r_bad.stdout)["status"], "INVALID_LOCKED_HASHES")

        lh_path.unlink()
        r_missing = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop_tamper))
        self.assertEqual(r_missing.returncode, 2)
        self.assertEqual(json.loads(r_missing.stdout)["status"], "INVALID_LOCKED_HASHES")

        # Restore corrupted JSON and run rehash-locked -> warns and scans all vault LOCKED blocks
        lh_path.write_text("[]\n", encoding="utf-8")
        r_rehash = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "rehash-locked")
        self.assertEqual(r_rehash.returncode, 0, r_rehash.stdout + r_rehash.stderr)
        rh = json.loads(r_rehash.stdout)
        self.assertTrue(rh["ok"])
        self.assertTrue(rh.get("warning"))
        self.assertIn("_core/LOCKED-rules.md", rh["rehashed_files"])
        self.assertIn(extra_rel, rh["rehashed_files"])

        # Now gate-apply MUST catch tamper on extra_locked.md via G6
        r_g6 = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop_tamper))
        self.assertEqual(r_g6.returncode, 1)
        self.assertIn("G6_LOCKED_HASH_MISMATCH", json.loads(r_g6.stdout)["quarantined"][extra_rel])

    def test_28_self_test_passes_after_normal_gate_apply_and_preserves_streak_bytes(self) -> None:
        mem_root, runtime_dir, cfg_path, _ = self._install_fixture(lang="en", primary_agent="main", vault_suffix="_st_stale")
        mem_file = mem_root / "agents" / "main" / "MEMORY.md"
        orig = mem_file.read_text(encoding="utf-8")
        prop = self.root / "prop_valid_stale.json"
        memory_os.atomic_write_utf8(
            prop,
            json.dumps(
                {
                    "files": {"agents/main/MEMORY.md": {"changed": True, "content": orig + "- Normal verified update.\n"}},
                    "change_log": [{"file": "agents/main/MEMORY.md", "action": "insert", "source_ref": "daily/1", "reason": "add"}],
                }
            ),
        )
        r_apply = _run_py(MEMORY_OS_PY, "--config", str(cfg_path), "gate-apply", "--proposal", str(prop))
        self.assertEqual(r_apply.returncode, 0, r_apply.stdout + r_apply.stderr)

        # Write exact custom bytes (no trailing newline) into quarantine_streak.json
        streak_file = runtime_dir / "quarantine" / "quarantine_streak.json"
        exact_bytes = b'{"consecutive_days":3,"last_quarantine_date":"2026-12-23","paused":true}'
        streak_file.write_bytes(exact_bytes)

        # Immediately run self-test WITHOUT re-bootstrapping -> freshness_status is STALE but healthy=true -> passes!
        r_st = _run_py(INSTALL_PY, "self-test", "--config", str(cfg_path))
        self.assertEqual(r_st.returncode, 0, r_st.stdout + r_st.stderr)
        st = json.loads(r_st.stdout)
        self.assertTrue(st["passed"])
        fh_chk = [c for c in st["checks"] if c["name"] == "freshness_and_health"][0]
        self.assertTrue(fh_chk["passed"])
        self.assertEqual(fh_chk["freshness_status"], "STALE_REBOOTSTRAP_NEEDED")
        self.assertEqual(streak_file.read_bytes(), exact_bytes)

    def test_29_unix_cron_helper_real_bash_idempotency(self) -> None:
        candidates: list[str] = []
        which_bash = shutil.which("bash")
        if which_bash:
            candidates.append(which_bash)
        if sys.platform.startswith("win"):
            for env_key in ("ProgramFiles", "ProgramFiles(x86)"):
                base = os.environ.get(env_key, "")
                if base:
                    for rel in ("Git/bin/bash.exe", "Git/usr/bin/bash.exe"):
                        p = pathlib.Path(base) / rel
                        if p.exists() and str(p) not in candidates:
                            candidates.append(str(p))

        working_bash: str | None = None
        for cand in candidates:
            try:
                probe = subprocess.run([cand, "-c", "echo ok"], capture_output=True, text=True, timeout=5)
                if probe.returncode == 0 and "ok" in probe.stdout:
                    working_bash = cand
                    break
            except (OSError, subprocess.SubprocessError):
                continue

        if not working_bash:
            self.skipTest("No working bash binary available in environment")

        _, runtime_dir, _, _ = self._install_fixture(lang="en", primary_agent="main", vault_suffix="_bash_cron")
        sh_path = runtime_dir / "bin" / "schedule_nightly_unix.sh"

        fake_bin = self.root / "fake_cron_bin"
        fake_bin.mkdir()
        cron_store = self.root / "fake_crontab_store.txt"
        cron_store.write_text("# User existing comment\n0 1 * * * echo keep_existing\n", encoding="utf-8", newline="\n")

        fake_crontab = fake_bin / "crontab"
        fake_crontab_body = (
            "#!/usr/bin/env bash\n"
            'STORE="$FAKE_CRONTAB_STORE"\n'
            'if [ "${1:-}" = "-l" ]; then\n'
            '  [ -f "$STORE" ] && cat "$STORE" && exit 0\n'
            "  exit 1\n"
            'elif [ "${1:-}" = "-" ]; then\n'
            '  cat > "${STORE}.tmp" && mv "${STORE}.tmp" "$STORE"\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n"
        )
        fake_crontab.write_text(fake_crontab_body, encoding="utf-8", newline="\n")
        try:
            os.chmod(fake_crontab, 0o755)
        except OSError:
            pass

        env = os.environ.copy()
        env["FAKE_CRONTAB_STORE"] = str(cron_store)
        env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")

        for run_idx in range(3):
            p = subprocess.run([working_bash, str(sh_path)], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(p.returncode, 0, f"Run {run_idx + 1} failed: {p.stdout}\n{p.stderr}")

        lines = [ln for ln in cron_store.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertIn("# User existing comment", lines)
        self.assertIn("0 1 * * * echo keep_existing", lines)
        marker_lines = [ln for ln in lines if "SSOTMemoryOS_Nightly" in ln]
        self.assertEqual(len(marker_lines), 1, f"Expected exactly 1 cron line, got: {marker_lines}")
        self.assertIn("drain", marker_lines[0])
        self.assertIn("audit-health", marker_lines[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
