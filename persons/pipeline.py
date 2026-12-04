"""Orchestration: grants -> people -> filter -> score -> names. Network access
is injected (fetch_org / fetch_name) so the whole flow runs offline in tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Optional

from persons.build import apply_employers, build_people, merge_duplicates, resolve_lead_orgs, resolve_names
from persons.models import GrantRecord, Person
from persons.patents import link_people
from persons.regions import in_regions, parse_regions
from persons.score import score_people
from sources import gtr

COMPANY_LINKED_SHOWN = 15


@dataclass
class Result:
    ranked: list[Person]
    company_linked: list[Person]
    total_people: int
    new_orgs: dict[str, Any]
    new_names: dict[str, str]
    new_employers: dict[str, str] = field(default_factory=dict)
    dormant: list[Person] = field(default_factory=list)


def run(
    grants: list[GrantRecord],
    cache: dict[str, dict[str, Any]],
    *,
    region: str = "all",
    limit: int = 60,
    today: Optional[date] = None,
    fetch_org: Callable[[str], Optional[dict[str, Any]]] = gtr._fetch_org_details,
    fetch_name: Callable[[str, str], Optional[str]] = gtr._fetch_entity_name,
    families: Optional[dict[str, Any]] = None,
    fetch_employer: Optional[Callable[[str], Optional[str]]] = None,
) -> Result:
    orgs, new_orgs = resolve_lead_orgs(grants, cache, fetch_org=fetch_org)
    regions = parse_regions(region)
    people = build_people(grants, orgs, regions)
    total = len(people)

    # Co-I-only people get their current employer as institution (GtR EMPLOYED link).
    emp_kwargs = {"fetch_org": fetch_org}
    if fetch_employer is not None:
        emp_kwargs["fetch_employer"] = fetch_employer
    new_emp, emp_orgs = apply_employers(people, cache, regions, **emp_kwargs)
    new_orgs = {**new_orgs, **emp_orgs}

    pool = list(people.values())
    if regions:
        # Company-linked people stay in if their company/lead org is in the region, so the
        # 'already in a company' list is still shown; everyone else needs an in-region institution.
        pool = [p for p in pool if p.in_region or (
            p.company_linked and any(in_regions(pg.lead_org_name, regions) for pg in p.grants))]

    # Names are needed for duplicate merging and inventor matching (cached after the first run).
    new_names: dict[str, str] = dict(resolve_names(pool, cache, fetch_name=fetch_name))
    pool = merge_duplicates(pool, regions)

    if families:
        linked = link_people(families, pool)
        for p in pool:
            p.patent_families = linked.get(p.person_id, [])

    scored = score_people(pool, today=today)
    active = [p for p in scored if not p.dormant]
    dormant = [p for p in scored if p.dormant and not p.company_linked]
    ranked = [p for p in active if not p.company_linked][:limit]
    company_linked = [p for p in scored if p.company_linked][:COMPANY_LINKED_SHOWN]

    new_names.update(resolve_names(ranked + company_linked, cache, fetch_name=fetch_name))
    return Result(ranked, company_linked, total, new_orgs, new_names, new_emp, dormant)
