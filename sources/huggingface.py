"""Hugging Face: corroboration for companies found by the other sources.

Hugging Face org profiles have no location field (confirmed in the live probe,
probe_out/ai/hf_org_overview*.json), so they can't drive UK/EU/India discovery.
They do carry the organisation's full name ('InstaDeep Ltd'), a short
description and counts of models, datasets and followers. So for each
candidate company already in the pool we look for a matching Hugging Face org
and, if found, add an OPEN_SOURCE signal under the same organisation name.
Clustering then sees a second, independent source for that company.

Endpoints and shapes confirmed live (Dec 2026):
  * /api/quicksearch?q=NAME&type=org -> {"orgs": [{"name", "fullname"}, ...]}
  * /api/organizations/{name}/overview -> fullname, details, numModels,
    numDatasets, numSpaces, numFollowers, isVerified
  * /api/models?author={name}&full=true -> [{id, lastModified, createdAt, tags,
    downloads, likes}]; author is case-sensitive ('InstaDeepAI', not 'instadeepai')
  * rate limit: 500 requests per 5-minute window (RateLimit-Policy header)
"""
from __future__ import annotations

import json
import logging
import math
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional

import requests

from core.cluster import company_key
from core.domain import STATE_DIR, explicit_company_orgs, is_company_org, is_large_corporate, matches_domain
from core.models import Signal, SignalType

logger = logging.getLogger(__name__)

API = "https://huggingface.co/api"
CACHE_PATH = STATE_DIR / "huggingface_cache.json"
CACHE_TTL_DAYS = 30
MAX_CALLS_PER_RUN = 300
REQUEST_TIMEOUT = 30
UA = {"User-Agent": "medtech-scout (github.com/ameya2693/medtech-scout)"}


class Client:
    def __init__(self, max_calls: int = MAX_CALLS_PER_RUN):
        self.s = requests.Session()
        self.s.headers.update(UA)
        self.calls = 0
        self.max_calls = max_calls

    @property
    def exhausted(self) -> bool:
        return self.calls >= self.max_calls

    def get(self, path: str, params: Optional[dict[str, Any]] = None) -> Any:
        self.calls += 1
        for attempt in range(3):
            try:
                r = self.s.get(f"{API}{path}", params=params, timeout=REQUEST_TIMEOUT)
            except requests.RequestException as exc:
                if attempt == 2:
                    logger.warning("Hugging Face %s failed: %s", path, exc)
                    return None
                time.sleep(2)
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            if r.status_code == 429 and attempt < 2:
                time.sleep(30)
                continue
            if r.status_code >= 500 and attempt < 2:
                time.sleep(3)
                continue
            logger.warning("Hugging Face %s: HTTP %s", path, r.status_code)
            return None
        return None


def _load(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _save(cache: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def _fresh(entry: dict[str, Any]) -> bool:
    try:
        return (date.today() - date.fromisoformat(entry["fetched"])).days <= CACHE_TTL_DAYS
    except (KeyError, ValueError, TypeError):
        return False


def candidate_companies(signals: list[Signal]) -> dict[str, str]:
    """{company_key: tagged organisation string} for companies worth checking,
    in signal-score order."""
    out: dict[str, str] = {}
    for s in sorted(signals, key=lambda x: -x.score):
        names = list(explicit_company_orgs(s)) + [o for o in s.organisations if is_company_org(o)]
        for org in names:
            if is_large_corporate(org):
                continue
            key = company_key(org)
            if key and len(key) >= 3 and key not in out:
                out[key] = org
    return out


def find_org(client: Client, display: str) -> Optional[dict[str, Any]]:
    key = company_key(display)
    query = key.title()
    data = client.get("/quicksearch", {"q": query, "type": "org"})
    for org in (data or {}).get("orgs") or []:
        if company_key(org.get("fullname", "")) == key or company_key(org.get("name", "")) == key:
            return org
    return None


def lookup(client: Client, display: str) -> Optional[dict[str, Any]]:
    org = find_org(client, display)
    if not org:
        return None
    name = org["name"]
    overview = client.get(f"/organizations/{name}/overview") or {}
    models = client.get("/models", {"author": name, "sort": "lastModified", "direction": -1,
                                     "limit": 10, "full": "true"}) or []
    latest = None
    tags: list[str] = []
    downloads = 0
    for m in models:
        d = str(m.get("lastModified") or m.get("createdAt") or "")[:10]
        if d and (latest is None or d > latest):
            latest = d
        tags.extend(t for t in m.get("tags") or [] if ":" not in t)
        downloads += int(m.get("downloads") or 0)
    return {
        "name": name,
        "fullname": overview.get("fullname") or org.get("fullname") or name,
        "details": overview.get("details") or "",
        "verified": bool(overview.get("isVerified")),
        "models": overview.get("numModels", len(models)),
        "datasets": overview.get("numDatasets", 0),
        "spaces": overview.get("numSpaces", 0),
        "followers": overview.get("numFollowers", 0),
        "latest": latest,
        "tags": sorted(set(tags))[:25],
        "recent_downloads": downloads,
    }


def to_signal(org_display: str, info: dict[str, Any]) -> Signal:
    text = f"{info['fullname']} {info['details']} {' '.join(t.replace('-', ' ') for t in info['tags'])}"
    _, matched = matches_domain(text)
    latest = None
    if info.get("latest"):
        try:
            latest = datetime.strptime(info["latest"], "%Y-%m-%d").date()
        except ValueError:
            pass
    traction = round(min(0.15 * math.log2(1 + int(info.get("followers") or 0)), 1.0), 2)
    sig = Signal(
        source="huggingface",
        signal_type=SignalType.OPEN_SOURCE,
        title=(f"Hugging Face org {info['fullname']}: {info['models']} models, "
               f"{info['datasets']} datasets"),
        summary=(info.get("details") or "")[:600],
        organisations=[org_display],
        signal_date=latest,
        url=f"https://huggingface.co/{info['name']}",
        external_id=info["name"].lower(),
        raw={
            "matched_terms": matched,
            "company_orgs": [org_display],
            "company_confidence": 1.0,
            "company_evidence": "matched by name to a company found by another source",
            "hf": info,
            "traction_bonus": traction,
            "traction_reason": f"Hugging Face: {info.get('followers', 0)} followers",
        },
    )
    sig.score_reasons.append(f"Hugging Face presence for {org_display}")
    if info.get("verified"):
        sig.score_reasons.append("verified Hugging Face org")
    return sig


def corroborate(signals: list[Signal], *, client: Optional[Client] = None,
                cache_path: Path = CACHE_PATH, max_companies: int = 200) -> list[Signal]:
    """Return new Hugging Face signals for candidate companies that have an org."""
    client = client or Client()
    cache = _load(cache_path)
    out: list[Signal] = []
    checked = 0
    for key, display in list(candidate_companies(signals).items())[:max_companies]:
        entry = cache.get(key)
        if not entry or not _fresh(entry):
            if client.exhausted:
                break
            info = lookup(client, display)
            entry = {"fetched": date.today().isoformat(), "info": info}
            cache[key] = entry
            checked += 1
        info = entry.get("info")
        # An org with nothing published is a placeholder account, not corroboration
        # (first live run: 13 of 17 name matches had 0 models, 0 datasets, 0 spaces).
        if info and (int(info.get("models") or 0) + int(info.get("datasets") or 0)
                     + int(info.get("spaces") or 0)) > 0:
            out.append(to_signal(display, info))
    _save(cache, cache_path)
    logger.info("Hugging Face: %d companies checked this run, %d with a non-empty org", checked, len(out))
    return out
