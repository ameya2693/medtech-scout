#!/usr/bin/env python3
"""Merge a run's copy of a shared JSON cache into the upstream copy.

Several scout workflows share state/gtr_name_cache.json and
state/companies_house_cache.json. When two runs overlap, a plain
`git pull --rebase` conflicts on those files. They are caches, so a key-level
union is always safe: entries are merged two levels deep (e.g.
cache["organisations"][uuid] or cache[company_number]), and on a clash the
entry from this run (newer) wins.

Usage: merge_json_cache.py OURS UPSTREAM OUT [INDENT]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def merge(ours: dict, upstream: dict, depth: int = 2) -> dict:
    out = dict(upstream)
    for k, v in ours.items():
        if depth > 1 and isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(v, out[k], depth - 1)
        else:
            out[k] = v
    return out


def main(argv: list[str]) -> int:
    ours_p, up_p, out_p = map(Path, argv[1:4])
    ours = json.loads(ours_p.read_text()) if ours_p.exists() else {}
    upstream = json.loads(up_p.read_text()) if up_p.exists() else {}
    indent = int(argv[4]) if len(argv) > 4 else 2
    Path(out_p).write_text(json.dumps(merge(ours, upstream), indent=indent))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
