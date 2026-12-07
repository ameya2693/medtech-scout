"""Offline tests for the climate profile.

The domain is chosen once at import (SCOUT_DOMAIN), so each check runs in a subprocess with the
climate profile selected. That also lets the default-process tests prove medtech is unchanged.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_in_domain(domain: str | None, code: str):
    env = {k: v for k, v in os.environ.items() if k != "SCOUT_DOMAIN"}
    if domain:
        env["SCOUT_DOMAIN"] = domain
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120
    )
    if out.returncode != 0:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])


def climate(code: str):
    return run_in_domain("climate", code)


class ClimateMatching(unittest.TestCase):
    def match(self, text: str) -> bool:
        return climate(
            f"import json; from core.domain import matches_domain; print(json.dumps(matches_domain({text!r})[0]))"
        )

    def test_real_technology_matches(self):
        for text in (
            "A solid-state battery with a lithium anode for long-life electric vehicles",
            "Green hydrogen from a PEM electrolyser powered by offshore wind, supporting decarbonisation",
            "Direct air capture sorbent for carbon dioxide removal",
            "Precision agriculture sensors that reduce nitrogen fertiliser and farm emissions",
            "Demand side response and smart grid control for heat pumps",
            "Battery recycling process recovering critical metals from end-of-life packs",
            "Ammonia as a zero-carbon marine fuel for ship engines",
            "Hydrogen storage in salt caverns for the energy system",
            "Fertiliser application sensors for variable-rate nitrogen management to reduce emissions from farming",
        ):
            self.assertTrue(self.match(text), text)

    def test_ambiguous_words_need_physical_context(self):
        for text in (
            "A battery of psychological tests for climate anxiety and sustainable behaviour",
            "Cell membrane protein structure for sustainable drug design",
            "Hydrogen bonding in protein folding and climate-resilient enzymes",
            "Perovskite LED displays with sustainable manufacturing",
            "Ammonia toxicity in aquatic organisms and climate change",
            "Hydrogen peroxide sterilisation of surfaces to support sustainable healthcare",
        ):
            self.assertFalse(self.match(text), text)

    def test_word_boundaries(self):
        self.assertFalse(self.match("Gridded climate data for sustainable cities"))

    def test_greenwashing_only_match_is_dropped_but_logged(self):
        text = "Wind farm sustainability reporting and ESG disclosure for net zero strategy"
        res = climate(
            "import json; import core.domain as d\n"
            f"ok = d.matches_domain({text!r})[0]\n"
            "print(json.dumps([ok, [r for r, _ in d.REJECTED.values()]]))"
        )
        self.assertFalse(res[0])
        self.assertTrue(any("veneer" in r for r in res[1]))

    def test_strong_technology_with_veneer_wording_is_kept_and_penalised(self):
        res = climate(
            "import json\n"
            "from datetime import date\n"
            "from core.domain import matches_domain\n"
            "from core.models import Signal, SignalType\n"
            "from core.score import score_signal\n"
            "def sig(title):\n"
            "    ok, terms = matches_domain(title)\n"
            "    s = Signal(source='gtr', signal_type=SignalType.GRANT, title=title, signal_date=date(2025, 6, 1),\n"
            "               raw={'matched_terms': terms})\n"
            "    return ok, score_signal(s, today=date(2026, 12, 3))\n"
            "ok1, plain = sig('Biochar carbon removal pilot')\n"
            "ok2, veneer = sig('Biochar carbon removal pilot with carbon credits, ESG reporting and a net zero pledge')\n"
            "ok3, single = sig('Biochar carbon removal pilot with carbon credits')\n"
            "ok4, policy = sig('Biochar carbon removal local industrial decarbonisation plan for the region')\n"
            "print(json.dumps([ok1, ok2, plain.score, veneer.score, veneer.score_reasons[-1], single.score, policy.score]))"
        )
        self.assertTrue(res[0] and res[1])
        self.assertLess(res[3], res[2])          # two veneer labels together: penalised
        self.assertEqual(res[5], res[2])         # one stray label on a strong match: not penalised
        self.assertLess(res[6], res[2] - 1.0)    # policy / plan wording: always penalised
        self.assertIn("greenwashing-style wording", " ".join(str(x) for x in res[4:]))

    def test_loose_only_match_is_penalised_and_loose_terms_not_counted(self):
        res = climate(
            "import json\n"
            "from datetime import date\n"
            "from core.domain import matches_domain, evidence_tier\n"
            "from core.models import Signal, SignalType\n"
            "from core.score import score_signal\n"
            "def sig(title):\n"
            "    ok, terms = matches_domain(title)\n"
            "    s = Signal(source='gtr', signal_type=SignalType.GRANT, title=title, signal_date=date(2025, 6, 1),\n"
            "               raw={'matched_terms': terms})\n"
            "    return ok, terms, score_signal(s, today=date(2026, 12, 3))\n"
            "ok1, t1, loose = sig('Wind turbine blade fatigue for sustainable composites')\n"
            "ok2, t2, firm = sig('Wind turbine blade fatigue for renewable energy generation')\n"
            "print(json.dumps([ok1, ok2, evidence_tier(t1), evidence_tier(t2), loose.score, firm.score,\n"
            "                  ' '.join(loose.score_reasons)]))"
        )
        self.assertTrue(res[0] and res[1])
        self.assertEqual(res[2], "loose")
        self.assertEqual(res[3], "firm")
        self.assertLess(res[4], res[5])
        self.assertIn("loose climate wording", res[6])


class ClimateOrganisations(unittest.TestCase):
    def test_research_bodies_consultancies_and_corporates_are_not_ventures(self):
        res = climate(
            "import json; from core.domain import is_company_org, is_large_corporate, any_company_org\n"
            "names = ['Hyperion Storage Ltd', 'Rothamsted Research Limited', 'Carbon Trust Advisory Ltd',\n"
            "         'Acme Sustainability Consulting Ltd', 'NIAB', 'Shell UK Limited', 'Kent County Council',\n"
            "         'Offset Markets Ltd']\n"
            "print(json.dumps({n: [is_company_org(n), is_large_corporate(n), any_company_org([n])] for n in names}))"
        )
        self.assertEqual(res["Hyperion Storage Ltd"], [True, False, True])
        for name in ("Rothamsted Research Limited", "Carbon Trust Advisory Ltd", "Acme Sustainability Consulting Ltd",
                     "NIAB", "Kent County Council", "Offset Markets Ltd"):
            self.assertFalse(res[name][0], name)
            self.assertFalse(res[name][2], name)
        self.assertTrue(res["Shell UK Limited"][1])
        self.assertFalse(res["Shell UK Limited"][2])

    def test_research_body_does_not_anchor_a_cluster(self):
        res = climate(
            "import json\n"
            "from datetime import date\n"
            "from core.cluster import build_ventures\n"
            "from core.models import Signal, SignalType\n"
            "def sig(i, orgs):\n"
            "    return Signal(source='gtr', signal_type=SignalType.GRANT, title=f'project {i}', organisations=orgs,\n"
            "                  signal_date=date(2025, 1, i), external_id=str(i), score=5.0)\n"
            "sigs = [sig(1, ['Rothamsted Research Limited']), sig(2, ['Rothamsted Research Limited']),\n"
            "        sig(3, ['Hyperion Storage Ltd']), sig(4, ['Hyperion Storage Ltd'])]\n"
            "print(json.dumps([v.name for v in build_ventures(sigs)]))"
        )
        self.assertEqual(res, ["HYPERION STORAGE LTD"])


class ClimateSubsectors(unittest.TestCase):
    def test_classification(self):
        res = climate(
            "import json\n"
            "from core.subsector import classify\n"
            "cases = {\n"
            "  'Sodium-ion battery cathode for grid-scale storage': 'storage',\n"
            "  'PEM electrolyser stack for green hydrogen production': 'hydrogen',\n"
            "  'Direct air capture with a solid sorbent': 'carbon_capture',\n"
            "  'Precision agriculture robots for soil and crop monitoring': 'agritech',\n"
            "  'Smart grid demand response and vehicle-to-grid control': 'grid',\n"
            "  'Offshore wind turbine foundations': 'wind_marine',\n"
            "  'Perovskite solar cell stability': 'solar',\n"
            "  'Quantum widgets': 'other',\n"
            "}\n"
            "print(json.dumps({t: classify(t, '', [])[0] == want for t, want in cases.items()}))"
        )
        self.assertTrue(all(res.values()), res)

    def test_wind_farm_is_not_agritech(self):
        res = climate(
            "import json; from core.subsector import classify; print(json.dumps(classify('Offshore wind farm cable monitoring', '', [])[0]))"
        )
        self.assertEqual(res, "wind_marine")


class ClimateReportShaping(unittest.TestCase):
    def test_subsector_quota_and_old_venture_pruning(self):
        res = climate(
            "import json\n"
            "from datetime import date\n"
            "from core.models import Signal, SignalType, Venture\n"
            "from core.subsector import apply_report_quota, assign_subsectors, prune_old_ventures\n"
            "def mk(i, title, score, terms, org='X%d Ltd'):\n"
            "    s = Signal(source='gtr', signal_type=SignalType.GRANT, title=title, signal_date=date(2025,1,1),\n"
            "               organisations=[org % i if '%d' in org else org], raw={'matched_terms': terms})\n"
            "    s.score = score; return s\n"
            "sigs = [mk(i, f'Green hydrogen electrolyser {i}', 20 - i, ['hydrogen', 'electrolyser']) for i in range(10)]\n"
            "sigs += [mk(100 + i, f'Smart grid demand response {i}', 5 - i, ['smart grid']) for i in range(3)]\n"
            "sigs.sort(key=lambda s: s.score, reverse=True)\n"
            "assign_subsectors(sigs)\n"
            "top = apply_report_quota(sigs, 6, 2)\n"
            "grid = sum(1 for s in top if 'grid' in s.title.lower())\n"
            "old = Signal(source='gtr', signal_type=SignalType.GRANT, title='t', organisations=['OLD CO LTD'],\n"
            "             raw={'company_info': {'1': {'name': 'OLD CO LTD', 'incorporated': '1990-01-01'}}})\n"
            "new = Signal(source='gtr', signal_type=SignalType.GRANT, title='t2', organisations=['NEW CO LTD'],\n"
            "             raw={'company_info': {'1': {'name': 'NEW CO LTD', 'incorporated': '2021-01-01'}}})\n"
            "kept = prune_old_ventures([Venture(name='OLD CO LTD', signals=[old], score=1, score_reasons=[]),\n"
            "                           Venture(name='NEW CO LTD', signals=[new], score=1, score_reasons=[])], [old, new])\n"
            "print(json.dumps([len(top), grid, [v.name for v in kept]]))"
        )
        self.assertEqual(res[0], 6)
        self.assertEqual(res[1], 2)              # grid signals pulled in despite lower scores
        self.assertEqual(res[2], ["NEW CO LTD"])  # 35-year-old company dropped from clusters


class DomainSeparation(unittest.TestCase):
    PATHS = (
        "import json, run\n"
        "print(json.dumps([str(run.DOMAIN_STATE_PATH.relative_to(run._ROOT)),\n"
        "                  str(run.DEFAULT_OUT_DIR.relative_to(run._ROOT)), run.REPORT_PREFIX]))"
    )

    def test_medtech_paths_unchanged(self):
        self.assertEqual(run_in_domain(None, self.PATHS), ["state/history.json", "reports", "medtech-scout"])

    def test_climate_history_and_reports_are_separate(self):
        self.assertEqual(
            run_in_domain("climate", self.PATHS),
            ["state/climate/history.json", "reports/climate", "climate-scout"],
        )


class MedtechUnchanged(unittest.TestCase):
    def test_medtech_matching_and_company_rules(self):
        res = run_in_domain(
            None,
            "import json\n"
            "from core.domain import matches_domain, is_company_org, is_large_corporate\n"
            "print(json.dumps([matches_domain('A microfluidic diagnostic for sepsis'),\n"
            "                  matches_domain('battery of tests for climate anxiety')[0],\n"
            "                  is_company_org('Rothamsted Research Limited'), is_large_corporate('Shell UK Limited')]))",
        )
        self.assertEqual(res, [[True, ["microfluidic diagnostic"]], False, True, False])


if __name__ == "__main__":
    unittest.main()
