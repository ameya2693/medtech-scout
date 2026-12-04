"""EPO Open Patent Services (OPS) client: published-data biblio search.

Verified against live responses (probes/probe_epo.py, probe_out/epo/summary.json, 2026-12-04):
  - OAuth client-credentials at /3.2/auth/accesstoken with EPO_CONSUMER_KEY / _SECRET
  - GET /3.2/rest-services/published-data/search/biblio?q=<CQL>&Range=a-b, JSON via Accept header
  - response: ops:world-patent-data / ops:biblio-search / @total-result-count,
    ops:search-result / exchange-documents[] / exchange-document {@family-id, @country,
    @doc-number, @kind, bibliographic-data{publication-reference, patent-classifications,
    classifications-ipcr, application-reference, priority-claims, parties, invention-title},
    abstract}
  - parties/inventors/inventor[]/inventor-name/name/$ with @data-format and @sequence
  - zero hits come back as HTTP 404 SERVER.EntityNotFound (not an error for us)
  - all of pd>=YYYYMMDD, pd within "a b", pd>YYYY are accepted
Unverified detail is parsed defensively and coverage is reported (see persons/patents.py).
"""

from __future__ import annotations

import base64
import logging
import os
import time
from typing import Any, Iterator, Optional

import requests

logger = logging.getLogger(__name__)

BASE = "https://ops.epo.org/3.2"
PAGE = 100            # OPS maximum range width per request
MAX_RESULTS = 2000    # OPS hard cap on how deep a search can page
TIMEOUT = 60
PAUSE_S = 1.2         # stay well inside fair-use pacing


class EPOError(RuntimeError):
    pass


def credentials_present() -> bool:
    return bool(os.environ.get("EPO_CONSUMER_KEY") and os.environ.get("EPO_CONSUMER_SECRET"))


class EPOClient:
    def __init__(self, session: Optional[requests.Session] = None):
        self.s = session or requests.Session()
        self._token: Optional[str] = None
        self._token_at = 0.0

    # Tokens last ~20 minutes; refresh after 15.
    def _auth(self) -> str:
        if self._token and time.time() - self._token_at < 15 * 60:
            return self._token
        cred = base64.b64encode(
            f"{os.environ['EPO_CONSUMER_KEY']}:{os.environ['EPO_CONSUMER_SECRET']}".encode()
        ).decode()
        r = self.s.post(f"{BASE}/auth/accesstoken", headers={"Authorization": f"Basic {cred}"},
                        data={"grant_type": "client_credentials"}, timeout=30)
        if r.status_code != 200:
            raise EPOError(f"EPO auth failed: HTTP {r.status_code}")
        self._token, self._token_at = r.json()["access_token"], time.time()
        return self._token

    def _get(self, q: str, begin: int, end: int) -> Optional[dict[str, Any]]:
        for attempt in range(4):
            r = self.s.get(
                f"{BASE}/rest-services/published-data/search/biblio",
                params={"q": q, "Range": f"{begin}-{end}"},
                headers={"Authorization": f"Bearer {self._auth()}", "Accept": "application/json"},
                timeout=TIMEOUT,
            )
            time.sleep(PAUSE_S)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404 and "EntityNotFound" in r.text:
                return None                                   # zero hits
            if r.status_code == 400 and "Token" in r.text:
                self._token = None                            # expired token: re-auth and retry
                continue
            if r.status_code in (403, 429, 500, 502, 503) and attempt < 3:
                logger.warning("EPO HTTP %s (attempt %d), backing off", r.status_code, attempt + 1)
                time.sleep(5 * (attempt + 1))
                continue
            raise EPOError(f"EPO search failed: HTTP {r.status_code}: {r.text[:200]}")
        raise EPOError("EPO search failed after retries")

    def search(self, q: str, max_results: int = 500) -> Iterator[dict[str, Any]]:
        """Yield raw `exchange-document` dicts for a CQL query."""
        cap = min(max_results, MAX_RESULTS)
        begin, total = 1, None
        while begin <= cap and (total is None or begin <= total):
            body = self._get(q, begin, min(begin + PAGE - 1, cap))
            if body is None:
                return
            bs = body.get("ops:world-patent-data", {}).get("ops:biblio-search", {})
            total = int(bs.get("@total-result-count", 0) or 0)
            docs = bs.get("ops:search-result", {}).get("exchange-documents", [])
            docs = [docs] if isinstance(docs, dict) else docs
            for d in docs:
                ed = d.get("exchange-document") if isinstance(d, dict) else None
                for one in ([ed] if isinstance(ed, dict) else (ed or [])):
                    yield one
            begin += PAGE
        if total and total > cap:
            logger.warning("EPO query capped at %d of %d results: %s", cap, total, q[:120])
