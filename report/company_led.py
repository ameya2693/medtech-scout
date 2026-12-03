"""Full list of company-led projects, for hand review.

Some domains (quantum) have a small company pool, so the ranked report's top
N is not enough: we also want every domain-matching project whose LEAD
organisation is a company (GtR LEAD_ORG / CORDIS coordinator; see
core.domain.lead_org_is_company), whatever its score. Written as a CSV (for
sorting/filtering by hand) and as a markdown section appended to the report.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path
from typing import Any, Optional

from core.cluster import _project_signature, company_key
from core.domain import lead_org_is_company
from core.models import Signal

CSV_COLUMNS = [
    "lead_company", "ch_number", "incorporated", "ch_status", "source", "funder",
    "grant_category", "start_date", "score", "title", "other_organisations", "url",
]


def _lead_company_info(s: Signal) -> Optional[dict[str, Any]]:
    lead_key = company_key(s.raw.get("lead_org_name", ""))
    for info in (s.raw.get("company_info") or {}).values():
        if lead_key and company_key(info.get("name", "")) == lead_key:
            return info
    return None


def company_led_signals(signals: list[Signal]) -> list[Signal]:
    """Company-led signals, one per project (GtR/CORDIS duplicates merged,
    keeping the higher-scoring copy), sorted by lead company then newest first."""
    best: dict[str, Signal] = {}
    for s in signals:
        if not lead_org_is_company(s):
            continue
        sig = _project_signature(s)
        if sig not in best or s.score > best[sig].score:
            best[sig] = s
    out = list(best.values())
    out.sort(key=lambda s: (s.signal_date or date.min), reverse=True)
    out.sort(key=lambda s: company_key(s.raw.get("lead_org_name", "")))
    return out


def _row(s: Signal) -> dict[str, Any]:
    info = _lead_company_info(s) or {}
    lead = s.raw.get("lead_org_name", "")
    others = [o for o in s.organisations if company_key(o) != company_key(lead)]
    return {
        "lead_company": lead,
        "ch_number": info.get("number", ""),
        "incorporated": info.get("incorporated", ""),
        "ch_status": info.get("status", ""),
        "source": s.source,
        "funder": s.raw.get("funder", "") if s.source == "gtr" else "Horizon Europe",
        "grant_category": s.raw.get("grant_category", ""),
        "start_date": s.signal_date.isoformat() if s.signal_date else "",
        "score": s.score,
        "title": s.title,
        "other_organisations": "; ".join(others),
        "url": s.url,
    }


def write_csv(signals: list[Signal], path: Path) -> int:
    rows = [_row(s) for s in company_led_signals(signals)]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def markdown_section(signals: list[Signal], csv_name: str = "") -> list[str]:
    led = company_led_signals(signals)
    companies = {company_key(s.raw.get("lead_org_name", "")) for s in led}
    lines = [
        "## 🏢 All company-led projects (hand review)",
        "",
        f"> {len(led)} projects led by {len(companies)} companies: every domain-matching project whose "
        "lead organisation (GtR lead org / CORDIS coordinator) is a company, regardless of score. "
        "Universities, national labs, hubs, Catapults and large corporates are excluded. "
        "Grouped by lead company, newest first."
        + (f" Same data as CSV: `{csv_name}`." if csv_name else ""),
        "",
        "| Lead company | Incorporated | Start | Funder / category | Score | Title |",
        "|---|---|---|---|---|---|",
    ]
    for s in led:
        r = _row(s)
        inc = r["incorporated"] or "—"
        if r["ch_status"] and r["ch_status"] != "active":
            inc += f" ({r['ch_status']})"
        fc = " / ".join(x for x in (r["funder"], r["grant_category"]) if x) or "—"
        title = s.title.replace("|", "/")[:90]
        if s.url:
            title = f"[{title}]({s.url})"
        lead = r["lead_company"].replace("|", "/")
        lines.append(f"| {lead} | {inc} | {r['start_date'] or '—'} | {fc} | {s.score} | {title} |")
    lines.append("")
    return lines
