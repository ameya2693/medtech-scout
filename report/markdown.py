"""Assembles the periodic markdown report from scored signals.

Layout: short header/summary, "new since last run", a clustered-ventures
section (Phase 4 -- companies/institutions showing up across multiple
signals or sources, the strongest kind of evidence this tool can surface),
then the full ranked table, then per-signal detail with Claude's commentary
interleaved if available. If Claude synthesis isn't available (no API key,
or the call failed), the report still renders in full using a templated
one-liner per signal -- degraded, not broken.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from core import subsector as sub
from core.domain import DOMAIN_TITLE
from core.models import Signal, Venture
from core.cluster import company_key
from sources.companies_house import format_company_info


def _fallback_commentary(signal: Signal) -> str:
    reasons = "; ".join(signal.score_reasons[:3])
    return f"Flagged on: {reasons}." if reasons else "Flagged by domain and recency scoring."


def _parse_claude_commentary(commentary: Optional[str], n_signals: int) -> dict[int, str]:
    if not commentary:
        return {}
    out: dict[int, str] = {}
    current_idx: Optional[int] = None
    buffer: list[str] = []

    def flush() -> None:
        if current_idx is not None and buffer:
            out[current_idx] = " ".join(buffer).strip()

    for line in commentary.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and "]" in stripped:
            try:
                idx_str = stripped[1:stripped.index("]")]
                idx = int(idx_str)
            except ValueError:
                buffer.append(stripped)
                continue
            flush()
            current_idx = idx
            buffer = [stripped[stripped.index("]") + 1:].strip()]
        elif stripped:
            buffer.append(stripped)
    flush()
    return out


def _signal_table_row(rank: int, signal: Signal, is_new: bool) -> str:
    new_marker = "🆕 " if is_new else ""
    orgs = ", ".join(signal.organisations) or "—"
    date_str = signal.signal_date.isoformat() if signal.signal_date else "—"
    title = signal.title.replace("|", "/")[:90]
    if sub.enabled():
        area = sub.label(sub.signal_subsector(signal))
        return f"| {rank} | {new_marker}{title} | {area} | {signal.signal_type.value} | {orgs[:50]} | {date_str} | {signal.score} |"
    return f"| {rank} | {new_marker}{title} | {signal.signal_type.value} | {orgs[:50]} | {date_str} | {signal.score} |"


def _table_header() -> list[str]:
    if sub.enabled():
        return ["| # | Title | Sub-sector | Type | Organisation | Date | Score |", "|---|---|---|---|---|---|---|"]
    return ["| # | Title | Type | Organisation | Date | Score |", "|---|---|---|---|---|---|"]


SUBSECTOR_TOP_SIGNALS = 8


def _subsector_section(signals: list[Signal], ventures: list[Venture], new_keys: set[str]) -> list[str]:
    """Per sub-sector: its repeat-funded companies and its top signals (climate profile only)."""
    if not sub.enabled():
        return []
    lines = [
        "## By sub-sector",
        "",
        "> Each signal is assigned to the sub-sector with the most term hits in its title and abstract "
        "(title hits count double). Secondary tags show other sub-sectors it touches.",
        "",
    ]
    for key in sub.order():
        sigs = [s for s in signals if sub.signal_subsector(s) == key]
        vents = [v for v in ventures if len(v.signals) >= 2 and sub.venture_subsector(v) == key]
        if not sigs and not vents:
            continue
        lines.append(f"### {sub.label(key)} — {len(sigs)} signal(s), {len(vents)} clustered venture(s)")
        lines.append("")
        if vents:
            lines.append("**Clustered ventures**")
            lines.append("")
            for v in vents[:5]:
                lines.append(f"- {v.name} — {len(v.signals)} signals, aggregate score {v.score}")
            lines.append("")
        if sigs:
            lines.append("| # | Title | Organisation | Date | Score | Also touches |")
            lines.append("|---|---|---|---|---|---|")
            for rank, s in enumerate(sigs[:SUBSECTOR_TOP_SIGNALS], start=1):
                new = "🆕 " if s.dedup_key() in new_keys else ""
                orgs = ", ".join(s.organisations) or "—"
                date_str = s.signal_date.isoformat() if s.signal_date else "—"
                also = ", ".join(sub.label(t) for t in s.raw.get("subsector_tags", [])[1:3]) or "—"
                lines.append(
                    f"| {rank} | {new}{s.title.replace('|', '/')[:80]} | {orgs[:45]} | {date_str} | {s.score} | {also} |"
                )
            lines.append("")
    return lines


def build_filtered_report(rejected: dict[str, tuple[str, str]], report_date: Optional[date] = None) -> str:
    """Texts the domain guards threw out, grouped by reason, for tuning the filters by eye."""
    report_date = report_date or date.today()
    by_reason: dict[str, list[str]] = {}
    for reason, text in rejected.values():
        by_reason.setdefault(reason, []).append(text)
    lines = [
        f"# {DOMAIN_TITLE} — filtered-out sample, {report_date.isoformat()}",
        "",
        f"{len(rejected)} distinct text(s) were rejected by the context guards or greenwashing filters "
        "(sample is capped; each line is the first 240 characters of the title and abstract).",
        "",
    ]
    for reason in sorted(by_reason, key=lambda r: -len(by_reason[r])):
        lines.append(f"## {reason} — {len(by_reason[reason])}")
        lines.append("")
        for text in by_reason[reason][:40]:
            lines.append(f"- {text.replace(chr(10), ' ')}")
        lines.append("")
    return "\n".join(lines)


def _venture_section(ventures: list[Venture]) -> list[str]:
    multi = [v for v in ventures if len(v.signals) >= 2]
    if not multi:
        return []
    lines = [
        "## 🔗 Clustered Ventures — repeat or cross-source signal",
        "",
        "> Companies/institutions appearing across multiple grants or multiple sources -- the strongest "
        "kind of evidence this tool can surface, since one grant could be noise but sustained activity "
        "usually isn't. Clustered from the full scored candidate pool, not just the signals below, so a "
        "company can appear here even if only one of its grants made the ranked list.",
        "",
    ]
    for v in multi:
        sources = sorted({s.source for s in v.signals})
        area = f" · {sub.label(sub.venture_subsector(v))}" if sub.enabled() else ""
        lines.append(f"### {v.name} — {len(v.signals)} signals, aggregate score {v.score}{area}")
        lines.append("")
        lines.append(f"- **Sources:** {', '.join(sources)}")
        lines.append(f"- **Why clustered:** {'; '.join(v.score_reasons)}")
        seen_numbers: set[str] = set()
        for s in v.signals:
            for number, info in (s.raw.get("company_info") or {}).items():
                if number in seen_numbers:
                    continue
                if company_key(info.get("name", "")) == company_key(v.name):
                    seen_numbers.add(number)
                    lines.append(f"- **Company register:** {format_company_info(info)}")
        lines.append("- **Contributing signals:**")
        for s in v.signals:
            date_str = s.signal_date.isoformat() if s.signal_date else "date unknown"
            lines.append(f"  - [{s.source}] {s.title} ({date_str}, score {s.score})")
        lines.append("")
    return lines


def _ip_section(company_rows: list, university_rows: list) -> list[str]:
    """Patent-phase priorities (IP-heavy profiles only; see core/ip_priority.py)."""
    if not company_rows and not university_rows:
        return []
    lines = [
        "## 🧾 Patent-phase priorities — where a patent search would add most",
        "",
        "> This sector is IP-heavy, and the patents phase is not built yet. These are the findings a patent "
        "search (EPO OPS / Google Patents) would tell us most about: mainly who owns the core IP (company "
        "or university), and whether filings follow the grants. Device, process and packaging work ranks "
        "above chip design, where IP is often kept as trade secret. CPC classes are the ones to query.",
        "",
    ]
    if company_rows:
        lines += ["### Companies", "",
                  "| Priority | Company | Technology area | Why patents help | CPC to query |",
                  "|---|---|---|---|---|"]
        for f in company_rows:
            why = "; ".join(f.why) or "IP-heavy technology area"
            lines.append(
                f"| {f.label} ({f.priority}) | {f.name} | {', '.join(f.areas[:2])} | "
                f"{why.replace('|', '/')} | {', '.join(f.cpc[:5])} |"
            )
        lines.append("")
    if university_rows:
        lines += ["### University-led projects with no company yet", "",
                  "> Ranked by technology area and grant score; no company exists yet, so these are "
                  "watch items rather than High/Medium/Low priorities.",
                  "",
                  "| # | Lead institution | Project | Technology area | CPC to query |",
                  "|---|---|---|---|---|"]
        for i, f in enumerate(university_rows, start=1):
            s = f.signals[0]
            lines.append(
                f"| {i} | {f.name} | {s.title.replace('|', '/')[:80]} | "
                f"{', '.join(f.areas[:2])} | {', '.join(f.cpc[:5])} |"
            )
        lines.append("")
    return lines


def _watchlist_section(watchlist: Optional[dict], pipeline_keys: set[str]) -> list[str]:
    """Manually curated companies, kept apart from the pipeline ranking. An entry
    is flagged when the pipeline has also surfaced the same company this run."""
    sections = (watchlist or {}).get("sections") or []
    if not any(sec.get("entries") for sec in sections):
        return []
    lines = [
        "## 📌 Manual watchlist — curated, not pipeline-ranked",
        "",
        "> Companies added by hand from direct research. Kept separate from the scored lists above; "
        "✅ marks an entry the pipeline also surfaced this run.",
        "",
    ]
    for sec in sections:
        entries = sec.get("entries") or []
        if not entries:
            continue
        lines.append(f"### {sec.get('name', 'Watchlist')}")
        if sec.get("note"):
            lines.append("")
            lines.append(f"_{sec['note']}_")
        lines.append("")
        lines.append("| Company | Location | Focus | Why on the list | Fit | Source |")
        lines.append("|---|---|---|---|---|---|")
        for e in entries:
            hit = " ✅" if company_key(e.get("name", "")) in pipeline_keys else ""
            src = e.get("source", "")
            if e.get("url"):
                src = f"[{src or 'link'}]({e['url']})"
            cells = [f"{e.get('name', '')}{hit}", e.get("location", ""), e.get("focus", ""),
                     e.get("why", ""), e.get("fit", ""), src]
            lines.append("| " + " | ".join(str(c).replace("|", "/") for c in cells) + " |")
        lines.append("")
    return lines


def build_report(
    signals: list[Signal],
    *,
    new_keys: set[str],
    commentary: Optional[str] = None,
    report_date: Optional[date] = None,
    domain_label: str = "diagnostics / IVD / microfluidics",
    ventures: Optional[list[Venture]] = None,
    title: str = "Medtech Venture Scout",
    ip_findings: Optional[tuple[list, list]] = None,
    extra_sections: Optional[list[str]] = None,
    data_sources: str = "UKRI Gateway to Research + CORDIS (EU Horizon Europe)",
    funnel_note: Optional[str] = None,
) -> str:
    report_date = report_date or date.today()
    commentary_by_idx = _parse_claude_commentary(commentary, len(signals))

    lines: list[str] = []
    lines.append(f"# {title} — {report_date.isoformat()}")
    lines.append("")
    lines.append(f"**Domain:** {domain_label}  ")
    lines.append(f"**Signals this run:** {len(signals)}  ")
    new_count = sum(1 for s in signals if s.dedup_key() in new_keys)
    lines.append(f"**New since last run:** {new_count}  ")
    lines.append("")
    lines.append(funnel_note or (
        "> Scouting funnel: grants (earliest) → patents → incorporations → funding rounds (latest). "
        "Signals are ranked by topic proximity, company vs. university, and commercial vs. academic "
        "grant track — see \"score reasons\" per item."
    ))
    lines.append("")

    if new_count:
        lines.append("## 🆕 New since last run")
        lines.append("")
        lines.extend(_table_header())
        rank = 1
        for s in signals:
            if s.dedup_key() in new_keys:
                lines.append(_signal_table_row(rank, s, is_new=False))
                rank += 1
        lines.append("")

    if ventures:
        lines.extend(_venture_section(ventures))

    if sub.enabled():
        lines.extend(_subsector_section(signals, ventures or [], new_keys))

    if ip_findings:
        lines.extend(_ip_section(*ip_findings))

    if extra_sections:
        lines.extend(extra_sections)

    lines.append("## Full ranked list")
    lines.append("")
    lines.extend(_table_header())
    for i, s in enumerate(signals, start=1):
        lines.append(_signal_table_row(i, s, is_new=s.dedup_key() in new_keys))
    lines.append("")

    lines.append("## Detail")
    lines.append("")
    for i, s in enumerate(signals, start=1):
        marker = " 🆕" if s.dedup_key() in new_keys else ""
        lines.append(f"### [{i}] {s.title}{marker}")
        lines.append("")
        orgs = ", ".join(s.organisations) or "unknown"
        people = ", ".join(s.people) or "unnamed"
        date_str = s.signal_date.isoformat() if s.signal_date else "unknown"
        lines.append(f"- **Type:** {s.signal_type.value}")
        if sub.enabled():
            tags = [sub.label(t) for t in s.raw.get("subsector_tags", [])]
            lines.append(f"- **Sub-sector:** {sub.label(sub.signal_subsector(s))}"
                         + (f" (also: {', '.join(tags[1:3])})" if len(tags) > 1 else ""))
        lines.append(f"- **Organisation(s):** {orgs}")
        lines.append(f"- **People:** {people}")
        lines.append(f"- **Date:** {date_str}")
        if s.raw.get("regions"):
            lines.append(f"- **Region:** {', '.join(s.raw['regions'])}")
        if s.raw.get("company_evidence") and s.raw.get("company_orgs"):
            lines.append(f"- **Company evidence:** {s.raw['company_evidence']}")
        for info in list((s.raw.get("company_info") or {}).values())[:3]:
            lines.append(f"- **Company register:** {format_company_info(info)}")
        lines.append(f"- **Score:** {s.score} ({'; '.join(s.score_reasons)})")
        if s.url:
            lines.append(f"- **Link:** {s.url}")
        lines.append("")
        analyst_note = commentary_by_idx.get(i) or _fallback_commentary(s)
        lines.append(analyst_note)
        lines.append("")

    lines.append("---")
    lines.append(
        f"_Generated {datetime.now().isoformat(timespec='seconds')}. "
        f"Data: {data_sources}. "
        "Cross-source clustering (Phase 4) now live; patents and incorporations land in later phases._"
    )
    return "\n".join(lines)


def ai_native_section(signals: list[Signal], new_keys: set[str], limit: int = 30) -> list[str]:
    """Papers, GitHub orgs and Hugging Face orgs ranked on their own. Their scores are not
    comparable with grants (no commercial-track bonus), so in one list they never surface."""
    picks = [s for s in sorted(signals, key=lambda x: -x.score)
             if s.source in ("openalex", "github", "huggingface")][:limit]
    if not picks:
        return []
    lines = [
        "## 🧪 AI-native signals — papers, GitHub and Hugging Face",
        "",
        "> Ranked separately from grants. Papers: OpenAlex works with a UK/EU/India company "
        "affiliation (big tech and subsidiaries dropped). GitHub: young orgs publishing deep-tech AI "
        "code. Hugging Face: published models/datasets from a company found elsewhere.",
        "",
        "| # | Source | Title | Company | Region | Company evidence | Date | Score |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, s in enumerate(picks, 1):
        mark = "🆕 " if s.dedup_key() in new_keys else ""
        orgs = ", ".join(s.raw.get("company_orgs") or s.organisations[:1]) or "—"
        title = s.title.replace("|", "/")[:80]
        if s.url:
            title = f"[{title}]({s.url})"
        cells = [str(i), s.source, f"{mark}{title}", orgs.replace("|", "/")[:50],
                 ", ".join(s.raw.get("regions") or []) or "—",
                 (s.raw.get("company_evidence") or "—").replace("|", "/")[:60],
                 s.signal_date.isoformat() if s.signal_date else "—", str(s.score)]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    return lines
