"""Offline tests for per-domain profiles. core.domain reads SCOUT_DOMAIN at import
time, so each check runs in a fresh interpreter with the variable set."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _run(domain: str, code: str):
    env = dict(os.environ, SCOUT_DOMAIN=domain)
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


PROBE = """
import json
from core import domain as d
from state.store import DEFAULT_STATE_PATH
from sources.companies_house import CACHE_PATH
names = %r
texts = %r
print(json.dumps({
    "title": d.DOMAIN_TITLE,
    "terms": d.gtr_search_terms(),
    "company": {n: d.is_company_org(n) for n in names},
    "large": {n: d.is_large_corporate(n) for n in names},
    "match": {t: d.matches_domain(t)[0] for t in texts},
    "state": str(DEFAULT_STATE_PATH.relative_to(DEFAULT_STATE_PATH.parents[2])),
    "ch_cache": str(CACHE_PATH.relative_to(CACHE_PATH.parents[2])),
}))
"""

NAMES = [
    "National Robotarium", "Bristol Robotics Laboratory", "Connected Places Catapult",
    "The Manufacturing Technology Centre Limited", "ABB Limited", "KUKA Robotics UK Ltd",
    "Rolls-Royce plc", "Boston Dynamics Inc", "BAE Systems plc", "Fanuc UK Limited",
    "Shadow Robot Company Ltd", "Extend Robotics Limited",
    "UK AGRI-TECH CENTRE LIMITED", "CROP HEALTH AND PROTECTION LIMITED", "BRADLEY FARMS", "NP HOLLOWAY & SON",
    "T.J.SMITH AND NEPHEW,LIMITED", "FARMB LABS LIMITED",
]
TEXTS = [
    "Insect exoskeleton chitin and crop pests",
    "Exoskeleton for stroke rehabilitation",
    "Swarm robotics for warehouse logistics",
    "Mealworm biorefinery: larvae exoskeletons for crop and farm manufacturing",
]


class RoboticsProfileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = _run("robotics", PROBE % (NAMES, TEXTS))

    def test_search_terms(self):
        self.assertEqual(len(self.r["terms"]), 13)
        self.assertIn("humanoid robot", self.r["terms"])

    def test_research_bodies_are_not_companies(self):
        for n in NAMES[:4]:
            self.assertFalse(self.r["company"][n], n)

    def test_large_corporates(self):
        for n in NAMES[4:10]:
            self.assertTrue(self.r["large"][n], n)

    def test_startups_are_companies(self):
        for n in NAMES[10:12] + ["FARMB LABS LIMITED"]:
            self.assertTrue(self.r["company"][n], n)
            self.assertFalse(self.r["large"][n], n)

    def test_review_fixes(self):
        for n in ["UK AGRI-TECH CENTRE LIMITED", "CROP HEALTH AND PROTECTION LIMITED", "BRADLEY FARMS", "NP HOLLOWAY & SON"]:
            self.assertFalse(self.r["company"][n], n)
        self.assertTrue(self.r["large"]["T.J.SMITH AND NEPHEW,LIMITED"])
        self.assertFalse(self.r["match"][TEXTS[3]])

    def test_biology_exclusion(self):
        self.assertFalse(self.r["match"][TEXTS[0]])
        self.assertTrue(self.r["match"][TEXTS[1]])
        self.assertTrue(self.r["match"][TEXTS[2]])

    def test_per_domain_paths(self):
        self.assertEqual(self.r["state"], "state/robotics/history.json")
        self.assertEqual(self.r["ch_cache"], "state/robotics/companies_house_cache.json")
        self.assertEqual(self.r["title"], "Robotics Venture Scout")


class MedtechUnchangedTest(unittest.TestCase):
    def test_medtech_has_no_robotics_rules(self):
        r = _run("medtech", PROBE % (NAMES, TEXTS))
        self.assertEqual(r["title"], "Medtech Venture Scout")
        # Robotics stoplist/corporates must not leak into medtech.
        self.assertTrue(r["company"]["The Manufacturing Technology Centre Limited"])
        self.assertFalse(r["large"]["KUKA Robotics UK Ltd"])
        self.assertEqual(r["state"], "state/medtech/history.json")


if __name__ == "__main__":
    unittest.main()
