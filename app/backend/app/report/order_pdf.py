"""Ganahl-style material order PDF for takeoff_v2 results:
LN# | QTY | SIZE | LENGTH | DESCRIPTION | FOOTAGE, sectioned by level, with
section subtotals and BOARD FTG / SQUARE FTG totals. No pricing.
Estimated lines are starred; a sources appendix lists the evidence."""
from __future__ import annotations

from datetime import date
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

COLS = [0.45 * inch, 0.55 * inch, 1.35 * inch, 0.6 * inch, 3.25 * inch, 0.8 * inch]


def _p(text, style):
    return Paragraph(escape(str(text or "")), style)


def generate_order_pdf(data: dict, out_path: str) -> str:
    ss = getSampleStyleSheet()
    small = ss["BodyText"].clone("small", fontSize=8, leading=9.5)
    hdr = ss["Heading2"].clone("hdr", fontSize=11, spaceBefore=10, spaceAfter=4)
    doc = SimpleDocTemplate(out_path, pagesize=letter, leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                            topMargin=0.5 * inch, bottomMargin=0.6 * inch, title="Material Order")
    proj = data.get("project") or {}
    story = [
        Paragraph("<b>Mel's Builders Pro Systems — Material Takeoff / Order List</b>", ss["Title"].clone("t", fontSize=14)),
        _p(f"Job: {proj.get('name') or ''}    {proj.get('address') or ''}", ss["BodyText"]),
        _p(f"Generated {date.today():%m/%d/%Y} from the uploaded plans. * = estimated quantity (measured/derived, not a count printed on the plans) — verify before ordering.", small),
        Spacer(1, 6),
    ]
    sections: dict[str, list] = {}
    for ln in data.get("order", []):
        sections.setdefault(ln["section"], []).append(ln)
    n = 0
    bf_total = sf_total = 0.0
    for sec, lines in sections.items():
        story.append(Paragraph(escape(sec), hdr))
        rows = [["LN#", "QTY", "SIZE", "LENGTH", "DESCRIPTION", "FOOTAGE"]]
        sec_bf = sec_sf = 0.0
        for ln in lines:
            n += 1
            qty = "" if ln.get("qty") is None else f"{ln['qty']:g}"
            if ln.get("estimated"):
                qty = (qty or "LF") + "*"
            foot = ln.get("footage") or 0
            if ln.get("unit") == "SF":
                sec_sf += foot
            elif ln.get("unit") == "BF":
                sec_bf += foot
            rows.append([str(n), qty, _p(ln.get("size"), small), str(ln.get("length") or ""),
                         _p(ln.get("description"), small), f"{foot:,.0f}" if foot else ""])
        rows.append(["", "", "", "", _p("SECTION SUBTOTAL", small), f"{sec_bf + sec_sf:,.0f}" if sec_bf + sec_sf else ""])
        t = Table(rows, colWidths=COLS, repeatRows=1)
        t.setStyle(TableStyle([
            ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8), ("FONT", (0, 1), (-1, -1), "Helvetica", 8),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black), ("LINEABOVE", (0, -1), (-1, -1), 0.4, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 1), (1, -1), "RIGHT"), ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f4f4f4")]),
        ]))
        story.append(t)
        bf_total += sec_bf
        sf_total += sec_sf
    story += [Spacer(1, 10),
              Paragraph(f"<b>BOARD FTG TOTAL: {bf_total:,.0f}&nbsp;&nbsp;&nbsp;&nbsp;SQUARE FTG TOTAL: {sf_total:,.0f}</b>", ss["BodyText"])]
    adjusted = list(data.get("override_notes") or [])
    if adjusted:
        story.append(Paragraph("Adjusted by the estimator", hdr))
        story += [_p(f"• {x}", small) for x in adjusted]
    notes = list(data.get("warnings") or []) + ((data.get("settings") or {}).get("notes") or [])
    if notes:
        story.append(Paragraph("AI notes / items to verify", hdr))
        story += [_p(f"• {x}", small) for x in notes[:30]]
    doc.build(story)
    return out_path
