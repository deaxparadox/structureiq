"""Native-CAD (DWG/DXF) hardware counting. Separate from the PDF pipeline —
DWG isn't an upload path in the web app yet, this is the standalone geometry-
count step validated in docs/hardware-quantity-problem-explained.md section 5.

Only holdowns are handled: they're the one hardware category that sits on a
clean, dedicated CAD layer in the real files tested (see that doc). Hangers/
straps have no equivalent clean layer yet -- not implemented, don't guess.
"""
import math
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import ezdxf

HOLDOWN_LAYER = "HOLDOWN"
# ponytail: legend text sits within this many drawing units (inches, both real
# files tested use INSUNITS=1) of its own example icon -- observed 20-130 on
# the 2 real files. Upgrade path: if a future file's legend is laid out much
# farther from its icon, widen this or switch to a smarter match.
LEGEND_PROXIMITY_UNITS = 150


def dwg_to_dxf(dwg_path: str | Path, out_dir: str | Path) -> Path:
    """Convert a DWG to DXF via the ODA File Converter, run headless under Xvfb.
    Requires `odafileconverter` (apt) and `xvfb-run` installed on the host --
    this is a local/dev tool today, not wired into Docker/the web app."""
    if shutil.which("xvfb-run") is None or shutil.which("ODAFileConverter") is None:
        raise RuntimeError(
            "xvfb-run and/or ODAFileConverter not found on PATH. Install ODA File "
            "Converter (https://www.opendesign.com/guestfiles/oda_file_converter) "
            "and `apt install xvfb`."
        )
    dwg_path = Path(dwg_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    in_dir = out_dir / "_dwg_in"
    in_dir.mkdir(exist_ok=True)
    staged = in_dir / dwg_path.name
    shutil.copy(dwg_path, staged)

    subprocess.run(
        ["xvfb-run", "-a", "ODAFileConverter", str(in_dir), str(out_dir), "ACAD2018", "DXF", "0", "1"],
        check=True, capture_output=True, timeout=300,
    )
    dxf_path = out_dir / (dwg_path.stem + ".dxf")
    if not dxf_path.exists():
        raise RuntimeError(f"ODA File Converter did not produce {dxf_path}")
    return dxf_path


def _holdown_legend_positions(msp) -> list[tuple[float, float]]:
    positions = []
    for e in msp:
        if e.dxftype() == "TEXT":
            text = e.dxf.text
            pos = e.dxf.insert
        elif e.dxftype() == "MTEXT":
            text = e.plain_text()
            pos = e.dxf.insert
        else:
            continue
        if "HOLDOWN" in text.upper():
            positions.append((pos.x, pos.y))
    return positions


def count_holdown_markers(doc) -> dict:
    """Count real field-placed holdown markers on an already-opened ezdxf Drawing.

    Verified logic (see docs/hardware-quantity-problem-explained.md section 5):
    holdowns are generic circles on layer HOLDOWN. The legend draws one example
    icon at a distinctly different radius than every field-placed marker
    (observed on both real files tested: field=2.33, legend=3.33). We treat the
    largest radius-bucket as the real count and the rest as legend icon(s).
    """
    msp = doc.modelspace()
    circles = [e for e in msp if e.dxftype() == "CIRCLE" and e.dxf.layer.upper() == HOLDOWN_LAYER]
    if not circles:
        return {"total": 0, "layer": HOLDOWN_LAYER, "legend_icon_excluded": False, "estimated": False}

    buckets = Counter(round(c.dxf.radius, 2) for c in circles)

    if len(buckets) > 1:
        _radius, field_count = buckets.most_common(1)[0]
        return {"total": field_count, "layer": HOLDOWN_LAYER, "legend_icon_excluded": True, "estimated": False}

    # Single radius bucket -- can't tell legend icon from field markers by size.
    _radius, only_count = buckets.most_common(1)[0]
    if only_count == 1:
        # One marker total: could be a real single holdown, or just the legend's
        # own icon on a sheet with zero real placements. Check proximity to a
        # "...HOLDOWN" legend text to tell the two apart.
        legend_positions = _holdown_legend_positions(msp)
        circle = circles[0]
        center = (circle.dxf.center.x, circle.dxf.center.y)
        if any(math.dist(center, p) < LEGEND_PROXIMITY_UNITS for p in legend_positions):
            return {"total": 0, "layer": HOLDOWN_LAYER, "legend_icon_excluded": True, "estimated": False}
    return {"total": only_count, "layer": HOLDOWN_LAYER, "legend_icon_excluded": False, "estimated": False}


def analyze_dwg_holdowns(dwg_path: str | Path, work_dir: str | Path) -> dict:
    """Convenience entry point: DWG -> DXF -> holdown count."""
    dxf_path = dwg_to_dxf(dwg_path, work_dir)
    doc = ezdxf.readfile(dxf_path)
    return count_holdown_markers(doc)
