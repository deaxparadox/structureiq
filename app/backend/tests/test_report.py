from app.report.generator import generate_report


def test_generate_report_creates_pdf(tmp_path):
    sample_data = {
        "project": {
            "name": "Test Residence",
            "address": "123 Main St, Los Angeles, CA",
            "architect": "Arch Co",
            "structural_engineer": "SE Inc",
            "total_sqft": 3500,
            "sheet_list": [{"sheet_no": "S0.1", "title": "General Notes"}],
        },
        "foundation": {
            "footing_types": [{"type": "Continuous", "width_in": 24, "depth_in": 12, "linear_feet": 120}],
            "concrete_cubic_yards": 15,
            "rebar": [{"size": "#4", "spacing_in": 12, "linear_feet": 480, "qty_pieces": 0}],
            "anchor_bolts": {"size": "5/8\"", "spacing_in": 48, "qty": 30},
            "hold_downs": [{"model": "HDU5", "qty": 4}],
        },
        "simpson_hardware": [
            {"model": "HDU5", "qty": 4},
            {"model": "LUS26", "qty": 12},
        ],
        "framing_details": [
            {"description": "beam to post connection", "hardware": "LCE4", "lumber_sizes": ["4x6"]},
        ],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "waste_factors": {},
        "notes": [],
    }

    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    assert output_path.exists()
    assert output_path.stat().st_size > 1000
    content = output_path.read_bytes()
    assert content[:4] == b"%PDF"


def test_generate_report_renders_calculated_hardware_section(tmp_path):
    sample_data = {
        "project": {"name": "Test Residence", "address": "123 Main St", "total_sqft": 2000},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {
            "total_sqft": 2000,
            "estimated": True,
            "floor_framing": [],
            "wall_framing": [],
            "plywood": [],
            "hardware": [
                {"hanger": "LUS", "size": "2x6", "spacing_in": 16,
                 "base_qty": 85, "waste_pct": 15, "estimated_qty": 98,
                 "estimated": True, "note": "estimated from 2000 sqft @ 16\" O.C., 2 ends/member (floor)"},
            ],
        },
        "waste_factors": {},
        "notes": [],
    }

    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    assert output_path.exists()
    content = output_path.read_bytes()
    assert content[:4] == b"%PDF"

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    # The hanger model from the fixture's "hardware" (calculated) row must
    # actually render — this is what catches the section silently failing
    # to appear, which a bare "%PDF" magic-bytes check cannot.
    assert "LUS" in full_text


def test_generate_report_renders_dwg_holdowns_section(tmp_path):
    sample_data = {
        "project": {"name": "508 Via De La Paz", "address": "508 Via De La Paz", "total_sqft": 0},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        "dwg_holdowns": [{"model": "HDU11", "qty": 4}, {"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}],
        "waste_factors": {},
        "notes": [],
    }
    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "HDU2" in full_text and "22" in full_text
    # The explicit present-but-empty `quantities` stub must suppress
    # generate_report()'s sqft-based fallback estimate (irrelevant to a DWG
    # takeoff with total_sqft=0) -- this is Review Focus item 4.
    assert "Preliminary Quantities" not in full_text


def test_generate_report_renders_dwg_warnings_for_undetermined_markers(tmp_path):
    """A nonzero marker count that couldn't be typed by model (dwg_holdowns
    empty, dwg_warnings set) must still show up in the report -- it is not
    the same as a verified zero and must not render as a blank section."""
    sample_data = {
        "project": {"name": "Test", "address": "Test", "total_sqft": 0},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        "dwg_holdowns": [],
        "dwg_warnings": ["no HOLDOWN legend text found -- cannot separate legend icon(s) from field markers (up to 7 marker(s), includes legend icon, model undetermined)"],
        "waste_factors": {},
        "notes": [],
    }
    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "up to 7 marker(s)" in full_text
    assert "Holdown Takeoff" in full_text


def test_generate_report_renders_shear_wall_lf(tmp_path):
    sample_data = {
        "project": {"name": "Test", "address": "Test", "total_sqft": 0},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        "dwg_holdowns": [],
        "dwg_shear_wall_lf": {"total_lf": 805.0, "segment_count": 41, "estimated": False, "warning": None},
        "waste_factors": {},
        "notes": [],
    }
    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "Shear Wall Linear Footage" in full_text
    assert "805.0 LF" in full_text
    assert "41 segment(s)" in full_text


def test_generate_report_shear_wall_warning_not_mixed_into_holdown_section(tmp_path):
    """A shear-wall-only warning must render under the Shear Wall section, not get
    mislabeled as a holdown finding when there's no actual holdown note alongside it."""
    sample_data = {
        "project": {"name": "Test", "address": "Test", "total_sqft": 0},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        "dwg_holdowns": [],
        "dwg_shear_wall_lf": {
            "total_lf": 0.0, "segment_count": 0, "estimated": False,
            "warning": "no parseable SHEAR-TEXT LEN values found -- check LEN attribute format",
        },
        "waste_factors": {},
        "notes": [],
    }
    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "Shear Wall Linear Footage" in full_text
    assert "no parseable SHEAR-TEXT LEN values found" in full_text
    assert "Holdown Takeoff" not in full_text


def test_generate_report_dwg_holdowns_caption_states_precedence_over_pdf_estimate(tmp_path):
    sample_data = {
        "project": {"name": "Test", "address": "Test", "total_sqft": 0},
        "foundation": {},
        "simpson_hardware": [{"model": "HDU2", "qty": 20}],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        "dwg_holdowns": [{"model": "HDU2", "qty": 22}],
        "waste_factors": {},
        "notes": [],
    }
    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "supersede any Simpson HDU estimate" in full_text
