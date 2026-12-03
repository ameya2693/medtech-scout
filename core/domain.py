"""Domain definitions (search profiles) for the venture scout.

Select a profile with the SCOUT_DOMAIN environment variable:
    SCOUT_DOMAIN=medtech   (default)  diagnostics / IVD / microfluidics (+ organ-on-chip, therapeutics-adjacent)
    SCOUT_DOMAIN=climate              climate tech: storage, hydrogen, carbon removal, heat, grid, solar
    SCOUT_DOMAIN=robotics             robotics: manipulation, mobile/legged, surgical, agri, inspection, exoskeletons

Each domain keeps its own state (state/<domain>/) and reports (reports/<domain>/).

Optional per-profile keys (all default to empty, so medtech is unchanged):
    title                   report heading, e.g. "Robotics Venture Scout"
    venture_phrase          how the Claude commentary prompt describes the target ventures
    cpc_classes             CPC patent classes (for the not-yet-built patent source)
    extra_academic_markers  research-body name fragments that beat a legal suffix
    org_stoplist            sector research bodies / catapult centres: never a company, never anchor
    extra_large_corporates  sector incumbents: no company bonus, never anchor

Everything else (company detection, grant-track classification, scoring,
clustering) is domain-independent.
"""

from __future__ import annotations

import os
import re

PROFILES: dict[str, dict] = {
    "medtech": {
        "label": "diagnostics / IVD / microfluidics",
        "platform_terms": [
            "microfluidic", "lab-on-chip", "lab on a chip", "lab-on-a-chip",
            "lateral flow", "point-of-care", "point of care", "poct",
            "biosensor", "immunoassay", "lateral-flow", "organ-on-chip",
            "organ-on-a-chip", "microphysiological", "paper-based assay",
            "digital pcr", "isothermal amplification", "loop-mediated",
            "lamp assay", "microarray", "electrochemical sensor",
            "surface plasmon resonance", "nanopore", "droplet microfluidic",
            "crispr", "wearable biosensor", "cell-free",
        ],
        "application_terms": [
            "diagnostic", "diagnosis", "in vitro diagnostic", "ivd",
            "molecular diagnostic", "infectious disease", "biomarker",
            "liquid biopsy", "early detection", "screening test", "assay",
            "pathogen detection", "companion diagnostic", "self-test",
            "rapid test", "antigen test", "antibody test", "sepsis",
            "antimicrobial resistance", "amr",
            "therapeutic", "drug discovery", "drug screening", "drug delivery",
        ],
        "strong_terms": [
            "microfluidic diagnostic", "lab-on-chip diagnostic",
            "point-of-care diagnostic", "in vitro diagnostic device",
            "digital pcr", "lateral flow assay", "organ-on-chip",
            "organ-on-a-chip", "microphysiological system",
        ],
        "gtr_search_terms": [
            "microfluidic diagnostic", "point-of-care diagnostic", "lab-on-chip",
            "in vitro diagnostic", "biosensor diagnostic", "lateral flow assay",
            # expansion
            "lab-on-a-chip", "organ-on-chip", "microphysiological system",
            "CRISPR diagnostic", "isothermal amplification", "digital PCR",
            "wearable biosensor", "sepsis diagnostic",
            "antimicrobial resistance diagnostic", "drug delivery microfluidic",
        ],
        "priority_funders": {"MRC", "EPSRC", "Innovate UK", "BBSRC", "NIHR"},
        "title": "Medtech Venture Scout",
        "cpc_classes": ["G01N33", "G01N27", "B01L3", "C12Q1", "A61B5", "B01L7", "G01N21"],
    },
    "climate": {
        "label": "climate tech (storage, hydrogen, carbon removal, heat, grid, solar)",
        "platform_terms": [
            "electrolyser", "electrolyzer", "electrolysis", "fuel cell",
            "solid-state battery", "sodium-ion", "lithium-ion", "flow battery",
            "battery", "supercapacitor", "perovskite", "photovoltaic",
            "solar cell", "heat pump", "thermal storage", "geothermal",
            "direct air capture", "carbon capture", "biochar", "enhanced weathering",
            "wind turbine", "offshore wind", "tidal", "smart grid",
            "power electronics", "sustainable aviation fuel", "e-fuel",
            "green hydrogen", "ammonia", "waste heat", "membrane",
        ],
        "application_terms": [
            "decarbonisation", "decarbonization", "net zero", "net-zero",
            "emissions reduction", "greenhouse gas", "carbon removal",
            "energy storage", "renewable", "clean energy", "low carbon",
            "low-carbon", "grid", "electrification", "circular economy",
            "recycling", "sustainable", "climate",
        ],
        "strong_terms": [
            "direct air capture", "green hydrogen", "solid-state battery",
            "long duration energy storage", "long-duration energy storage",
            "carbon dioxide removal", "sustainable aviation fuel",
            "grid-scale storage", "heat pump", "enhanced weathering",
        ],
        "gtr_search_terms": [
            "direct air capture", "green hydrogen electrolyser",
            "solid-state battery", "sodium-ion battery",
            "long duration energy storage", "carbon dioxide removal",
            "heat pump decarbonisation", "perovskite solar",
            "sustainable aviation fuel", "grid-scale storage",
            "battery recycling", "geothermal",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "NERC", "BBSRC", "STFC"},
        "title": "Climate Venture Scout",
        "venture_phrase": "climate-tech ventures",
        "cpc_classes": ["H01M", "C25B", "Y02E", "Y02P", "Y02C", "F24T", "B01D53"],
    },
    "robotics": {
        "label": "robotics (manipulation, mobile & legged, surgical, agri, inspection, exoskeletons)",
        "title": "Robotics Venture Scout",
        "venture_phrase": "robotics and automation hardware ventures",
        # Longer phrases first: the regex alternation takes the first alternative that
        # matches at a position, so "robotic arm" must precede "robot" to be counted.
        "platform_terms": [
            "robotic manipulator", "robotic arm", "robot arm", "end-effector",
            "end effector", "gripper", "manipulator", "dexterous", "grasping",
            "soft actuator", "actuator", "exoskeleton", "exosuit", "teleoperation",
            "teleoperated", "telerobotic", "cobot", "quadruped", "legged",
            "humanoid", "biped", "mobile robot", "autonomous navigation",
            "motion planning", "path planning", "slam", "haptic",
            "robotics", "robotic", "robot",
        ],
        "application_terms": [
            "manufacturing", "factory", "assembly", "automation", "automated",
            "warehouse", "logistics", "order picking", "picking", "agricultur",
            "harvest", "horticultur", "farm", "crop", "inspection", "maintenance",
            "asset integrity", "nuclear", "decommissioning", "offshore", "subsea",
            "hazardous", "surgery", "surgical", "minimally invasive",
            "rehabilitation", "assistive", "mobility", "social care", "care home",
            "construction", "food processing", "recycling", "waste sorting",
            "laboratory automation", "commercialis", 
        ],
        "strong_terms": [
            "robotic manipulation", "soft robot", "autonomous mobile robot",
            "robotic grasping", "robotic exoskeleton", "powered exoskeleton",
            "wearable exoskeleton", "wearable robot", "surgical robot",
            "robot-assisted surgery", "robotic surgery", "agricultural robot",
            "harvesting robot", "inspection robot", "collaborative robot",
            "legged robot", "quadruped robot", "swarm robot", "robotic teleoperation",
            "telerobotic", "humanoid robot", "robotic arm", "robotic gripper",
        ],
        "gtr_search_terms": [
            "robotic manipulation", "soft robotics", "autonomous mobile robot",
            "robotic grasping", "exoskeleton", "surgical robot",
            "agricultural robot", "inspection robot", "collaborative robot",
            "legged robot", "swarm robotics", "teleoperation", "humanoid robot",
        ],
        # Biology senses of "exoskeleton", "grasping", "legged" etc. Block the weak
        # platform+application path only; a strong robotics phrase still matches.
        "exclude_terms": [
            "insect", "arthropod", "crustacean", "chitin", "cuticle", "beetle",
            "moult", "coral", "invertebrate", "primate", "monkey",
            "mealworm", "larva", "chitosan", "frass", "black soldier fly",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "STFC", "BBSRC", "NIHR"},
        "cpc_classes": ["B25J", "B62D57", "A61B34", "A61H3", "G05D1", "A01D46", "B25J9"],
        "extra_academic_markers": ["national robotarium", "robotarium", "robotics laborator",
                                   "robotics lab"],
        "org_stoplist": [
            # Research bodies
            "BRISTOL ROBOTICS LAB", "NATIONAL ROBOTARIUM",
            # Catapults ("catapult" is already an academic marker; named here for clarity)
            "HIGH VALUE MANUFACTURING CATAPULT", "HVM CATAPULT", "CONNECTED PLACES CATAPULT",
            # HVM Catapult centres, which appear on grants under their own names
            "MANUFACTURING TECHNOLOGY CENTRE", "MTC LTD", "THE MTC",
            "ADVANCED MANUFACTURING RESEARCH CENTRE", "AMRC",
            "NATIONAL COMPOSITES CENTRE", "ADVANCED FORMING RESEARCH CENTRE",
            # Added after first-run review (3 Dec 2026)
            "UK AGRI-TECH CENTRE", "AGRI-EPI CENTRE", "THE OPEN GROUP", "INNOVATION PARK",
            "CROP HEALTH AND PROTECTION", "AGRIMETRICS",
            "CENTRE FOR INNOVATION EXCELLENCE IN LIVESTOCK",
        ],
        # Trial hosts / end users on agri-robotics grants: they appear as lead or partner
        # but are not the robotics venture. Treated like the stoplist.
        "end_user_markers": [
            "FARM", "FARMS", "FARMING", "VINEYARD", "VINEYARDS", "GROWERS",
            "NURSERIES", "ESTATES", "& SON", "& SONS",
            "CAMBRIDGE ASPARAGUS", "HAYGROVE", "APS PRODUCE",
        ],
        "extra_large_corporates": [
            "ABB", "FANUC", "KUKA", "BAE SYSTEMS", "ROLLS-ROYCE", "ROLLS ROYCE",
            "BOSTON DYNAMICS",
            # Added after first-run review (3 Dec 2026)
            "SMITH AND NEPHEW", "SMITH & NEPHEW", "ASSOCIATED BRITISH FOODS",
        ],
    },
}

DOMAIN_NAME = os.environ.get("SCOUT_DOMAIN", "medtech").strip().lower() or "medtech"
if DOMAIN_NAME not in PROFILES:
    raise SystemExit(
        f"Unknown SCOUT_DOMAIN {DOMAIN_NAME!r}; choose one of {sorted(PROFILES)}"
    )
_PROFILE = PROFILES[DOMAIN_NAME]

DOMAIN_LABEL = _PROFILE["label"]
DOMAIN_TITLE = _PROFILE.get("title", "Medtech Venture Scout")
VENTURE_PHRASE = _PROFILE.get("venture_phrase", "")
PLATFORM_TERMS = _PROFILE["platform_terms"]
APPLICATION_TERMS = _PROFILE["application_terms"]
STRONG_TERMS = _PROFILE["strong_terms"]
PRIORITY_FUNDERS = _PROFILE["priority_funders"]

# Used by the (not yet built) patent source.
CPC_CLASSES = list(_PROFILE.get("cpc_classes", []))

_STRONG_RE = re.compile("|".join(re.escape(t) for t in STRONG_TERMS), re.I)
_PLATFORM_RE = re.compile("|".join(re.escape(t) for t in PLATFORM_TERMS), re.I)
_APP_RE = re.compile("|".join(re.escape(t) for t in APPLICATION_TERMS), re.I)
EXCLUDE_TERMS = list(_PROFILE.get("exclude_terms", []))
_EXCLUDE_RE = re.compile(
    r"\b(" + "|".join(re.escape(t) for t in EXCLUDE_TERMS) + r")", re.I
) if EXCLUDE_TERMS else None


def matches_domain(text: str) -> tuple[bool, list[str]]:
    if not text:
        return False, []
    matched: list[str] = []
    strong = _STRONG_RE.findall(text)
    if strong:
        matched.extend(sorted({m.lower() for m in strong}))
        return True, matched
    if _EXCLUDE_RE is not None and _EXCLUDE_RE.search(text):
        return False, []
    plat = _PLATFORM_RE.findall(text)
    app = _APP_RE.findall(text)
    if plat and app:
        matched.extend(sorted({m.lower() for m in plat}))
        matched.extend(sorted({m.lower() for m in app}))
        return True, matched
    return False, []


def gtr_search_terms() -> list[str]:
    return list(_PROFILE["gtr_search_terms"])


# --- Company vs. academic-institution detection -----------------------------

COMPANY_SUFFIXES = [
    "ltd", "limited", "llc", "plc", "inc", "incorporated", "corp", "corporation",
    "gmbh", "sa", "s.a.", "srl", "s.r.l.", "bv", "b.v.", "ag", "ab", "oy",
    "nv", "n.v.", "sarl", "s.a.r.l.", "kft", "sp. z o.o.", "spzoo",
]
ACADEMIC_MARKERS = [
    "university", "universit", "college", "institute of", "institute",
    "institut ", "school of", "hospital", "ospedale", "klinikum", "nhs",
    "polytechnic", "academy of", "centre national", "national oceanography centre",
    "fraunhofer", "cnrs", "max planck", "helmholtz", "forschung", "research centre",
    "research center", "competence centre", "competence center", "csem",
    "national physical laboratory", "npl management", "foundation", "fundacion",
    "fundacao", "stichting", "society", "alliance", "ministry",
    "tutkimuskeskus", "catapult", "centre for process innovation",
] + list(_PROFILE.get("extra_academic_markers", []))

# Sector research bodies that carry a legal suffix (e.g. "... Centre Limited") but are
# not ventures. Matched as whole words, case-insensitive, anywhere in the name.
ORG_STOPLIST_MARKERS = list(_PROFILE.get("org_stoplist", [])) + list(_PROFILE.get("end_user_markers", []))

_COMPANY_SUFFIX_RE = re.compile(
    r"\b(" + "|".join(re.escape(s) for s in COMPANY_SUFFIXES) + r")\b\.?", re.I
)
_ACADEMIC_MARKER_RE = re.compile(
    "|".join(re.escape(m) for m in ACADEMIC_MARKERS), re.I
)
# Never compile an empty alternation: it would match every name.
# Alphanumeric lookarounds rather than \b, so markers like "& SONS" work.
_STOPLIST_RE = re.compile(
    r"(?<![A-Za-z0-9])(" + "|".join(re.escape(m) for m in ORG_STOPLIST_MARKERS) + r")(?![A-Za-z0-9])", re.I
) if ORG_STOPLIST_MARKERS else None


def is_stoplisted_org(name: str) -> bool:
    return bool(name) and _STOPLIST_RE is not None and bool(_STOPLIST_RE.search(name))


def is_company_org(name: str) -> bool:
    """True for commercial organisations. Academic / research-centre / hospital /
    non-profit markers win over a legal suffix, so 'Helmholtz Zentrum ... GmbH'
    or 'Polymer Competence Center Leoben GmbH' are NOT companies."""
    if not name:
        return False
    if _ACADEMIC_MARKER_RE.search(name) or is_stoplisted_org(name):
        return False
    return bool(_COMPANY_SUFFIX_RE.search(name))


# Large established corporates: they show up in consortia but are not the early-stage
# ventures this tool scouts. They earn no company bonus and never anchor a cluster.
LARGE_CORPORATE_MARKERS = [
    "MEDTRONIC", "SIEMENS", "ROCHE", "ABBOTT", "THERMO FISHER", "BECTON", "DANAHER",
    "PHILIPS", "GE HEALTHCARE", "BIOMERIEUX", "ILLUMINA", "QIAGEN", "AGILENT",
    "JOHNSON & JOHNSON", "JOHNSON AND JOHNSON", "SANOFI", "NOVARTIS", "ASTRAZENECA",
    "GLAXOSMITHKLINE", "PFIZER", "INFINEON", "BOSCH", "BAYER", "MERCK", "BIO-RAD",
    "SYSMEX", "BECKMAN", "HOLOGIC", "PERKINELMER", "REVVITY", "CEPHEID",
] + list(_PROFILE.get("extra_large_corporates", []))
_LARGE_CORPORATE_RE = re.compile(
    r"\b(" + "|".join(re.escape(m) for m in LARGE_CORPORATE_MARKERS) + r")\b", re.I
)


def is_large_corporate(name: str) -> bool:
    return bool(name) and bool(_LARGE_CORPORATE_RE.search(name))


_PROFILE_CORPORATES = list(_PROFILE.get("extra_large_corporates", []))
_PROFILE_CORPORATE_RE = re.compile(
    r"\b(" + "|".join(re.escape(m) for m in _PROFILE_CORPORATES) + r")\b", re.I
) if _PROFILE_CORPORATES else None


def is_excluded_lead(name: str) -> bool:
    """For the Innovate UK lead-org company inference (sources/gtr.py): profile
    stoplist and profile-specific incumbents. Empty for medtech, so the inference
    there behaves exactly as before."""
    if not name:
        return False
    return is_stoplisted_org(name) or (
        _PROFILE_CORPORATE_RE is not None and bool(_PROFILE_CORPORATE_RE.search(name))
    )


def any_company_org(organisations: list[str]) -> bool:
    return any(is_company_org(o) and not is_large_corporate(o) for o in organisations)


# --- Commercial vs. academic-track grant classification ---------------------

COMMERCIAL_GRANT_CATEGORY_TERMS = [
    "grant for r&d", "collaborative r&d", "feasibility stud",  # "stud" matches GtR's real "Feasibility Studies"
    "knowledge transfer partnership", "ktp", "smart grant", "innovate uk",
    "fast start",
]
ACADEMIC_GRANT_CATEGORY_TERMS = [
    "studentship", "fellowship", "training grant", "doctoral", "phd",
    "career development", "early career",
]

_COMMERCIAL_CATEGORY_RE = re.compile(
    "|".join(re.escape(t) for t in COMMERCIAL_GRANT_CATEGORY_TERMS), re.I
)
_ACADEMIC_CATEGORY_RE = re.compile(
    "|".join(re.escape(t) for t in ACADEMIC_GRANT_CATEGORY_TERMS), re.I
)


def grant_category_track(category: str) -> str:
    if not category:
        return "neutral"
    if _COMMERCIAL_CATEGORY_RE.search(category):
        return "commercial"
    if _ACADEMIC_CATEGORY_RE.search(category):
        return "academic"
    return "neutral"
