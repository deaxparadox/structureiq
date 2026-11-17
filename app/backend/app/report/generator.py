import os
from datetime import date
from xml.sax.saxutils import escape as _xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.pipeline.hardware import (
    extraction_confirmed_models,
    is_real_model,
    normalise_model,
    redistribute_hw_phases,
)

BRAND_YELLOW = colors.HexColor("#F5C518")
BRAND_BLACK = colors.HexColor("#1A1A1A")
BRAND_GRAY = colors.HexColor("#333333")
BRAND_LIGHT = colors.HexColor("#F9F9F9")

COMPANY_NAME = "Mel's Builders Pro Systems"
TAGLINE = "On Time, On Budget, Beyond Expectations."


def _styles():
    return {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=16, textColor=BRAND_YELLOW),
        "tagline": ParagraphStyle("tagline", fontName="Helvetica-Oblique", fontSize=10, textColor=colors.white),
        "section": ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=13, textColor=BRAND_YELLOW, spaceBefore=16),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=9, textColor=colors.black),
        "label": ParagraphStyle("label", fontName="Helvetica-Bold", fontSize=9, textColor=BRAND_GRAY),
    }


def _header_block(styles, project: dict) -> list:
    elements = []
    header_data = [[
        Paragraph(COMPANY_NAME, styles["title"]),
        Paragraph(TAGLINE, styles["tagline"]),
    ]]
    header_table = Table(header_data, colWidths=[4 * inch, 3.5 * inch])
    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), BRAND_BLACK),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (0, 0), 12),
        ("RIGHTPADDING", (-1, 0), (-1, 0), 12),
        ("TOPPADDING", (0, 0), (-1, -1), 14),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 14),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 0.2 * inch))

    proj_rows = [
        ["Project:", project.get("name", "—")],
        ["Address:", project.get("address", "—")],
        ["Architect:", project.get("architect", "—")],
        ["Structural Engineer:", project.get("structural_engineer", "—")],
        ["Total Area:", f"{project.get('total_sqft', 0):,} sqft" if project.get("total_sqft") else "—"],
    ]
    proj_table = Table(proj_rows, colWidths=[1.8 * inch, 5.7 * inch])
    proj_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), BRAND_GRAY),
        ("TEXTCOLOR", (1, 0), (1, -1), colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elements.append(proj_table)
    elements.append(HRFlowable(width="100%", thickness=2, color=BRAND_YELLOW, spaceAfter=6))
    return elements


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(BRAND_GRAY)
    canvas.drawString(0.75 * inch, 0.45 * inch, COMPANY_NAME)
    canvas.drawCentredString(4.25 * inch, 0.45 * inch, f"Generated: {date.today().strftime('%B %d, %Y')}")
    canvas.drawRightString(7.75 * inch, 0.45 * inch, f"Page {doc.page}")
    canvas.setStrokeColor(BRAND_YELLOW)
    canvas.setLineWidth(0.5)
    canvas.line(0.75 * inch, 0.6 * inch, 7.75 * inch, 0.6 * inch)
    canvas.restoreState()


def _section_title(text: str, styles) -> list:
    return [Paragraph(text, styles["section"]), HRFlowable(width="100%", thickness=1, color=BRAND_YELLOW, spaceAfter=4)]


def _hardware_table(hardware: list) -> Table | None:
    if not hardware:
        return None
    # Deduplicate by model, keeping highest qty. Use the shared normalise_model/
    # is_real_model (single source of truth, app/pipeline/hardware.py) instead
    # of a local copy -- a local copy here previously missed the "SIMP." prefix
    # and hyphen variants the shared one now handles (docs/pipeline-findings.md §37).
    seen: dict[str, int] = {}
    for h in hardware:
        model = (h.get("model") or "").strip()
        if not model:
            continue
        model = normalise_model(model)
        if not is_real_model(model):
            continue
        try:
            qty = int(h.get("qty", h.get("qty_mentioned", 0)) or 0)
        except (ValueError, TypeError):
            qty = 0
        if model not in seen or qty > seen[model]:
            seen[model] = qty
    # Filter zero-qty rows
    rows = [["Model", "Qty"]]
    for model, qty in seen.items():
        if qty > 0:
            rows.append([model, str(qty)])
    if len(rows) == 1:
        return None
    t = Table(rows, colWidths=[5.5 * inch, 1.5 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLACK),
        ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_YELLOW),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def _std_table(rows: list, col_widths: list) -> Table:
    t = Table(rows, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLACK),
        ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_YELLOW),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]))
    return t


def _framing_section(title: str, items: list, headers: list, col_widths: list, row_fn, styles) -> list:
    """Render a framing quantities table (joists, beams, rafters, etc.)."""
    valid = [r for r in items if any(row_fn(r))]
    if not valid:
        return []
    elements = []
    elements.extend(_section_title(title, styles))
    rows = [headers] + [row_fn(r) for r in valid]
    elements.append(_std_table(rows, col_widths))
    elements.append(Spacer(1, 0.1 * inch))
    return elements


def generate_report(data: dict, output_path: str) -> None:
    """Generate a branded PDF report from the analysis result dict."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    doc = SimpleDocTemplate(
        output_path,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = _styles()
    elements = []

    elements.extend(_header_block(styles, data.get("project", {})))

    hw_count = len([h for h in data.get("simpson_hardware", []) if isinstance(h, dict) and h.get("model") and (h.get("qty") or h.get("qty_mentioned", 0)) > 0])
    conn_count = len([c for c in data.get("framing_details", []) if isinstance(c, dict) and c.get("description")])
    pages_analyzed = len([p for p in data.get("_pages", []) if p.get("category") not in ("skip", "unknown")])
    summary_parts = []
    if hw_count:      summary_parts.append(f"{hw_count} hardware items")
    if conn_count:    summary_parts.append(f"{conn_count} framing connections")
    if pages_analyzed: summary_parts.append(f"{pages_analyzed} pages analyzed")
    if summary_parts:
        elements.append(Paragraph("  ·  ".join(summary_parts), styles["body"]))
        elements.append(Spacer(1, 0.15 * inch))

    # ── Hardware by Construction Phase ────────────────────────────────────────
    # Also pull from simpson_hardware for items not in hardware_by_phase
    _raw_phase = data.get("hardware_by_phase", {})
    if not any(_raw_phase.values()):
        # Fallback: build from simpson_hardware using phase heuristics
        _raw_phase = {"foundation": [], "floor_framing": [], "wall_framing": [],
                      "roof_framing": [], "general": []}
        for h in data.get("simpson_hardware", []):
            if h.get("model"):
                _raw_phase["general"].append(h)
    hw_by_phase = redistribute_hw_phases(_raw_phase)
    _phase_labels = [
        ("foundation",    "Foundation Hardware"),
        ("floor_framing", "Floor Framing Hardware"),
        ("wall_framing",  "Wall Framing Hardware"),
        ("roof_framing",  "Roof Framing Hardware"),
        ("general",       "General / Connections Hardware"),
    ]
    _phase_headers = ParagraphStyle("ph", fontName="Helvetica-Bold", fontSize=8,
                                    textColor=BRAND_YELLOW, leading=10)
    _phase_cell = ParagraphStyle("pc", fontName="Helvetica", fontSize=8, leading=10)
    any_phase_hw = any(
        [h for h in hw_by_phase.get(k, [])
         if is_real_model(normalise_model(h.get("model", ""))) and
         (h.get("qty") or h.get("qty_mentioned", 0))]
        for k, _ in _phase_labels
    )
    if any_phase_hw:
        elements.extend(_section_title("Hardware Schedule — by Phase", styles))
        elements.append(Paragraph(
            "* counts from OCR plan callouts where available, otherwise from Gemini extraction",
            styles["body"]
        ))
        elements.append(Spacer(1, 0.05 * inch))
        for phase_key, phase_label in _phase_labels:
            items = [
                h for h in hw_by_phase.get(phase_key, [])
                if is_real_model(normalise_model(h.get("model", ""))) and
                (h.get("qty") or h.get("qty_mentioned", 0))
            ]
            if not items:
                continue
            # Deduplicate
            seen: dict[str, int] = {}
            for h in items:
                m = normalise_model(h.get("model", ""))
                if not m:
                    continue
                qty = int(h.get("qty") or h.get("qty_mentioned", 0) or 0)
                if m not in seen or qty > seen[m]:
                    seen[m] = qty
            rows = [[Paragraph(phase_label, _phase_headers),
                     Paragraph("Qty", _phase_headers)]]
            for m, qty in sorted(seen.items()):
                if qty > 0:
                    rows.append([Paragraph(m, _phase_cell), Paragraph(str(qty), _phase_cell)])
            if len(rows) > 1:
                pt = Table(rows, colWidths=[5.5 * inch, 1.5 * inch])
                pt.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLACK),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]))
                elements.append(pt)
                elements.append(Spacer(1, 0.06 * inch))
        elements.append(Spacer(1, 0.1 * inch))

    # ── Preliminary Quantities ────────────────────────────────────────────────
    qty = data.get("quantities", {})
    if not qty:
        # Compute at render time — estimate_quantities has its own 2000 sqft fallback
        try:
            from app.pipeline.quantities import estimate_quantities
            qty = estimate_quantities(data)
        except Exception:
            qty = {}
    _has_qty = bool(qty.get("floor_framing") or qty.get("wall_framing") or qty.get("plywood") or qty.get("hardware"))
    if _has_qty:
        elements.extend(_section_title("Preliminary Quantities *", styles))
        elements.append(Paragraph(
            f"* AI-estimated from {qty.get('total_sqft', 0):,} sqft floor area + extracted specs. "
            "Verify all quantities before ordering.",
            styles["body"]
        ))
        elements.append(Spacer(1, 0.08 * inch))

        # Framing lumber — show Base Qty + Waste% + Order Qty
        framing_rows = [["Description", "Size", "Base Qty", "+Waste", "Order Qty"]]
        for item in qty.get("floor_framing", []):
            base = item.get("base_qty", item.get("estimated_qty", 0))
            wpct = item.get("waste_pct")
            framing_rows.append([
                "Floor Joists",
                item.get("size", ""),
                str(base),
                f"+{wpct}%" if wpct else "—",
                str(item.get("estimated_qty", 0)),
            ])
        for item in qty.get("wall_framing", []):
            base = item.get("base_qty", item.get("estimated_qty", 0))
            wpct = item.get("waste_pct")
            length = item.get("stud_length_ft", "")
            size = item.get("size", "")
            # Size + length up front (per Melvin): e.g. "2x6 x10ft"
            size_len = f"{size} x{length}ft" if (size and length) else size
            framing_rows.append([
                f"{item.get('wall_type', '')} Wall Studs",
                size_len,
                str(base),
                f"+{wpct}%" if wpct else "—",
                str(item.get("estimated_qty", 0)),
            ])
        # Concrete row (if available)
        conc = qty.get("concrete")
        if conc:
            framing_rows.append([
                "Concrete (foundation)",
                "CY",
                str(conc.get("base_qty", 0)),
                f"+{conc.get('waste_pct', 8)}%",
                str(conc.get("estimated_qty", 0)),
            ])
        if len(framing_rows) > 1:
            elements.append(_std_table(framing_rows,
                [2.5*inch, 1.0*inch, 1.0*inch, 0.9*inch, 1.6*inch]))
            elements.append(Spacer(1, 0.08 * inch))

        # Plywood — show Base + Waste% + Order Sheets. No separate "Grade"
        # column: the Description cell already includes thickness+grade
        # (quantities.py's _sheathing_description), so a second column
        # showing the same text was pure redundancy that, with no Paragraph
        # wrapping, visually bled into the neighboring columns on a real
        # long grade string (confirmed live on Woodlane Court's deployed
        # report, docs/pipeline-findings.md §50). Description is wrapped in
        # a Paragraph so it grows the row height instead of overflowing.
        ply_cell = ParagraphStyle("plyCell", fontName="Helvetica", fontSize=9, leading=11)
        ply_rows = [["Plywood / Sheathing", "Base", "+Waste", "Order Sheets"]]
        for item in qty.get("plywood", []):
            base = item.get("base_qty", item.get("estimated_qty", 0))
            wpct = item.get("waste_pct")
            ply_rows.append([
                Paragraph(_xml_escape(item.get("description", "")), ply_cell),
                str(base),
                f"+{wpct}%" if wpct else "—",
                str(item.get("estimated_qty", 0)),
            ])
        if len(ply_rows) > 1:
            elements.append(_std_table(ply_rows, [4.3*inch, 0.9*inch, 0.9*inch, 1.9*inch]))
            elements.append(Spacer(1, 0.1 * inch))

        # Calculated Hardware — hanger counts derived from joist/rafter spacing
        # (separate 15% waste factor from lumber/plywood — confirmed by Melvin 2026-08-20)
        # Skip any model already shown above in "Hardware Schedule — by Phase" —
        # that table comes from real plan extraction (Vision/OCR/callout-engine);
        # this one is a sqft/LF-derived formula estimate. Without this filter the
        # same physical part can show twice with two different quantities and no
        # indication they're the same part (confirmed real bug, 508 Via De La
        # Paz's A35: 170 here vs 9 there; docs/pipeline-findings.md §37).
        _confirmed = extraction_confirmed_models(data.get("hardware_by_phase", {}))
        hw_calc = [item for item in qty.get("hardware", [])
                   if normalise_model(item.get("hanger", "")) not in _confirmed]
        if hw_calc:
            hw_calc_rows = [["Hardware (calculated)", "Size", "Base Qty", "+Waste", "Order Qty"]]
            for item in hw_calc:
                base = item.get("base_qty", item.get("estimated_qty", 0))
                wpct = item.get("waste_pct")
                hw_calc_rows.append([
                    item.get("hanger", ""),
                    item.get("size", ""),
                    str(base),
                    f"+{wpct}%" if wpct else "—",
                    str(item.get("estimated_qty", 0)),
                ])
            elements.append(_std_table(hw_calc_rows, [2.2*inch, 1.3*inch, 0.9*inch, 0.9*inch, 1.6*inch]))
            elements.append(Spacer(1, 0.1 * inch))

    # ── DWG-derived Holdown Takeoff ─────────────────────────────────────────────
    # These counts come from exact CAD geometry (shape-based detection), not a
    # sqft estimate — rendered unconditionally, independent of `quantities`.
    dwg_hw = data.get("dwg_holdowns", [])
    dwg_warnings = data.get("dwg_warnings", [])
    shear_lf = data.get("dwg_shear_wall_lf")
    if shear_lf is not None:
        elements.extend(_section_title("Shear Wall Linear Footage (from DWG geometry)", styles))
        elements.append(Paragraph(
            f"{shear_lf['total_lf']} LF across {shear_lf.get('segment_count', 0)} segment(s), "
            "from engineer-authored SHEAR-TEXT length callouts. Exact — not an estimate.",
            styles["body"]
        ))
        if shear_lf.get("warning"):
            elements.append(Paragraph(f"Warning: {shear_lf['warning']}", styles["body"]))
        elements.append(Spacer(1, 0.1 * inch))
    if dwg_hw or dwg_warnings:
        elements.extend(_section_title("Holdown Takeoff (from DWG geometry)", styles))
        if dwg_hw:
            elements.append(Paragraph(
                "Exact counts from CAD geometry — not an estimate.",
                styles["body"]
            ))
            elements.append(Spacer(1, 0.08 * inch))
            dwg_hw_rows = [["Holdown Model", "Qty"]] + [
                [item.get("model", ""), str(item.get("qty", 0))] for item in dwg_hw
            ]
            elements.append(_std_table(dwg_hw_rows, [5.5 * inch, 1.5 * inch]))
            elements.append(Paragraph(
                "These exact DWG counts supersede any Simpson HDU estimate elsewhere in this report.",
                styles["body"]
            ))
        for warning in dwg_warnings:
            elements.append(Paragraph(f"Warning: {warning}", styles["body"]))
        elements.append(Spacer(1, 0.1 * inch))

    # Pricing/labor intentionally excluded — this is a takeoff-only report
    # (per Melvin 2026-06-23). Cost lives in a future per-trade pricing app.

    foundation = data.get("foundation", {})
    _est = foundation.get("estimated", False)
    _has_foundation = bool(foundation.get("footing_types") or foundation.get("anchor_bolts"))
    if _has_foundation:
        elements.extend(_section_title("Foundation", styles))

        # Quantity summary (from OCR — estimated, not per-type)
        total_lf = foundation.get("total_lf") or 0
        cy = foundation.get("concrete_cubic_yards") or 0
        if total_lf or cy:
            scale = foundation.get("drawing_scale", "")
            note = f"Scale: {scale}  — " if scale else ""
            note += "* AI-estimated from drawing dimensions, verify before ordering"
            elements.append(Paragraph(note, styles["body"]))
            qty_parts = []
            if total_lf:
                qty_parts.append(f"Total footing LF: {total_lf} ft *")
            if cy:
                qty_parts.append(f"Estimated concrete: {round(cy, 1)} CY *")
            elements.append(Paragraph("  |  ".join(qty_parts), styles["label"]))
            elements.append(Spacer(1, 0.1 * inch))

        # Footing schedule — type, cross-section, reinforcement
        footing_types = [ft for ft in foundation.get("footing_types", []) if isinstance(ft, dict)]
        if footing_types:
            has_rf = any(ft.get("top_rf") or ft.get("bottom_rf") for ft in footing_types)
            if has_rf:
                hdr = ["Type", "W (in)", "D (in)", "Top R/F", "Bot R/F", "Stirrups"]
                rows = [hdr]
                for ft in footing_types:
                    rows.append([
                        ft.get("type", ""),
                        str(ft.get("width_in", 0)),
                        str(ft.get("depth_in", 0)),
                        ft.get("top_rf", "—"),
                        ft.get("bottom_rf", "—"),
                        ft.get("stirrups", "—"),
                    ])
                elements.append(_std_table(rows, [1.5*inch, 0.7*inch, 0.7*inch, 1.1*inch, 1.1*inch, 1.9*inch]))
            else:
                # Fallback: no reinforcement data, show basic dimensions
                rows = [["Type", "Width (in)", "Depth (in)"]]
                for ft in footing_types:
                    rows.append([ft.get("type", ""), str(ft.get("width_in", 0)), str(ft.get("depth_in", 0))])
                elements.append(_std_table(rows, [3.0*inch, 2.0*inch, 2.0*inch]))
            elements.append(Spacer(1, 0.1 * inch))

    anchor = foundation.get("anchor_bolts") or {}
    if anchor.get("size"):
        qty_str = str(anchor.get("qty", 0)) if anchor.get("qty") else "per plan"
        if anchor.get("qty") and anchor.get("estimated"):
            qty_str += " (est.)"
        ab_rows = [["Size", "Spacing (in)", "Qty"], [
            anchor.get("size", "—"),
            str(anchor.get("spacing_in", 0)) if anchor.get("spacing_in") else "per plan",
            qty_str,
        ]]
        elements.append(Paragraph("Anchor Bolts", styles["label"]))
        elements.append(_std_table(ab_rows, [2.5 * inch, 2.5 * inch, 2.0 * inch]))
        elements.append(Spacer(1, 0.1 * inch))

    lumber_specs = data.get("lumber_specs", [])
    if lumber_specs:
        elements.extend(_section_title("Lumber Specifications", styles))
        for ls in lumber_specs:
            if isinstance(ls, str):
                elements.append(Paragraph(f"  • {ls}", styles["body"]))
                elements.append(Spacer(1, 0.03 * inch))
                continue
            lumber_type = ls.get("type", ls.get("species_grade", ls.get("species", "")))
            if lumber_type:
                elements.append(Paragraph(lumber_type, styles["label"]))
            props = ls.get("properties", [])
            if props:
                for prop in props:
                    elements.append(Paragraph(f"  • {prop}", styles["body"]))
            else:
                parts = [ls.get("size", ""), ls.get("use", ""), ls.get("notes", "")]
                line = "  —  ".join(p for p in parts if p)
                if line:
                    elements.append(Paragraph(f"  {line}", styles["body"]))
            elements.append(Spacer(1, 0.05 * inch))
        elements.append(Spacer(1, 0.05 * inch))

    concrete_specs = data.get("concrete_specs", [])
    if concrete_specs:
        elements.extend(_section_title("Concrete Specifications", styles))
        for cs in concrete_specs:
            if isinstance(cs, str):
                elements.append(Paragraph(f"  • {cs}", styles["body"]))
                elements.append(Spacer(1, 0.03 * inch))
                continue
            concrete_type = cs.get("type", cs.get("location", cs.get("use", "")))
            if concrete_type:
                elements.append(Paragraph(concrete_type, styles["label"]))
            # Nested specs list: [{f'c: ..., bar_sizes: [...]}]
            nested = cs.get("specs", [])
            if isinstance(nested, list) and nested:
                for spec in nested:
                    # LLM shape varies by firm: nested specs may be plain strings
                    if isinstance(spec, str):
                        elements.append(Paragraph(f"  • {spec}", styles["body"]))
                        continue
                    if not isinstance(spec, dict):
                        continue
                    fc = spec.get("f'c", spec.get("fc", spec.get("strength", "")))
                    if fc:
                        elements.append(Paragraph(f"  f'c = {fc}", styles["body"]))
            else:
                # flat schema fallback
                psi = cs.get("psi", cs.get("strength_psi", ""))
                notes = cs.get("notes", "")
                line = "  —  ".join(str(p) for p in [psi, notes] if p)
                if line:
                    elements.append(Paragraph(f"  {line}", styles["body"]))
            elements.append(Spacer(1, 0.05 * inch))
        elements.append(Spacer(1, 0.05 * inch))

    floor_framing = data.get("floor_framing", {})
    _ff_est = " *" if floor_framing.get("estimated") else ""
    # Only show rows where at least one numeric value is non-zero.
    # Exclude RR (Roof Rafter) entries — the LLM occasionally puts rafter specs
    # in floor_framing.joists; they belong in the Roof Framing section instead.
    import re as _re
    _RR = _re.compile(r'\bRR\b', _re.IGNORECASE)
    joists = [r for r in floor_framing.get("joists", []) if isinstance(r, dict)
              and not _RR.search(str(r.get("size", "")))
              and (r.get("spacing_in") or r.get("span_ft") or r.get("linear_feet") or r.get("qty_pieces"))]
    beams  = [r for r in floor_framing.get("beams",  []) if isinstance(r, dict) and (r.get("span_ft") or r.get("linear_feet") or r.get("qty_pieces"))]
    _total_joist_lf = floor_framing.get("total_joist_lf") or 0
    if _total_joist_lf:
        elements.extend(_section_title("Floor Framing — Plan Totals", styles))
        elements.append(Paragraph(
            f"Total joist LF (from drawing dimensions): {_total_joist_lf} ft *", styles["label"]
        ))
        elements.append(Spacer(1, 0.1 * inch))
    elements.extend(_framing_section(
        "Floor Framing — Joists", joists,
        ["Size", "Spacing (in)", "Span (ft)", f"Linear Ft{_ff_est}", f"Qty Pieces{_ff_est}"],
        [2.2*inch, 1.2*inch, 1.2*inch, 1.2*inch, 1.2*inch],
        lambda r: [r.get("size",""), str(r.get("spacing_in",0)), str(r.get("span_ft",0)),
                   str(r.get("linear_feet",0)), str(r.get("qty_pieces",0))],
        styles,
    ))
    elements.extend(_framing_section(
        "Floor Framing — Beams", beams,
        ["Size", "Span (ft)", f"Linear Ft{_ff_est}", f"Qty Pieces{_ff_est}"],
        [2.5*inch, 1.5*inch, 1.5*inch, 1.5*inch],
        lambda r: [r.get("size",""), str(r.get("span_ft",0)),
                   str(r.get("linear_feet",0)), str(r.get("qty_pieces",0))],
        styles,
    ))

    wall_framing = data.get("wall_framing", {})
    _wf_est = " *" if wall_framing.get("estimated") else ""
    ext = wall_framing.get("exterior_walls") or {}
    int_ = wall_framing.get("interior_walls") or {}
    if ext.get("stud_size") or int_.get("stud_size"):
        elements.extend(_section_title("Wall Framing", styles))
        wall_rows = [["", "Stud Size", "Spacing (in)", "Height (ft)", f"Linear Ft{_wf_est}"]]
        if ext.get("stud_size"):
            wall_rows.append(["Exterior", ext.get("stud_size",""), str(ext.get("stud_spacing_in",0)),
                               str(ext.get("height_ft",0)), str(ext.get("linear_feet",0))])
        if int_.get("stud_size"):
            wall_rows.append(["Interior", int_.get("stud_size",""), str(int_.get("stud_spacing_in",0)),
                               str(int_.get("height_ft",0)), str(int_.get("linear_feet",0))])
        elements.append(_std_table(wall_rows, [1.4*inch, 1.6*inch, 1.4*inch, 1.4*inch, 1.2*inch]))
        elements.append(Spacer(1, 0.1*inch))

    roof_framing = data.get("roof_framing", {})
    _rf_est = " *" if roof_framing.get("estimated") else ""
    rafters = [r for r in roof_framing.get("rafters", []) if isinstance(r, dict) and (r.get("spacing_in") or r.get("span_ft") or r.get("linear_feet") or r.get("qty_pieces"))]
    _total_rafter_lf = roof_framing.get("total_rafter_lf") or 0
    if _total_rafter_lf:
        elements.extend(_section_title("Roof Framing — Plan Totals", styles))
        elements.append(Paragraph(
            f"Total rafter LF (from drawing dimensions): {_total_rafter_lf} ft *", styles["label"]
        ))
        elements.append(Spacer(1, 0.1 * inch))
    elements.extend(_framing_section(
        "Roof Framing — Rafters", rafters,
        ["Size", "Spacing (in)", "Span (ft)", f"Linear Ft{_rf_est}", f"Qty Pieces{_rf_est}"],
        [2.2*inch, 1.2*inch, 1.2*inch, 1.2*inch, 1.2*inch],
        lambda r: [r.get("size",""), str(r.get("spacing_in",0)), str(r.get("span_ft",0)),
                   str(r.get("linear_feet",0)), str(r.get("qty_pieces",0))],
        styles,
    ))
    ridge = roof_framing.get("ridge_beam") or {}
    if ridge.get("size"):
        elements.extend(_section_title("Roof Framing — Ridge Beam", styles))
        elements.append(Paragraph(
            f"{ridge['size']}  —  {ridge.get('linear_feet', 0)} LF", styles["body"]
        ))
        elements.append(Spacer(1, 0.1*inch))

    nailing = data.get("nailing_schedule", [])
    if nailing:
        elements.extend(_section_title("Nailing Schedule", styles))
        for n in nailing:
            if isinstance(n, str):
                elements.append(Paragraph(f"  • {n}", styles["body"]))
                elements.append(Spacer(1, 0.03 * inch))
                continue
            desc = n.get("description", "")
            connection = n.get("connection", n.get("connection_type", ""))
            nail_size = n.get("nail_size", n.get("size", ""))
            spacing = n.get("spacing", n.get("pattern", ""))
            if desc and not connection:
                elements.append(Paragraph(desc, styles["body"]))
            elif connection:
                line = connection
                if nail_size:
                    line += f"  |  {nail_size}"
                if spacing:
                    line += f"  |  {spacing}"
                elements.append(Paragraph(line, styles["body"]))
            elements.append(Spacer(1, 0.03 * inch))
        elements.append(Spacer(1, 0.05 * inch))

    # Show consolidated hardware table only when phase section is absent
    # (when phase section is shown it already covers all hardware)
    hardware = data.get("simpson_hardware", [])
    ht = _hardware_table(hardware)
    if ht and not any_phase_hw:
        elements.extend(_section_title("Simpson Hardware Schedule", styles))
        elements.append(ht)
        elements.append(Spacer(1, 0.1 * inch))

    connections = [
        c for c in data.get("framing_details", [])
        if isinstance(c, dict) and c.get("description") and (c.get("hardware") or c.get("lumber_sizes"))
    ]
    if connections:
        elements.extend(_section_title("Framing Connection Details", styles))
        cell_style = ParagraphStyle("cell", fontName="Helvetica", fontSize=8, leading=10)
        hdr_style = ParagraphStyle("hdr", fontName="Helvetica-Bold", fontSize=8, textColor=BRAND_YELLOW, leading=10)
        conn_rows = [[
            Paragraph("Connection Description", hdr_style),
            Paragraph("Hardware", hdr_style),
            Paragraph("Lumber Sizes", hdr_style),
        ]]
        for c in connections:
            conn_rows.append([
                Paragraph(c.get("description", ""), cell_style),
                Paragraph(c.get("hardware", ""), cell_style),
                Paragraph(", ".join(c.get("lumber_sizes", [])), cell_style),
            ])
        ct = Table(conn_rows, colWidths=[3.5 * inch, 2.0 * inch, 1.5 * inch])
        ct.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLACK),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, BRAND_LIGHT]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        elements.append(ct)
        elements.append(Spacer(1, 0.1 * inch))

    # Sheet list intentionally excluded from PDF — too long for print, available in web results view

    doc.build(elements, onFirstPage=_footer, onLaterPages=_footer)
