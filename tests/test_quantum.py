"""Runs tests/quantum_cases.py with SCOUT_DOMAIN=quantum in a subprocess
(core.domain picks its profile at import time), and checks that the default
medtech profile is unchanged by the per-profile options.

Run:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class QuantumProfile(unittest.TestCase):
    def test_quantum_cases(self):
        env = {**os.environ, "SCOUT_DOMAIN": "quantum"}
        r = subprocess.run([sys.executable, str(ROOT / "tests" / "quantum_cases.py")],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class MedtechUnchanged(unittest.TestCase):
    def test_default_layout(self):
        if os.environ.get("SCOUT_DOMAIN", "medtech") != "medtech":
            self.skipTest("medtech checks need the default profile")
        from core import domain
        self.assertEqual(domain.DOMAIN_TITLE, "Medtech Venture Scout")
        self.assertFalse(domain.COMPANY_LED_LIST)
        self.assertEqual(domain.MAX_PROJECTS_PER_VENTURE, 12)
        self.assertFalse(domain.is_large_corporate("IBM United Kingdom Limited"))
        self.assertFalse(domain.is_stoplisted_title("Hub for diagnostics"))


class SharedCacheMerge(unittest.TestCase):
    def test_union_two_levels_ours_wins(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from merge_json_cache import merge
        up = {"organisations": {"a": {"name": "A"}, "b": {"name": "B"}}, "persons": {"p": "P"}}
        ours = {"organisations": {"b": {"name": "B2", "reg_number": "1"}, "c": {"name": "C"}}}
        m = merge(ours, up)
        self.assertEqual(set(m["organisations"]), {"a", "b", "c"})
        self.assertEqual(m["organisations"]["b"], {"name": "B2", "reg_number": "1"})
        self.assertEqual(m["persons"], {"p": "P"})
