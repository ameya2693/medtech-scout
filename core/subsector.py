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
    scores: dict[str, int] = {}
    for key, patterns in _COMPILED.items():
        # Distinct patterns hit, weighted: the terms the scorer matched are the strongest evidence,
        # then the title, then the body text.
        in_terms = sum(1 for p in patterns if p.search(terms))
        in_title = sum(1 for p in patterns if p.search(title or ""))
        in_body = sum(1 for p in patterns if p.search(body))
        score = 3 * in_terms + 2 * in_title + min(in_body, 3)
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
