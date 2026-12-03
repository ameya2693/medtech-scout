"""Checks for the semis profile. Run in a subprocess with SCOUT_DOMAIN=semis
(the profile is chosen at import time), see tests/test_semis.py."""
from datetime import date, timedelta

from core import domain as d
from core.cluster import build_ventures
from core.ip_priority import patent_priorities
from core.models import Signal, SignalType
from core.score import score_signals
from report.markdown import build_report

assert d.DOMAIN_NAME == "semis"
assert len(d.gtr_search_terms()) == 12

# matching: short acronyms must not fire inside ordinary words
assert d.matches_domain("GaN-on-Si power transistors for EV inverters")[0]
assert d.matches_domain("A RISC-V core for edge AI")[0]
assert not d.matches_domain("Organic farming basic input study")[0]
assert not d.matches_domain("Lab-on-chip diagnostic for sepsis")[0]

# stoplists
for body in ["CSA Catapult", "Compound Semiconductor Applications Catapult Limited",
             "Compound Semiconductor Centre Limited", "PhotonDelta", "IMEC VZW", "Tyndall National Institute"]:
    assert not d.is_company_org(body), body
for corp in ["Arm Limited", "Intel Corporation", "TSMC", "Infineon Technologies UK Ltd", "NXP Semiconductors",
             "STMicroelectronics SRL", "Samsung Electronics", "Wolfspeed Inc"]:
    assert d.is_large_corporate(corp), corp
for ok in ["Robotic Arm Ltd", "Intelligent Chips Ltd", "Clas-SiC Wafer Fab Ltd"]:
    assert not d.is_large_corporate(ok), ok

today = date.today()


def grant(title, orgs, category="Collaborative R&D", days=200, info=None):
    s = Signal(source="gtr", signal_type=SignalType.GRANT, title=title, summary=title,
               organisations=orgs, signal_date=today - timedelta(days=days), external_id=title,
               raw={"matched_terms": d.matches_domain(title)[1], "grant_category": category})
    if info:
        s.raw["company_info"] = {info["number"]: info}
    return s


young = {"number": "SC700001", "name": "NOVAGAN LTD", "status": "active",
         "incorporated": (today - timedelta(days=600)).isoformat(), "psc": []}
sigs = [
    grant("Vertical gallium nitride power devices", ["NovaGaN Ltd", "University of Glasgow"], info=young),
    grant("GaN-on-Si reliability for EV inverters", ["NovaGaN Ltd"], info=young),
    grant("RISC-V chip design for sensors", ["Corecraft Ltd"]),
    grant("Silicon photonics modulators", ["University of Southampton"], category="Research Grant"),
    grant("Intel silicon photonics", ["Intel Corporation"]),
]
scored = score_signals(sigs)
companies, unis = patent_priorities(scored)
names = [f.name for f in companies]
assert names[0] == "NOVAGAN LTD", names
assert companies[0].label == "High", companies[0]
assert "INTEL CORPORATION" not in names
assert any("design-led" in w for f in companies if f.name == "CORECRAFT LTD" for w in f.why)
assert unis and unis[0].name == "University of Southampton"

report = build_report(scored, new_keys=set(), ventures=build_ventures(scored),
                      domain_label=d.DOMAIN_LABEL, title=d.DOMAIN_TITLE, ip_findings=(companies, unis))
assert report.startswith("# Semiconductor & Photonics Venture Scout")
assert "Patent-phase priorities" in report and "H10D" in report

import run  # noqa: E402
assert run.DEFAULT_OUT_DIR.name == "semis" and run.DOMAIN_STATE_PATH.parent.name == "semis"
print("semis checks OK")
