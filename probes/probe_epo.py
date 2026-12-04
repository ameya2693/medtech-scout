"""Probe EPO Open Patent Services (OPS) before writing any parser.

Answers, from live responses:
  1. Does auth work with EPO_CONSUMER_KEY / EPO_CONSUMER_SECRET?
  2. Which CQL date syntax does the search accept?
  3. Which applicant strings find university / tech-transfer filings
     (e.g. "imperial college innovations", "cambridge enterprise")?
  4. What does the biblio payload look like, and are inventors present?

The repo is public, so this records structure, not personal data: key names and
types, result counts, applicant (organisation) names, CPC codes, dates, and the
NUMBER of inventors per record, never inventor names.

Output: probe_out/epo/summary.json
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import sys
import time
from typing import Any

import requests

BASE = "https://ops.epo.org/3.2"
OUT = pathlib.Path(__file__).resolve().parent.parent / "probe_out" / "epo"

TOPIC = "(cpc=A61B or cpc=A61M or cpc=B01L or cpc=G01N33 or cpc=C12Q1)"
DATE_VARIANTS = ["pd>=20250101", 'pd within "20250101 20261204"', "pd>2024"]
APPLICANTS = [
    # London
    "imperial college", "imperial college innovations", "ucl business", "university college london",
    "kings college london", "queen mary", "st georges",
    # Cambridge
    "cambridge enterprise", "university of cambridge",
    "chancellor masters and scholars of the university of cambridge",
    # Edinburgh
    "university of edinburgh", "heriot watt", "edinburgh napier",
]


def token() -> str:
    cred = base64.b64encode(
        f"{os.environ['EPO_CONSUMER_KEY']}:{os.environ['EPO_CONSUMER_SECRET']}".encode()
    ).decode()
    r = requests.post(
        f"{BASE}/auth/accesstoken",
        headers={"Authorization": f"Basic {cred}"},
        data={"grant_type": "client_credentials"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def shape(obj: Any, depth: int = 8) -> Any:
    if depth == 0:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {k: shape(v, depth - 1) for k, v in obj.items()}
    if isinstance(obj, list):
        return [shape(obj[0], depth - 1)] if obj else []
    return type(obj).__name__


def walk(obj: Any, path: str = ""):
    """Yield (path, scalar) pairs."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v, path)
    else:
        yield path, obj


def safe_facts(payload: Any) -> dict[str, Any]:
    """Non-personal facts only: organisation applicants, CPC, dates, inventor COUNT."""
    applicants, cpcs, dates, inventor_paths = set(), set(), set(), set()
    for path, val in walk(payload):
        p = path.lower()
        if "inventor" in p:
            inventor_paths.add(path)
            continue
        if "applicant" in p and "name" in p and isinstance(val, str):
            applicants.add(val)
        elif "classification" in p and isinstance(val, str) and len(val) < 30:
            cpcs.add(val.strip())
        elif "date" in p and isinstance(val, str) and val.isdigit():
            dates.add(val)
    return {
        "applicants": sorted(applicants)[:40],
        "classification_values_sample": sorted(cpcs)[:40],
        "dates_sample": sorted(dates)[-10:],
        "inventor_field_paths": sorted(inventor_paths)[:15],
        "inventor_values_seen": sum(1 for p, _ in walk(payload) if "inventor" in p.lower()),
    }


def search(h: dict, q: str, rng: str = "1-5") -> tuple[int, Any, dict]:
    r = requests.get(
        f"{BASE}/rest-services/published-data/search/biblio",
        params={"q": q, "Range": rng}, headers=h, timeout=60,
    )
    try:
        body = r.json()
    except ValueError:
        body = {"_non_json": r.text[:500]}
    meta = {"status": r.status_code, "bytes": len(r.content),
            "throttling": r.headers.get("X-Throttling-Control", "")}
    time.sleep(1.5)
    return r.status_code, body, meta


def total_count(body: Any) -> Any:
    for path, val in walk(body):
        if path.endswith("@total-result-count"):
            return val
    return None


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {"auth": None, "date_syntax": [], "applicants": [], "biblio_shape": None}
    try:
        h = {"Authorization": f"Bearer {token()}", "Accept": "application/json"}
        summary["auth"] = "ok"
    except Exception as exc:  # noqa: BLE001
        summary["auth"] = f"FAILED: {exc}"
        (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
        print(summary["auth"])
        return 1

    # 1. Date syntax, on a broad applicant that certainly files.
    good_date = None
    for d in DATE_VARIANTS:
        q = f'pa="imperial college" and {d} and {TOPIC}'
        status, body, meta = search(h, q)
        summary["date_syntax"].append({"query": q, **meta, "total": total_count(body),
                                       "error": body if status != 200 else None})
        if status == 200 and good_date is None:
            good_date = d
            summary["biblio_shape"] = shape(body)
            summary["biblio_facts_example"] = safe_facts(body)
    good_date = good_date or DATE_VARIANTS[0]

    # 2. Applicant variants.
    for a in APPLICANTS:
        q = f'pa="{a}" and {good_date} and {TOPIC}'
        status, body, meta = search(h, q)
        entry = {"applicant_query": a, **meta, "total": total_count(body)}
        if status == 200:
            entry.update(safe_facts(body))
        else:
            entry["error"] = body
        summary["applicants"].append(entry)

    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
    for e in summary["date_syntax"]:
        print("DATE", e["status"], e["total"], e["query"][:70])
    for e in summary["applicants"]:
        print("PA  ", e["status"], e.get("total"), e["applicant_query"])
    return 0


if __name__ == "__main__":
    if not (os.environ.get("EPO_CONSUMER_KEY") and os.environ.get("EPO_CONSUMER_SECRET")):
        sys.exit("Set EPO_CONSUMER_KEY and EPO_CONSUMER_SECRET (repo secrets)")
    sys.exit(main())
