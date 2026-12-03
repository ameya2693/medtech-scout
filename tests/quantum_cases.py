"""Quantum-profile cases. Must run with SCOUT_DOMAIN=quantum (core.domain reads
the profile at import time), so tests/test_quantum.py runs this file in a
subprocess. Payloads are SYNTHETIC; real-data checks happen on the Actions run.
"""

from __future__ import annotations

import csv
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
assert os.environ.get("SCOUT_DOMAIN") == "quantum", "run via tests/test_quantum.py"

from core import domain  # noqa: E402
from core.cluster import build_ventures  # noqa: E402
from core.models import Signal, SignalType  # noqa: E402
from core.score import score_signals  # noqa: E402
from report import company_led  # noqa: E402
from report.markdown import build_report  # noqa: E402
from sources import gtr  # noqa: E402


def sig(title, lead, orgs=None, *, source="gtr", funder="Innovate UK", cat="Collaborative R&D",
        d=date(2026, 6, 1), regnum="", terms=("quantum computer",)):
    raw = {"lead_org_name": lead, "lead_org_regnum": regnum, "funder": funder,
           "grant_category": cat, "matched_terms": list(terms)}
    return Signal(source=source, signal_type=SignalType.GRANT, title=title,
                  organisations=list(orgs if orgs is not None else [lead]),
                  signal_date=d, external_id=title, url=f"https://x/{abs(hash(title))}", raw=raw)


class ProfileTests(unittest.TestCase):
    def test_profile_loaded(self):
        self.assertEqual(domain.DOMAIN_NAME, "quantum")
        self.assertEqual(domain.DOMAIN_TITLE, "Quantum Venture Scout")
        self.assertEqual(len(domain.gtr_search_terms()), 11)
        self.assertIn("cryogenic", domain.gtr_search_terms())
        self.assertEqual(gtr.MAX_PAGES_PER_QUERY, 20)
        self.assertIn("G06N10", domain.CPC_CLASSES)
        from core import cluster
        self.assertEqual(cluster.MAX_PROJECTS_PER_VENTURE, 30)

    def test_reports_and_history_are_per_domain(self):
        import run
        self.assertEqual(run.DEFAULT_OUT_DIR, ROOT / "reports" / "quantum")
        self.assertEqual(run.REPORT_PREFIX, "quantum-scout")
        self.assertEqual(run.DOMAIN_STATE_PATH, ROOT / "state" / "quantum" / "history.json")

    def test_domain_matching(self):
        ok, _ = domain.matches_domain("Scalable superconducting qubit control electronics")
        self.assertTrue(ok)
        ok, _ = domain.matches_domain("Cryogenic tank insulation for liquid hydrogen aircraft")
        self.assertFalse(ok)  # 'cryogenic' alone is not quantum
        ok, _ = domain.matches_domain("Cryogenic CMOS readout for a fault-tolerant quantum computer")
        self.assertTrue(ok)
        ok, _ = domain.matches_domain("Quantum dot displays for televisions")
        self.assertFalse(ok)

    def test_title_stoplist_drops_hubs(self):
        self.assertTrue(domain.is_stoplisted_title("UK Quantum Technology Hub in Sensing, Imaging and Timing"))
        self.assertTrue(domain.is_stoplisted_title("QCS Hub Partnership Resource call"))
        self.assertFalse(domain.is_stoplisted_title("Trapped-ion quantum computer demonstrator"))
        proj = {"title": "Integrated Quantum Networks Hub", "abstractText": "quantum key distribution",
                "id": "u1", "links": {"link": []}}
        self.assertIsNone(gtr._project_to_signal(proj))
        proj["title"] = "QKD over metro fibre"
        self.assertIsNotNone(gtr._project_to_signal(proj))

    def test_research_bodies_not_companies(self):
        for name in ["National Quantum Computing Centre", "NPL Management Limited",
                     "National Physical Laboratory", "Compound Semiconductor Applications Catapult Limited",
                     "Science and Technology Facilities Council", "UK Quantum Technology Hub Ltd",
                     "Defence Science and Technology Laboratory"]:
            self.assertFalse(domain.is_company_org(name) and not domain.is_large_corporate(name), name)

    def test_corporates(self):
        for name in ["IBM United Kingdom Limited", "Google UK Limited", "TOSHIBA EUROPE LIMITED",
                     "British Telecommunications Plc", "BT Group plc", "Airbus Defence and Space Ltd",
                     "THALES UK LIMITED"]:
            self.assertTrue(domain.is_large_corporate(name), name)
        self.assertFalse(domain.is_large_corporate("Oxford Ionics Ltd"))
        self.assertFalse(domain.is_large_corporate("Phasecraft Ltd"))


class CompanyLedTests(unittest.TestCase):
    def setUp(self):
        self.signals = [
            sig("Ion trap chip A", "Oxford Ionics Ltd"),
            sig("Ion trap chip B", "Oxford Ionics Ltd", d=date(2025, 3, 1)),
            sig("Algorithms for chemistry", "PHASECRAFT", regnum=""),   # Innovate UK lead, no suffix
            sig("University QKD", "University of Bristol", funder="EPSRC", cat="Research Grant"),
            sig("BT QKD trial", "British Telecommunications Plc"),
            sig("Testbed at NQCC", "National Quantum Computing Centre"),
            sig("EU photonic QC", "QUANDELA SAS (FR)", ["QUANDELA SAS (FR)", "SORBONNE UNIVERSITE (FR)"],
                source="cordis", funder="", cat=""),
            sig("EU consortium", "UNIVERSITEIT LEIDEN (NL)", ["UNIVERSITEIT LEIDEN (NL)", "QPHOX BV (NL)"],
                source="cordis", funder="", cat=""),
            sig("Lab-led EPSRC grant", "SOMECOMPANY", funder="EPSRC", cat="Research Grant"),
        ]

    def test_lead_detection(self):
        led = {s.title for s in self.signals if domain.lead_org_is_company(s)}
        self.assertEqual(led, {"Ion trap chip A", "Ion trap chip B", "Algorithms for chemistry", "EU photonic QC"})

    def test_csv_and_markdown(self):
        score_signals(self.signals, today=date(2026, 12, 3))
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "quantum-company-led.csv"
            n = company_led.write_csv(self.signals, p)
            self.assertEqual(n, 4)
            rows = list(csv.DictReader(p.open()))
            self.assertEqual(rows[0]["lead_company"], "Oxford Ionics Ltd")
            self.assertEqual(rows[0]["start_date"], "2026-06-01")  # newest first within a company
            self.assertEqual(rows[-1]["lead_company"], "QUANDELA SAS (FR)")
        md = company_led.markdown_section(self.signals, csv_name="x.csv")
        self.assertIn("4 projects led by 3 companies", md[2])
        report = build_report(self.signals, new_keys=set(), title=domain.DOMAIN_TITLE,
                              domain_label=domain.DOMAIN_LABEL, extra_sections=md,
                              ventures=build_ventures(self.signals))
        self.assertTrue(report.startswith("# Quantum Venture Scout"))
        self.assertIn("All company-led projects", report)
        self.assertIn("OXFORD IONICS LTD — 2 signals", report)

    def test_corporate_and_stoplist_never_anchor(self):
        extra = [sig("BT two", "British Telecommunications Plc"), sig("NPL a", "NPL", ["NPL"]),
                 sig("NPL b", "NPL", ["NPL"])]
        names = {v.name for v in build_ventures(self.signals + extra)}
        self.assertNotIn("BRITISH TELECOMMUNICATIONS PLC", names)
        self.assertNotIn("NPL", names)


if __name__ == "__main__":
    unittest.main(verbosity=2)
