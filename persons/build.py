"""Turn GrantRecords into Person records (keyed on GtR person UUID)."""

from __future__ import annotations

import logging
import re
from collections import Counter
from datetime import date
from typing import Any, Callable, Optional

from core.domain import _ACADEMIC_MARKER_RE, is_company_org
from persons.models import GrantRecord, Person, PersonGrant
from persons.regions import in_regions
from sources import gtr

logger = logging.getLogger(__name__)


def _org_needs_fetch(entry: Any) -> bool:
    # Mirrors sources.gtr.resolve_names: missing, legacy plain-string, or
    # cached before reg_number was stored -> fetch again.
    return entry is None or isinstance(entry, str) or "reg_number" not in entry


def resolve_lead_orgs(
    grants: list[GrantRecord],
    cache: dict[str, dict[str, Any]],
    fetch_org: Callable[[str], Optional[dict[str, Any]]] = gtr._fetch_org_details,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Resolve lead organisations only (a Co-I's own organisation is not
    identifiable from project links). Returns (entries by id, newly fetched)."""
    org_cache = cache.setdefault("organisations", {})
    ids = {g.lead_org_id for g in grants if g.lead_org_id}
    to_fetch = [i for i in ids if _org_needs_fetch(org_cache.get(i))]
    logger.info("Lead organisations: %d total, %d to fetch", len(ids), len(to_fetch))
    new: dict[str, Any] = {}
    for oid in to_fetch:
        details = fetch_org(oid)
        if details:
            org_cache[oid] = details
            new[oid] = details
    resolved: dict[str, dict[str, Any]] = {}
    for oid in ids:
        entry = org_cache.get(oid)
        if isinstance(entry, str):          # legacy entry that could not be refreshed
            entry = {"name": entry, "has_regnum": False, "reg_number": ""}
        if entry:
            resolved[oid] = entry
    return resolved, new


def lead_is_company(funder: str, entry: Optional[dict[str, Any]]) -> bool:
    """Same three signals the scout uses: a Companies House regNumber, a legal
    suffix, or an Innovate UK lead with no academic marker in its name."""
    if not entry:
        return False
    name = entry.get("name", "")
    if entry.get("has_regnum") or is_company_org(name):
        return True
    return funder == "Innovate UK" and bool(name) and not _ACADEMIC_MARKER_RE.search(name)


def build_people(
    grants: list[GrantRecord],
    orgs: dict[str, dict[str, Any]],
    regions: Optional[list[str]] = None,
) -> dict[str, Person]:
    """`regions` = selected region names; empty/None flags against all known regions."""
    people: dict[str, Person] = {}
    for g in grants:
        entry = orgs.get(g.lead_org_id)
        lead_name = entry.get("name", "") if entry else ""
        is_co = lead_is_company(g.funder, entry)
        for pid, role in g.people:
            p = people.setdefault(pid, Person(person_id=pid))
            p.grants.append(PersonGrant(grant=g, role=role, lead_org_name=lead_name, lead_is_company=is_co))

    for p in people.values():
        p.grants = collapse_transfers(p.grants)
        _derive(p, regions)
    logger.info("Built %d people from %d grants", len(people), len(grants))
    return people


def _title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()[:120]


def collapse_transfers(grants: list[PersonGrant]) -> list[PersonGrant]:
    """GtR records a grant that moves institution as a new project with the same title
    (refs .../1 and .../2). Keep one per title and role: the newest, noting where it came from.
    Otherwise a transfer is counted as 'sustained activity'."""
    groups: dict[tuple[str, str], list[PersonGrant]] = {}
    for pg in grants:
        groups.setdefault((_title_key(pg.grant.title), pg.role), []).append(pg)
    out = []
    for (_, _), pgs in groups.items():
        pgs.sort(key=lambda x: x.grant.start or date.min, reverse=True)
        keep = pgs[0]
        keep.transferred_from = [x.lead_org_name for x in pgs[1:] if x.lead_org_name and x.lead_org_name != keep.lead_org_name]
        out.append(keep)
    return out


def _derive(p: Person, regions: Optional[list[str]]) -> None:
    pi = p.pi_grants
    if pi:
        # Most-used (then most recent) institution leads.
        pi_sorted = sorted(pi, key=lambda pg: pg.grant.start or date.min, reverse=True)
        counts = Counter(pg.lead_org_name for pg in pi_sorted if pg.lead_org_name)
        p.institutions = [name for name, _ in counts.most_common()]
        p.institution_source = "pi-grant"
    p.company_linked = any(pg.lead_is_company for pg in pi)
    p.in_region = any(in_regions(pg.lead_org_name, regions) for pg in pi if not pg.lead_is_company)


# ---------------------------------------------------------------- employer (Co-I institutions)

def fetch_employer_id(person_id: str) -> Optional[str]:
    """Organisation UUID from the person's EMPLOYED link (confirmed present by the
    2026-12-04 probe). Returns "" when the person has no such link, None on failure.
    Only the link is read; names, email and ORCID in the payload are not kept."""
    try:
        data = gtr._get_with_retries(f"{gtr.BASE_URL}/persons/{person_id}")
    except gtr.GtRClientError as exc:
        logger.warning("Could not fetch person %s: %s", person_id, exc)
        return None
    for link in gtr._iter_links(data):
        if (link.get("rel") or "").upper() == "EMPLOYED" and link.get("href"):
            return gtr._uuid_from_href(link["href"])
    return ""


def apply_employers(
    people: dict[str, Person],
    cache: dict[str, dict[str, Any]],
    regions: Optional[list[str]],
    fetch_employer: Callable[[str], Optional[str]] = fetch_employer_id,
    fetch_org: Callable[[str], Optional[dict[str, Any]]] = gtr._fetch_org_details,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Give Co-I-only people (no PI grant, so no institution) their current employer.
    An employer that is a company marks the person company-linked (they are company staff).
    Returns (new employer links, new orgs) for caching."""
    emp_cache = cache.setdefault("employers", {})
    org_cache = cache.setdefault("organisations", {})
    new_emp: dict[str, str] = {}
    new_orgs: dict[str, Any] = {}
    targets = [p for p in people.values() if not p.institutions]
    for p in targets:
        if p.person_id not in emp_cache:
            oid = fetch_employer(p.person_id)
            if oid is None:
                continue
            emp_cache[p.person_id] = oid
            new_emp[p.person_id] = oid
        oid = emp_cache.get(p.person_id) or ""
        if not oid:
            continue
        if _org_needs_fetch(org_cache.get(oid)):
            details = fetch_org(oid)
            if details:
                org_cache[oid] = details
                new_orgs[oid] = details
        entry = org_cache.get(oid)
        if isinstance(entry, str):
            entry = {"name": entry, "has_regnum": False}
        if not entry or not entry.get("name"):
            continue
        name = entry["name"]
        p.institutions = [name]
        p.institution_source = "employer"
        if entry.get("has_regnum") or is_company_org(name):
            p.company_linked = True
        else:
            p.in_region = in_regions(name, regions)
    logger.info("Employers: %d Co-I-only people, %d newly looked up", len(targets), len(new_emp))
    return new_emp, new_orgs


# ---------------------------------------------------------------- duplicate people

def merge_duplicates(people: list[Person], regions: Optional[list[str]] = None) -> list[Person]:
    """Merge records with the same normalised name AND a shared institution (never on name
    alone). The record with the most grants keeps its ID; the others are listed in merged_ids."""
    from persons.patents import _norm, institution_key

    def inst_keys(p: Person) -> set[str]:
        return {institution_key(i) or _norm(i) for i in p.institutions if i}

    by_name: dict[str, list[Person]] = {}
    for p in people:
        if p.name:
            by_name.setdefault(_norm(p.name), []).append(p)
    out: list[Person] = [p for p in people if not p.name]
    for group in by_name.values():
        remaining = sorted(group, key=lambda p: len(p.grants), reverse=True)
        while remaining:
            base = remaining.pop(0)
            keys = inst_keys(base)
            same = [q for q in remaining if keys and keys & inst_keys(q)]
            for q in same:
                remaining.remove(q)
                base.grants.extend(q.grants)
                base.merged_ids.append(q.person_id)
                base.merged_ids.extend(q.merged_ids)
                for i in q.institutions:
                    if i not in base.institutions:
                        base.institutions.append(i)
                keys |= inst_keys(q)
            if same:
                base.grants = collapse_transfers(base.grants)
                src = base.institution_source
                insts = list(base.institutions)
                _derive(base, regions)
                if not base.pi_grants:              # keep employer-derived institutions
                    base.institutions, base.institution_source = insts, src
                base.in_region = base.in_region or any(in_regions(i, regions) for i in base.institutions)
            out.append(base)
    n = sum(len(p.merged_ids) for p in out)
    if n:
        logger.info("Merged %d duplicate person record(s)", n)
    return out


def resolve_names(
    persons: list[Person],
    cache: dict[str, dict[str, Any]],
    fetch_name: Callable[[str, str], Optional[str]] = gtr._fetch_entity_name,
) -> dict[str, str]:
    """Fill Person.name from the cache, fetching only what is missing.
    Returns newly fetched names (to be saved to this tool's own cache)."""
    person_cache = cache.setdefault("persons", {})
    new: dict[str, str] = {}
    for p in persons:
        if p.person_id not in person_cache:
            name = fetch_name("persons", p.person_id)
            if name:
                person_cache[p.person_id] = name
                new[p.person_id] = name
        p.name = person_cache.get(p.person_id, "")
    logger.info("Names: %d resolved, %d newly fetched", sum(1 for p in persons if p.name), len(new))
    return new
