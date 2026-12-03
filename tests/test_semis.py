import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SemisProfileTest(unittest.TestCase):
    def test_semis_profile(self):
        env = dict(os.environ, SCOUT_DOMAIN="semis")
        out = subprocess.run([sys.executable, str(ROOT / "tests" / "semis_checks.py")],
                             cwd=ROOT, env={**env, "PYTHONPATH": str(ROOT)},
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_medtech_unchanged(self):
        env = dict(os.environ, SCOUT_DOMAIN="medtech", PYTHONPATH=str(ROOT))
        code = ("import run; from core import domain as d; "
                "assert run.DEFAULT_OUT_DIR.name == 'reports'; "
                "assert run.DOMAIN_STATE_PATH.name == 'history.json' and run.DOMAIN_STATE_PATH.parent.name == 'state'; "
                "assert d.DOMAIN_TITLE == 'Medtech Venture Scout'; "
                "assert not d.is_large_corporate('Intel Corporation'); "
                "from core.ip_priority import patent_priorities; assert patent_priorities([]) == ([], [])")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
