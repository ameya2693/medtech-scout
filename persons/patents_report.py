"""Standalone report: newest medtech patent families from target universities."""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any, Optional

from persons.patents import INSTITUTIONS, PATENT_CPC, PRIORITY_SWEET_SPOT, Family, FetchStats

INST_LABEL = {
    "imperial": "Imperial", "ucl": "UCL", "kcl": "King's", "qmul": "Queen Mary",
    "st-georges": "St George's", "cambridge": "Cambridge", "edinburgh": "Edinburgh",
    "heriot-watt": "Heriot-Watt", "napier": "Edinburgh Napier",
}


def _md(t: str) -> str:
    return (t or "").replace("|", "/").replace("\n", " ")


def _age_months(f: Family, today: date) -> Optional[int]:
    return (today - f.earliest_priority).days // 30 if f.earliest_priority else None


def build_patents_report(
    families: dict[str, Family],
    stats: FetchStats,
    *,
    new_ids: set[str],
    person_names: dict[str, str],
    region: str,
    today: Optional[date] = None,
) -> str:
    today = today or date.today()
    fams = sorted(families.values(), key=lambda f: (f.latest_publication or date.min), reverse=True)
    uni_only = [f for f in fams if f.university_only]
    lo, hi = PRIORITY_SWEET_SPOT
    sweet = [f for f in uni_only if f.earliest_priority and lo <= (today - f.earliest_priority).days <= hi]
    linked = [f for f in fams if f.matched_people]

    o: list[str] = []
    o.append(f"# Seed Scout — university patent families ({today.isoformat()})\n")
    o.append(f"Source: EPO Open Patent Services · Region filter: **{region}** · "
             f"CPC: {', '.join(PATENT_CPC)} · published in the last 24 months\n")
    o.append(f"**Families:** {len(fams)} · **university-only applicants:** {len(uni_only)} · "
             f"**filed 6–36 months ago, university-only:** {len(sweet)} · "
             f"**linked to a GtR PI:** {len(linked)} · **new since last run:** {len(new_ids & set(families))}\n")

    o.append("## How to read this\n")
    o.append(
        "- One row per patent **family** (the same invention filed in several countries).\n"
        "- **University-only** = no company co-applicant: the IP is most likely still unlicensed. "
        "A company co-applicant usually means an industry partner or licensee already exists.\n"
        "- Priority date = first filing. Applications publish ~18 months after it, so nothing filed "
        "in the last ~18 months can appear yet.\n"
        "- **Linked PI** = an inventor matched to a person in the GtR report: same institution AND "
        "surname + first initial. Never on name alone. Other inventors are counted, not named.\n"
    )

    o.append("## Data quality\n")
    def pct(n: int) -> str:
        return f"{n}/{stats.publications}" if stats.publications else "0"
    o.append(f"- {stats.queries} searches, {stats.publications} publications parsed; "
             f"classification codes found on {pct(stats.with_cpc)}, inventors on {pct(stats.with_inventors)}, "
             f"priority date on {pct(stats.with_priority_date)}.")
    if stats.failed_queries:
        o.append(f"- **Searches that failed (results incomplete):** {', '.join(sorted(set(stats.failed_queries)))}")
    o.append("")

    by_inst = Counter(k for f in fams for k in f.institutions)
    o.append("## By institution\n")
    o.append("| Institution | Families | University-only |")
    o.append("|---|---|---|")
    for key in INSTITUTIONS:
        if by_inst.get(key):
            u = sum(1 for f in uni_only if key in f.institutions)
            o.append(f"| {INST_LABEL.get(key, key)} | {by_inst[key]} | {u} |")
    o.append("")

    def table(rows: list[Family], title: str) -> None:
        o.append(f"## {title} ({len(rows)})\n")
        if not rows:
            o.append("None.\n")
            return
        o.append("| | Priority | Published | Institution | Title | Countries | Inventors | Linked PI | Co-applicant |")
        o.append("|---|---|---|---|---|---|---|---|---|")
        for f in rows:
            mark = "🆕" if f.family_id in new_ids else ""
            pr = f.earliest_priority.isoformat() if f.earliest_priority else "—"
            pub = f.latest_publication.isoformat() if f.latest_publication else "—"
            num = f.numbers[0] if f.numbers else f.family_id
            inst = ", ".join(INST_LABEL.get(k, k) for k in f.institutions)
            pis = ", ".join(person_names.get(pid, pid) for pid, _ in f.matched_people) or "—"
            co = _md(", ".join(f.company_coapplicants[:2])) or "—"
            o.append(f"| {mark} | {pr} | {pub} | {inst} | [{_md(f.title)[:80]}]({f.url}) ({num}) | "
                     f"{', '.join(f.jurisdictions)} | {len(f.inventors)} | {_md(pis)} | {co} |")
        o.append("")

    table([f for f in uni_only if f in sweet], "University-only, filed 6–36 months ago (best pre-company window)")
    table([f for f in uni_only if f not in sweet], "University-only, other dates")
    table([f for f in fams if not f.university_only], "Co-filed with a company")
    return "\n".join(o)
