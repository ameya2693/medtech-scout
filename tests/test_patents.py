"""Offline tests for the EPO patent client and person linking.

Synthetic records follow the structure confirmed by probes/probe_epo.py (2026-12-04);
leaf details (classification parts, IPCR text, document-id dates) follow OPS's
published format and are also re-checked by the coverage line in the patents report.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from persons import patents  # noqa: E402
from persons.models import Person  # noqa: E402
from persons.score import score_person  # noqa: E402
from sources import epo  # noqa: E402


def setUpModule():
    # Offline: the employer lookup must never reach GtR from tests.
    import persons.pipeline as _pl
    _orig = _pl.apply_employers
    _pl.apply_employers = lambda people, cache, regions, **kw: _orig(
        people, cache, regions, **{**kw, "fetch_employer": kw.get("fetch_employer") or (lambda _id: "")})

TODAY = date(2026, 12, 4)


def party(kind, names_original, names_epodoc=()):
    items = [{"@data-format": "original", "@sequence": str(i + 1),
              f"{kind}-name": {"name": {"$": n}}} for i, n in enumerate(names_original)]
    items += [{"@data-format": "epodoc", "@sequence": str(i + 1),
               f"{kind}-name": {"name": {"$": n}}} for i, n in enumerate(names_epodoc)]
    return {kind: items}


def doc(number, family, title, *, applicants, inventors, pub="20260611", prio="20250115",
        cpc=(("A", "61", "B", "5", "145"),), ipcr=None, epodoc_apps=(), epodoc_invs=()):
    cc, num, kind = number[:2], number[2:-2], number[-2:]
    bib = {
        "publication-reference": {"document-id": [
            {"@document-id-type": "docdb", "country": {"$": cc}, "doc-number": {"$": num},
             "kind": {"$": kind}, "date": {"$": pub}}]},
        "application-reference": {"document-id": [{"@document-id-type": "docdb", "date": {"$": prio}}]},
        "priority-claims": {"priority-claim": [{"@sequence": "1", "document-id": {"date": {"$": prio}}}]},
        "parties": {"applicants": party("applicant", applicants, epodoc_apps),
                    "inventors": party("inventor", inventors, epodoc_invs)},
        "invention-title": [{"@lang": "en", "$": title}, {"@lang": "fr", "$": "Titre"}],
    }
    if cpc:
        bib["patent-classifications"] = {"patent-classification": [
            {"section": {"$": s}, "class": {"$": c}, "subclass": {"$": sc},
             "main-group": {"$": g}, "subgroup": {"$": sg}} for s, c, sc, g, sg in cpc]}
    if ipcr:
        bib["classifications-ipcr"] = {"classification-ipcr": [{"@sequence": "1", "text": {"$": ipcr}}]}
    return {"@family-id": family, "@country": cc, "@doc-number": num, "@kind": kind,
            "bibliographic-data": bib}


HW = doc("GB2600001A1", "F1", "Microfluidic cfDNA extraction cartridge",
         applicants=["Heriot-Watt University"], inventors=["KERSAUDY-KERHOAS, Maïwenn", "SMITH, John"],
         epodoc_apps=["UNIV HERIOT WATT [GB]"], epodoc_invs=["KERSAUDY-KERHOAS MAIWENN [GB]"])
HW_WO = doc("WO2026123456A1", "F1", "Microfluidic cfDNA extraction cartridge",
            applicants=["HERIOT-WATT UNIVERSITY [GB]"], inventors=["KERSAUDY-KERHOAS MAIWENN"],
            pub="20260801")
IMP_CO = doc("EP4500000A1", "F2", "Wearable sweat sensor",
             applicants=["IMPERIAL COLLEGE INNOVATIONS LTD [GB]", "Acme Sensors Ltd"],
             inventors=["Au, Sam"], prio="20240301", cpc=None, ipcr="A61B   5/145       20060101AFI20250101BHEP")
IMP_ONLY = doc("GB2600002A1", "F3", "Implantable glucose monitor",
               applicants=["Imperial College Innovations Limited"], inventors=["Doe, Jane"], prio="20190101")
OTHER = doc("US20260001A1", "F4", "Unrelated",
            applicants=["The Trustees of the University of Pennsylvania"], inventors=["Roe, R"])


class ParseTests(unittest.TestCase):
    def test_fields(self):
        p = patents.parse_publication(HW)
        self.assertEqual(p.number, "GB2600001A1")
        self.assertEqual(p.family_id, "F1")
        self.assertEqual(p.title, "Microfluidic cfDNA extraction cartridge")
        self.assertEqual(p.cpc, ["A61B5/145"])
        self.assertEqual((p.pub_date, p.priority_date), (date(2026, 6, 11), date(2025, 1, 15)))
        self.assertEqual(p.applicants, ["Heriot-Watt University"])        # 'original' format preferred
        self.assertEqual(len(p.inventors), 2)

    def test_ipcr_fallback_and_country_suffix_strip(self):
        p = patents.parse_publication(IMP_CO)
        self.assertEqual(p.cpc, ["A61B5/145"])
        self.assertIn("IMPERIAL COLLEGE INNOVATIONS LTD", p.applicants)

    def test_malformed_record_is_skipped(self):
        self.assertIsNone(patents.parse_publication({"bibliographic-data": "garbage"}))


class FamilyTests(unittest.TestCase):
    def setUp(self):
        pubs = [patents.parse_publication(d) for d in (HW, HW_WO, IMP_CO, IMP_ONLY, OTHER)]
        self.fams = patents.build_families(pubs)

    def test_grouping_and_jurisdictions(self):
        f = self.fams["F1"]
        self.assertEqual(f.numbers, ["GB2600001A1", "WO2026123456A1"])
        self.assertEqual(f.jurisdictions, ["GB", "WO"])
        self.assertEqual(f.latest_publication, date(2026, 8, 1))
        self.assertEqual(len(f.applicants), 1)    # 'Heriot-Watt University' == 'HERIOT-WATT UNIVERSITY'

    def test_applicant_classification(self):
        self.assertEqual(self.fams["F1"].institutions, ["heriot-watt"])
        self.assertTrue(self.fams["F1"].university_only)
        self.assertEqual(self.fams["F2"].company_coapplicants, ["Acme Sensors Ltd"])   # TTO 'Ltd' is not a company
        self.assertFalse(self.fams["F2"].university_only)
        self.assertTrue(self.fams["F3"].university_only)
        self.assertEqual(self.fams["F4"].institutions, [])    # not a target institution

    def test_institution_keys(self):
        k = patents.institution_key
        self.assertEqual(k("CAMBRIDGE ENTERPRISE LIMITED"), "cambridge")
        self.assertEqual(k("UNIVERSITY OF CAMBRIDGE"), "cambridge")
        self.assertEqual(k("THE UNIVERSITY COURT OF THE UNIVERSITY OF EDINBURGH"), "edinburgh")
        self.assertEqual(k("KING S COLLEGE LONDON"), "kcl")
        self.assertEqual(k("UCL BUSINESS LTD"), "ucl")
        self.assertEqual(k("CITY ST GEORGES UNIV OF LONDON"), "st-georges")
        self.assertIsNone(k("University College Cork"))
        self.assertIsNone(k("Edinburgh Instruments Ltd"))


class MatchTests(unittest.TestCase):
    def test_name_variants(self):
        m = patents.name_match
        self.assertTrue(m("Maiwenn KERSAUDY-KERHOAS", "KERSAUDY-KERHOAS, Maïwenn"))
        self.assertTrue(m("Maiwenn Kersaudy-Kerhoas", "KERSAUDY-KERHOAS MAIWENN"))
        self.assertTrue(m("Sam Au", "Au, Sam"))
        self.assertTrue(m("Ali K. Yetisen", "YETISEN ALI KEMAL"))
        self.assertFalse(m("Sam Au", "Au, Peter"))           # initial mismatch
        self.assertFalse(m("Sam Au", "Auer, Samuel"))        # token, not substring
        self.assertFalse(m("Sam", "Sam, Smith"))             # single-token name never matches

    def test_link_requires_same_institution(self):
        fams = patents.build_families([patents.parse_publication(HW)])
        hw = Person("P1", name="Maiwenn KERSAUDY-KERHOAS", institutions=["Heriot-Watt University"])
        same_name_elsewhere = Person("P2", name="Maiwenn Kersaudy-Kerhoas", institutions=["University of Leeds"])
        no_inst = Person("P3", name="Maiwenn Kersaudy-Kerhoas", institutions=[])
        linked = patents.link_people(fams, [hw, same_name_elsewhere, no_inst])
        self.assertEqual(set(linked), {"P1"})
        self.assertIn("same institution (heriot-watt)", fams["F1"].matched_people[0][1])


class QueryTests(unittest.TestCase):
    def test_queries_follow_region_and_window(self):
        qs = patents.build_queries(["edinburgh"], today=TODAY)
        keys = {k for k, _ in qs}
        self.assertEqual(keys, {"edinburgh", "heriot-watt", "napier"})
        self.assertTrue(all("pd>=20241204" in q and "cpc=A61B" in q and "cpc=G01N33" in q for _, q in qs))
        self.assertGreater(len(patents.build_queries([], today=TODAY)), len(qs))


class ScoreTests(unittest.TestCase):
    def _person(self, fams):
        from persons.models import GrantRecord, PersonGrant
        g = GrantRecord("G", "Microfluidic diagnostic", "EPSRC", "Research Grant", "neutral",
                        date(2025, 1, 1), None, "", "ORG", 1, [("P", "PI")], ["microfluidic", "diagnostic"])
        p = Person("P", name="X Y", grants=[PersonGrant(g, "PI", "Heriot-Watt University")],
                   institutions=["Heriot-Watt University"])
        p.patent_families = fams
        return score_person(p, today=TODAY)

    def test_patent_signals_rank_as_designed(self):
        fams = patents.build_families([patents.parse_publication(d) for d in (HW, IMP_CO, IMP_ONLY)])
        none = self._person([]).score
        uni = self._person([fams["F1"]]).score
        co = self._person([fams["F2"]]).score
        stale = self._person([fams["F3"]]).score
        self.assertGreater(uni, stale)
        self.assertGreater(stale, co)
        self.assertGreater(co, none)
        two = self._person([fams["F1"], fams["F3"]])
        self.assertGreater(two.score, uni)
        self.assertTrue(any("repeat filings" in r for r in two.score_reasons))
        self.assertTrue(any("possibly a spin-out" in r for r in self._person([fams["F2"]]).score_reasons))


class FakeResp:
    def __init__(self, status, body=None, text=""):
        self.status_code, self._body = status, body
        self.text = text or json.dumps(body or {})

    def json(self):
        return self._body


class FakeSession:
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def post(self, *a, **k):
        return FakeResp(200, {"access_token": "t"})

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append(params["Range"])
        return self.pages.pop(0)


def page(total, docs):
    return FakeResp(200, {"ops:world-patent-data": {"ops:biblio-search": {
        "@total-result-count": str(total),
        "ops:search-result": {"exchange-documents": [{"exchange-document": d} for d in docs]}}}})


class ClientTests(unittest.TestCase):
    def setUp(self):
        import os
        os.environ.setdefault("EPO_CONSUMER_KEY", "k")
        os.environ.setdefault("EPO_CONSUMER_SECRET", "s")
        epo.PAUSE_S = 0

    def test_pagination(self):
        s = FakeSession([page(150, [HW] * 100), page(150, [IMP_CO] * 50)])
        out = list(epo.EPOClient(session=s).search("q"))
        self.assertEqual(len(out), 150)
        self.assertEqual(s.calls, ["1-100", "101-200"])

    def test_zero_hits_404_is_empty_not_error(self):
        s = FakeSession([FakeResp(404, text="<fault><code>SERVER.EntityNotFound</code></fault>")])
        self.assertEqual(list(epo.EPOClient(session=s).search("q")), [])

    def test_hard_error_raises(self):
        s = FakeSession([FakeResp(400, text="<fault><code>CLIENT.InvalidQuery</code></fault>")])
        with self.assertRaises(epo.EPOError):
            list(epo.EPOClient(session=s).search("q"))


class EndToEndTests(unittest.TestCase):
    def test_fixture_run_writes_both_reports_and_links_inventor(self):
        import test_persons as tp
        projects = [tp.project("1", "Microfluidic sepsis diagnostic", funder="MRC",
                               category="Research Grant", lead="ORG-HW", pi="P-HW")]
        orgs = {"ORG-HW": {"name": "Heriot-Watt University", "has_regnum": False, "reg_number": ""}}
        with tempfile.TemporaryDirectory() as td:
            fx, out = Path(td) / "fx.json", Path(td) / "out.md"
            fx.write_text(json.dumps({"projects": projects, "organisations": orgs,
                                      "persons": {"P-HW": "Maiwenn KERSAUDY-KERHOAS"},
                                      "epo_documents": [HW, HW_WO, IMP_CO, OTHER]}))
            r = subprocess.run([sys.executable, str(ROOT / "run_persons.py"), "--fixture", str(fx),
                                "--out", str(out), "--region", "edinburgh"],
                               capture_output=True, text=True, cwd=ROOT,
                               env={"PYTHONPATH": str(ROOT), "PATH": "/usr/bin:/bin"})
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            people_md = out.read_text()
            patents_md = (Path(td) / "out-patents.md").read_text()
        self.assertIn("Patent families (as inventor)", people_md)
        self.assertIn("inventor on patent family", people_md)
        self.assertIn("Microfluidic cfDNA extraction cartridge", patents_md)
        self.assertIn("Maiwenn KERSAUDY-KERHOAS", patents_md)      # linked PI shown
        self.assertNotIn("SMITH", patents_md)                       # unlinked inventors are not named
        self.assertNotIn("Wearable sweat sensor", patents_md)       # Imperial family: outside the edinburgh region


if __name__ == "__main__":
    unittest.main()


class RelevanceAndApplicantTests(unittest.TestCase):
    def test_area_from_cpc(self):
        a = patents.cpc_area
        self.assertEqual(a(["A61M5/142", "A61K9/00"]), "device")            # device wins
        self.assertEqual(a(["G01N33/5438"]), "diagnostic")
        self.assertEqual(a(["C12Q1/6886", "A61P35/00"]), "biomarker / therapeutic")
        self.assertEqual(a(["A61K39/395", "C07K16/28"]), "therapeutic")
        self.assertEqual(a(["F28D15/02"]), "other")

    def test_non_profits_are_not_companies_and_corporates_are_split_from_small_companies(self):
        d = doc("WO2026000009A1", "F9", "Neural probe", applicants=[
            "Imperial College Innovations Limited", "Beth Israel Deaconess Medical Center, Inc.",
            "MAX-PLANCK-GESELLSCHAFT ZUR FÖRDERUNG DER WISSENSCHAFTEN E.V.",
            "Fundació Institució Catalana de Recerca I Estudis Avançats",
            "GLAXOSMITHKLINE INTELLECTUAL PROPERTY DEVELOPMENT LIMITED", "Neuroharmonics Ltd",
            "TOTALENERGIES ONETECH", "Smith, John"], inventors=["Smith, John"])
        f = patents.build_families([patents.parse_publication(d)])["F9"]
        self.assertEqual(f.large_coapplicants, ["GLAXOSMITHKLINE INTELLECTUAL PROPERTY DEVELOPMENT LIMITED"])
        self.assertEqual(sorted(f.small_coapplicants), ["Neuroharmonics Ltd", "TOTALENERGIES ONETECH"])
        # 'Smith, John' is an inventor-applicant, not a company

    def test_therapeutic_patent_scores_below_device_patent(self):
        dev = doc("GB2600010A1", "D", "Infusion pump", applicants=["Heriot-Watt University"],
                  inventors=["A, B"], cpc=(("A", "61", "M", "5", "142"),))
        thera = doc("GB2600011A1", "T", "Antibody", applicants=["Heriot-Watt University"],
                    inventors=["A, B"], cpc=(("A", "61", "K", "39", "395"),))
        fams = patents.build_families([patents.parse_publication(x) for x in (dev, thera)])
        s = ScoreTests()._person
        self.assertGreater(s([fams["D"]]).score, s([fams["T"]]).score)
        self.assertTrue(any("area therapeutic" in r for r in s([fams["T"]]).score_reasons))
