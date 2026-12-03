"""OpenAlex: recent AI papers and preprints (arXiv included) with a company
affiliation in the UK, EU or India.

Why OpenAlex and not the arXiv API: the arXiv API returned no affiliation data
at all in the live probe (probe_out/ai/arxiv_query.txt), while OpenAlex indexes
arXiv (source S4306400194) and attaches typed institutions to each author.

Shapes confirmed against live payloads (probe_out/ai/oa_*.json, Dec 2026):
  * work: id, display_name, publication_date, doi, abstract_inverted_index,
    authorships[].institutions[] {display_name, country_code, type, ror}
  * institution display names carry a country in brackets, e.g.
    'Google DeepMind (United Kingdom)'
  * the type/country filters match across authorships independently, so a
    US company + UK university paper matches; we re-check per institution.
  * pricing: anonymous calls share a $0.10/day budget per IP (~1,000 list
    calls). GitHub Actions IPs are shared, so set OPENALEX_API_KEY (free key,
    own $1/day budget) to avoid an empty run.

Small startups often have no ROR record, so they appear only in
raw_affiliation_strings. When an authorship has no matched institution we try
to read a company name (legal suffix + target-country name) from that string,
at lower confidence.
"""
from __future__ import annotations

import logging
import os
import re
import time
from datetime import date, datetime, timedelta
from typing import Any, Optional

import requests

from core.domain import is_large_corporate, matches_domain
from core.models import Signal, SignalType
from sources.geo import TARGET_COUNTRIES, country_from_location, region_of, tag

logger = logging.getLogger(__name__)

BASE_URL = "https://api.openalex.org/works"
INSTITUTIONS_URL = "https://api.openalex.org/institutions"
# OpenAlex types applied-research GmbHs and big firms without a parent record as
# "company" too (first full run: Know Center, BASF, Syngenta, L'Oreal, Criteo...).
# An organisation with this many indexed works is established, not a startup.
ESTABLISHED_WORKS_COUNT = 200
LOOKBACK_DAYS = 90
PER_PAGE = 200
MAX_PAGES = 30                # 6,000 works max per run; each page costs one list call
REQUEST_TIMEOUT = 60
# Machine learning, Artificial intelligence, Deep learning, Artificial neural network.
# C119857082 confirmed in the live probe; OpenAlex ORs values separated by '|'.
AI_CONCEPTS = ["C119857082", "C154945302", "C108583219", "C50644808"]
SELECT = "id,doi,display_name,publication_date,authorships,abstract_inverted_index,primary_location"
UA = {"User-Agent": "medtech-scout (github.com/ameya2693/medtech-scout)"}

RAW_COMPANY_CONFIDENCE = 0.6
_BRACKET_RE = re.compile(r"\s*\([^()]*\)\s*$")
_SUFFIX_RE = re.compile(
    r"\b(Ltd|Limited|GmbH|Pvt\.? Ltd|Private Limited|Inc|SAS|S\.A\.S\.|B\.V\.|BV|AB|Oy|"
    r"S\.r\.l\.|Srl|AG|SA|S\.A\.|SL|S\.L\.|ApS|AS|A/S|LLP|Sp\. z o\.o\.)\b\.?",
)


class OpenAlexError(RuntimeError):
    pass


def _get(params: dict[str, Any], url: str = BASE_URL) -> dict[str, Any]:
    key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if key:
        params["api_key"] = key
    mailto = os.environ.get("OPENALEX_MAILTO", "").strip()
    if mailto:
        params["mailto"] = mailto
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=REQUEST_TIMEOUT)
        except requests.RequestException as exc:
            if attempt == 3:
                raise OpenAlexError(str(exc)) from exc
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
            logger.warning("OpenAlex HTTP %s, retrying", r.status_code)
            time.sleep(5 * (attempt + 1))
            continue
        raise OpenAlexError(f"HTTP {r.status_code}: {r.text[:300]}")
    raise OpenAlexError("retries exhausted")


def abstract_from_index(index: Optional[dict[str, list[int]]]) -> str:
    if not index:
        return ""
    positions: dict[int, str] = {}
    for word, idxs in index.items():
        for i in idxs:
            positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))


def clean_institution_name(display_name: str) -> str:
    """'Google DeepMind (United Kingdom)' -> 'Google DeepMind'."""
    return _BRACKET_RE.sub("", display_name or "").strip()


def company_from_raw_affiliation(raw: str) -> Optional[tuple[str, str]]:
    """'Acme Bio Ltd., Cambridge, UK' -> ('Acme Bio Ltd', 'GB'). Conservative:
    needs a legal suffix in one comma segment and a target country in the string."""
    if not raw:
        return None
    cc = country_from_location(raw)
    if not cc or cc not in TARGET_COUNTRIES:
        return None
    for seg in (p.strip() for p in raw.split(",")):
        if _SUFFIX_RE.search(seg) and 2 < len(seg) < 80:
            # drop leading department text like "R&D, Acme Ltd" -> segment already split
            return seg.rstrip("."), cc
    return None


def work_to_signal(work: dict[str, Any]) -> Optional[Signal]:
    title = (work.get("display_name") or "").strip()
    abstract = abstract_from_index(work.get("abstract_inverted_index"))
    ok, matched = matches_domain(f"{title} {abstract}")
    if not ok:
        return None

    companies: dict[str, tuple[str, float]] = {}   # tagged name -> (region, confidence)
    company_ids: dict[str, str] = {}                # tagged name -> OpenAlex institution id
    others: list[str] = []
    people: list[str] = []
    for a in work.get("authorships") or []:
        insts = a.get("institutions") or []
        author_hit = False
        for inst in insts:
            name = clean_institution_name(inst.get("display_name", ""))
            cc = (inst.get("country_code") or "").upper()
            if not name:
                continue
            tagged = tag(name, cc)
            # lineage > 1 means the institution sits under a parent organisation
            # (e.g. 'Fujitsu (United Kingdom)' under Fujitsu): a subsidiary, not a startup.
            subsidiary = len(inst.get("lineage") or []) > 1
            if (inst.get("type") == "company" and cc in TARGET_COUNTRIES
                    and not subsidiary and not is_large_corporate(name)):
                companies[tagged] = (region_of(cc), 1.0)
                if inst.get("id"):
                    company_ids[tagged] = inst["id"].rsplit("/", 1)[-1]
                author_hit = True
            elif tagged not in others:
                others.append(tagged)
        if not insts:
            for raw in a.get("raw_affiliation_strings") or []:
                hit = company_from_raw_affiliation(raw)
                if hit and not is_large_corporate(hit[0]):
                    tagged = tag(*hit)
                    companies.setdefault(tagged, (region_of(hit[1]), RAW_COMPANY_CONFIDENCE))
                    author_hit = True
        if author_hit:
            name = ((a.get("author") or {}).get("display_name") or a.get("raw_author_name") or "").strip()
            if name and name not in people:
                people.append(name)

    if not companies:
        return None   # the point is company-affiliated work; big-tech-only papers are dropped

    pub = None
    try:
        pub = datetime.strptime(work.get("publication_date", ""), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        pass
    loc = work.get("primary_location") or {}
    venue = ((loc.get("source") or {}).get("display_name")) or ""
    url = work.get("doi") or loc.get("landing_page_url") or work.get("id", "")
    company_names = list(companies)
    conf = max(c for _, c in companies.values())
    sig = Signal(
        source="openalex",
        signal_type=SignalType.PUBLICATION,
        title=title,
        summary=abstract[:600],
        organisations=company_names + [o for o in others if o not in companies],
        people=people[:8],
        signal_date=pub,
        url=url,
        external_id=(work.get("id") or "").rsplit("/", 1)[-1],
        raw={
            "matched_terms": matched,
            "company_orgs": company_names,
            "company_confidence": conf,
            "company_evidence": "OpenAlex institution type: company" if conf == 1.0
                                else "company name in raw paper affiliation",
            "regions": sorted({r for r, _ in companies.values()}),
            "company_regions": {k: r for k, (r, _) in companies.items()},
            "company_ids": company_ids,
            "venue": venue,
        },
    )
    sig.score_reasons.append(f"domain match: {', '.join(matched[:4])}")
    sig.score_reasons.append(f"company-affiliated paper ({', '.join(sig.raw['regions'])})")
    if venue:
        sig.score_reasons.append(f"venue: {venue}")
    return sig


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def drop_established(signals: list[Signal], works_counts: dict[str, int]) -> list[Signal]:
    """Remove companies with a large publication record from each signal; drop
    signals left with no company."""
    out = []
    for s in signals:
        ids = s.raw.get("company_ids") or {}
        keep = [c for c in s.raw["company_orgs"]
                if works_counts.get(ids.get(c, ""), 0) < ESTABLISHED_WORKS_COUNT]
        dropped = [c for c in s.raw["company_orgs"] if c not in keep]
        if not keep:
            continue
        if dropped:
            s.raw["established_dropped"] = dropped
            s.organisations = keep + [o for o in s.organisations if o not in s.raw["company_orgs"]]
            s.raw["company_orgs"] = keep
            regions = s.raw.get("company_regions") or {}
            s.raw["regions"] = sorted({regions[c] for c in keep if c in regions}) or s.raw.get("regions")
        out.append(s)
    return out


def fetch_works_counts(ids: list[str]) -> dict[str, int]:
    """works_count per OpenAlex institution id, 50 ids per call."""
    counts: dict[str, int] = {}
    for i in range(0, len(ids), 50):
        chunk = ids[i:i + 50]
        data = None
        for key in ("openalex", "ids.openalex"):
            try:
                data = _get({"filter": f"{key}:" + "|".join(chunk), "per-page": 50,
                             "select": "id,display_name,works_count"}, url=INSTITUTIONS_URL)
                break
            except OpenAlexError as exc:
                logger.warning("OpenAlex institutions lookup (%s) failed: %s", key, str(exc)[:200])
        for inst in (data or {}).get("results") or []:
            counts[(inst.get("id") or "").rsplit("/", 1)[-1]] = int(inst.get("works_count") or 0)
    return counts


def _filter(since: date, countries: list[str]) -> str:
    return ",".join([
        "authorships.institutions.type:company",
        "authorships.institutions.country_code:" + "|".join(countries),
        f"from_publication_date:{since.isoformat()}",
        "concepts.id:" + "|".join(AI_CONCEPTS),
    ])


def fetch_signals(*, today: Optional[date] = None) -> list[Signal]:
    today = today or date.today()
    since = today - timedelta(days=LOOKBACK_DAYS)
    countries = sorted(TARGET_COUNTRIES)
    # Cursor paging past page 1 needs an API key (HTTP 401 seen live, Dec 2026). Without a
    # key, try plain page numbers instead and stop at the first refusal.
    has_key = bool(os.environ.get("OPENALEX_API_KEY", "").strip())
    cursor = "*"
    seen: dict[str, Signal] = {}
    pages = works = 0
    while cursor and pages < MAX_PAGES:
        params = {"filter": _filter(since, countries), "per-page": PER_PAGE, "select": SELECT}
        if has_key:
            params["cursor"] = cursor
        else:
            params["page"] = pages + 1
        try:
            data = _get(params)
        except OpenAlexError as exc:
            msg = str(exc)
            if "401" in msg and not has_key:
                logger.error("OpenAlex refused page %d without an API key; add the OPENALEX_API_KEY "
                             "secret (free at https://openalex.org/settings/api) to read all pages", pages + 1)
            else:
                logger.error("OpenAlex page %d failed: %s", pages + 1, msg[:300])
            break
        pages += 1
        results = data.get("results") or []
        if pages == 1:
            meta = data.get("meta") or {}
            logger.info("OpenAlex: %s candidate works since %s", meta.get("count"), since)
            if meta.get("notice"):
                logger.info("OpenAlex notice: %s", str(meta["notice"])[:160])
        for w in results:
            works += 1
            sig = work_to_signal(w)
            if sig:
                seen[sig.dedup_key()] = sig
        if has_key:
            cursor = (data.get("meta") or {}).get("next_cursor")
        if not results or len(results) < PER_PAGE:
            break
    signals = list(seen.values())
    # Preprint versions (v1/v2/v3) share a title: keep the most recent one.
    by_title: dict[str, Signal] = {}
    for s in signals:
        k = _norm_title(s.title)
        if k not in by_title or (s.signal_date or date.min) > (by_title[k].signal_date or date.min):
            by_title[k] = s
    signals = list(by_title.values())
    ids = sorted({i for s in signals for i in (s.raw.get("company_ids") or {}).values()})
    counts = fetch_works_counts(ids) if ids else {}
    before = len(signals)
    signals = drop_established(signals, counts)
    n_est = sum(1 for v in counts.values() if v >= ESTABLISHED_WORKS_COUNT)
    logger.info("OpenAlex: %d works read over %d pages, %d company-affiliated domain signals "
                "(%d after dropping %d established organisations with >= %d works; %d of %d ids sized)",
                works, pages, before, len(signals), n_est, ESTABLISHED_WORKS_COUNT, len(counts), len(ids))
    return signals
