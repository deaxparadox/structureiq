import fitz

from app.report.order_list_generator import _subtotal_display, generate_order_list_report


def test_subtotal_display_blank_when_section_has_no_footage():
    # Found during Task 6 real-data validation: a hardware-only section (no
    # lumber/plywood lines) showed "0" in its subtotal row, which reads as a
    # real (wrong-looking) figure rather than "not applicable."
    assert _subtotal_display(0, 0) == ""


def test_subtotal_display_shows_whichever_is_nonzero():
    assert _subtotal_display(1500, 0) == "1,500"
    assert _subtotal_display(0, 320) == "320"


def test_generate_order_list_report_creates_pdf(tmp_path):
    data = {
        "project": {"name": "Test Residence", "total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    assert output_path.exists()
    assert output_path.read_bytes()[:4] == b"%PDF"


def test_generate_order_list_report_renders_real_line_items(tmp_path):
    data = {
        "project": {"name": "Test", "total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []},
        "floor_framing": {"joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
                          "beams": [], "posts": []},
        "hardware_by_phase": {"foundation": [{"model": "HDUE3-SDS3", "qty": 11}],
                              "floor_framing": [], "wall_framing": [], "roof_framing": [], "general": []},
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "2 X 10" in full_text
    assert "SST: HDUE3-SDS3" in full_text


def test_generate_order_list_report_marks_estimated_lines_in_pdf(tmp_path):
    # Critical 1 (final review): an estimated line (e.g. CA-default wall studs
    # derived from sqft, not a real extracted count) must be visibly marked in
    # the rendered PDF, not just carried internally -- otherwise it reads as a
    # confirmed order quantity (Rule 5). Mirrors the existing report's own
    # "* AI-estimated..." disclaimer pattern (generator.py).
    data = {
        "project": {"name": "Test", "total_sqft": 2000},
        "lumber_specs": [], "foundation": {},
        "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    # Wall studs here are always CA-default sqft estimates (no real extraction
    # in this fixture) -- the qty cell must carry a visible estimate marker.
    assert "*" in full_text
    assert "estimated" in full_text.lower()


def test_generate_order_list_report_wraps_long_description_instead_of_overflowing(tmp_path):
    # Real case found via live VPS validation (Woodlane Court): a real long
    # plywood description (plan-extracted grade/type text) rendered as a
    # plain unwrapped string cell and visually bled into the FOOTAGE column.
    # docs/pipeline-findings.md §50.
    long_grade = "T&G STURD-I-FLOOR EXPOSURE 1 WOOD STRUCTURAL PANEL PSR 48/24"
    data = {
        "project": {"name": "Test", "total_sqft": 2000},
        "lumber_specs": [], "foundation": {},
        "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
        "quantities": {
            "floor_framing": [], "wall_framing": [], "beams": [], "rafters": [],
            "plywood": [{
                "description": f'Subfloor (3/4" {long_grade})',
                "size": "4x8", "estimated_qty": 69, "estimated": True,
            }],
            "hardware": [],
        },
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    normalized = " ".join(full_text.split())
    assert normalized.count(long_grade) == 1


def test_generate_order_list_report_shows_grand_totals(tmp_path):
    data = {
        "project": {"name": "Test", "total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []},
        "floor_framing": {"joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
                          "beams": [], "posts": []},
        "hardware_by_phase": {"foundation": [{"model": "HDUE3-SDS3", "qty": 11}],
                              "floor_framing": [], "wall_framing": [], "roof_framing": [], "general": []},
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "BOARD FTG TOTAL" in full_text


def test_generate_order_list_report_handles_empty_input(tmp_path):
    data = {"project": {}, "lumber_specs": [], "hardware_by_phase": {}}
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))  # must not raise
    assert output_path.read_bytes()[:4] == b"%PDF"


def test_generate_order_list_report_shows_no_materials_message_when_sections_empty(tmp_path):
    # NOTE (ruling, see ledger Task 3): real input can't actually produce zero
    # sections (Task 2's ruling -- estimate_quantities() always synthesizes
    # CA-default wall/plywood lines), so test_generate_order_list_report_handles_empty_input
    # never exercises the "No materials extracted" branch written in Step 3.
    # Patching build_order_list is the only way to prove that branch actually
    # works rather than leaving it unverified dead code.
    from unittest.mock import patch

    with patch("app.report.order_list_generator.build_order_list",
               return_value={"sections": [], "board_ftg_total": 0, "square_ftg_total": 0}):
        output_path = tmp_path / "order_list.pdf"
        generate_order_list_report({"project": {}}, str(output_path))

    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "No materials extracted" in full_text
