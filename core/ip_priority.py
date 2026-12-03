"""Flag which findings would gain most from the (not yet built) patents phase.

Used by IP-heavy profiles (those that define `ip_categories` in core/domain.py,
currently `semis`). For each company in the candidate pool, and for the best
university-led projects with no company yet, this estimates how much a patent
search would add, and says why and which CPC classes to query.

The logic is deliberately simple and explained per row:
  * technology area weight: device, process and packaging work is usually
    patented; chip design IP is often kept as trade secret or licensed RTL,
    so it is weighted lower
  * young or unregistered companies: who owns the core IP (the company, or the
    university it came from) is the open question a patent search answers
  * a university partner on the company's grants: same ownership question
  * repeat funding: filing cadence against grant dates shows momentum
  * established firms (over 15 years) gain less; dead companies are skipped
No external calls; works on whatever the run already holds.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from core.cluster import _anchor_companies, company_key
from core.domain import IP_CATEGORIES, STRONG_TERMS, WEAK_TERMS, _ACADEMIC_MARKER_RE, is_company_org
from core.models import Signal
from sources.companies_house import age_years, is_dead

YOUNG_BONUS = 1.5            # under 5 years since incorporation
VERY_YOUNG_EXTRA = 0.5       # under 3 years
UNREGISTERED_BONUS = 0.5     # no Companies House match (EU firm, or name not resolved)
OLD_PENALTY = -1.0           # over 15 years
UNIVERSITY_PARTNER_BONUS = 1.0
REPEAT_FUNDING_BONUS = 0.5
HIGH, MEDIUM = 3.0, 2.0

MAX_COMPANY_ROWS = 12
MAX_UNIVERSITY_ROWS = 6
MAX_CONSORTIUM_ORGS = 8
_STRONG = {t.lower() for t in STRONG_TERMS}
_UNI_RE = re.compile(r"universit|college|school of|institut|hochschule|politecnic|polytechn", re.I)


@dataclass
class IPFinding:
    name: str
    kind: str                        # "company" or "university-led project"
    priority: float
    areas: list[str]
    cpc: list[str]
    why: list[str] = field(default_factory=list)
    signals: list[Signal] = field(default_factory=list)

    @property
    def label(self) -> str:
        return "High" if self.priority >= HIGH else "Medium" if self.priority >= MEDIUM else "Low"


def _text(s: Signal) -> str:
    return f" {s.title} {s.summary} {' '.join(s.raw.get('matched_terms', []))} ".lower()


def classify(signals: list[Signal]) -> tuple[float, list[str], list[str]]:
    """Return (best area weight, areas hit ordered by weight, CPC classes)."""
    text = " ".join(_text(s) for s in signals)
    hits = [
        (name, cfg) for name, cfg in IP_CATEGORIES.items()
        if any(t in text for t in cfg["terms"])
    ]
    if not hits:
        return 0.0, [], []
    hits.sort(key=lambda h: h[1]["weight"], reverse=True)
    cpc: list[str] = []
    for _, cfg in hits:
        for c in cfg["cpc"]:
            if c not in cpc:
                cpc.append(c)
    return hits[0][1]["weight"], [h[0] for h in hits], cpc


def _specific(s: Signal) -> bool:
    """At least one matched term that is not a generic (weak) word."""
    return any(t not in WEAK_TERMS for t in s.raw.get("matched_terms", []))


def _universities(signals: list[Signal]) -> list[str]:
    """Academic / research partners, actual universities first."""
    out: list[str] = []
    for s in signals:
        for o in s.organisations:
            if not is_company_org(o) and _ACADEMIC_MARKER_RE.search(o) and o not in out:
                out.append(o)
    return sorted(out, key=lambda o: not _UNI_RE.search(o))


def _company_info_for(key: str, signals: list[Signal]) -> Optional[dict]:
    for s in signals:
        for info in (s.raw.get("company_info") or {}).values():
            if company_key(info.get("name", "")) == key:
                return info
    return None


def _company_findings(candidates: list[Signal]) -> list[IPFinding]:
    by_company: dict[str, list[Signal]] = {}
    names: dict[str, str] = {}
    for s in candidates:
        for key, display in _anchor_companies(s).items():
            by_company.setdefault(key, []).append(s)
            names.setdefault(key, display)

    findings: list[IPFinding] = []
    for key, sigs in by_company.items():
        sigs = [s for s in sigs if _specific(s)]
        if not sigs:
            continue
        weight, areas, cpc = classify(sigs)
        if not areas:
            continue
        info = _company_info_for(key, sigs)
        if info and is_dead(info):
            continue
        priority = weight
        why: list[str] = []
        unis = _universities(sigs)
        age = age_years(info) if info else None

        if info is None:
            priority += UNREGISTERED_BONUS
            why.append("no UK register match: the assignee name on any filing will pin down the legal entity")
        elif age is not None and age < 5:
            priority += YOUNG_BONUS + (VERY_YOUNG_EXTRA if age < 3 else 0.0)
            if unis:
                why.append(f"{age}y-old company with a research partner ({unis[0]}): check whether core IP "
                           "is assigned to the company or licensed from that partner")
            else:
                why.append(f"{age}y-old company: check whether founders' filings are assigned to it")
        elif age is not None and age > 15:
            priority += OLD_PENALTY
            why.append(f"established firm ({age}y): patents mainly show whether this is a new product line")

        if unis and not (age is not None and age < 5):
            priority += UNIVERSITY_PARTNER_BONUS
            why.append(f"research partner ({unis[0]}): joint or partner-owned filings would show who holds the IP")
        elif unis:
            priority += UNIVERSITY_PARTNER_BONUS

        projects = {s.title.strip().upper() for s in sigs}
        if len(projects) >= 2:
            priority += REPEAT_FUNDING_BONUS
            why.append(f"{len(projects)} funded projects: compare filing dates with grant dates for momentum")

        if weight < 0.8:
            why.append("design-led: much of the IP may be trade secret or licensed, so a patent search says less")

        best = max(s.score for s in sigs)
        findings.append(IPFinding(
            name=names[key], kind="company", priority=round(priority + best / 20, 2),
            areas=areas, cpc=cpc, why=why, signals=sorted(sigs, key=lambda s: s.score, reverse=True),
        ))
    findings.sort(key=lambda f: f.priority, reverse=True)
    return findings[:MAX_COMPANY_ROWS]


def _university_findings(candidates: list[Signal]) -> list[IPFinding]:
    pool = [s for s in candidates
            if s.organisations and len(s.organisations) <= MAX_CONSORTIUM_ORGS and not _anchor_companies(s)
            and any(t in _STRONG for t in s.raw.get("matched_terms", []))]
    pool = [s for s in pool if s.raw.get("grant_category", "").lower().find("studentship") < 0]
    out: list[IPFinding] = []
    for s in sorted(pool, key=lambda s: s.score, reverse=True):
        weight, areas, cpc = classify([s])
        if weight < 0.8:
            continue
        unis = [u for u in _universities([s]) if _UNI_RE.search(u)]
        if not unis:
            continue
        out.append(IPFinding(
            name=unis[0], kind="university-led project", priority=round(weight + s.score / 20, 2),
            areas=areas, cpc=cpc, signals=[s],
            why=[f"no company yet: a {unis[0]} filing in these classes would be the earliest spin-out tell"],
        ))
        if len(out) >= MAX_UNIVERSITY_ROWS:
            break
    return out


def patent_priorities(candidates: list[Signal]) -> tuple[list[IPFinding], list[IPFinding]]:
    """(company findings, university-led findings); both empty if the profile has no ip_categories."""
    if not IP_CATEGORIES:
        return [], []
    return _company_findings(candidates), _university_findings(candidates)
