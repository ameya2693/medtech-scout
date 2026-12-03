"""Robotics profile checks; run with SCOUT_DOMAIN=robotics (see test_robotics.py)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import domain as d  # noqa: E402
from core.cluster import _anchor_companies  # noqa: E402
from core.models import Signal, SignalType  # noqa: E402

assert d.DOMAIN_NAME == "robotics", d.DOMAIN_NAME
assert d.DOMAIN_TITLE == "Robotics Venture Scout"
assert len(d.gtr_search_terms()) == 13


def anchors(name):
    s = Signal(source="gtr", signal_type=SignalType.GRANT, title="t", summary="",
               organisations=[name], people=[], signal_date=None, url="", external_id="x")
    return bool(_anchor_companies(s))


NOT_VENTURES = [  # research bodies, catapults and centres, agri-tech centres, farm end users
    "Bristol Robotics Laboratory", "National Robotarium", "Connected Places Catapult",
    "High Value Manufacturing Catapult", "The Manufacturing Technology Centre Limited", "MTC Ltd",
    "UK AGRI-TECH CENTRE LIMITED", "CROP HEALTH AND PROTECTION LIMITED", "THE OPEN GROUP LIMITED",
    "SWITZERLAND INNOVATION PARK BIEL/BIENNE AG", "BRADLEY FARMS", "NP HOLLOWAY & SON",
    "CAMBRIDGE ASPARAGUS LTD", "ACMIT GMBH (AT)",
]
LARGE = ["ABB Limited", "FANUC UK LIMITED", "KUKA Robotics UK Ltd", "BAE Systems plc",
         "Rolls-Royce plc", "Boston Dynamics Inc", "T.J.SMITH AND NEPHEW,LIMITED", "THALES ALENIA SPACE FRANCE SAS"]
VENTURES = ["Shadow Robot Company Ltd", "Extend Robotics Limited", "FARMB LABS LTD",
            "DOGTOOTH TECHNOLOGIES LIMITED", "FIELDWORK ROBOTICS LIMITED"]

for n in NOT_VENTURES:
    assert not d.is_company_org(n) and not anchors(n), n
    assert d._ACADEMIC_MARKER_RE.search(n) or d.is_non_venture_name(n), f"lead inference: {n}"
for n in LARGE:
    assert d.is_large_corporate(n) and not anchors(n), n
for n in VENTURES:
    assert d.is_company_org(n) and not d.is_large_corporate(n) and anchors(n), n

MATCH = ["Exoskeleton for stroke rehabilitation", "Swarm robotics for warehouse logistics",
         "Teleoperation of robots in nuclear decommissioning", "Legged robot locomotion",
         "A soft robotic gripper for food processing lines", "Microrobotics for minimally invasive surgery"]
NO_MATCH = ["Mealworm biorefinery: larvae exoskeletons for crop and farm manufacturing",
            "Insect exoskeleton chitin and crop pests",
            "Grasping behaviour in primates and crop foraging"]
for t in MATCH:
    assert d.matches_domain(t)[0], t
for t in NO_MATCH:
    assert not d.matches_domain(t)[0], t

# Medtech-only corporates are still excluded here; robotics ones do not leak the other way
# (checked in test_robotics.MedtechUnchanged).
assert d.is_large_corporate("Siemens plc")
print("robotics cases OK")
