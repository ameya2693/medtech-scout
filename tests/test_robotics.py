"""Runs tests/robotics_cases.py with SCOUT_DOMAIN=robotics in a subprocess (core.domain
picks its profile at import time) and checks medtech is unaffected by the robotics lists."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class RoboticsProfile(unittest.TestCase):
    def test_robotics_cases(self):
        env = {**os.environ, "SCOUT_DOMAIN": "robotics"}
        r = subprocess.run([sys.executable, str(ROOT / "tests" / "robotics_cases.py")],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class MedtechUnchanged(unittest.TestCase):
    def test_robotics_lists_do_not_leak(self):
        if os.environ.get("SCOUT_DOMAIN", "medtech") != "medtech":
            self.skipTest("medtech checks need the default profile")
        from core import domain
        self.assertFalse(domain.is_large_corporate("KUKA Robotics UK Ltd"))
        self.assertTrue(domain.is_company_org("The Manufacturing Technology Centre Limited"))
        self.assertTrue(domain.is_company_org("BRADLEY FARMS LIMITED"))


if __name__ == "__main__":
    unittest.main()
