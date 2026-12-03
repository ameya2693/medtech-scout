"""GitHub: young organisations in the UK, EU or India publishing open-source AI
code in deep-tech areas.

Discovery runs through repository topics (drug-discovery, materials-science,
robot-learning, ...) rather than org location. Location search was tested
live and is too noisy for this: 'type:org location:India created:>2022-12-01'
returns ~43,000 orgs, mostly student and hackathon groups, while a deep-tech
topic returns a few hundred repos. For each org-owned repo we fetch the org
profile once (cached) to read location, website and creation date.

Shapes confirmed against live payloads (Dec 2026):
  * search/repositories items: full_name, description, topics, stargazers_count,
    created_at, pushed_at, fork, owner{login, type}
  * orgs/{login}: name, location (free text), blog, created_at, description

Budget: in Actions the built-in GITHUB_TOKEN gives 30 searches/min and 1,000
core calls/hour. Searches sleep 2.2s; org lookups are capped per run and
cached for ORG_CACHE_TTL_DAYS, so later runs complete the backlog.
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import requests

from core.domain import STATE_DIR, _ACADEMIC_MARKER_RE, is_company_org, is_large_corporate, matches_domain
from core.models import Signal, SignalType
from sources.geo import TARGET_COUNTRIES, country_from_location, region_of, tag

logger = logging.getLogger(__name__)

API = "https://api.github.com"
CACHE_PATH = STATE_DIR / "github_org_cache.json"
ORG_CACHE_TTL_DAYS = 90
MAX_ORG_LOOKUPS_PER_RUN = 600
SEARCH_SLEEP_S = 2.2
PAGES_PER_TOPIC = 2
MIN_STARS = 5
REPO_CREATED_SINCE_DAYS = 3 * 365
MAX_ORG_AGE_YEARS = 6          # older orgs are established groups, not new ventures
REQUEST_TIMEOUT = 30

DEEP_TECH_TOPICS = [
    "drug-discovery", "protein-design", "protein-structure-prediction", "cheminformatics",
    "computational-chemistry", "molecular-dynamics", "machine-learning-potentials",
    "materials-science", "materials-informatics", "single-cell", "computational-biology",
    "medical-imaging", "computational-pathology", "digital-pathology",
    "physics-informed-neural-networks", "scientific-machine-learning", "ai4science",
    "surrogate-modeling", "robot-learning", "embodied-ai", "predictive-maintenance",
    "industrial-ai", "digital-twin", "weather-forecasting", "earth-observation",
    "lab-automation", "self-driving-lab", "neuromorphic", "quantum-machine-learning",
    "precision-agriculture",
]

# Org names that read as university groups rather than ventures.
_LAB_NAME_RE = re.compile(r"(\blab\b|-lab\b|lab$|\bgroup\b|research group|\bcentre\b|\bcenter\b|"
                          r"consortium|initiative|\bteaching\b|\bcourse\b|\bstudents?\b)", re.I)
_ACADEMIC_DOMAIN_RE = re.compile(r"(\.edu\b|\.ac\.[a-z]{2}\b|\.edu\.[a-z]{2}\b|univ|\buni-|"
                                 r"\.ethz\.ch|\.epfl\.ch|\.tum\.de|\.mpg\.de|\.inria\.fr|\.cnrs\.fr|"
                                 r"\.kit\.edu|\.res\.in|\.iisc\.|\.iit[a-z]*\.)", re.I)
PROBABLE_COMPANY_CONFIDENCE = 0.6


class GitHubError(RuntimeError):
    pass


class Client:
    def __init__(self, token: str = "", max_core_calls: int = MAX_ORG_LOOKUPS_PER_RUN):
        self.s = requests.Session()
        self.s.headers.update({"Accept": "application/vnd.github+json",
                               "User-Agent": "medtech-scout"})
        if token:
            self.s.headers["Authorization"] = f"Bearer {token}"
        self.core_calls = 0
        self.max_core_calls = max_core_calls

    @property
    def exhausted(self) -> bool:
        return self.core_calls >= self.max_core_calls

    def get(self, path: str, params: Optional[dict[str, Any]] = None, *, search: bool = False) -> Any:
        if not search:
            self.core_calls += 1
        for attempt in range(3):
            r = self.s.get(f"{API}{path}", params=params, timeout=REQUEST_TIMEOUT)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            if r.status_code in (403, 429) and "rate limit" in r.text.lower():
                reset = int(r.headers.get("X-RateLimit-Reset", "0") or 0)
                wait = max(5, min(70, reset - int(time.time()) + 2)) if reset else 30
                logger.warning("GitHub rate limited on %s; sleeping %ss", path, wait)
                time.sleep(wait)
                continue
            if r.status_code >= 500 and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise GitHubError(f"{path}: HTTP {r.status_code} {r.text[:200]}")
        raise GitHubError(f"{path}: retries exhausted")


def _load_cache(path: Path = CACHE_PATH) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(cache: dict[str, Any], path: Path = CACHE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def _fresh(entry: dict[str, Any], today: date) -> bool:
    try:
        return (today - date.fromisoformat(entry["fetched"])).days <= ORG_CACHE_TTL_DAYS
    except (KeyError, ValueError, TypeError):
        return False


def _parse_dt(value: Any) -> Optional[date]:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def search_topic_repos(client: Client, topic: str, since: date) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for page in range(1, PAGES_PER_TOPIC + 1):
        q = f"topic:{topic} created:>{since.isoformat()} stars:>={MIN_STARS}"
        data = client.get("/search/repositories",
                          {"q": q, "sort": "stars", "order": "desc", "per_page": 100, "page": page},
                          search=True)
        time.sleep(SEARCH_SLEEP_S)
        items = (data or {}).get("items") or []
        out.extend(items)
        if len(items) < 100:
            break
    return out


def classify_org(profile: dict[str, Any]) -> tuple[bool, float, str]:
    """(is_company, confidence, evidence) for a GitHub org profile."""
    name = (profile.get("name") or profile.get("login") or "").strip()
    blog = (profile.get("blog") or "").strip().lower()
    desc = profile.get("description") or ""
    if _ACADEMIC_MARKER_RE.search(name) or _ACADEMIC_MARKER_RE.search(desc[:120]):
        return False, 0.0, "academic marker"
    if _LAB_NAME_RE.search(name) and not re.search(r"labs\b", name, re.I):
        return False, 0.0, "research-group style name"
    if blog and _ACADEMIC_DOMAIN_RE.search(blog):
        return False, 0.0, f"academic website ({blog})"
    if is_company_org(name):
        return True, 1.0, "legal suffix in GitHub org name"
    if blog and "github.io" not in blog:
        return True, PROBABLE_COMPANY_CONFIDENCE, f"GitHub org with own website ({blog})"
    return False, 0.0, "no company evidence"


def org_to_signal(profile: dict[str, Any], repos: list[dict[str, Any]], today: date) -> Optional[Signal]:
    login = profile.get("login", "")
    name = (profile.get("name") or login).strip()
    cc = country_from_location(profile.get("location") or "")
    if not cc or cc not in TARGET_COUNTRIES or is_large_corporate(name):
        return None
    created = _parse_dt(profile.get("created_at"))
    if created and (today - created).days > MAX_ORG_AGE_YEARS * 365:
        return None
    text_parts = [name, profile.get("description") or ""]
    for r in repos:
        text_parts.append(r.get("description") or "")
        text_parts.append(" ".join(t.replace("-", " ") for t in r.get("topics") or []))
    ok, matched = matches_domain(" ".join(text_parts))
    if not ok:
        return None
    is_co, conf, evidence = classify_org(profile)
    stars = sum(int(r.get("stargazers_count") or 0) for r in repos)
    latest = max((d for d in (_parse_dt(r.get("created_at")) for r in repos) if d), default=None)
    tagged = tag(name, cc)
    top = sorted(repos, key=lambda r: -(r.get("stargazers_count") or 0))[:3]
    summary = (profile.get("description") or "").strip()
    summary += (" | " if summary else "") + "; ".join(
        f"{r['name']}: {(r.get('description') or '')[:90]}" for r in top)
    traction = round(min(0.2 * math.log2(1 + stars), 1.0), 2)
    sig = Signal(
        source="github",
        signal_type=SignalType.OPEN_SOURCE,
        title=f"GitHub org {name}: {len(repos)} deep-tech AI repo(s), {stars} stars",
        summary=summary[:600],
        organisations=[tagged],
        signal_date=latest,
        url=f"https://github.com/{login}",
        external_id=login.lower(),
        raw={
            "matched_terms": matched,
            "company_orgs": [tagged] if is_co else [],
            "company_confidence": conf,
            "company_evidence": evidence,
            "regions": [region_of(cc)],
            "org_created": created.isoformat() if created else None,
            "website": profile.get("blog") or "",
            "location": profile.get("location") or "",
            "stars": stars,
            "repos": [r.get("full_name") for r in top],
            "traction_bonus": traction,
            "traction_reason": f"GitHub traction: {stars} stars",
        },
    )
    sig.score_reasons.append(f"domain match: {', '.join(matched[:4])}")
    sig.score_reasons.append(f"GitHub org in {region_of(cc)} ({profile.get('location')}); {evidence}")
    if created:
        sig.score_reasons.append(f"org created {created.isoformat()}")
    return sig


def fetch_signals(*, today: Optional[date] = None, client: Optional[Client] = None,
                  cache_path: Path = CACHE_PATH) -> list[Signal]:
    today = today or date.today()
    client = client or Client(os.environ.get("GITHUB_TOKEN", "").strip())
    since = today - timedelta(days=REPO_CREATED_SINCE_DAYS)

    repos_by_org: dict[str, list[dict[str, Any]]] = {}
    for topic in DEEP_TECH_TOPICS:
        try:
            items = search_topic_repos(client, topic, since)
        except GitHubError as exc:
            logger.warning("GitHub topic search %r failed: %s", topic, exc)
            continue
        for r in items:
            owner = r.get("owner") or {}
            if owner.get("type") != "Organization" or r.get("fork"):
                continue
            lst = repos_by_org.setdefault(owner.get("login", ""), [])
            if r.get("full_name") not in {x.get("full_name") for x in lst}:
                lst.append(r)
    logger.info("GitHub: %d org-owned repo owners across %d topics", len(repos_by_org), len(DEEP_TECH_TOPICS))

    cache = _load_cache(cache_path)
    looked_up = skipped = consecutive_failures = 0
    signals: list[Signal] = []
    # Orgs with the most matching repos first, so the per-run cap spends calls well.
    for login in sorted(repos_by_org, key=lambda k: -len(repos_by_org[k])):
        if not login:
            continue
        entry = cache.get(login.lower())
        if not entry or not _fresh(entry, today):
            if client.exhausted:
                skipped += 1
                continue
            try:
                prof = client.get(f"/orgs/{login}")
            except GitHubError as exc:
                consecutive_failures += 1
                logger.warning("GitHub org lookup %s failed: %s", login, str(exc)[:160])
                if consecutive_failures >= 10:
                    logger.error("GitHub: 10 org lookups failed in a row (token scope?); stopping lookups")
                    client.core_calls = client.max_core_calls
                continue
            consecutive_failures = 0
            looked_up += 1
            keep = {k: (prof or {}).get(k) for k in ("login", "name", "location", "blog", "created_at", "description")}
            entry = {"fetched": today.isoformat(), "profile": keep if prof else None}
            cache[login.lower()] = entry
        prof = entry.get("profile")
        if not prof:
            continue
        sig = org_to_signal(prof, repos_by_org[login], today)
        if sig:
            signals.append(sig)
    _save_cache(cache, cache_path)
    logger.info("GitHub: %d org profiles fetched, %d deferred to later runs (cap), %d target-region signals",
                looked_up, skipped, len(signals))
    return signals
