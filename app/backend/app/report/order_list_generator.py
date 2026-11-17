import os
from xml.sax.saxutils import escape as _xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.pipeline.order_list import build_order_list
from app.report.generator import BRAND_BLACK, BRAND_LIGHT, BRAND_YELLOW, _header_block, _styles

_DESC_CELL = ParagraphStyle("orderDesc", fontName="Helvetica", fontSize=8, leading=10)

_COL_WIDTHS = [0.5 * inch, 0.6 * inch, 1.6 * inch, 0.7 * inch, 3.3 * inch, 0.8 * inch]
_HEADERS = ["LN#", "QTY", "SIZE", "LENGTH", "DESCRIPTION", "FOOTAGE"]

_GRADE_DISCLAIMER = (
    "Grade/species shown is the plan's default per general notes — verify "
    "member-specific overrides before ordering."
)
_ESTIMATE_DISCLAIMER = (
    "* Estimated quantity (AI-derived from floor area/specs, not a confirmed "
    "count) — verify before ordering."
)


def _cell(value) -> str:
    return "" if value is None else str(value)


def _qty_cell(line: dict) -> str:
    return f"{line['qty']}*" if line.get("estimated") else str(line["qty"])


def _subtotal_display(board_ftg: int, square_ftg: int) -> str:
    """Blank for a hardware-only section (neither figure applicable) rather
    than a misleading '0' (found via Task 6 real-data validation)."""
    value = board_ftg or square_ftg
    return f"{value:,}" if value else ""


def _section_table(section: dict, styles) -> Table:
    rows = [_HEADERS]
    for line in section["lines"]:
        rows.append([
            _cell(line["ln"]), _qty_cell(line), _cell(line["size"]),
            _cell(line["length"]),
            # Wrapped in a Paragraph so a long real plan-extracted description
            # grows the row height instead of bleeding into (and clipping
            # into) the FOOTAGE column -- confirmed live on the deployed
            # order-list PDF (docs/pipeline-findings.md §50).
            Paragraph(_xml_escape(_cell(line["description"])), _DESC_CELL),
            _cell(line["footage"]),
        ])
    subtotal_label = f"{section['label']} SUBTOTAL"
    rows.append(["", "", "", "", subtotal_label, _subtotal_display(section["board_ftg"], section["square_ftg"])])

    table = Table(rows, colWidths=_COL_WIDTHS)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BRAND_BLACK),
        ("TEXTCOLOR", (0, 0), (-1, 0), BRAND_YELLOW),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, BRAND_LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.lightgrey),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def generate_order_list_report(data: dict, output_path: str) -> None:
    """Generate the Ganahl-order-style materials list PDF, additive alongside
    the existing narrative report. Pure render of build_order_list()'s output
    -- no raw_json schema change (see docs/superpowers/specs/2026-11-06-ganahl-order-list-report-design.md)."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    doc = SimpleDocTemplate(
        output_path, pagesize=letter,
        leftMargin=0.75 * inch, rightMargin=0.75 * inch,
        topMargin=0.75 * inch, bottomMargin=0.75 * inch,
    )
    styles = _styles()
    elements = []
    elements.extend(_header_block(styles, data.get("project", {})))

    order_list = build_order_list(data)

    if not order_list["sections"]:
        elements.append(Spacer(1, 0.2 * inch))
        elements.append(Paragraph("No materials extracted for this project.", styles["body"]))
        doc.build(elements)
        return

    for section in order_list["sections"]:
        elements.append(Spacer(1, 0.15 * inch))
        elements.append(_section_table(section, styles))

    elements.append(Spacer(1, 0.2 * inch))
    elements.append(Paragraph(f"BOARD FTG TOTAL: {order_list['board_ftg_total']:,}", styles["label"]))
    elements.append(Paragraph(f"SQUARE FTG TOTAL: {order_list['square_ftg_total']:,}", styles["label"]))
    elements.append(Spacer(1, 0.1 * inch))
    elements.append(Paragraph(_GRADE_DISCLAIMER, styles["body"]))
    if any(line.get("estimated") for section in order_list["sections"] for line in section["lines"]):
        elements.append(Paragraph(_ESTIMATE_DISCLAIMER, styles["body"]))

    doc.build(elements)
