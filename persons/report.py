"""Markdown report for the persons tool."""

from __future__ import annotations

from datetime import date
from typing import Optional

from core.domain import DOMAIN_LABEL
from persons.models import Person

MAX_HISTORY_LINES = 8


def _md(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def _inst(p: Person) -> str:
    base = _md("; ".join(p.institutions[:2]))
    if not base:
        return "unknown (Co-I only)"
    return base + (" (employer)" if p.institution_source == "employer" else "")


def _roles(p: Person) -> str:
    pi = len(p.pi_grants)
    coi = len(p.grants) - pi
    return ", ".join(x for x in (f"{pi}x PI" if pi else "", f"{coi}x Co-I" if coi else "") if x)


def _best_track(p: Person) -> str:
    tracks = {pg.grant.track for pg in p.grants}
    for t in ("commercial", "neutral", "academic"):
        if t in tracks:
            return t
    return "—"


def _history(p: Person) -> list[str]:
    ordered = sorted(p.grants, key=lambda pg: pg.grant.start or date.min, reverse=True)
    lines = []
    for pg in ordered[:MAX_HISTORY_LINES]:
        g = pg.grant
        when = g.start.strftime("%Y-%m") if g.start else "undated"
        title = _md(g.title)[:90]
        link = f"[{title}]({g.url})" if g.url else title
        lead = f" (lead: {_md(pg.lead_org_name)}{', company' if pg.lead_is_company else ''})" if pg.lead_org_name else ""
        if pg.transferred_from:
            lead += f" (moved from {_md(', '.join(pg.transferred_from))})"
        lines.append(f"- {when} · {g.funder or '—'} · {g.category or 'no category'} · {pg.role} · {link}{lead}")
    if len(ordered) > MAX_HISTORY_LINES:
        lines.append(f"- … and {len(ordered) - MAX_HISTORY_LINES} older")
    return lines


def build_report(
    ranked: list[Person],
    company_linked: list[Person],
    *,
    dormant: Optional[list[Person]] = None,
    new_ids: set[str],
    total_people: int,
    region: str,
    today: Optional[date] = None,
) -> str:
    today = today or date.today()
    out: list[str] = []
    out.append(f"# Seed Scout — people ({today.isoformat()})\n")
    out.append(
        f"Domain: **{DOMAIN_LABEL}** · Source: UKRI Gateway to Research (step 1 of 5) · "
        f"Region filter: **{region}**\n"
    )
    out.append(
        f"{total_people} people (PI / Co-I) found on domain-matching grants; "
        f"{len(ranked)} shown, {len(company_linked)} flagged as likely already in a company.\n"
    )
    out.append("## How to read this\n")
    out.append(
        "- Unit is a **person**, keyed on their GtR person ID (no name matching yet).\n"
        "- Higher = academic PI, recent translational funding, on-topic, no company evidence *in GtR*.\n"
        "- **Company check is not done yet**: a person shown here may still have a company. "
        "The Companies House officer/PSC check is step 4.\n"
        "- **Patents** (when EPO credentials are set): families where the person is a matched inventor "
        "(same institution + surname/initial). See the separate patents report for all families.\n"
        "- Institution = the lead organisation of their PI grants, or for Co-Is their current GtR employer.\n"
        "- The same person under several GtR IDs is merged only when name AND institution match; "
        "a grant moved between institutions counts once.\n"
        "- Region filter is by institution name, so approximate."
        + (" People who appear only as Co-I are excluded under a region filter because their institution is unknown." if region != "all" else "")
        + "\n"
        "- Names and roles are public GtR data; only name, role, institution and grants are kept. "
        "Outreach is a separate, human step.\n"
    )

    new = [p for p in ranked if p.person_id in new_ids]
    out.append(f"## New since last run ({len(new)})\n")
    if new:
        for p in new[:15]:
            out.append(f"- {p.name or p.person_id} — {_inst(p)} — score {p.score:.2f}")
        if len(new) > 15:
            out.append(f"- … and {len(new) - 15} more (see ranked table)")
    else:
        out.append("None.")
    out.append("")

    out.append("## Ranked people\n")
    out.append("| # | Person | Institution | Roles | Latest | Best track | Patents | Score |")
    out.append("|---|--------|-------------|-------|--------|------------|---------|-------|")
    for i, p in enumerate(ranked, 1):
        mark = "🆕 " if p.person_id in new_ids else ""
        latest = p.last_start.isoformat() if p.last_start else "—"
        out.append(
            f"| {i} | {mark}{_md(p.name or p.person_id)} | {_inst(p)} | {_roles(p)} | "
            f"{latest} | {_best_track(p)} | {len(p.patent_families) or '—'} | {p.score:.2f} |"
        )
    out.append("")

    out.append("## Detail\n")
    for i, p in enumerate(ranked, 1):
        out.append(f"### {i}. {p.name or p.person_id} — {_inst(p)}\n")
        merged = f" · merged GtR records: {len(p.merged_ids) + 1}" if p.merged_ids else ""
        out.append(f"Score **{p.score:.2f}** · {_roles(p)} · company check: not yet done (step 4){merged}\n")
        out.append("**Why flagged**")
        out.extend(f"- {r}" for r in p.score_reasons)
        out.append("\n**Funding history**")
        out.extend(_history(p))
        if p.patent_families:
            out.append("\n**Patent families (as inventor)**")
            for f in sorted(p.patent_families, key=lambda f: f.earliest_priority or date.min, reverse=True):
                pr = f.earliest_priority.isoformat() if f.earliest_priority else "undated"
                co = f" · co-applicant: {_md(', '.join(f.company_coapplicants))}" if f.company_coapplicants else ""
                num = f.numbers[0] if f.numbers else f.family_id
                out.append(f"- priority {pr} · [{num}]({f.url}) · {_md(f.title)[:90]} · {', '.join(f.jurisdictions)}{co}")
        out.append("")

    if dormant:
        out.append(f"## Dormant ({len(dormant)}): on-topic, but no grant in 6 years and no recent patent\n")
        out.append(", ".join(f"{_md(p.name or p.person_id)} ({_inst(p)})" for p in dormant[:80])
                   + (f", and {len(dormant) - 80} more" if len(dormant) > 80 else ""))
        out.append("")

    if company_linked:
        out.append("## Likely already in a company (belongs to the main scout)\n")
        out.append("PI on a grant whose lead organisation is a company. Listed for completeness, not ranked.\n")
        for p in company_linked:
            out.append(f"- {p.name or p.person_id} — {_inst(p)} — {_roles(p)} (score {p.score:.2f})")
        out.append("")

    return "\n".join(out)
