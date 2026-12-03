"""Offline tests for the AI scout (run with SCOUT_DOMAIN=ai).

    SCOUT_DOMAIN=ai python -m pytest tests/test_ai_scout.py -q

OpenAlex parsing runs against the real payloads committed by the live probe
(probe_out/ai/). GitHub and Hugging Face records mirror the confirmed shapes.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from pathlib import Path

import unittest

# Only run when explicitly asked for. Setting SCOUT_DOMAIN here (as an earlier
# version did) leaked the 'ai' profile into every later test module under
# `python -m unittest discover`, which the other workflows run before scouting.
# unittest.SkipTest at import is honoured by both unittest and pytest.
if os.environ.get("SCOUT_DOMAIN") != "ai":
    raise unittest.SkipTest("needs SCOUT_DOMAIN=ai (run this file on its own)")
if "core.domain" in sys.modules and sys.modules["core.domain"].DOMAIN_NAME != "ai":
    raise unittest.SkipTest("core.domain already loaded for another domain; run this file on its own")
try:
    import pytest
except ImportError:  # pytest is not in requirements.txt
    raise unittest.SkipTest("needs pytest")

from core.cluster import build_ventures, company_key  # noqa: E402
from core.domain import DOMAIN_NAME, STATE_DIR, matches_domain  # noqa: E402
import run  # noqa: E402
from core.models import Signal, SignalType  # noqa: E402
from core.score import score_signals  # noqa: E402
from sources import github_orgs, huggingface, openalex  # noqa: E402
from sources.geo import country_from_location  # noqa: E402

PROBE = Path(__file__).resolve().parent.parent / "probe_out" / "ai"
TODAY = date(2026, 12, 3)


def test_domain_paths_are_separate():
    assert DOMAIN_NAME == "ai"
    assert STATE_DIR.name == "ai"
    assert run.DOMAIN_STATE_PATH.parts[-2:] == ("ai", "history.json")
    assert run.DEFAULT_OUT_DIR.name == "ai" and run.REPORT_PREFIX == "ai-scout"


@pytest.mark.parametrize("text,ok", [
    ("Deep learning for protein design", True),
    ("Machine learning predictive maintenance for wind turbines", True),
    ("Physics-informed neural networks for aerodynamics", True),
    ("LLM chatbot for marketing teams", False),
    ("A diffusion model for microprocessor layout", False),   # 'fusion' / 'crop' substring traps
    ("Graph neural network for crystal structure prediction", True),
])
def test_domain_scope(text, ok):
    assert matches_domain(text)[0] is ok


@pytest.mark.parametrize("loc,cc", [
    ("London, UK", "GB"), ("Bengaluru, India", "IN"), ("Berlin", "DE"), ("Zürich, Switzerland", "CH"),
    ("Cambridge", "GB"), ("Cambridge, MA", None), ("London, Ontario", None), ("San Francisco", None),
    ("Paris, Texas", None), ("Remote", None), ("", None),
])
def test_country_from_location(loc, cc):
    assert country_from_location(loc) == cc


def test_openalex_abstract_and_names():
    assert openalex.abstract_from_index({"a": [1], "Hello": [0]}) == "Hello a"
    assert openalex.clean_institution_name("Google DeepMind (United Kingdom)") == "Google DeepMind"
    assert openalex.company_from_raw_affiliation("Acme Bio Ltd., Cambridge, United Kingdom") == ("Acme Bio Ltd", "GB")
    assert openalex.company_from_raw_affiliation("Acme Inc., Boston, USA") is None


@pytest.mark.skipif(not (PROBE / "oa_works_company_gb.json").exists(), reason="no probe output")
def test_openalex_real_payload_filters_big_tech_and_foreign_companies():
    works = []
    for f in ("oa_works_company_gb.json", "oa_works_company_in_ai.json", "oa_works_concept_ml.json"):
        works += json.loads((PROBE / f).read_text())["results"]
    sigs = [s for s in (openalex.work_to_signal(w) for w in works) if s]
    for s in sigs:
        assert s.signal_type is SignalType.PUBLICATION
        assert s.raw["company_orgs"], "every emitted paper must have a target-region company"
        for org in s.raw["company_orgs"]:
            assert "DeepMind" not in org and "Microsoft" not in org and "Samsung" not in org
            assert org.endswith(")") and org[-3:-1].isalpha()
    # The real IN result 'TheoPhysEval' has only Google DeepMind (a big corporate) as company: dropped.
    assert not any("TheoPhysEval" in s.title for s in sigs)


def _org(**kw):
    base = {"login": "acmeai", "name": "Acme AI", "location": "London, UK", "blog": "https://acme.ai",
            "created_at": "2024-03-01T00:00:00Z", "description": "Machine learning for drug discovery"}
    base.update(kw)
    return base


REPOS = [{"full_name": "acmeai/molgen", "name": "molgen", "description": "Generative models for drug design",
          "topics": ["drug-discovery", "deep-learning"], "stargazers_count": 120,
          "created_at": "2026-05-01T00:00:00Z", "fork": False}]


def test_github_org_classification():
    assert github_orgs.classify_org(_org())[:2] == (True, 0.6)
    assert github_orgs.classify_org(_org(name="Acme AI Ltd"))[:2] == (True, 1.0)
    assert github_orgs.classify_org(_org(name="Smith Lab"))[0] is False
    assert github_orgs.classify_org(_org(name="Acyclic Labs"))[0] is True
    assert github_orgs.classify_org(_org(blog="https://www.ox.ac.uk/acme"))[0] is False
    assert github_orgs.classify_org(_org(blog=""))[0] is False


def test_github_org_to_signal_region_and_age_filters():
    s = github_orgs.org_to_signal(_org(), REPOS, TODAY)
    assert s and s.organisations == ["Acme AI (GB)"] and s.raw["company_orgs"] == ["Acme AI (GB)"]
    assert 0 < s.raw["traction_bonus"] <= 1.0
    assert github_orgs.org_to_signal(_org(location="Palo Alto, CA"), REPOS, TODAY) is None
    assert github_orgs.org_to_signal(_org(created_at="2012-01-01T00:00:00Z"), REPOS, TODAY) is None
    assert github_orgs.org_to_signal(_org(login="google", name="Google"), REPOS, TODAY) is None


class FakeHF:
    exhausted = False

    def get(self, path, params=None):
        if path == "/quicksearch":
            return {"orgs": [{"name": "AcmeAI", "fullname": "Acme AI Ltd"}, {"name": "x", "fullname": "Other"}]}
        if path.endswith("/overview"):
            return {"fullname": "Acme AI Ltd", "details": "Protein design with deep learning",
                    "numModels": 4, "numDatasets": 2, "numFollowers": 63, "isVerified": False}
        if path == "/models":
            return [{"id": "AcmeAI/m1", "lastModified": "2026-11-20T00:00:00.000Z", "tags": ["biology", "region:us"],
                     "downloads": 10}]
        return None


def test_cross_source_cluster_merges_one_company(tmp_path):
    gh = github_orgs.org_to_signal(_org(), REPOS, TODAY)
    paper = Signal(source="openalex", signal_type=SignalType.PUBLICATION, title="Diffusion models for molecules",
                   organisations=["Acme AI (GB)", "University of Oxford (GB)"], signal_date=date(2026, 11, 1),
                   external_id="W1", raw={"matched_terms": ["deep learning", "molecular"],
                                          "company_orgs": ["Acme AI (GB)"], "company_confidence": 1.0})
    grant = Signal(source="gtr", signal_type=SignalType.GRANT, title="ML drug discovery feasibility",
                   organisations=["ACME AI LIMITED"], signal_date=date(2026, 6, 1), external_id="G1",
                   raw={"matched_terms": ["machine learning drug discovery"], "grant_category": "Feasibility Studies"})
    pool = score_signals([gh, paper, grant], today=TODAY)
    hf = huggingface.corroborate(pool, client=FakeHF(), cache_path=tmp_path / "hf.json")
    assert len(hf) == 1 and hf[0].organisations[0] in {"Acme AI (GB)", "ACME AI LIMITED"}
    ventures = build_ventures(score_signals(pool + hf, today=TODAY))
    assert len(ventures) == 1
    v = ventures[0]
    assert company_key(v.name) == "ACME AI"
    assert {s.source for s in v.signals} == {"github", "openalex", "gtr", "huggingface"}


def test_explicit_company_bonus_scaled_by_confidence():
    gh = github_orgs.org_to_signal(_org(), REPOS, TODAY)
    score_signals([gh], today=TODAY)
    assert any("company organisation present (GitHub org with own website" in r and "+1.50" in r
               for r in gh.score_reasons)


def test_openalex_emits_small_target_company_and_skips_subsidiary():
    def inst(name, cc, lineage_len=1, typ="company"):
        return {"display_name": name, "country_code": cc, "type": typ,
                "lineage": [f"https://openalex.org/I{i}" for i in range(lineage_len)]}
    work = {
        "id": "https://openalex.org/W123", "display_name": "Graph neural networks for battery electrolyte design",
        "publication_date": "2026-11-10", "doi": "https://doi.org/10.1/x",
        "abstract_inverted_index": {"Machine": [0], "learning": [1], "for": [2], "materials": [3], "discovery": [4]},
        "authorships": [
            {"author": {"display_name": "A. Founder"}, "institutions": [inst("Polaris Materials (United Kingdom)", "GB")]},
            {"author": {"display_name": "B. Corp"}, "institutions": [inst("Fujitsu (United Kingdom)", "GB", 2)]},
            {"author": {"display_name": "C. Prof"}, "institutions": [inst("University of Leeds", "GB", typ="education")]},
            {"author": {"display_name": "D. Startup"}, "institutions": [],
             "raw_affiliation_strings": ["Quanta Labs Pvt Ltd, Bengaluru, India"]},
        ],
    }
    s = openalex.work_to_signal(work)
    assert s is not None
    assert s.raw["company_orgs"] == ["Polaris Materials (GB)", "Quanta Labs Pvt Ltd (IN)"]
    assert "Fujitsu (GB)" not in s.raw["company_orgs"]
    assert s.raw["regions"] == ["India", "UK"] and s.raw["company_confidence"] == 1.0
    assert s.people == ["A. Founder", "D. Startup"]


class EmptyHF(FakeHF):
    def get(self, path, params=None):
        if path.endswith("/overview"):
            return {"fullname": "Acme AI Ltd", "numModels": 0, "numDatasets": 0, "numSpaces": 0, "numFollowers": 1}
        if path == "/models":
            return []
        return super().get(path, params)


def test_empty_hugging_face_org_is_not_corroboration(tmp_path):
    gh = github_orgs.org_to_signal(_org(), REPOS, TODAY)
    assert huggingface.corroborate(score_signals([gh], today=TODAY), client=EmptyHF(),
                                   cache_path=tmp_path / "hf.json") == []


def test_ai_native_section_lists_non_grant_signals():
    from report.markdown import ai_native_section
    gh = github_orgs.org_to_signal(_org(), REPOS, TODAY)
    grant = Signal(source="gtr", signal_type=SignalType.GRANT, title="g", external_id="G9", raw={"matched_terms": []})
    lines = ai_native_section(score_signals([gh, grant], today=TODAY), {gh.dedup_key()})
    body = "\n".join(lines)
    assert "GitHub org Acme AI" in body and "| gtr |" not in body and "🆕" in body


def test_openalex_drops_established_companies():
    s = Signal(source="openalex", signal_type=SignalType.PUBLICATION, title="t",
               organisations=["Big Chem (DE)", "Tiny AI (GB)", "Uni X (GB)"],
               raw={"company_orgs": ["Big Chem (DE)", "Tiny AI (GB)"],
                    "company_ids": {"Big Chem (DE)": "I1", "Tiny AI (GB)": "I2"},
                    "company_regions": {"Big Chem (DE)": "EU", "Tiny AI (GB)": "UK"}, "regions": ["EU", "UK"]})
    only_big = Signal(source="openalex", signal_type=SignalType.PUBLICATION, title="u",
                      organisations=["Big Chem (DE)"], raw={"company_orgs": ["Big Chem (DE)"],
                                                           "company_ids": {"Big Chem (DE)": "I1"}})
    out = openalex.drop_established([s, only_big], {"I1": 25000, "I2": 4})
    assert len(out) == 1 and out[0].raw["company_orgs"] == ["Tiny AI (GB)"]
    assert out[0].raw["regions"] == ["UK"] and out[0].organisations[0] == "Tiny AI (GB)"
