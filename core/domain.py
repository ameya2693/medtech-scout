"""Domain definitions (search profiles) for the venture scout.

Select a profile with the SCOUT_DOMAIN environment variable:
    SCOUT_DOMAIN=medtech   (default)  diagnostics / IVD / microfluidics (+ organ-on-chip, therapeutics-adjacent)
    SCOUT_DOMAIN=climate              climate tech: storage, hydrogen, carbon removal, heat, grid, solar
    SCOUT_DOMAIN=semis                semiconductors / photonics: compound semis (SiC, GaN), silicon
                                      photonics / PICs, chip design (RISC-V), MEMS, power electronics,
                                      packaging, neuromorphic, 2D materials

    SCOUT_DOMAIN=quantum              quantum computing, sensing, timing, communications, enabling hardware

A profile may also carry optional keys:
    title                    report heading
    extra_academic_markers   sector research / catapult / network bodies (never treated as companies)
    extra_large_corporates   sector incumbents (no company bonus, never anchor a cluster)
    cpc_classes              CPC classes for the (not yet built) patent phase
    ip_categories            technology areas used to flag findings for the patent phase
    weak_terms               generic terms that pass the domain gate but earn no topic points
                             (when set, application terms are weak too)
    org_stoplist             exact normalised names that never anchor a cluster or lead
    title_stoplist           regexes; GtR/CORDIS projects whose TITLE matches are dropped
    gtr_max_pages            GtR pages (x25 records) per search term, default 8
    company_led_list         True -> also write the full list of company-led projects

Note: matching is substring-based (no word boundaries), so short acronyms such as
"GaN", "SiC", "InP" or "ASIC" must only appear inside longer phrases, otherwise
they fire on "organ", "basic", "input" and so on.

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
            # cartridge implies a microfluidic / lab-on-chip consumable
            "in vitro cartridge", "diagnostic cartridge", "test cartridge",
            "assay cartridge", "microfluidic cartridge", "cartridge-based",
        ],
        "application_terms": [
            "diagnostic", "diagnosis", "in vitro diagnostic", "ivd",
            "molecular diagnostic", "infectious disease", "biomarker",
            "liquid biopsy", "early detection", "screening test", "assay",
            "pathogen detection", "companion diagnostic", "self-test",
            "rapid test", "antigen test", "antibody test", "sepsis",
            "antimicrobial resistance", "amr",
            "therapeutic", "drug discovery", "drug screening", "drug delivery",
            # home / consumer diagnostics
            "hormone monitoring", "in-home monitoring", "at-home test",
            "home testing", "saliva test", "women's health",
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
            # home / consumer diagnostics and cartridges
            "in-home monitoring", "at-home test", "home testing", "hormone monitoring",
            "saliva test", "women's health diagnostic", "in vitro cartridge",
            "diagnostic cartridge", "microfluidic cartridge",
        ],
        "priority_funders": {"MRC", "EPSRC", "Innovate UK", "BBSRC", "NIHR"},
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
    },
    "semis": {
        "label": "semiconductors / photonics (compound semis, silicon photonics, chip design, MEMS, power electronics, packaging)",
        "title": "Semiconductor & Photonics Venture Scout",
        "platform_terms": [
            # compound / wide-bandgap
            "compound semiconductor", "silicon carbide", "4h-sic", "sic mosfet", "sic power",
            "sic device", "sic wafer", "sic substrate", "gallium nitride", "gan-on-si",
            "gan-on-silicon", "gan hemt", "gan transistor", "gan power", "gan-based", "gan device",
            "gallium oxide", "ga2o3", "indium phosphide", "gallium arsenide", "wide bandgap",
            "wide-bandgap", "ultra-wide bandgap", "power semiconductor", "power device",
            "power electronics", "power module",
            # photonics
            "silicon photonics", "photonic integrated circuit", "integrated photonics",
            "photonic chip", "photonic integrated", "silicon nitride waveguide", "lithium niobate",
            "co-packaged optics", "optical transceiver", "vcsel", "laser diode",
            "semiconductor laser", "quantum dot laser", "micro-led", "microled", "photodetector",
            "single-photon detector", "waveguide",
            # chip design / compute
            "risc-v", "chip design", "an asic", "asic design", "application-specific integrated circuit",
            "system-on-chip", "system on chip", "chiplet", "electronic design automation",
            "processor design", "processor architecture", "ai accelerator", "hardware accelerator",
            "fpga", "integrated circuit", "microprocessor", "microcontroller", "cmos", "transistor",
            "microchip", "semiconductor chip", "silicon chip",
            # MEMS / packaging
            "mems", "microelectromechanical", "micro-electro-mechanical",
            "semiconductor packaging", "advanced packaging", "heterogeneous integration",
            "3d integration", "through-silicon via", "wafer bonding", "hybrid bonding",
            "wafer-level packaging", "flip-chip",
            # neuromorphic / novel devices
            "neuromorphic", "memristor", "spintronic", "in-memory computing", "phase-change memory",
            # 2D materials / growth
            "2d material", "two-dimensional material", "graphene", "transition metal dichalcogenide",
            "mos2", "hexagonal boron nitride", "epitaxy", "epitaxial", "mocvd", "molecular beam epitaxy",
            "semiconductor", "microelectronic", "nanoelectronic", "photonic", "wafer",
        ],
        "application_terms": [
            "electric vehicle", "inverter", "power conversion", "charging", "high voltage",
            "high-voltage", "data centre", "data center", "datacom", "telecom",
            "optical communication", "optical interconnect", "interconnect", "5g", "6g",
            "radio frequency", "rf power", "radar", "lidar", "satellite", "aerospace", "automotive",
            "quantum computing", "quantum technolog", "artificial intelligence", "machine learning",
            "edge computing", "computing", "low power", "low-power", "energy-efficient",
            "energy efficient", "energy efficiency", "sensor", "sensing", "imaging", "display",
            "foundry", "bandwidth", "renewable", "grid",
        ],
        # Generic words: they still help an abstract pass the domain gate, but earn no
        # topic-proximity points, so "semiconductor ... manufacturing" can't outrank
        # "GaN HEMT" or "silicon photonics". All application terms are treated as weak too.
        "weak_terms": [
            "semiconductor", "photonic", "wafer", "transistor", "cmos", "integrated circuit",
            "microelectronic", "nanoelectronic", "waveguide", "microchip", "silicon chip",
            "semiconductor chip", "microcontroller", "microprocessor", "fpga", "epitaxial",
            "power electronics", "power device", "power module", "graphene", "mems",
        ],
        "strong_terms": [
            "compound semiconductor", "silicon carbide", "gallium nitride", "gallium oxide",
            "indium phosphide", "wide bandgap semiconductor", "wide-bandgap semiconductor",
            "power semiconductor", "silicon photonics", "photonic integrated circuit",
            "integrated photonics", "co-packaged optics", "thin-film lithium niobate",
            "risc-v", "chip design", "chiplet", "electronic design automation",
            "semiconductor packaging", "advanced packaging", "heterogeneous integration",
            "neuromorphic", "memristor", "gan-on-si", "gan hemt", "sic mosfet",
        ],
        "gtr_search_terms": [
            "compound semiconductor", "silicon carbide", "gallium nitride",
            "silicon photonics", "photonic integrated circuit", "RISC-V", "chip design",
            "MEMS", "power electronics", "semiconductor packaging", "neuromorphic",
            "2D materials",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "STFC"},
        "cpc_classes": [
            "H01L", "H10D", "H10H", "H10F", "H10B", "H10N", "G02B6/12", "G02F1",
            "H01S5", "B81B", "B81C", "G06F30", "G06F15/78", "G06N3/063", "H02M", "C30B",
        ],
        # Sector bodies that appear on grants but are not ventures. Matched as
        # case-insensitive substrings; 'catapult' and 'fraunhofer' are already global.
        "extra_academic_markers": [
            "csa catapult", "compound semiconductor applications", "compound semiconductor centre",
            "csconnected", "cs connected", "uk semiconductor centre", "national epitaxy facility",
            "photonics leadership group", "photondelta", "photonhub", "photonics21",
            "european photonics industry consortium", "technology scotland", "photonics scotland",
            "silicon catalyst", "knowledge transfer network", "innovate uk business connect",
            "imec", "cea-leti", "commissariat a l energie", "tyndall", "silicon saxony",
            "joanneum", "sintef", "toegepast natuurwetenschappelijk", "consiglio nazionale",
            "facilities council", "electronics skills foundation",
            # seen in the first live run (3 Dec 2026): research labs, test houses, consultancies
            "angewandte mikro und optoelektronik", "silicon austria labs", "tuv nord",
            "alter technology", "eura ag", "oboe ipr",
        ],
        # Upper-case, word-bounded. A leading '^' anchors to the start of the name, so
        # 'Arm Limited' hits but 'Robotic Arm Ltd' does not.
        "extra_large_corporates": [
            "^ARM LIMITED", "^ARM LTD", "^ARM HOLDINGS", "^ARM UK", "INTEL", "TSMC",
            "TAIWAN SEMICONDUCTOR", "NXP", "STMICROELECTRONICS", "ST MICROELECTRONICS",
            "SAMSUNG", "WOLFSPEED", "CREE",
            # further incumbents (not in the brief, added for the same reason)
            "ASML", "QUALCOMM", "NVIDIA", "BROADCOM", "TEXAS INSTRUMENTS", "ANALOG DEVICES",
            "RENESAS", "ONSEMI", "ON SEMICONDUCTOR", "GLOBALFOUNDRIES", "X-FAB", "AMS OSRAM",
            "OSRAM", "NEXPERIA", "VISHAY", "MICROCHIP TECHNOLOGY", "IQE", "OXFORD INSTRUMENTS",
            "COHERENT", "LUMENTUM", "AIXTRON", "SPTS", "SONY", "IBM", "HUAWEI", "NOKIA",
            "ERICSSON", "BRITISH TELECOMMUNICATIONS", "THALES", "BAE SYSTEMS", "LEONARDO",
            "AIRBUS", "ROLLS-ROYCE", "JAGUAR LAND ROVER", "MELLANOX", "TOSHIBA", "SEAGATE",
        ],
        "ip_categories": {
            "wide-bandgap power devices": {
                "terms": ["silicon carbide", "sic ", "4h-sic", "gallium nitride", "gan-", "gan ",
                          "gallium oxide", "ga2o3", "wide bandgap", "wide-bandgap",
                          "power semiconductor", "power device", "power module"],
                "cpc": ["H10D", "H01L21/02", "H02M"], "weight": 1.0,
            },
            "photonic integration": {
                "terms": ["silicon photonic", "integrated photonic", "photonic integrated", "photonic chip",
                          "silicon nitride waveguide", "lithium niobate", "co-packaged optics",
                          "optical transceiver", "vcsel", "laser diode", "semiconductor laser",
                          "quantum dot laser", "indium phosphide", "micro-led", "microled", "photodetector"],
                "cpc": ["G02B6/12", "G02F1", "H01S5", "H10H"], "weight": 1.0,
            },
            "packaging and heterogeneous integration": {
                "terms": ["semiconductor packaging", "advanced packaging", "chip packaging",
                          "heterogeneous integration", "3d integration", "through-silicon via",
                          "wafer bonding", "hybrid bonding", "flip-chip", "chiplet"],
                "cpc": ["H01L23", "H01L25", "H01L21/50"], "weight": 1.0,
            },
            "neuromorphic and novel memory": {
                "terms": ["neuromorphic", "memristor", "spintronic", "in-memory computing", "phase-change memory"],
                "cpc": ["G06N3/063", "H10B", "H10N"], "weight": 1.0,
            },
            "epitaxy and materials growth": {
                "terms": ["epitax", "mocvd", "molecular beam epitaxy", "crystal growth",
                          "sic wafer", "sic substrate", "gan substrate"],
                "cpc": ["C30B", "C23C16", "H01L21/02"], "weight": 0.9,
            },
            "MEMS": {
                "terms": ["mems", "microelectromechanical", "micro-electro-mechanical"],
                "cpc": ["B81B", "B81C"], "weight": 0.8,
            },
            "2D materials": {
                "terms": ["graphene", "2d material", "two-dimensional material",
                          "transition metal dichalcogenide", "mos2", "hexagonal boron nitride"],
                "cpc": ["C01B32/182", "H10K", "H01L29/16"], "weight": 0.8,
            },
            # Design IP is often kept as trade secret / licensed RTL rather than patented,
            # so a patent search tells you less here.
            "chip design and architecture": {
                "terms": ["risc-v", "chip design", "asic", "system-on-chip", "system on chip",
                          "electronic design automation", "processor", "accelerator", "fpga"],
                "cpc": ["G06F30", "G06F15/78", "G06F9/30"], "weight": 0.6,
            },
        },
    },
    "quantum": {
        "label": "quantum technologies (computing, sensing, timing, communications, enabling hardware)",
        "title": "Quantum Venture Scout",
        "platform_terms": [
            "qubit", "superconducting", "josephson", "trapped ion", "trapped-ion",
            "ion trap", "neutral atom", "cold atom", "ultracold atom", "rydberg",
            "silicon spin", "spin qubit", "photonic quantum", "single photon",
            "single-photon", "entangled photon", "entanglement", "squeezed light",
            "nitrogen-vacancy", "nv centre", "nv center", "quantum dot",
            "optical lattice", "atom interferometer", "atom interferometry",
            "optically pumped magnetometer", "atomic magnetometer",
            "quantum magnetometer", "atomic clock", "optical clock",
            "cryogenic", "cryostat", "dilution refrigerator", "cryo-cmos",
            "quantum memory", "quantum error correction", "error correction",
            "quantum algorithm", "quantum annealing", "quantum compiler",
        ],
        "application_terms": [
            "quantum computing", "quantum computer", "quantum computation",
            "quantum sensing", "quantum sensor", "quantum communication",
            "quantum key distribution", "qkd", "quantum network", "quantum internet",
            "quantum-safe", "quantum safe", "quantum secure", "quantum simulation",
            "quantum software", "quantum advantage", "fault-tolerant", "fault tolerant",
            "quantum imaging", "quantum navigation", "quantum timing",
            "positioning, navigation and timing", "pnt", "gravimetry", "gravimeter",
            "magnetoencephalography", "quantum technolog",
        ],
        "strong_terms": [
            "superconducting qubit", "trapped-ion quantum", "trapped ion quantum",
            "silicon spin qubit", "photonic quantum comput", "neutral atom quantum",
            "quantum key distribution", "atomic clock", "optical atomic clock",
            "chip-scale atomic clock", "quantum gravimeter", "cold atom interferomet",
            "optically pumped magnetometer", "quantum error correction",
            "quantum computer", "quantum sensor", "dilution refrigerator",
            "quantum software", "quantum network",
        ],
        "gtr_search_terms": [
            "quantum computing", "quantum sensing", "quantum communication",
            "quantum key distribution", "atomic clock", "superconducting qubit",
            "trapped ion", "silicon spin qubit", "photonic quantum",
            "quantum software", "cryogenic",
        ],
        "priority_funders": {"EPSRC", "Innovate UK", "STFC"},
        # National labs, NQCC (hosted by STFC/UKRI), hubs and Catapults are not
        # ventures. "catapult" and NPL are already in the base markers.
        "extra_academic_markers": [
            "national quantum computing centre", "nqcc", "quantum hub",
            "technology hub", "facilities council",
            "uk research and innovation", "defence science and technology",
        ],
        "extra_large_corporates": [
            "IBM", "GOOGLE", "TOSHIBA", "BT", "BRITISH TELECOMMUNICATIONS",
            "AIRBUS", "THALES",
        ],
        "org_stoplist": [
            "NPL", "NATIONAL PHYSICAL LABORATORY", "NATIONAL QUANTUM COMPUTING CENTRE",
        ],
        # The UK Quantum Technology Hubs (and their partnership-resource calls)
        # are big academic programme grants; drop them by title.
        "title_stoplist": [r"\bhubs?\b"],
        "cpc_classes": ["G06N10", "H04L9", "B82Y10", "G04F5", "G01R33", "H10N60", "G01V7"],
        "gtr_max_pages": 20,
        "company_led_list": True,
    },
}

DOMAIN_NAME = os.environ.get("SCOUT_DOMAIN", "medtech").strip().lower() or "medtech"
if DOMAIN_NAME not in PROFILES:
    raise SystemExit(
        f"Unknown SCOUT_DOMAIN {DOMAIN_NAME!r}; choose one of {sorted(PROFILES)}"
    )
_PROFILE = PROFILES[DOMAIN_NAME]

DOMAIN_LABEL = _PROFILE["label"]
DOMAIN_TITLE = _PROFILE.get("title") or f"{DOMAIN_NAME.capitalize()} Venture Scout"
if DOMAIN_NAME == "medtech":
    DOMAIN_TITLE = "Medtech Venture Scout"
IP_CATEGORIES: dict[str, dict] = _PROFILE.get("ip_categories", {})
# Terms that count for the domain gate but earn no topic-proximity points (empty for
# medtech/climate, so their scoring is unchanged).
WEAK_TERMS: set[str] = (
    {t.lower() for t in _PROFILE.get("weak_terms", [])}
    | ({t.lower() for t in _PROFILE["application_terms"]} if _PROFILE.get("weak_terms") else set())
)
PLATFORM_TERMS = _PROFILE["platform_terms"]
APPLICATION_TERMS = _PROFILE["application_terms"]
STRONG_TERMS = _PROFILE["strong_terms"]
PRIORITY_FUNDERS = _PROFILE["priority_funders"]

# Used by the (not yet built) patent source.
_DEFAULT_CPC = {
    "medtech": ["G01N33", "G01N27", "B01L3", "C12Q1", "A61B5", "B01L7", "G01N21"],
    "climate": ["H01M", "C25B", "Y02E", "Y02P", "Y02C", "F24T", "B01D53"],
}
CPC_CLASSES = list(_PROFILE.get("cpc_classes") or _DEFAULT_CPC.get(DOMAIN_NAME, []))

GTR_MAX_PAGES = int(_PROFILE.get("gtr_max_pages", 8))
COMPANY_LED_LIST = bool(_PROFILE.get("company_led_list", False))

_TITLE_STOPLIST_RE = (
    re.compile("|".join(_PROFILE["title_stoplist"]), re.I)
    if _PROFILE.get("title_stoplist") else None
)


def is_stoplisted_title(title: str) -> bool:
    """True if a project title matches the profile's title stoplist (e.g. the
    UK Quantum Technology Hubs). Such projects are dropped at the source."""
    return bool(_TITLE_STOPLIST_RE and title and _TITLE_STOPLIST_RE.search(title))

_STRONG_RE = re.compile("|".join(re.escape(t) for t in STRONG_TERMS), re.I)
_PLATFORM_RE = re.compile("|".join(re.escape(t) for t in PLATFORM_TERMS), re.I)
_APP_RE = re.compile("|".join(re.escape(t) for t in APPLICATION_TERMS), re.I)


def matches_domain(text: str) -> tuple[bool, list[str]]:
    if not text:
        return False, []
    matched: list[str] = []
    strong = _STRONG_RE.findall(text)
    if strong:
        matched.extend(sorted({m.lower() for m in strong}))
        return True, matched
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
    "sas", "sasu", "s.a.s.", "aps", "spa", "s.p.a.",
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

_COMPANY_SUFFIX_RE = re.compile(
    r"\b(" + "|".join(re.escape(s) for s in COMPANY_SUFFIXES) + r")\b\.?", re.I
)
_ACADEMIC_MARKER_RE = re.compile(
    "|".join(re.escape(m) for m in ACADEMIC_MARKERS), re.I
)


def is_company_org(name: str) -> bool:
    """True for commercial organisations. Academic / research-centre / hospital /
    non-profit markers win over a legal suffix, so 'Helmholtz Zentrum ... GmbH'
    or 'Polymer Competence Center Leoben GmbH' are NOT companies."""
    if not name:
        return False
    if _ACADEMIC_MARKER_RE.search(name):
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

# Exact normalised names (see core.cluster.normalize_org_name / company_key)
# that never anchor a cluster or count as a company lead.
PROFILE_ORG_STOPLIST = {n.upper() for n in _PROFILE.get("org_stoplist", [])}
_LARGE_CORPORATE_RE = re.compile(
    "|".join(
        (r"^\s*" + re.escape(m[1:]) if m.startswith("^") else r"\b" + re.escape(m)) + r"\b"
        for m in LARGE_CORPORATE_MARKERS
    ),
    re.I,
)


def is_large_corporate(name: str) -> bool:
    return bool(name) and bool(_LARGE_CORPORATE_RE.search(name))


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


# --- Company-led projects ----------------------------------------------------

def lead_org_is_company(signal) -> bool:
    """True when the project's LEAD organisation (GtR LEAD_ORG / CORDIS
    coordinator, stored in raw["lead_org_name"]) is a company that this tool
    scouts: not academic, not a large corporate, not on the stoplist.

    Innovate UK leads with no academic marker count as companies even without
    a Ltd suffix (same inference sources/gtr.py makes)."""
    lead = (signal.raw.get("lead_org_name") or "").strip()
    if not lead:
        return False
    bare = re.sub(r"\s*\([A-Z]{2,3}\)\s*$", "", lead).upper()
    if is_large_corporate(bare) or bare.rstrip(".") in PROFILE_ORG_STOPLIST:
        return False
    if _ACADEMIC_MARKER_RE.search(bare):
        return False
    if is_company_org(bare):
        return True
    return signal.source == "gtr" and (
        bool(signal.raw.get("lead_org_regnum")) or signal.raw.get("funder") == "Innovate UK"
    )
