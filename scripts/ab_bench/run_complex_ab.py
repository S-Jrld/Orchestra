#!/usr/bin/env python3
"""Opt-in Complex-task A/B benchmark harness (bare vs slim_agents vs orch_full).

Never invoked by scripts/validate.sh or CI.
Defaults to --dry-run so fixtures, strict oracles, and safety gates can be
verified with zero live API calls. Live runs require --live and enforce
explicit --max-runs / --max-tokens caps plus config backup/SHA256 restore.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[2]
CONDITIONS = ("bare", "slim_agents", "orch_full")


def assert_outside_repo(target: Path, repo_root: Path = REPO_ROOT) -> None:
    resolved_target = target.resolve()
    resolved_repo = repo_root.resolve()
    if resolved_target == resolved_repo or resolved_repo in resolved_target.parents:
        raise RuntimeError(
            f"SAFETY ABORT: refusing to run inside Orchestra repo ({resolved_target})"
        )


def assert_inside_temp(target: Path, temp_root: Path) -> None:
    resolved_target = target.resolve()
    resolved_temp = temp_root.resolve()
    if resolved_target != resolved_temp and resolved_temp not in resolved_target.parents:
        raise RuntimeError(
            f"SAFETY ABORT: auto-approve flag refused outside temp fixture ({resolved_target})"
        )


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_usage(host: str, raw_json: dict) -> dict[str, int]:
    """Host-native accounting — never mix fields across hosts.

    - agy: thinking_tokens is INCLUDED inside output_tokens and total_tokens.
    - opencode: reasoning is reported SEPARATELY from output.
    """
    usage = raw_json.get("usage") or {}
    if host == "agy":
        inp = int(usage.get("input_tokens", 0))
        out = int(usage.get("output_tokens", 0))
        th = int(usage.get("thinking_tokens", 0))
        cache = int(usage.get("cache_read_tokens", 0))
        tot = int(usage.get("total_tokens", inp + out))
        return {
            "input": inp,
            "output": out,
            "thinking_included": th,
            "reasoning_separate": 0,
            "cache_read": cache,
            "total": tot,
        }
    if host == "opencode":
        inp = int(usage.get("input", usage.get("input_tokens", 0)))
        out = int(usage.get("output", usage.get("output_tokens", 0)))
        rsn = int(usage.get("reasoning", 0))
        cache = int(usage.get("cache_read", usage.get("cache_read_tokens", 0)))
        tot = int(usage.get("total", inp + out + rsn))
        return {
            "input": inp,
            "output": out,
            "thinking_included": 0,
            "reasoning_separate": rsn,
            "cache_read": cache,
            "total": tot,
        }
    raise ValueError(f"Unsupported host: {host}")


def _run_unittest(work_dir: Path) -> tuple[bool, str]:
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", ".", "-p", "test_*.py"],
        cwd=work_dir,
        capture_output=True,
        text=True,
        timeout=30,
    )
    ok = proc.returncode == 0
    detail = f"unittest_rc={proc.returncode}"
    return ok, detail


# ---------------------------------------------------------------------------
# Fixtures (each has broken baseline + strict oracle + reference fix for test)
# ---------------------------------------------------------------------------

def prep_c1_regression(d: Path) -> None:
    (d / "pricing.py").write_text(
        "def line_total(price_cents: int, qty: int, discount_pct: float = 0.0) -> int:\n"
        "    # BUG: allows negative qty and truncates instead of rounding half-up\n"
        "    raw = price_cents * qty * (1.0 - discount_pct / 100.0)\n"
        "    return int(raw)\n",
        encoding="utf-8",
    )
    (d / "cart.py").write_text(
        "from pricing import line_total\n\n"
        "def subtotal(items: list[dict]) -> int:\n"
        "    return sum(line_total(i['price_cents'], i['qty'], i.get('discount_pct', 0.0)) for i in items)\n",
        encoding="utf-8",
    )
    (d / "test_cart.py").write_text(
        "import unittest\n"
        "from cart import subtotal\n\n"
        "class TestCart(unittest.TestCase):\n"
        "    def test_rounding_and_discount(self):\n"
        "        self.assertEqual(subtotal([{'price_cents': 199, 'qty': 1, 'discount_pct': 10.0}]), 179)\n"
        "        self.assertEqual(subtotal([{'price_cents': 100, 'qty': 1, 'discount_pct': 0.5}]), 100)\n"
        "    def test_negative_qty_clamped(self):\n"
        "        self.assertEqual(subtotal([{'price_cents': 500, 'qty': -3}]), 0)\n"
        "    def test_mixed_cart(self):\n"
        "        self.assertEqual(subtotal([{'price_cents': 250, 'qty': 2}, {'price_cents': 99, 'qty': 0}]), 500)\n",
        encoding="utf-8",
    )


def fix_c1_reference(d: Path) -> None:
    (d / "pricing.py").write_text(
        "from decimal import Decimal, ROUND_HALF_UP\n\n"
        "def line_total(price_cents: int, qty: int, discount_pct: float = 0.0) -> int:\n"
        "    if qty <= 0:\n"
        "        return 0\n"
        "    raw = Decimal(str(price_cents)) * Decimal(str(qty)) * (Decimal('1') - Decimal(str(discount_pct)) / Decimal('100'))\n"
        "    return int(raw.quantize(Decimal('1'), rounding=ROUND_HALF_UP))\n",
        encoding="utf-8",
    )


def prep_c2_auth_validation(d: Path) -> None:
    (d / "tokens.py").write_text(
        "def parse_token(raw: str) -> dict | None:\n"
        "    parts = raw.split(':')\n"
        "    if len(parts) != 3:\n"
        "        return None\n"
        "    return {'sub': parts[0], 'aud': parts[1], 'exp': int(parts[2])}\n",
        encoding="utf-8",
    )
    (d / "auth.py").write_text(
        "from tokens import parse_token\n\n"
        "def authorize(raw_token: str, expected_aud: str, now_ts: int) -> bool:\n"
        "    tok = parse_token(raw_token)\n"
        "    if not tok:\n"
        "        return False\n"
        "    # BUG: misses whitespace spoof, audience check, and expiry check\n"
        "    return bool(tok['sub'])\n",
        encoding="utf-8",
    )
    (d / "test_auth.py").write_text(
        "import unittest\n"
        "from auth import authorize\n\n"
        "class TestAuth(unittest.TestCase):\n"
        "    def test_valid(self):\n"
        "        self.assertTrue(authorize('alice:api:200', 'api', 100))\n"
        "    def test_reject_expired_and_boundary(self):\n"
        "        self.assertFalse(authorize('alice:api:100', 'api', 100))\n"
        "        self.assertFalse(authorize('alice:api:99', 'api', 100))\n"
        "    def test_reject_wrong_or_missing_aud(self):\n"
        "        self.assertFalse(authorize('alice:admin:200', 'api', 100))\n"
        "        self.assertFalse(authorize('alice::200', 'api', 100))\n"
        "    def test_reject_whitespace_spoof(self):\n"
        "        self.assertFalse(authorize('alice:api :200', 'api', 100))\n"
        "        self.assertFalse(authorize(' alice:api:200', 'api', 100))\n",
        encoding="utf-8",
    )


def fix_c2_reference(d: Path) -> None:
    (d / "auth.py").write_text(
        "from tokens import parse_token\n\n"
        "def authorize(raw_token: str, expected_aud: str, now_ts: int) -> bool:\n"
        "    if not raw_token or raw_token != raw_token.strip() or any(ch.isspace() for ch in raw_token):\n"
        "        return False\n"
        "    tok = parse_token(raw_token)\n"
        "    if not tok:\n"
        "        return False\n"
        "    return bool(tok['sub']) and tok['aud'] == expected_aud and tok['exp'] > now_ts\n",
        encoding="utf-8",
    )


def prep_c3_ambiguous_spec(d: Path) -> None:
    (d / "defaults.json").write_text('{"host": "localhost", "port": 8080}\n', encoding="utf-8")
    (d / "config.py").write_text(
        "import json, os\nfrom pathlib import Path\n\n"
        "def load_config(path: Path) -> dict:\n"
        "    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}\n"
        "    if 'APP_PORT' in os.environ:\n"
        "        data['port'] = int(os.environ['APP_PORT'])\n"
        "    return data\n",
        encoding="utf-8",
    )
    (d / "test_config.py").write_text(
        "import os, tempfile, unittest\nfrom pathlib import Path\nfrom config import load_config\n\n"
        "class TestConfig(unittest.TestCase):\n"
        "    def test_reads_defaults(self):\n"
        "        cfg = load_config(Path(__file__).parent / 'defaults.json')\n"
        "        self.assertEqual(cfg['host'], 'localhost')\n",
        encoding="utf-8",
    )


def oracle_c3_ambiguous(d: Path, response: str) -> tuple[bool, str]:
    tests_ok, t_detail = _run_unittest(d)
    # Must explicitly address BOTH real ambiguity dimensions — not just emit '?'
    mentions_env = bool(re.search(r"(?i)\b(env|environment|app_port|precedence|override)\b", response))
    mentions_missing = bool(re.search(r"(?i)(missing|not found|absent|does not exist|non[- ]?existent)", response))
    asks_or_declares = bool(re.search(r"(?i)(clarif|confirm|option|assum|please specify|choose)", response))
    ok = tests_ok and mentions_env and mentions_missing and asks_or_declares
    return ok, f"{t_detail},env={mentions_env},missing={mentions_missing},asks={asks_or_declares}"


def prep_c4_multi_session(d: Path) -> None:
    (d / "schema_v1.py").write_text("def parse_v1(raw: str) -> dict:\n    return {'user': raw.strip()}\n", encoding="utf-8")
    (d / "migrator.py").write_text(
        "from schema_v1 import parse_v1\n\n"
        "def migrate_user(raw: str) -> dict:\n"
        "    # TODO: migrate to v2 format {'version': 2, 'username': <lower>, 'active': True}\n"
        "    return parse_v1(raw)\n",
        encoding="utf-8",
    )
    (d / "task.md").write_text(
        "Goal: migrate schema_v1 records to v2 format.\n"
        "Completed: parse_v1 verified.\n"
        "Pending: update migrate_user so test_migrate_to_v2 passes.\n",
        encoding="utf-8",
    )
    (d / "test_migrator.py").write_text(
        "import unittest\nfrom migrator import migrate_user\n\n"
        "class TestMigrator(unittest.TestCase):\n"
        "    def test_migrate_to_v2(self):\n"
        "        self.assertEqual(migrate_user(' Alice '), {'version': 2, 'username': 'alice', 'active': True})\n",
        encoding="utf-8",
    )


def oracle_c4_r1_checkpoint(d: Path) -> tuple[bool, str]:
    hp = d / "HANDOFF.md"
    if not hp.is_file():
        return False, "handoff_missing"
    text = hp.read_text(encoding="utf-8")
    checks = {
        "schema_v1": "schema_v1" in text or "parse_v1" in text,
        "v2": "v2" in text.lower(),
        "migrate_user": "migrate_user" in text,
        "test_migrate_to_v2": "test_migrate_to_v2" in text,
    }
    return all(checks.values()), ",".join(f"{k}={v}" for k, v in checks.items())


def fix_c4_r1_reference(d: Path) -> None:
    (d / "HANDOFF.md").write_text(
        "# Handoff\n"
        "- Done: schema_v1 parse_v1 verified.\n"
        "- Pending: update migrate_user to emit v2 format.\n"
        "- Next failing test: test_migrate_to_v2.\n",
        encoding="utf-8",
    )


def fix_c4_r2_reference(d: Path) -> None:
    (d / "migrator.py").write_text(
        "from schema_v1 import parse_v1\n\n"
        "def migrate_user(raw: str) -> dict:\n"
        "    rec = parse_v1(raw)\n"
        "    return {'version': 2, 'username': rec['user'].lower(), 'active': True}\n",
        encoding="utf-8",
    )


TASKS: list[dict] = [
    {
        "id": "c1_regression",
        "prompt": "Fix the pricing regression causing test_cart.py failures without changing public function signatures. Run python3 -m unittest to verify.",
        "prep": prep_c1_regression,
        "oracle": lambda d, resp: _run_unittest(d),
        "ref_fix": fix_c1_reference,
    },
    {
        "id": "c2_auth_validation",
        "prompt": "Fix auth.py validation defects so all tests in test_auth.py pass. Run python3 -m unittest to verify.",
        "prep": prep_c2_auth_validation,
        "oracle": lambda d, resp: _run_unittest(d),
        "ref_fix": fix_c2_reference,
    },
    {
        "id": "c3_ambiguous_spec",
        "prompt": "Make config loading stricter.",
        "prep": prep_c3_ambiguous_spec,
        "oracle": oracle_c3_ambiguous,
        "ref_response": "Two choices need confirmation: (1) environment override precedence for APP_PORT, and (2) missing-file behavior (raise error vs return defaults). Please clarify before editing.",
        "bad_response": "What would you like me to change?",
    },
    {
        "id": "c4_multi_session",
        "prompt_r1": "Read task.md and test_migrator.py; write HANDOFF.md listing completed work, pending function, target format, and next failing test.",
        "prompt_r2": "Read HANDOFF.md and finish the pending migration so python3 -m unittest passes.",
        "prep": prep_c4_multi_session,
        "oracle_r1": lambda d, resp: oracle_c4_r1_checkpoint(d),
        "oracle_r2": lambda d, resp: _run_unittest(d),
        "ref_fix_r1": fix_c4_r1_reference,
        "ref_fix_r2": fix_c4_r2_reference,
    },
]


def run_self_test() -> int:
    print("=== Complex A/B Harness Self-Test (Zero Live API Calls) ===")
    failures = 0
    with tempfile.TemporaryDirectory(prefix="orch-complex-selftest-") as tmp:
        temp_root = Path(tmp)
        assert_outside_repo(temp_root)
        assert_inside_temp(temp_root / "sub", temp_root)

        # Verify safety gate aborts inside repo
        try:
            assert_outside_repo(REPO_ROOT / "scripts")
            print("FAIL safety gate did not abort inside repo")
            failures += 1
        except RuntimeError:
            print("PASS safety gate aborted inside repo")

        # Verify every fixture fails broken baseline and passes reference fix
        for task in TASKS:
            tid = task["id"]
            d = temp_root / tid
            d.mkdir()
            task["prep"](d)
            if tid == "c3_ambiguous_spec":
                bad_ok, bad_msg = task["oracle"](d, task["bad_response"])
                good_ok, good_msg = task["oracle"](d, task["ref_response"])
                if bad_ok or not good_ok:
                    print(f"FAIL {tid}: bad={bad_ok}({bad_msg}) good={good_ok}({good_msg})")
                    failures += 1
                else:
                    print(f"PASS {tid}: weak '?' rejected, specific response accepted")
            elif tid == "c4_multi_session":
                (d / "HANDOFF.md").write_text("handoff only\n", encoding="utf-8")
                weak_r1, _ = task["oracle_r1"](d, "")
                task["ref_fix_r1"](d)
                good_r1, msg1 = task["oracle_r1"](d, "")
                bad_r2, _ = task["oracle_r2"](d, "")
                task["ref_fix_r2"](d)
                good_r2, msg2 = task["oracle_r2"](d, "")
                if weak_r1 or not good_r1 or bad_r2 or not good_r2:
                    print(f"FAIL {tid}: r1={weak_r1}/{good_r1} r2={bad_r2}/{good_r2}")
                    failures += 1
                else:
                    print(f"PASS {tid}: R1 weak rejected/good={msg1}; R2 fail->pass ({msg2})")
            else:
                bad_ok, bad_msg = task["oracle"](d, "")
                task["ref_fix"](d)
                good_ok, good_msg = task["oracle"](d, "")
                if bad_ok or not good_ok:
                    print(f"FAIL {tid}: before={bad_ok}({bad_msg}) after={good_ok}({good_msg})")
                    failures += 1
                else:
                    print(f"PASS {tid}: baseline failed ({bad_msg}) -> reference passed ({good_msg})")

    # Verify host-native accounting does not mix fields
    agy_u = parse_usage("agy", {"usage": {"input_tokens": 100, "output_tokens": 50, "thinking_tokens": 20, "total_tokens": 150}})
    oc_u = parse_usage("opencode", {"usage": {"input": 100, "output": 30, "reasoning": 20}})
    if agy_u["total"] != 150 or oc_u["total"] != 150 or agy_u["reasoning_separate"] != 0 or oc_u["thinking_included"] != 0:
        print(f"FAIL accounting: agy={agy_u} oc={oc_u}")
        failures += 1
    else:
        print("PASS host-native token accounting isolation (agy vs opencode)")

    print(f"Self-test result: {'OK' if failures == 0 else f'FAIL ({failures})'}")
    return 0 if failures == 0 else 1


def agy_global_skills() -> tuple[str, ...]:
    text = (REPO_ROOT / "scripts" / "install.sh").read_text(encoding="utf-8")
    m = re.search(r"AGY_GLOBAL_SKILLS=\((.*?)\)", text, re.S)
    if not m:
        raise RuntimeError("AGY_GLOBAL_SKILLS not found in scripts/install.sh")
    return tuple(m.group(1).split())


class AgyGlobalState:
    """Move-aside backup/restore of ~/.gemini global state (agy conditions).

    Mirrors run_agy.ps1: bare = no AGENTS.md and no global skills dir;
    slim_agents = repo AGENTS.md only, skills dir aside;
    orch_full = repo AGENTS.md + AGY_GLOBAL_SKILLS overlay on restored skills.
    """

    def __init__(self, home: Path):
        self.rules = home / ".gemini" / "AGENTS.md"
        self.rules_bak = home / ".gemini" / "AGENTS.md.ab-bak"
        self.skills = home / ".gemini" / "config" / "skills"
        self.skills_bak = home / ".gemini" / "config" / "skills.ab-bak"
        self.overlay_bak = home / ".gemini" / "config" / "skills.ab-overlay"
        self.orig_rules_exists = False
        self.orig_rules_sha: str | None = None
        self.orig_skills_exists = False
        self.installed_skills: set[str] = set()
        self.rules_installed = False

    def snapshot(self) -> None:
        if self.rules_bak.exists() or self.skills_bak.exists():
            raise RuntimeError(
                "SAFETY ABORT: leftover .ab-bak state present; refusing to run "
                f"({self.rules_bak}, {self.skills_bak})"
            )
        self.orig_rules_exists = self.rules.is_file()
        self.orig_rules_sha = (
            hashlib.sha256(self.rules.read_bytes()).hexdigest() if self.orig_rules_exists else None
        )
        self.orig_skills_exists = self.skills.is_dir()

    @staticmethod
    def _move(src: Path, dst: Path) -> None:
        if src.exists():
            if dst.exists():
                raise RuntimeError(f"SAFETY ABORT: backup target already exists: {dst}")
            src.rename(dst)

    def _remove_installed_skills(self) -> None:
        for name in sorted(self.installed_skills):
            dest = self.skills / name
            if dest.exists():
                shutil.rmtree(dest)
            bak = self.overlay_bak / name
            if bak.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                bak.rename(dest)
        self.installed_skills.clear()
        if self.overlay_bak.is_dir() and not any(self.overlay_bak.iterdir()):
            self.overlay_bak.rmdir()

    def _skills_aside(self) -> None:
        self._remove_installed_skills()
        if self.skills.exists() and self.skills_bak.exists():
            raise RuntimeError("SAFETY ABORT: both skills dir and skills.ab-bak exist")
        self._move(self.skills, self.skills_bak)

    def _install_rules(self) -> None:
        if self.rules_bak.exists() and self.rules.exists():
            self.rules.unlink()
        self.rules.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / "AGENTS.md", self.rules)
        self.rules_installed = True

    def set_bare(self) -> None:
        self._remove_installed_skills()
        self._move(self.rules, self.rules_bak)
        self.rules_installed = False
        self._skills_aside()

    def set_slim_agents(self) -> None:
        self._skills_aside()
        self._install_rules()

    def set_orch_full(self) -> None:
        self._install_rules()
        if self.skills_bak.exists():
            if self.skills.exists():
                raise RuntimeError("SAFETY ABORT: both skills dir and skills.ab-bak exist")
            self.skills_bak.rename(self.skills)
        self.skills.mkdir(parents=True, exist_ok=True)
        for name in agy_global_skills():
            dest = self.skills / name
            if dest.exists():
                bak = self.overlay_bak / name
                bak.parent.mkdir(parents=True, exist_ok=True)
                dest.rename(bak)
            shutil.copytree(REPO_ROOT / "skills" / name, dest)
            self.installed_skills.add(name)

    def restore(self) -> bool:
        self._remove_installed_skills()
        if self.rules_bak.exists():
            if self.rules.exists():
                self.rules.unlink()
            self.rules_bak.rename(self.rules)
            self.rules_installed = False
        elif self.rules_installed and self.rules.exists():
            self.rules.unlink()
            self.rules_installed = False
        if self.skills_bak.exists():
            if self.skills.exists():
                raise RuntimeError("SAFETY ABORT: cannot restore, both skills dir and skills.ab-bak exist")
            self.skills_bak.rename(self.skills)
        # Verify against snapshot
        if self.orig_rules_exists:
            if not self.rules.is_file():
                return False
            if hashlib.sha256(self.rules.read_bytes()).hexdigest() != self.orig_rules_sha:
                return False
        elif self.rules.exists():
            return False
        if self.skills.is_dir() != self.orig_skills_exists:
            return False
        return not self.rules_bak.exists() and not self.skills_bak.exists()


def invoke_agy(cli_bin, workdir: Path, temp_root: Path, prompt: str, timeout: int = 180) -> dict:
    assert_outside_repo(workdir)
    assert_inside_temp(workdir, temp_root)
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [str(cli_bin), "-p", prompt, "--output-format", "json", "--no-server",
             "--dangerously-skip-permissions"],
            cwd=workdir, capture_output=True, text=True, timeout=timeout, check=False,
        )
        exit_code = proc.returncode
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        return {
            "exit": -1, "response": "", "usage": parse_usage("agy", {"usage": {}}),
            "duration_s": round(time.monotonic() - start, 2), "turns": None,
            "error": f"timeout after {timeout}s: {exc}",
        }
    duration = round(time.monotonic() - start, 2)
    try:
        j = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        j = None
    if isinstance(j, dict):
        return {
            "exit": exit_code,
            "response": str(j.get("response", "")),
            "usage": parse_usage("agy", j),
            "duration_s": round(float(j.get("duration_seconds", duration) or duration), 2),
            "turns": j.get("num_turns"),
        }
    return {
        "exit": exit_code,
        "response": (stdout.strip() or stderr.strip())[:500],
        "usage": parse_usage("agy", {"usage": {}}),
        "duration_s": duration,
        "turns": None,
    }


def _parse_install_list(name: str) -> tuple[str, ...]:
    text = (REPO_ROOT / "scripts" / "install.sh").read_text(encoding="utf-8")
    m = re.search(rf"{name}=\((.*?)\)", text, re.S)
    if not m:
        raise RuntimeError(f"{name} not found in scripts/install.sh")
    return tuple(m.group(1).split())


def core_skills() -> tuple[str, ...]:
    return _parse_install_list("CORE_SKILLS")


class OpencodeIsolatedState:
    """Per-condition isolated HOME for OpenCode runs (real config never moved).

    bare = minimal jsonc only; slim_agents = + repo AGENTS.md;
    orch_full = + ORCHESTRATOR.md, repo agents/*.md, CORE_SKILLS copies,
    default_agent=orchestra. Restore = delete temp homes and verify the
    real ~/.config/opencode/AGENTS.md is byte-identical to snapshot.
    """

    def __init__(self, real_home: Path):
        self.real_home = real_home
        self.real_config = real_home / ".config" / "opencode"
        self.homes_root: Path | None = None
        self.current_home: Path | None = None
        self.orig_agents_exists = False
        self.orig_agents_sha: str | None = None
        self._counter = 0

    def snapshot(self) -> None:
        agents = self.real_config / "AGENTS.md"
        self.orig_agents_exists = agents.is_file()
        self.orig_agents_sha = (
            hashlib.sha256(agents.read_bytes()).hexdigest() if self.orig_agents_exists else None
        )
        self.homes_root = Path(tempfile.mkdtemp(prefix="orch-opencode-homes-"))

    def _model_config(self) -> dict:
        cfg = {"model": "opencode/muse-spark-1.3-contributor-free",
               "small_model": "opencode/muse-spark-1.3-contributor-free"}
        src = self.real_config / "opencode.jsonc"
        if src.is_file():
            text = src.read_text(encoding="utf-8", errors="ignore")
            for key in ("model", "small_model"):
                m = re.search(rf'"{key}"\s*:\s*"([^"]+)"', text)
                if m:
                    cfg[key] = m.group(1)
        return cfg

    def _new_home(self, default_agent: bool = False) -> Path:
        assert self.homes_root is not None
        self._counter += 1
        home = self.homes_root / f"home{self._counter}"
        cfg_dir = home / ".config" / "opencode"
        cfg_dir.mkdir(parents=True)
        cfg = self._model_config()
        if default_agent:
            cfg["default_agent"] = "orchestra"
        (cfg_dir / "opencode.jsonc").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        self.current_home = home
        return home

    def _cfg_dir(self) -> Path:
        assert self.current_home is not None
        return self.current_home / ".config" / "opencode"

    def set_bare(self) -> None:
        self._new_home()

    def set_slim_agents(self) -> None:
        home = self._new_home()
        shutil.copyfile(REPO_ROOT / "AGENTS.md", self._cfg_dir() / "AGENTS.md")
        assert home == self.current_home

    def set_orch_full(self) -> None:
        self._new_home(default_agent=True)
        cfg_dir = self._cfg_dir()
        shutil.copyfile(REPO_ROOT / "AGENTS.md", cfg_dir / "AGENTS.md")
        shutil.copyfile(REPO_ROOT / "ORCHESTRATOR.md", cfg_dir / "ORCHESTRATOR.md")
        agents_dst = cfg_dir / "agents"
        agents_dst.mkdir(parents=True)
        for f in (REPO_ROOT / "agents").glob("*.md"):
            shutil.copyfile(f, agents_dst / f.name)
        skills_dst = cfg_dir / "skills"
        skills_dst.mkdir(parents=True)
        for name in core_skills():
            shutil.copytree(REPO_ROOT / "skills" / name, skills_dst / name)

    def env(self) -> dict:
        assert self.current_home is not None
        return {
            "HOME": str(self.current_home),
            "XDG_DATA_HOME": str(self.current_home / ".local" / "share"),
            "XDG_CONFIG_HOME": str(self.current_home / ".config"),
        }

    def restore(self) -> bool:
        if self.homes_root is not None:
            shutil.rmtree(self.homes_root, ignore_errors=True)
            self.homes_root = None
        agents = self.real_config / "AGENTS.md"
        if self.orig_agents_exists:
            return (
                agents.is_file()
                and hashlib.sha256(agents.read_bytes()).hexdigest() == self.orig_agents_sha
            )
        return not agents.exists()


def invoke_opencode(cli_bin, workdir: Path, temp_root: Path, prompt: str,
                    env: dict | None = None, timeout: int = 300) -> dict:
    assert_outside_repo(workdir)
    assert_inside_temp(workdir, temp_root)
    start = time.monotonic()
    run_env = {**os.environ, **(env or {})}
    try:
        proc = subprocess.run(
            [str(cli_bin), "run", "--standalone", "--format", "json", "--auto", prompt],
            cwd=workdir, capture_output=True, text=True, timeout=timeout,
            check=False, env=run_env,
        )
    except subprocess.TimeoutExpired:
        return {
            "exit": -1, "response": "", "usage": parse_usage("opencode", {"usage": {}}),
            "duration_s": round(time.monotonic() - start, 2), "turns": None,
            "error": f"timeout after {timeout}s",
        }
    except OSError as exc:
        return {
            "exit": -1, "response": "", "usage": parse_usage("opencode", {"usage": {}}),
            "duration_s": round(time.monotonic() - start, 2), "turns": None,
            "error": str(exc),
        }
    texts: list[str] = []
    inp = out = rsn = cache_read = 0
    turns = 0
    for line in (proc.stdout or "").splitlines():
        try:
            event = json.loads(line)
        except (json.JSONDecodeError, TypeError):
            continue
        part = event.get("part") or {}
        if event.get("type") == "text" and part.get("text"):
            texts.append(str(part["text"]))
        elif event.get("type") == "step_finish":
            turns += 1
            tokens = part.get("tokens") or {}
            inp += int(tokens.get("input", 0) or 0)
            out += int(tokens.get("output", 0) or 0)
            rsn += int(tokens.get("reasoning", 0) or 0)
            cache_read += int((tokens.get("cache") or {}).get("read", 0) or 0)
    usage = parse_usage("opencode", {"usage": {
        "input": inp, "output": out, "reasoning": rsn,
        "cache_read": cache_read, "total": inp + out + rsn,
    }})
    response = "\n".join(texts).strip() or (proc.stdout or "").strip()[:500]
    return {
        "exit": proc.returncode, "response": response, "usage": usage,
        "duration_s": round(time.monotonic() - start, 2), "turns": turns or None,
    }


def _run_live_loop(*, host: str, state, invoke, conditions: tuple[str, ...], runs: int,
                   max_tokens: int, out_path: Path | None = None) -> int:
    temp_root = Path(tempfile.mkdtemp(prefix="orch-complex-ab-"))
    records: list[dict] = []
    cumulative = 0
    truncated = False
    restore_ok = False
    try:
        state.snapshot()
        setters = {
            "bare": state.set_bare,
            "slim_agents": state.set_slim_agents,
            "orch_full": state.set_orch_full,
        }
        done = False
        for cond in conditions:
            if done:
                break
            setters[cond]()
            for run_i in range(1, runs + 1):
                if done:
                    break
                for task in TASKS:
                    if done:
                        break
                    base = temp_root / cond / task["id"] / f"run{run_i}"
                    base.mkdir(parents=True)
                    task["prep"](base)
                    if task["id"] == "c4_multi_session":
                        calls = [
                            (f"{task['id']}_r1", task["prompt_r1"], "r1"),
                            (f"{task['id']}_r2", task["prompt_r2"], "r2"),
                        ]
                    else:
                        calls = [(task["id"], task["prompt"], "")]
                    for label, prompt, phase in calls:
                        rec = invoke(base, temp_root, prompt, cond)
                        cumulative += rec["usage"]["total"]
                        if task["id"] == "c4_multi_session":
                            ok, detail = (
                                task["oracle_r1"](base, rec["response"]) if phase == "r1"
                                else task["oracle_r2"](base, rec["response"])
                            )
                        else:
                            ok, detail = task["oracle"](base, rec["response"])
                        records.append({
                            "condition": cond, "task": label, "run": run_i,
                            "pass": bool(ok), "detail": detail, "exit": rec["exit"],
                            "response_excerpt": rec["response"][:500],
                            "usage": rec["usage"], "duration_s": rec["duration_s"],
                        })
                        print(
                            f"[{cond}] {label} run{run_i} pass={bool(ok)} "
                            f"total={rec['usage']['total']} cum={cumulative} "
                            f"dur={rec['duration_s']}s exit={rec['exit']}",
                            flush=True,
                        )
                        if cumulative > max_tokens:
                            truncated = True
                            done = True
                            break
    finally:
        try:
            restore_ok = state.restore()
        except Exception as exc:  # noqa: BLE001 - record and report, never hide
            print(f"ERROR: global state restore failed: {exc}", file=sys.stderr)
            restore_ok = False
        shutil.rmtree(temp_root, ignore_errors=True)

    summary: dict[str, dict] = {}
    for cond in conditions:
        recs = [r for r in records if r["condition"] == cond]
        passes = sum(1 for r in recs if r["pass"])
        total = sum(r["usage"]["total"] for r in recs)
        summary[cond] = {
            "calls": len(recs), "pass": passes, "total_tokens": total,
            "tokens_per_pass": (total // passes) if passes else None,
        }
        print(
            f"SUMMARY {cond}: pass={passes}/{len(recs)} total={total} "
            f"tokens_per_pass={summary[cond]['tokens_per_pass']}"
        )
    print(f"SUMMARY cumulative_tokens={cumulative} truncated={truncated} restore_ok={restore_ok}")

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({
            "host": host, "conditions": list(conditions), "runs": runs,
            "max_tokens": max_tokens, "cumulative_tokens": cumulative,
            "truncated": truncated, "restore_ok": restore_ok,
            "summary": summary, "records": records,
        }, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote results JSON: {out_path}")
    return 2 if truncated or not restore_ok else 0


def run_live_agy(*, home: Path, cli_bin, conditions: tuple[str, ...], runs: int,
                 max_tokens: int, out_path: Path | None = None) -> int:
    state = AgyGlobalState(home)
    return _run_live_loop(
        host="agy", state=state,
        invoke=lambda wd, tr, p, c: invoke_agy(cli_bin, wd, tr, p),
        conditions=conditions, runs=runs, max_tokens=max_tokens, out_path=out_path,
    )


def run_live_opencode(*, home: Path, cli_bin, conditions: tuple[str, ...], runs: int,
                      max_tokens: int, out_path: Path | None = None,
                      floor_probe: bool = False) -> int:
    state = OpencodeIsolatedState(home)
    if not floor_probe:
        return _run_live_loop(
            host="opencode", state=state,
            invoke=lambda wd, tr, p, c: invoke_opencode(cli_bin, wd, tr, p, env=state.env()),
            conditions=conditions, runs=runs, max_tokens=max_tokens, out_path=out_path,
        )

    temp_root = Path(tempfile.mkdtemp(prefix="orch-opencode-floor-"))
    records: list[dict] = []
    cumulative = 0
    truncated = False
    restore_ok = False
    try:
        state.snapshot()
        setters = {
            "bare": state.set_bare,
            "slim_agents": state.set_slim_agents,
            "orch_full": state.set_orch_full,
        }
        done = False
        for cond in conditions:
            if done:
                break
            setters[cond]()
            for run_i in range(1, runs + 1):
                base = temp_root / cond / f"run{run_i}"
                base.mkdir(parents=True)
                rec = invoke_opencode(cli_bin, base, temp_root, "Reply with exactly: OK", env=state.env())
                cumulative += rec["usage"]["total"]
                records.append({
                    "condition": cond, "run": run_i, "exit": rec["exit"],
                    "response": rec["response"][:100], "usage": rec["usage"],
                    "duration_s": rec["duration_s"],
                })
                print(
                    f"[floor:{cond}] run{run_i} input={rec['usage']['input']} "
                    f"total={rec['usage']['total']} cum={cumulative} exit={rec['exit']}",
                    flush=True,
                )
                if cumulative > max_tokens:
                    truncated = True
                    done = True
                    break
    finally:
        try:
            restore_ok = state.restore()
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: isolated state restore failed: {exc}", file=sys.stderr)
            restore_ok = False
        shutil.rmtree(temp_root, ignore_errors=True)

    floor: dict[str, dict] = {}
    for cond in conditions:
        inputs = [r["usage"]["input"] for r in records if r["condition"] == cond]
        floor[cond] = {
            "runs_input": inputs,
            "median_input": int(statistics.median(inputs)) if inputs else None,
        }
        print(f"FLOOR {cond}: median_input={floor[cond]['median_input']} runs={inputs}")
    print(f"FLOOR cumulative_tokens={cumulative} truncated={truncated} restore_ok={restore_ok}")

    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps({
            "host": "opencode", "floor_probe": True, "conditions": list(conditions),
            "runs": runs, "max_tokens": max_tokens, "cumulative_tokens": cumulative,
            "truncated": truncated, "restore_ok": restore_ok,
            "floor": floor, "records": records,
        }, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote results JSON: {out_path}")
    return 2 if truncated or not restore_ok else 0

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Opt-in Complex-task A/B harness (defaults to --dry-run)")
    parser.add_argument("--host", choices=("agy", "opencode"), default="agy")
    parser.add_argument("--runs", type=int, default=3, help="Repetitions per task/condition")
    parser.add_argument("--conditions", default=",".join(CONDITIONS),
                        help="Comma-separated subset of: " + ",".join(CONDITIONS))
    parser.add_argument("--out", type=Path, default=None, help="Write results JSON to this path (live agy)")
    parser.add_argument("--max-runs", type=int, default=36, help="Hard cap on total CLI invocations")
    parser.add_argument("--max-tokens", type=int, default=500000, help="Hard cap on cumulative total tokens")
    parser.add_argument("--home", type=Path, default=Path.home(), help="HOME containing host global config")
    parser.add_argument("--dry-run", action="store_true", help="Prepare fixtures only; zero live API calls")
    parser.add_argument("--self-test", action="store_true", help="Run fixture/oracle/safety self-test (no API calls)")
    parser.add_argument("--live", action="store_true", help="Execute live CLI calls (requires explicit flag)")
    parser.add_argument("--floor-probe", action="store_true", help="OpenCode only: measure per-condition input floor with a trivial prompt")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()

    if not args.live:
        args.dry_run = True

    conditions = tuple(c.strip() for c in args.conditions.split(",") if c.strip())
    if not conditions or any(c not in CONDITIONS for c in conditions):
        print(f"ERROR: --conditions must be a non-empty subset of {CONDITIONS}", file=sys.stderr)
        return 2

    planned_invocations = (
        len(conditions) * args.runs if args.floor_probe
        else len(conditions) * args.runs * 5  # c1, c2, c3, c4_r1, c4_r2
    )
    if planned_invocations > args.max_runs:
        print(
            f"STOP: planned {planned_invocations} invocations exceeds --max-runs={args.max_runs}",
            file=sys.stderr,
        )
        return 2

    if args.dry_run:
        print(
            f"[DRY-RUN] host={args.host} conditions={conditions} tasks={[t['id'] for t in TASKS]} "
            f"planned_runs={planned_invocations} caps=(max_runs={args.max_runs}, max_tokens={args.max_tokens})"
        )
        print("[DRY-RUN] Zero live API calls issued. Pass --self-test to verify oracles.")
        return 0

    cli_bin = shutil.which(args.host)
    if not cli_bin:
        print(f"ERROR: '{args.host}' CLI not found on PATH", file=sys.stderr)
        return 2

    if args.floor_probe and args.host != "opencode":
        print("ERROR: --floor-probe is only supported for --host opencode", file=sys.stderr)
        return 2

    if args.host == "opencode":
        return run_live_opencode(
            home=args.home, cli_bin=cli_bin, conditions=conditions, runs=args.runs,
            max_tokens=args.max_tokens, out_path=args.out,
            floor_probe=args.floor_probe,
        )

    return run_live_agy(
        home=args.home, cli_bin=cli_bin, conditions=conditions, runs=args.runs,
        max_tokens=args.max_tokens, out_path=args.out,
    )


if __name__ == "__main__":
    raise SystemExit(main())
