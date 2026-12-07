"""Sub-sector classification for domains that define one (currently climate).

Each profile sub-sector is a list of regex terms. A signal is assigned to the sub-sector with the
most distinct term hits (title hits count double, since a title is more specific than an abstract);
ties go to the earlier sub-sector in the profile, and no hit at all means "other". Every sub-sector
that hit is also kept as a secondary tag. For domains with no sub-sectors (medtech) everything here
is a no-op, so medtech output is unchanged.
"""

from __future__ import annotations

import re
from collections import defaultdict

from core.domain import OTHER_SUBSECTOR_LABEL, SUBSECTORS
from core.models import Signal, Venture

OTHER = "other"

_COMPILED: dict[str, list[re.Pattern]] = {
    key: [
        re.compile(rf"(?<![A-Za-z0-9])(?:{term})(?![A-Za-z0-9])", re.I)
        for term in spec["terms"]
    ]
    for key, spec in SUBSECTORS.items()
}


def enabled() -> bool:
    return bool(SUBSECTORS)


def label(key: str) -> str:
    if key == OTHER:
        return OTHER_SUBSECTOR_LABEL
    return SUBSECTORS.get(key, {}).get("label", key)


def order() -> list[str]:
    """Report order: profile order, then 'other'."""
    return list(SUBSECTORS) + [OTHER]


def classify(title: str, summary: str, matched_terms: list[str]) -> tuple[str, list[str]]:
    """(primary sub-sector key, all sub-sector keys that hit, best first)."""
    if not SUBSECTORS:
        return OTHER, []
    body = f"{summary or ''}"
    terms = " ".join(matched_terms)
    scores: dict[str, float] = {}
    for key, patterns in _COMPILED.items():
        # Distinct patterns hit, weighted: the terms the scorer matched are the strongest evidence,
        # then the title, then the body text.
        in_terms = sum(1 for p in patterns if p.search(terms))
        in_title = sum(1 for p in patterns if p.search(title or ""))
        in_body = sum(1 for p in patterns if p.search(body))
        score = (3 * in_terms + 3 * in_title + min(in_body, 3)) * float(SUBSECTORS[key].get("weight", 1))
        if score:
            scores[key] = score
    if not scores:
        return OTHER, []
    ranked = sorted(scores, key=lambda k: (-scores[k], list(SUBSECTORS).index(k)))
    return ranked[0], ranked


def assign_subsectors(signals: list[Signal]) -> None:
    """Set raw['subsector'] and raw['subsector_tags'] on each signal, in place."""
    if not SUBSECTORS:
        return
    for s in signals:
        primary, tags = classify(s.title, s.summary, s.raw.get("matched_terms", []))
        s.raw["subsector"] = primary
        s.raw["subsector_tags"] = tags


def signal_subsector(signal: Signal) -> str:
    return signal.raw.get("subsector", OTHER)


def venture_subsector(venture: Venture) -> str:
    """Score-weighted vote across the venture's signals."""
    weight: dict[str, float] = defaultdict(float)
    for s in venture.signals:
        weight[signal_subsector(s)] += max(s.score, 0.1)
    if not weight:
        return OTHER
    keys = order()
    return max(weight, key=lambda k: (weight[k], -keys.index(k) if k in keys else 0))


def apply_report_quota(candidates: list[Signal], limit: int, min_per: int) -> list[Signal]:
    """The top `limit` candidates, except that each sub-sector with candidates is guaranteed at least
    `min_per` slots (taken from the next-best signals in that sub-sector, replacing the lowest-ranked
    signals of sub-sectors above quota). Result is score-sorted. No-op without sub-sectors."""
    if not enabled() or not min_per:
        return candidates[:limit]
    chosen = list(candidates[:limit])
    in_report = {id(s) for s in chosen}
    for key in order():
        have = [s for s in chosen if signal_subsector(s) == key]
        need = min_per - len(have)
        if need <= 0:
            continue
        extra = [s for s in candidates if id(s) not in in_report and signal_subsector(s) == key][:need]
        for s in extra:
            # drop the lowest-scoring signal from a sub-sector that stays above quota afterwards
            counts = defaultdict(int)
            for c in chosen:
                counts[signal_subsector(c)] += 1
            victim = next((c for c in reversed(chosen)
                           if counts[signal_subsector(c)] > min_per and c not in extra), None)
            if victim is None:
                break
            chosen.remove(victim)
            in_report.discard(id(victim))
            chosen.append(s)
            in_report.add(id(s))
    return sorted(chosen, key=lambda s: s.score, reverse=True)


def prune_old_ventures(ventures: list[Venture], candidates: list[Signal]) -> list[Venture]:
    """Drop clusters whose company is older than the profile's venture_max_age_years (register data)."""
    from core.domain import VENTURE_MAX_AGE_YEARS
    if not VENTURE_MAX_AGE_YEARS:
        return ventures
    from core.cluster import company_key
    from sources.companies_house import age_years
    kept = []
    for v in ventures:
        key = company_key(v.name)
        ages = [
            age_years(info)
            for s in v.signals
            for info in (s.raw.get("company_info") or {}).values()
            if company_key(info.get("name") or "") == key
        ]
        ages = [a for a in ages if a is not None]
        if ages and min(ages) >= VENTURE_MAX_AGE_YEARS:
            continue
        kept.append(v)
    return kept
