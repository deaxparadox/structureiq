"""Score a generated order against a real Ganahl order (ground-truth CSV).

Metrics (all 0-100, higher is better):
- category BF ratio: generated / real board-feet per coarse category
- piece match: BF-weighted overlap of (size, length) -> qty between orders,
  i.e. how much of the real order's lumber we produced line-for-line
- hardware match: overlap of model -> qty
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict

from .rules import Line, bf, norm_size, parse_size

COARSE = {
    "sill_plate": "sill", "wall_plate": "plates", "stud_precut": "studs", "stud_long": "studs", "stud": "studs",
    "header": "beams/headers", "beam_sawn": "beams/headers", "beam_engineered": "beams/headers", "beam": "beams/headers",
    "ridge_hip": "beams/headers", "ridge": "beams/headers", "hip_valley": "beams/headers", "ledger": "beams/headers",
    "post": "posts", "floor_joist": "floor framing", "i_joist": "floor framing", "rim": "floor framing",
    "blocking": "blocking/misc", "rafter": "roof framing", "ceiling_joist": "roof framing",
    "sheathing_wall": "sheathing (SF)", "sheathing_roof": "sheathing (SF)", "sheathing_floor": "sheathing (SF)",
    "fascia/trim": "fascia/trim",
}


def _hw_key(desc: str) -> str:
    """Canonical hardware model: 'HFX-24X10' == 'HFX2410 HARDYFRAME', 'MST48 12 GA' == 'MST48',
    'HDU2-SDS2.5' == 'HDU2'."""
    d = desc.upper().replace("SST:", "").strip()
    m = re.search(r"HFX-?\s*(\d+)\s*X\s*(\d+)", d)
    if m:
        return f"HFX{int(m.group(1)):02d}{int(m.group(2)):02d}"
    d = d.replace(" ", "")
    for pat in (r"HFX\d{4}", r"HDUE?\d+", r"MSTC?I?\d{2}", r"CMSTC?\d+", r"HUC?Q?\d{3,4}", r"U\d{3}", r"LUS\w+?\d{2,3}",
                r"A35", r"H2\.5A?", r"H\d+", r"ECCQ\d+", r"LTP4", r"WSWH?[-\w]*", r"ST\d+", r"HTT\d+", r"PHD\d+", r"STHD\d+"):
        m = re.search(pat, d)
        if m:
            return m.group(0)
    return d


def load_truth(path: str) -> list[dict]:
    rows = []
    for r in csv.DictReader(open(path)):
        if r.get("category") in ("misc/tools", "comment", "") or not (r.get("size") or r.get("description")):
            continue
        r["_src"] = path
        rows.append(r)
    return rows


def _piece_key(size: str, length: str) -> tuple | None:
    p = parse_size(size.split("-")[0])
    if not p:
        return None
    try:
        L = int(float(re.match(r"[\d.]+", length).group()))
    except (AttributeError, ValueError):
        return None
    return (norm_size(size.split("-")[0]), L)


def score(lines: list[Line], truth_rows: list[dict]) -> dict:
    # category BF
    gen_cat, tru_cat = defaultdict(float), defaultdict(float)
    for ln in lines:
        c = COARSE.get(ln.category)
        if c:
            gen_cat[c] += ln.footage or 0
    for r in truth_rows:
        c = COARSE.get(r["category"])
        if c:
            tru_cat[c] += float((r.get("footage") or "0").replace(",", "") or 0)
    cats = {c: {"real": round(tru_cat[c]), "ours": round(gen_cat[c]),
                "ratio": round(gen_cat[c] / tru_cat[c], 2) if tru_cat[c] else None}
            for c in sorted(set(gen_cat) | set(tru_cat))}

    # piece lines (qty given) keyed by size+length
    gen_p, tru_p = defaultdict(float), defaultdict(float)
    for ln in lines:
        if ln.qty and ln.unit == "BF" and (k := _piece_key(ln.size, ln.length)):
            gen_p[k] += ln.qty
    for r in truth_rows:
        if r.get("qty") and (r.get("footage_unit") or "BF") == "BF" and (k := _piece_key(r["size"], r.get("length") or "")):
            tru_p[k] += float(r["qty"])
    tot = sum(bf(q, k[0], k[1]) for k, q in tru_p.items())
    hit = sum(bf(min(q, gen_p.get(k, 0)), k[0], k[1]) for k, q in tru_p.items())
    gen_tot = sum(bf(q, k[0], k[1]) for k, q in gen_p.items())
    piece = {
        "recall_bf_pct": round(100 * hit / tot, 1) if tot else None,  # share of real piece-lumber BF we matched exactly by size+length
        "precision_bf_pct": round(100 * hit / gen_tot, 1) if gen_tot else None,
        "real_lines": len(tru_p), "our_lines": len(gen_p),
        "missing": sorted(((k, q - gen_p.get(k, 0)) for k, q in tru_p.items() if q > gen_p.get(k, 0)), key=lambda x: -bf(x[1], x[0][0], x[0][1]))[:25],
        "extra": sorted(((k, q - tru_p.get(k, 0)) for k, q in gen_p.items() if q > tru_p.get(k, 0)), key=lambda x: -bf(x[1], x[0][0], x[0][1]))[:25],
    }

    # hardware
    gen_h, tru_src = defaultdict(float), defaultdict(lambda: defaultdict(float))
    for ln in lines:
        if ln.category.startswith("hardware") or "HFX" in ln.description.upper():
            gen_h[_hw_key(ln.description)] += ln.qty or 0
    for r in truth_rows:
        if r["category"].startswith("hardware") or r["category"] == "shear_panel_proprietary":
            if "TEMPLATE" in r["description"].upper():
                continue
            tru_src[_hw_key(r["description"])][r.get("_src")] += float(r.get("qty") or 0)
    # the same item can appear on both the lumber and the hardware order (HardyFrames): count it once
    tru_h = {k: max(v.values()) for k, v in tru_src.items()}
    hw_tot = sum(tru_h.values())
    hw_hit = sum(min(q, gen_h.get(k, 0)) for k, q in tru_h.items())
    hw = {"recall_pct": round(100 * hw_hit / hw_tot, 1) if hw_tot else None,
          "by_model": {k: {"real": tru_h.get(k, 0), "ours": gen_h.get(k, 0)} for k in sorted(set(tru_h) | set(gen_h))}}

    real_total = sum(tru_cat.values())
    ours_total = sum(gen_cat.values())
    return {"categories": cats, "pieces": piece, "hardware": hw,
            "total_footage": {"real": round(real_total), "ours": round(ours_total)},
            "lines": {"real": len(truth_rows), "ours": len(lines)}}


def format_report(sc: dict) -> str:
    out = [f"lines: real {sc['lines']['real']} / ours {sc['lines']['ours']}   total footage real {sc['total_footage']['real']} / ours {sc['total_footage']['ours']}",
           f"piece lumber exact size+length match: recall {sc['pieces']['recall_bf_pct']}% of real BF, precision {sc['pieces']['precision_bf_pct']}%",
           f"hardware qty recall: {sc['hardware']['recall_pct']}%", "", "category            real    ours  ratio"]
    for c, v in sc["categories"].items():
        out.append(f"{c:18s} {v['real']:6d}  {v['ours']:6d}  {v['ratio']}")
    out.append("\nhardware model: real / ours")
    for k, v in sc["hardware"]["by_model"].items():
        out.append(f"  {k:14s} {v['real']:g} / {v['ours']:g}")
    out.append("\nbiggest missing piece lines (size,len): qty short")
    out += [f"  {k}: {q:g}" for k, q in sc["pieces"]["missing"][:15]]
    out.append("biggest extra piece lines: qty over")
    out += [f"  {k}: {q:g}" for k, q in sc["pieces"]["extra"][:15]]
    return "\n".join(out)
