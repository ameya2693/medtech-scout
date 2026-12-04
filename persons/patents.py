"""University patent families (EPO OPS) and their link to people.

Pipeline:
  1. Search OPS per tech-transfer applicant name x device/diagnostics CPC x publication window.
  2. Parse publications defensively, group into families by @family-id.
  3. Classify applicants: university / tech-transfer vs company co-applicant.
  4. Match inventors to GtR people. Rule (design doc): never on name alone. A match needs
     the SAME institution (person's PI institution vs patent's university applicant) AND
     surname tokens present AND a compatible first initial. Each match records its basis.

Inventor names are used in memory only; they are not written to state files. The report
shows matched PIs (already public in the GtR-based report) and inventor COUNTS.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Iterable, Optional

from core.domain import CPC_CLASSES, _ACADEMIC_MARKER_RE, is_large_corporate

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- configuration

# Device + diagnostics. The domain profile's CPC list is diagnostics-only; the original ask
# was "medical device space", so device classes are added here. Edit freely.
DEVICE_CPC = ["A61B", "A61M", "A61F", "A61N", "B01L"]
PATENT_CPC = list(dict.fromkeys(DEVICE_CPC + [c for c in CPC_CLASSES if not c.startswith("B01L")]))

# Applicant query strings that the probe showed return each institution's filings.
# Institution key -> (region, OPS applicant queries).
INSTITUTIONS: dict[str, tuple[str, list[str]]] = {
    "imperial":    ("london-cambridge", ["imperial college innovations", "imperial college"]),
    "ucl":         ("london-cambridge", ["ucl business", "university college london"]),
    "kcl":         ("london-cambridge", ["kings college london"]),
    "qmul":        ("london-cambridge", ["queen mary"]),
    "st-georges":  ("london-cambridge", ["st georges"]),
    "cambridge":   ("london-cambridge", ["cambridge enterprise", "university of cambridge"]),
    "edinburgh":   ("edinburgh", ["university of edinburgh"]),
    "heriot-watt": ("edinburgh", ["heriot watt"]),
    "napier":      ("edinburgh", ["edinburgh napier"]),
}

# Name patterns -> institution key; applied to BOTH GtR institution names and patent applicants.
_INST_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("imperial", re.compile(r"imperial college", re.I)),
    ("ucl", re.compile(r"\bucl\b|university college london", re.I)),
    ("kcl", re.compile(r"king'?\s?s college london", re.I)),
    ("qmul", re.compile(r"queen mary", re.I)),
    ("st-georges", re.compile(r"st\.? george'?s", re.I)),
    ("cambridge", re.compile(r"cambridge enterprise|university of cambridge|univ(?:ersity)? of cambridge|cambridge university", re.I)),
    ("edinburgh", re.compile(r"university of edinburgh|univ(?:ersity)? court of the university of edinburgh|univ edinburgh", re.I)),
    ("heriot-watt", re.compile(r"heriot[- ]watt", re.I)),
    ("napier", re.compile(r"edinburgh napier|napier univ", re.I)),
]

# University-side bodies that are not companies even though they carry "Ltd".
_TTO_RE = re.compile(
    r"imperial college innovations|ucl business|cambridge enterprise|cancer research tech|"
    r"genome research|medical research council|\bukri\b|nhs|health service|"
    r"oxford university innovation|university|college|institute|instituut|institut|hospital|"
    r"trust|universit|school of|foundation|charit|fundaci|fondazione|stiftung|max[- ]planck|"
    r"gesellschaft zur|medical cent|assistance publique|istituto|recerca|recherche|inserm|cnrs|"
    r"trustees|regents|consiglio|consejo|klinik|ospedale|karolinska|\bchu\b|ministry|council",
    re.I,
)

# Area by CPC prefix. Device first, then diagnostics; therapeutic-led families are kept but down-weighted.
_DEVICE_CPC = ("A61B", "A61M", "A61F", "A61N", "A61H", "A61G", "B01L")
_DIAG_CPC = ("G01N33/48", "G01N33/49", "G01N33/5", "G01N33/6", "G01N33/7", "G01N33/8", "G01N33/9",
             "G01N27", "G01N21", "C12Q1/68", "C12Q1/69", "C12Q1/70", "G16H50")
_THERA_CPC = ("A61K", "A61P", "C07K", "C07D", "C07H", "C12N")
AREA_FACTOR = {"device": 1.0, "diagnostic": 1.0, "biomarker / therapeutic": 0.6,
               "therapeutic": 0.4, "other": 0.3}
CORE_AREAS = {"device", "diagnostic"}


def cpc_area(codes: list[str]) -> str:
    dev = any(c.startswith(_DEVICE_CPC) for c in codes)
    diag = any(c.startswith(_DIAG_CPC) for c in codes)
    thera = any(c.startswith(_THERA_CPC) for c in codes)
    if dev:
        return "device"
    if diag and not thera:
        return "diagnostic"
    if diag and thera:
        return "biomarker / therapeutic"
    if thera:
        return "therapeutic"
    return "other"

PUBLICATION_WINDOW_DAYS = 2 * 365
PRIORITY_SWEET_SPOT = (180, 3 * 365)   # design doc: family filed 6-36 months ago


def in_selected_regions(f: "Family", regions: list[str]) -> bool:
    return not regions or any(INSTITUTIONS[k][0] in regions for k in f.institutions if k in INSTITUTIONS)


def institution_key(name: str) -> Optional[str]:
    for key, rx in _INST_PATTERNS:
        if name and rx.search(name):
            return key
    return None


# ---------------------------------------------------------------- data model

@dataclass
class Publication:
    number: str               # e.g. GB2612345A
    family_id: str
    title: str
    pub_date: Optional[date]
    priority_date: Optional[date]
    cpc: list[str]
    applicants: list[str]     # cleaned organisation / person names as published
    inventors: list[str]      # memory only


@dataclass
class Family:
    family_id: str
    title: str = ""
    publications: list[Publication] = field(default_factory=list)
    applicants: list[str] = field(default_factory=list)
    inventors: list[str] = field(default_factory=list)
    cpc: list[str] = field(default_factory=list)
    institutions: list[str] = field(default_factory=list)       # institution keys
    company_coapplicants: list[str] = field(default_factory=list)
    large_coapplicants: list[str] = field(default_factory=list)    # established corporates: IP likely licensed
    small_coapplicants: list[str] = field(default_factory=list)    # small companies: possibly a spin-out already
    matched_people: list[tuple[str, str]] = field(default_factory=list)   # (person_id, basis)

    @property
    def earliest_priority(self) -> Optional[date]:
        ds = [p.priority_date for p in self.publications if p.priority_date]
        return min(ds) if ds else None

    @property
    def latest_publication(self) -> Optional[date]:
        ds = [p.pub_date for p in self.publications if p.pub_date]
        return max(ds) if ds else None

    @property
    def numbers(self) -> list[str]:
        return sorted({p.number for p in self.publications})

    @property
    def jurisdictions(self) -> list[str]:
        return sorted({re.match(r"[A-Z]{2}", n).group(0) for n in self.numbers if re.match(r"[A-Z]{2}", n)})

    @property
    def area(self) -> str:
        return cpc_area(self.cpc)

    @property
    def university_only(self) -> bool:
        return bool(self.institutions) and not self.company_coapplicants

    @property
    def url(self) -> str:
        n = self.numbers[0] if self.numbers else ""
        return f"https://worldwide.espacenet.com/patent/search?q=pn%3D{n}" if n else ""


# ---------------------------------------------------------------- parsing helpers

def _list(x: Any) -> list:
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def _txt(x: Any) -> str:
    if isinstance(x, dict):
        return str(x.get("$", "")).strip()
    return str(x).strip() if x is not None else ""


def _date(s: str) -> Optional[date]:
    s = (s or "").strip()
    if len(s) >= 8 and s[:8].isdigit():
        try:
            return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except ValueError:
            return None
    return None


def _doc_ids(ref: Any) -> list[dict]:
    out = []
    for r in _list(ref):
        if isinstance(r, dict):
            out.extend(d for d in _list(r.get("document-id")) if isinstance(d, dict))
    return out


def _clean_party(name: str) -> str:
    name = re.sub(r"\s*\[[A-Z]{2}\]\s*$", "", name or "").strip().rstrip(",").strip()
    return re.sub(r"\s+", " ", name)


def _parties(bib: dict, kind: str) -> list[str]:
    """kind = 'applicant' | 'inventor'. Prefer data-format 'original' (nicer casing),
    fall back to whatever is present; de-duplicate case-insensitively."""
    group = (bib.get("parties") or {}).get(f"{kind}s") or {}
    items = [i for i in _list(group.get(kind)) if isinstance(i, dict)]
    preferred = [i for i in items if i.get("@data-format") == "original"] or items
    seen, out = set(), []
    for i in preferred:
        n = _clean_party(_txt((i.get(f"{kind}-name") or {}).get("name")))
        k = _norm(n)
        if n and k not in seen:
            seen.add(k)
            out.append(n)
    return out


def _cpc(bib: dict) -> list[str]:
    codes = []
    for pc in _list((bib.get("patent-classifications") or {}).get("patent-classification")):
        if not isinstance(pc, dict):
            continue
        parts = [_txt(pc.get(k)) for k in ("section", "class", "subclass", "main-group", "subgroup")]
        if all(parts[:3]):
            code = "".join(parts[:3])
            if parts[3]:
                code += parts[3] + ("/" + parts[4] if parts[4] else "")
            codes.append(code)
    if not codes:   # fall back to IPCR text, e.g. "A61B   5/145  20060101AFI..."
        for c in _list((bib.get("classifications-ipcr") or {}).get("classification-ipcr")):
            t = _txt(c.get("text")) if isinstance(c, dict) else ""
            m = re.match(r"([A-H]\d{2}[A-Z])\s*(\d+)\s*/\s*(\d+)", t)
            if m:
                codes.append(f"{m.group(1)}{m.group(2)}/{m.group(3)}")
    return list(dict.fromkeys(codes))


def _title(bib: dict) -> str:
    titles = [t for t in _list(bib.get("invention-title")) if isinstance(t, dict)]
    en = [t for t in titles if t.get("@lang") == "en"]
    return _txt((en or titles or [{}])[0])


def parse_publication(ed: dict) -> Optional[Publication]:
    try:
        bib = ed.get("bibliographic-data") or {}
        number = f"{ed.get('@country', '')}{ed.get('@doc-number', '')}{ed.get('@kind', '')}"
        pub_dates = [_date(_txt(d.get("date"))) for d in _doc_ids(bib.get("publication-reference"))]
        prio_dates = [
            _date(_txt(d.get("date")))
            for pc in _list((bib.get("priority-claims") or {}).get("priority-claim")) if isinstance(pc, dict)
            for d in _list(pc.get("document-id")) if isinstance(d, dict)
        ]
        app_dates = [_date(_txt(d.get("date"))) for d in _doc_ids(bib.get("application-reference"))]
        prio = [d for d in prio_dates if d] or [d for d in app_dates if d]
        return Publication(
            number=number,
            family_id=str(ed.get("@family-id", "")) or number,
            title=_title(bib),
            pub_date=max([d for d in pub_dates if d], default=None),
            priority_date=min(prio, default=None),
            cpc=_cpc(bib),
            applicants=_parties(bib, "applicant"),
            inventors=_parties(bib, "inventor"),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Skipping malformed EPO record: %s", exc)
        return None


# ---------------------------------------------------------------- families

def build_families(pubs: Iterable[Publication]) -> dict[str, Family]:
    fams: dict[str, Family] = {}
    for p in pubs:
        f = fams.setdefault(p.family_id, Family(family_id=p.family_id))
        if any(x.number == p.number for x in f.publications):
            continue
        f.publications.append(p)
        if not f.title or (p.title and len(p.title) > len(f.title) and p.title.isascii()):
            f.title = p.title or f.title
        for a in p.applicants:
            if _norm(a) not in {_norm(x) for x in f.applicants}:
                f.applicants.append(a)
        for i in p.inventors:
            if _norm(i) not in {_norm(x) for x in f.inventors}:
                f.inventors.append(i)
        f.cpc = list(dict.fromkeys(f.cpc + p.cpc))
    for f in fams.values():
        classify_applicants(f)
    return fams


def _is_inventor(name: str, inventors: list[str]) -> bool:
    # Individual applicants (US practice: inventors listed as applicants). Only treated as a
    # person when the name actually matches one of the family's inventors - a bare two-word
    # company name such as 'TOTALENERGIES ONETECH' must stay a company.
    toks = set(_tokens(name))
    return bool(toks) and any(set(_tokens(i)) == toks for i in inventors)


def classify_applicants(f: Family) -> None:
    insts, companies = [], []
    for a in f.applicants:
        key = institution_key(a)
        if key:
            insts.append(key)
        elif _TTO_RE.search(a) or _ACADEMIC_MARKER_RE.search(a):
            continue                      # another university / charity / hospital / research body
        elif _is_inventor(a, f.inventors):
            continue
        else:
            companies.append(a)
    f.institutions = list(dict.fromkeys(insts))
    f.company_coapplicants = list(dict.fromkeys(companies))
    f.large_coapplicants = [c for c in f.company_coapplicants if is_large_corporate(c)]
    f.small_coapplicants = [c for c in f.company_coapplicants if c not in f.large_coapplicants]


# ---------------------------------------------------------------- name matching

def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z ]+", " ", s.lower().replace("-", " ")).strip()


def _tokens(s: str) -> list[str]:
    return [t for t in _norm(s).split() if t]


def split_gtr_name(name: str) -> tuple[list[str], str]:
    """GtR names are 'First [Middle] Surname'. Return (surname tokens, first initial).
    Hyphenated surnames become several tokens ('Kersaudy-Kerhoas' -> kersaudy, kerhoas)."""
    raw = (name or "").split()
    if len(raw) < 2:
        return _tokens(name), ""
    # An ALL-CAPS tail is the surname (GtR often writes 'Maiwenn KERSAUDY-KERHOAS').
    caps = [w for w in raw[1:] if w.isupper() and len(re.sub(r"[^A-Za-z]", "", w)) > 1]
    surname = " ".join(caps) if caps else raw[-1]
    return _tokens(surname), (_tokens(raw[0]) or [""])[0][:1]


def name_match(gtr_name: str, inventor: str) -> bool:
    sur, initial = split_gtr_name(gtr_name)
    inv = _tokens(inventor)
    if not sur or not initial or not inv or not all(t in inv for t in sur):
        return False
    rest = [t for t in inv if t not in sur]
    return any(t[0] == initial for t in rest)


def link_people(families: dict[str, Family], people: Iterable[Any]) -> dict[str, list[Family]]:
    """people: objects with person_id, name, institutions (PI-role institution names).
    Returns person_id -> families. Also fills Family.matched_people with an audit basis."""
    by_person: dict[str, list[Family]] = {}
    people = list(people)
    for f in families.values():
        if not f.institutions:
            continue
        for p in people:
            p_insts = {institution_key(i) for i in (p.institutions or [])} - {None}
            shared = p_insts & set(f.institutions)
            if not shared or not p.name:
                continue
            hit = next((i for i in f.inventors if name_match(p.name, i)), None)
            if hit:
                basis = f"same institution ({', '.join(sorted(shared))}) + surname/initial match"
                f.matched_people.append((p.person_id, basis))
                by_person.setdefault(p.person_id, []).append(f)
    return by_person


# ---------------------------------------------------------------- fetching

def build_queries(regions: list[str], today: Optional[date] = None,
                  window_days: int = PUBLICATION_WINDOW_DAYS) -> list[tuple[str, str]]:
    """(institution key, CQL). One query per applicant string, all CPC classes OR-ed."""
    today = today or date.today()
    since = (today - timedelta(days=window_days)).strftime("%Y%m%d")
    topic = "(" + " or ".join(f"cpc={c}" for c in PATENT_CPC) + ")"
    out = []
    for key, (region, queries) in INSTITUTIONS.items():
        if regions and region not in regions:
            continue
        for q in queries:
            out.append((key, f'pa="{q}" and pd>={since} and {topic}'))
    return out


@dataclass
class FetchStats:
    queries: int = 0
    failed_queries: list[str] = field(default_factory=list)
    publications: int = 0
    with_cpc: int = 0
    with_inventors: int = 0
    with_priority_date: int = 0


def fetch_families(client, regions: list[str], today: Optional[date] = None,
                   max_per_query: int = 500) -> tuple[dict[str, Family], FetchStats]:
    stats = FetchStats()
    pubs: dict[str, Publication] = {}
    for key, q in build_queries(regions, today):
        stats.queries += 1
        try:
            for ed in client.search(q, max_results=max_per_query):
                p = parse_publication(ed)
                if p and p.number not in pubs:
                    pubs[p.number] = p
        except Exception as exc:  # noqa: BLE001 - one bad institution must not kill the run
            logger.error("EPO query failed for %s: %s", key, exc)
            stats.failed_queries.append(key)
    stats.publications = len(pubs)
    stats.with_cpc = sum(1 for p in pubs.values() if p.cpc)
    stats.with_inventors = sum(1 for p in pubs.values() if p.inventors)
    stats.with_priority_date = sum(1 for p in pubs.values() if p.priority_date)
    fams = build_families(pubs.values())
    # Keep families where at least one applicant is a target institution
    # (the pa= search is word-based and can return near-miss applicants).
    fams = {k: f for k, f in fams.items() if f.institutions and in_selected_regions(f, regions)}
    logger.info("EPO: %d publications -> %d families at target institutions", stats.publications, len(fams))
    return fams, stats
