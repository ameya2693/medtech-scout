"""Render probe / state JSON files as readable markdown next to them (foo.json -> foo.md),
so GitHub shows a formatted page instead of raw JSON.

    python probes/render_json.py probe_out/epo/summary.json state/persons_probe.json

Lists of flat dicts become tables; dicts become headed sections; deep structures
(payload shapes) are shown as an indented key tree.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

MAX_CELL = 90


def _cell(v: Any) -> str:
    if isinstance(v, (dict, list)):
        s = json.dumps(v, ensure_ascii=False)
    else:
        s = "" if v is None else str(v)
    s = s.replace("|", "/").replace("\n", " ")
    return s if len(s) <= MAX_CELL else s[: MAX_CELL - 1] + "…"


def _is_table(v: Any) -> bool:
    return isinstance(v, list) and v and all(isinstance(x, dict) for x in v)


def _tree(v: Any, indent: int = 0) -> list[str]:
    pad = "  " * indent
    if isinstance(v, dict):
        out = []
        for k, x in v.items():
            if isinstance(x, (dict, list)):
                out.append(f"{pad}- **{k}**")
                out.extend(_tree(x, indent + 1))
            else:
                out.append(f"{pad}- **{k}**: {_cell(x)}")
        return out
    if isinstance(v, list):
        if not v:
            return [f"{pad}- (empty list)"]
        if all(not isinstance(x, (dict, list)) for x in v):
            return [f"{pad}- {_cell(v)}"]
        return [f"{pad}- list of {len(v)}, first item:"] + _tree(v[0], indent + 1)
    return [f"{pad}- {_cell(v)}"]


def _table(rows: list[dict]) -> list[str]:
    cols: list[str] = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(_cell(r.get(c)) for c in cols) + " |" for r in rows]
    return out


def render(data: Any, title: str) -> str:
    out = [f"# {title}", "", "_Generated from the JSON file of the same name. Values longer than "
           f"{MAX_CELL} characters are truncated; the JSON has the full content._", ""]
    if not isinstance(data, dict):
        return "\n".join(out + _tree(data)) + "\n"
    scalars = {k: v for k, v in data.items() if not isinstance(v, (dict, list))}
    if scalars:
        out += ["| Field | Value |", "|---|---|"] + [f"| {k} | {_cell(v)} |" for k, v in scalars.items()] + [""]
    for k, v in data.items():
        if k in scalars:
            continue
        out.append(f"## {k}\n")
        if _is_table(v) and all(all(not isinstance(x, dict) or len(json.dumps(x)) < 400 for x in r.values()) for r in v):
            out += _table(v)
        elif isinstance(v, dict) and v and all(isinstance(x, dict) and not any(isinstance(y, (dict, list)) for y in x.values()) for x in v.values()):
            out += _table([{"key": kk, **vv} for kk, vv in v.items()])
        else:
            out += _tree(v)
        out.append("")
    return "\n".join(out) + "\n"


def main(paths: list[str]) -> int:
    for p in map(Path, paths):
        if not p.exists():
            print(f"skip (missing): {p}")
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        md = p.with_suffix(".md")
        md.write_text(render(data, p.name), encoding="utf-8")
        print(f"wrote {md}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
