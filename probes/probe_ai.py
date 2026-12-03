#!/usr/bin/env python3
"""One-off probe for the AI scout's new sources (Hugging Face, OpenAlex, arXiv).

The development sandbox can't reach these hosts, so this runs on GitHub
Actions and commits the raw responses to probe_out/ai/. Parsers get written
against these real payloads, not against documentation.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "probe_out" / "ai"
OUT.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "medtech-scout-probe (github.com/ameya2693/medtech-scout)"}
SINCE = (date.today() - timedelta(days=60)).isoformat()

PROBES = {
    # --- Hugging Face ---
    "hf_models_recent": "https://huggingface.co/api/models?sort=createdAt&direction=-1&limit=5&full=true",
    "hf_models_author": "https://huggingface.co/api/models?author=instadeepai&limit=3&full=true",
    "hf_org_overview": "https://huggingface.co/api/organizations/instadeepai/overview",
    "hf_org_overview_2": "https://huggingface.co/api/organizations/sarvamai/overview",
    "hf_quicksearch_org": "https://huggingface.co/api/quicksearch?q=instadeep&type=org",
    "hf_models_search": "https://huggingface.co/api/models?search=protein&sort=createdAt&direction=-1&limit=5",
    "hf_datasets_author": "https://huggingface.co/api/datasets?author=instadeepai&limit=3",
    # --- OpenAlex ---
    "oa_works_company_gb": (
        "https://api.openalex.org/works?per-page=3&filter="
        f"authorships.institutions.type:company,authorships.institutions.country_code:GB,"
        f"from_publication_date:{SINCE},primary_topic.field.id:17"
    ),
    "oa_works_company_in_ai": (
        "https://api.openalex.org/works?per-page=3&filter="
        f"authorships.institutions.type:company,authorships.institutions.country_code:IN,"
        f"from_publication_date:{SINCE},primary_topic.subfield.id:1702"
    ),
    "oa_works_concept_ml": (
        "https://api.openalex.org/works?per-page=2&filter="
        f"authorships.institutions.type:company,authorships.institutions.country_code:DE,"
        f"from_publication_date:{SINCE},concepts.id:C119857082"
    ),
    "oa_institutions_company_gb": "https://api.openalex.org/institutions?per-page=3&filter=type:company,country_code:GB",
    "oa_group_by_inst": (
        "https://api.openalex.org/works?group_by=authorships.institutions.id&filter="
        f"authorships.institutions.type:company,authorships.institutions.country_code:GB,"
        f"from_publication_date:{SINCE},primary_topic.subfield.id:1702"
    ),
    "oa_arxiv_source": "https://api.openalex.org/sources?search=arxiv&per-page=3",
    # --- arXiv ---
    "arxiv_query": (
        "https://export.arxiv.org/api/query?search_query=cat:cs.LG+AND+all:drug"
        "&sortBy=submittedDate&sortOrder=descending&max_results=3"
    ),
}


def main() -> None:
    summary = {}
    for name, url in PROBES.items():
        try:
            r = requests.get(url, headers=UA, timeout=60)
            ext = "json" if "json" in r.headers.get("content-type", "") else "txt"
            (OUT / f"{name}.{ext}").write_text(r.text[:200_000], encoding="utf-8")
            summary[name] = {
                "url": url,
                "status": r.status_code,
                "content_type": r.headers.get("content-type"),
                "bytes": len(r.content),
                "ratelimit_headers": {k: v for k, v in r.headers.items() if "limit" in k.lower()},
            }
        except Exception as exc:  # noqa: BLE001
            summary[name] = {"url": url, "error": repr(exc)}
    (OUT / "_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
