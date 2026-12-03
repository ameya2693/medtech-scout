"""Companies House enrichment (Phase 3, enrichment half).

Looks up UK companies the scout already knows about and attaches
register facts to each signal: incorporation date and age, status, SIC codes,
who controls the company (PSC), and current directors.

GtR's `regNumber` turned out to be empty for every organisation we cache, so
companies are found by NAME on the register (/search/companies). UK company
names are unique among live companies, so an exact match on the canonical
name (legal suffix and punctuation stripped) is reliable; anything else is
left unmatched rather than guessed. If a signal ever does carry registration
numbers in `raw["org_regnums"]`, those are used directly.

Display-only for now: it does NOT change scores. Once we have seen a few
reports of real data we can decide how age / university-PSC should weigh in.

Free API: https://developer.company-information.service.gov.uk/
  * Needs an API key -> env var COMPANIES_HOUSE_API_KEY (optional; without it
    this module does nothing and the pipeline runs as before).
  * Auth: HTTP Basic, key as the username and an empty password.
  * Limit: 600 requests / 5 minutes (HTTP 429 beyond that). We throttle to
    well under it, cache every company for CACHE_TTL_DAYS, and stop cleanly
    at MAX_CALLS_PER_RUN.

Personal data: officers/PSC names are on the public register, but we keep
only name, role and appointment date -- no dates of birth or addresses.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import requests

from urllib.parse import quote

from core.cluster import company_key
from core.domain import _ACADEMIC_MARKER_RE, explicit_company_orgs, is_company_org
from core.models import Signal

logger = logging.getLogger(__name__)

BASE_URL = "https://api.company-information.service.gov.uk"
CACHE_PATH = Path(__file__).resolve().parent.parent / "state" / "companies_house_cache.json"
CACHE_TTL_DAYS = 30
MIN_SECONDS_BETWEEN_CALLS = 0.6      # ~500 calls / 5 min, under the 600 limit
MAX_CALLS_PER_RUN = 450
REQUEST_TIMEOUT = 20
MAX_OFFICERS_KEPT = 6
MAX_PSC_KEPT = 6


class CompaniesHouseError(RuntimeError):
    pass


def api_key() -> str:
    return (os.environ.get("COMPANIES_HOUSE_API_KEY") or "").strip()


def normalise_number(number: str) -> str:
    """Companies House numbers are 8 characters: digits zero-padded
    ('1234567' -> '01234567'), or a 2-letter prefix + digits ('SC123456')."""
    n = re.sub(r"\s+", "", (number or "")).upper()
    if n.isdigit():
        return n.zfill(8)
    return n


# ---------------------------------------------------------------- client

class Client:
    def __init__(self, key: str, max_calls: int = MAX_CALLS_PER_RUN):
        self.session = requests.Session()
        self.session.auth = (key, "")
        self.max_calls = max_calls
        self.calls = 0
        self._last_call = 0.0
        self.rate_limited = False

    @property
    def exhausted(self) -> bool:
        return self.rate_limited or self.calls >= self.max_calls

    def get(self, path: str) -> Optional[dict[str, Any]]:
        """GET a JSON resource. Returns None for 404 (unknown company / no
        data). Raises CompaniesHouseError for anything else we can't use."""
        if self.exhausted:
            raise CompaniesHouseError("call budget exhausted or rate limited")
        for attempt in range(1, 4):
            wait = MIN_SECONDS_BETWEEN_CALLS - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()
            self.calls += 1
            try:
                resp = self.session.get(f"{BASE_URL}{path}", timeout=REQUEST_TIMEOUT)
            except requests.RequestException as exc:
                logger.warning("Companies House request error (%d/3): %s", attempt, exc)
                time.sleep(2 * attempt)
                continue
            if resp.status_code == 200:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise CompaniesHouseError(f"non-JSON 200 for {path}") from exc
            if resp.status_code == 404:
                return None
            if resp.status_code == 401:
                self.rate_limited = True  # stop trying; key is wrong
                raise CompaniesHouseError("401 unauthorised -- check COMPANIES_HOUSE_API_KEY")
            if resp.status_code == 429:
                logger.warning("Companies House rate limit hit; stopping enrichment for this run")
                self.rate_limited = True
                raise CompaniesHouseError("429 rate limited")
            if resp.status_code >= 500:
                logger.warning("Companies House %s (%d/3)", resp.status_code, attempt)
                time.sleep(2 * attempt)
                continue
            raise CompaniesHouseError(f"HTTP {resp.status_code} for {path}")
        raise CompaniesHouseError(f"gave up on {path}")


# ---------------------------------------------------------------- parsing

def _parse_date(value: Any) -> Optional[date]:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


_NATURE_RE = re.compile(r"(ownership-of-shares|voting-rights)-(\d+)-to-(\d+)-percent")


def _describe_natures(natures: list[str]) -> str:
    parts = []
    for n in natures or []:
        m = _NATURE_RE.fullmatch(n)
        if m:
            kind = "shares" if m.group(1) == "ownership-of-shares" else "votes"
            parts.append(f"{m.group(2)}-{m.group(3)}% {kind}")
        elif n == "right-to-appoint-and-remove-directors":
            parts.append("appoints directors")
        else:
            parts.append(n.replace("-", " "))
    return ", ".join(parts[:3])


def summarise(profile: dict[str, Any], psc: Optional[dict[str, Any]],
              officers: Optional[dict[str, Any]]) -> dict[str, Any]:
    addr = profile.get("registered_office_address") or {}
    place = ", ".join(p for p in (addr.get("locality"), addr.get("postal_code", "")[:4].strip()) if p)
    pscs = []
    for item in (psc or {}).get("items", []) or []:
        if item.get("ceased_on") or item.get("ceased"):
            continue
        kind = (item.get("kind") or "")
        pscs.append({
            "name": item.get("name", ""),
            "type": "individual" if "individual" in kind else
                    "company" if "corporate" in kind else
                    "legal-person" if "legal-person" in kind else "other",
            "control": _describe_natures(item.get("natures_of_control") or []),
        })
    offs = []
    seen_officers: set[str] = set()
    for item in (officers or {}).get("items", []) or []:
        if item.get("resigned_on"):
            continue
        oname = " ".join((item.get("name") or "").upper().split())
        if oname in seen_officers:      # same person in several roles (director + secretary)
            continue
        seen_officers.add(oname)
        offs.append({
            "name": item.get("name", ""),
            "role": item.get("officer_role", ""),
            "appointed": item.get("appointed_on", ""),
        })
    return {
        "number": profile.get("company_number", ""),
        "name": profile.get("company_name", ""),
        "status": profile.get("company_status", ""),
        "type": profile.get("type", ""),
        "incorporated": profile.get("date_of_creation", ""),
        "sic_codes": profile.get("sic_codes") or [],
        "place": place,
        "has_charges": bool(profile.get("has_charges")),
        "psc": pscs[:MAX_PSC_KEPT],
        "officers": offs[:MAX_OFFICERS_KEPT],
        "active_officer_count": len(offs),
    }


def age_years(info: dict[str, Any], today: Optional[date] = None) -> Optional[float]:
    d = _parse_date(info.get("incorporated"))
    if not d:
        return None
    return round(((today or date.today()) - d).days / 365.25, 1)


def university_linked(info: dict[str, Any]) -> bool:
    return any(
        p.get("type") in ("company", "legal-person") and _ACADEMIC_MARKER_RE.search(p.get("name", ""))
        for p in info.get("psc", [])
    )


def stage_hint(info: dict[str, Any]) -> str:
    age = age_years(info)
    if age is None:
        return ""
    if age < 1.5:
        return "very young"
    if age < 3:
        return "young"
    if age < 7:
        return "maturing"
    return "established"


DEAD_STATUSES = {
    "liquidation", "dissolved", "administration", "receivership", "converted-closed",
    "insolvency-proceedings", "closed", "removed",
}
_FOREIGN_PARENT_RE = re.compile(
    r"\b(INC|INCORPORATED|CORP|CORPORATION|LLC|LLP US|GMBH|AG|B\.?V|N\.?V|S\.?A|AB|OY|APS|PTY|SAS|SARL|KK)\.?$",
    re.I,
)


def is_dead(info: dict[str, Any]) -> bool:
    return (info.get("status") or "").lower() in DEAD_STATUSES


def foreign_parent(info: dict[str, Any]) -> bool:
    """A corporate controller whose name carries a non-UK legal form (Inc, GmbH, ...)."""
    return any(
        p.get("type") in ("company", "legal-person") and _FOREIGN_PARENT_RE.search((p.get("name") or "").strip())
        for p in info.get("psc", [])
    )


# Score adjustments from the register (applied after enrichment, see apply_register_adjustments).
AGE_YOUNG_BONUS = 1.0        # < 3 years since incorporation
AGE_RECENT_BONUS = 0.5       # 3 to < 5 years
AGE_OLD_PENALTY = -1.0       # > 15 years: established firm with grant income, not a new venture
DEAD_COMPANY_PENALTY = -3.0  # liquidation / dissolved / administration


def register_adjustment(info: dict[str, Any]) -> tuple[float, str]:
    if is_dead(info):
        return DEAD_COMPANY_PENALTY, f"company {info.get('status')} per register ({DEAD_COMPANY_PENALTY:+.2f})"
    age = age_years(info)
    if age is None:
        return 0.0, ""
    if age < 3:
        return AGE_YOUNG_BONUS, f"young company, {age}y since incorporation ({AGE_YOUNG_BONUS:+.2f})"
    if age < 5:
        return AGE_RECENT_BONUS, f"recent company, {age}y since incorporation ({AGE_RECENT_BONUS:+.2f})"
    if age > 15:
        return AGE_OLD_PENALTY, f"established company, {age}y since incorporation ({AGE_OLD_PENALTY:+.2f})"
    return 0.0, ""


def apply_register_adjustments(signals: list[Signal]) -> int:
    """Nudge scores using register facts. Idempotent per signal. When a signal
    has several matched companies, a dead one only counts if all are dead;
    otherwise the most favourable live company decides. Returns signals changed."""
    changed = 0
    for s in signals:
        infos = list((s.raw.get("company_info") or {}).values())
        if not infos or s.raw.get("register_adjusted"):
            continue
        live = [i for i in infos if not is_dead(i)]
        if live:
            delta, reason = max((register_adjustment(i) for i in live), key=lambda t: t[0])
        else:
            delta, reason = register_adjustment(infos[0])
        s.raw["register_adjusted"] = True
        if delta and reason:
            s.score = round(s.score + delta, 2)
            s.score_reasons.append(reason)
            changed += 1
    return changed


def format_company_info(info: dict[str, Any]) -> str:
    """One compact line for the markdown report."""
    bits = [f"{info.get('name') or ''} ({info.get('number', '')})"]
    status = info.get("status", "")
    if status and status != "active":
        bits.append(f"**{status}**")
    inc = info.get("incorporated", "")
    if inc:
        age = age_years(info)
        hint = stage_hint(info)
        bits.append(f"inc. {inc[:7]}" + (f" ({age}y, {hint})" if age is not None else ""))
    if info.get("sic_codes"):
        bits.append("SIC " + "/".join(info["sic_codes"][:3]))
    if info.get("place"):
        bits.append(info["place"])
    pscs = info.get("psc") or []
    if pscs:
        shown = "; ".join(
            f"{p['name']}" + (f" [{p['control']}]" if p.get("control") else "") for p in pscs[:3]
        )
        tag = (" 🎓 university-linked" if university_linked(info) else "") + (
            " 🌍 foreign parent" if foreign_parent(info) else "")
        bits.append(f"controlled by {shown}{tag}")
    uniq: dict[str, str] = {}
    for o in info.get("officers") or []:      # cached entries may predate dedupe in summarise()
        uniq.setdefault(" ".join((o.get("name") or "").upper().split()), o.get("name") or "")
    if uniq:
        n = info.get("active_officer_count") or len(uniq)
        n = min(n, len(uniq)) if n == len(info.get("officers") or []) else n
        bits.append(f"{n} active officer(s): " + ", ".join(list(uniq.values())[:3]))
    return " · ".join(bits)


# ---------------------------------------------------------------- cache

def _load_cache(path: Path = CACHE_PATH) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_cache(cache: dict[str, Any], path: Path = CACHE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(cache, f, indent=1)
    tmp.replace(path)


def _fresh(entry: dict[str, Any]) -> bool:
    fetched = _parse_date(entry.get("fetched"))
    return bool(fetched) and (date.today() - fetched) <= timedelta(days=CACHE_TTL_DAYS)


# ---------------------------------------------------------------- name -> number

_COUNTRY_TAG_RE = re.compile(r"\s*\(([A-Z]{2,3})\)\s*$")


def _split_country(name: str) -> tuple[str, str]:
    m = _COUNTRY_TAG_RE.search(name or "")
    return (name[:m.start()].strip(), m.group(1)) if m else ((name or "").strip(), "")


def resolve_number(client: Client, name: str) -> Optional[str]:
    """Find a company's registration number from its name via the search
    endpoint. Exact canonical-name match only; prefers an active company."""
    clean, _ = _split_country(name)
    data = client.get(f"/search/companies?q={quote(clean)}&items_per_page=10")
    if not data:
        return None
    target = company_key(clean)
    matches = [i for i in data.get("items", []) or [] if company_key(i.get("title", "")) == target]
    if not matches:
        return None
    matches.sort(key=lambda i: (i.get("company_status") != "active", i.get("date_of_creation", "") or ""), reverse=False)
    active = [i for i in matches if i.get("company_status") == "active"]
    best = active[0] if active else matches[-1]
    return normalise_number(best.get("company_number", "")) or None


def _candidate_orgs(s: Signal) -> list[str]:
    """UK company organisations on a signal worth looking up."""
    inferred = s.raw.get("org_company_inferred")
    explicit = set(explicit_company_orgs(s))
    out = []
    for org in s.organisations or []:
        clean, country = _split_country(org)
        if country and country not in ("UK", "GB"):
            continue
        if org in explicit and not country:
            continue   # untagged source-typed names (no country) are too loose to search
        if is_company_org(clean) or clean == inferred or org in explicit:
            out.append(org)
    return out


# ---------------------------------------------------------------- public API

def fetch_company(client: Client, number: str) -> Optional[dict[str, Any]]:
    profile = client.get(f"/company/{number}")
    if not profile:
        return None
    psc = officers = None
    try:
        psc = client.get(f"/company/{number}/persons-with-significant-control")
        officers = client.get(f"/company/{number}/officers")
    except CompaniesHouseError as exc:
        logger.warning("Partial Companies House data for %s: %s", number, exc)
    return summarise(profile, psc, officers)


def enrich(signals: list[Signal], client: Optional[Client] = None,
           cache_path: Path = CACHE_PATH) -> int:
    """Attach `raw["company_info"] = {number: summary}` to every signal that
    has registration numbers in `raw["org_regnums"]` ({org name: number}).
    Returns the number of signals enriched. Safe to call without a key
    (returns 0)."""
    if client is None:
        key = api_key()
        if not key:
            logger.info("Companies House: no COMPANIES_HOUSE_API_KEY set; skipping enrichment")
            return 0
        client = Client(key)

    cache = _load_cache(cache_path)
    names_cache: dict[str, Any] = cache.setdefault("_names", {})

    # Step 1: resolve company names to registration numbers (cached, including misses).
    resolved = 0
    for s in signals:
        regs = dict(s.raw.get("org_regnums") or {})
        for org in _candidate_orgs(s):
            if org in regs:
                continue
            key = company_key(_split_country(org)[0])
            entry = names_cache.get(key)
            if entry is None or not _fresh(entry):
                if client.exhausted:
                    continue
                try:
                    number = resolve_number(client, org)
                except CompaniesHouseError as exc:
                    logger.warning("Companies House search failed for %r: %s", org, exc)
                    continue
                entry = {"fetched": date.today().isoformat(), "number": number}
                names_cache[key] = entry
                resolved += 1
            if entry.get("number"):
                regs[org] = entry["number"]
        s.raw["org_regnums"] = regs

    wanted: dict[str, None] = {}
    for s in signals:
        for number in (s.raw.get("org_regnums") or {}).values():
            n = normalise_number(number)
            if n:
                wanted[n] = None
    logger.info("Companies House: %d names searched this run, %d registration numbers known", resolved, len(wanted))
    if not wanted:
        _save_cache(cache, cache_path)
        return 0

    found = 0
    fetched = 0
    for number in wanted:
        entry = cache.get(number)
        if entry and isinstance(entry, dict) and _fresh(entry):
            continue
        if client.exhausted:
            break
        try:
            data = fetch_company(client, number)
        except CompaniesHouseError as exc:
            logger.warning("Companies House lookup failed for %s: %s", number, exc)
            if client.exhausted:
                break
            continue
        cache[number] = {"fetched": date.today().isoformat(), "data": data}
        fetched += 1
    _save_cache(cache, cache_path)

    for s in signals:
        infos = {}
        for number in (s.raw.get("org_regnums") or {}).values():
            n = normalise_number(number)
            data = (cache.get(n) or {}).get("data")
            if data:
                infos[n] = data
        if infos:
            s.raw["company_info"] = infos
            found += 1
    logger.info(
        "Companies House: %d companies wanted, %d fetched this run (%d API calls), %d signals enriched",
        len(wanted), fetched, client.calls, found,
    )
    return found
