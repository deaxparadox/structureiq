"""Deterministic pre-pass: measure what code can measure before the agent starts.

The agent drifted toward eyeballing crops (47 views, 1 wall measurement on
St George). Giving it code-measured walls, CAD layers and member-label
lengths up front makes the measurable categories consistent run to run; the
agent's job becomes verifying/correcting these and doing the judgement work.
"""
from __future__ import annotations

import json
import re

from .tools import ToolBox

MEMBER_RX = r"(\d+(?:\.\d+)?(?:\s+\d/\d+)?\s*[xX]\s*\d+(?:\.\d+)?(?:\s+\d/\d+)?|PSL|PARALLAM|LVL|GLB|TJI)\b.*(BM|BEAM|HDR|HEADER|RDG|RIDGE|GIRDER|DRAG|PSL|LVL|GLB)"


def prepass(box: ToolBox, max_chars: int = 14000) -> str:
    from .walls import find_plan_views, measure_walls

    out = []
    for n, s in box.sheets.items():
        if n not in box.allowed or not s.scales():
            continue
        try:
            views = find_plan_views(s.page)
        except Exception:
            views = []
        lay = s.layer_summary()
        names = [r["layer"] for r in lay[:25] if r["layer"] != "(none)"]
        block = [f"p{n}: layers={names[:25] or 'none (flattened)'}"]
        for v in views[:4]:
            r = v["region"]
            try:
                w = measure_walls(s.page, r, v["pts_per_ft"])
                if not w["buildings"] and w["totals"]["bridged_openings"] > 0.35 * max(w["totals"]["drawn_only"], 1):
                    block.append(f"  view '{v['title']}' region={[round(x) for x in r]}: no wall outline found (not a wall plan, e.g. roof plan) — skipped")
                    continue
                bld = [f"{b['size_ft'][0]:.0f}x{b['size_ft'][1]:.0f}ft ext {b['ext_lf']} int {b['int_lf']} bbox {[round(x) for x in b['bbox']]}" for b in w["buildings"]]
                block.append(f"  view '{v['title']}' region={[round(x) for x in r]} scale={v['pts_per_ft']}pt/ft: walls total {w['totals']['total']} LF "
                             f"(ext {w['totals']['ext']}, int {w['totals']['int']}, bridged openings {w['totals']['bridged_openings']}); buildings: {bld}; {('; '.join(w['notes']))}")
            except Exception as e:
                block.append(f"  view '{v['title']}' region={[round(x) for x in r]}: wall measurement failed ({type(e).__name__})")
        txt, _ = box.call("member_lengths", {"page": n, "pattern": MEMBER_RX})
        if txt and not txt.startswith("no labels"):
            # drop legend/notes text matched by the size regex (autoconst-style hit filtering):
            # real member tags are short; notes say ALL/DENOTES/NOTE/TYP. SEE ...
            lines = [l for l in txt.splitlines()
                     if not re.match(r"'(?:[^']{40,}|.*\b(ALL|DENOTES|NOTE|SEE|PER|SHALL|UNLESS)\b.*)'", l)][:40]
            block.append("  member labels (label @[x,y]: parallel drawn lines, nearest first):\n    " + "\n    ".join(l[:220] for l in lines))
        out.append("\n".join(block))
    text = "\n".join(out)
    return text[:max_chars] + ("\n...(truncated)" if len(text) > max_chars else "")
