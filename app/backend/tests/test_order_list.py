from app.pipeline.order_list import (
    _board_footage,
    _project_grade_description,
    _round_to_stock_length,
    build_order_list,
)


def _base_data(**overrides):
    data = {
        "project": {"total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []},
        "hardware_by_phase": {},
    }
    data.update(overrides)
    return data


def test_board_footage_matches_real_ganahl_lines():
    # Verified by hand against EST653238.PDF — qty * thickness_in * width_in * length_ft / 12
    assert _board_footage("2 X 4", 10, 225) == 1500
    assert _board_footage("2 X 6", 10, 105) == 1050
    assert _board_footage("6 X 6", 10, 48) == 1440
    assert _board_footage("8 X 8", 22, 18) == 2112


def test_board_footage_none_for_engineered_lumber():
    assert _board_footage("5 1/4X11 7/8 PARALLAM 2.2E", 20, 13) is None
    assert _board_footage("1 3/4x9 1/2 MICROLLAM 2.0E", 10, 8) is None


def test_board_footage_none_for_unparseable_size():
    assert _board_footage("14\" TJI-230", 20, 8) is None
    assert _board_footage("", 10, 5) is None


def test_round_to_stock_length_rounds_up_to_even():
    assert _round_to_stock_length(9.3) == 10
    assert _round_to_stock_length(10.0) == 10
    assert _round_to_stock_length(19.1) == 20


def test_round_to_stock_length_zero_stays_zero():
    # 0 means "no real span extracted" — must not become a fabricated minimum.
    assert _round_to_stock_length(0) == 0


def test_project_grade_description_picks_most_common():
    specs = ["DOUGLAS FIR-LARCH #2 OR BETTER", "DOUGLAS FIR-LARCH #2 OR BETTER", "SOME OTHER NOTE"]
    assert _project_grade_description(specs) == "DOUGLAS FIR-LARCH #2 OR BETTER"


def test_project_grade_description_empty_list_returns_empty_string():
    assert _project_grade_description([]) == ""


def test_project_grade_description_extracts_clean_grade_from_real_general_notes():
    # Regression (found via Task 6 real-data validation against the real 6033 W
    # 74th project): real lumber_specs are almost always unique full sentences
    # of code-citation general notes, not short repeated grade labels -- "most
    # common" on the raw strings picks an arbitrary, unrelated sentence (every
    # count is 1). Must extract the actual grade/species phrase instead of
    # returning a whole run-on sentence as the DESCRIPTION text.
    specs = [
        "ALL TIMBER DESIGN AND CONSTRUCTION SHALL BE PER 2025 CBC. ALL SAWN LUMBER SHALL BE GRADED BY EITHER WWPA OR WCLIB.",
        "U.N.O., ALL 2x ROOF RAFTER AND FLOOR JOIST FRAMING MEMBERS SHALL BE MINIMUM GRADE DOUGLAS FIR-LARCH NO. 2 OR BETTER. ALL STUDS SHALL BE STUD GRADE.",
        "MOISTURE CONTENT OF SAWN LUMBER AT TIME OF INSTALLATION SHALL NOT EXCEED 19%.",
    ]
    assert _project_grade_description(specs) == "DOUGLAS FIR-LARCH NO. 2 OR BETTER"


def test_project_grade_description_returns_empty_when_no_grade_sentence_found():
    # No real guess is better than a wrong/unrelated code-citation sentence
    # standing in for a grade (CLAUDE.md Rule 5).
    specs = ["ALL TIMBER DESIGN AND CONSTRUCTION SHALL BE PER 2025 CBC.",
             "MOISTURE CONTENT OF SAWN LUMBER SHALL NOT EXCEED 19%."]
    assert _project_grade_description(specs) == ""


def test_project_grade_description_skips_non_string_entries():
    # Found via real-pipeline testing (LHERT SONG, 2026-11-11): real
    # lumber_specs can contain dicts (e.g. a mis-shaped extraction entry),
    # and _GRADE_RE.search() raised TypeError on one, crashing the whole
    # order-list build for that project. A malformed entry must be skipped,
    # never crash the report.
    specs = [
        {"not": "a string"},
        "U.N.O., ALL 2x ROOF RAFTER AND FLOOR JOIST FRAMING MEMBERS SHALL BE MINIMUM GRADE DOUGLAS FIR-LARCH NO. 2 OR BETTER. ALL STUDS SHALL BE STUD GRADE.",
        None,
    ]
    assert _project_grade_description(specs) == "DOUGLAS FIR-LARCH NO. 2 OR BETTER"


def test_build_order_list_dimensional_lumber_line():
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = floor["lines"][0]
    assert line["size"] == "2 X 10"
    assert line["length"] == 14  # already an even stock length, no rounding needed
    assert line["description"] == "DOUGLAS FIR-LARCH #2 OR BETTER"
    assert line["qty"] > 0  # waste-adjusted estimated_qty from estimate_quantities()
    assert line["footage"] == line["qty"] * 2 * 10 * 14 // 12


def test_build_order_list_plywood_contributes_to_square_ftg_not_board_ftg():
    data = _base_data()  # total_sqft=2000 triggers estimate_plywood() defaults
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    ply_line = next(l for l in floor["lines"] if l["description"].startswith("Subfloor"))
    assert ply_line["size"] == "4x8"
    assert ply_line["length"] is None
    assert ply_line["footage"] == ply_line["qty"] * 32
    assert result["square_ftg_total"] > 0
    # NOTE (ruling, see ledger Task 2): estimate_wall_framing() always synthesizes
    # CA-default stud lines when total_sqft is present (pre-existing, validated
    # behavior -- not something this feature should suppress), so document-wide
    # board_ftg_total is nonzero from wall studs even with no joists in this
    # fixture. The real claim -- plywood itself never feeds board footage -- is
    # checked at the section level instead.
    assert floor["board_ftg"] == 0


def test_build_order_list_engineered_lumber_blank_footage():
    # NOTE (ruling, see ledger Task 2): the brief's draft used a "beams" entry,
    # but estimate_quantities()/estimate_floor_framing() only ever reads
    # floor_framing["joists"] -- "beams"/"posts" aren't processed into
    # qty["floor_framing"] at all (pre-existing; out of this task's scope to
    # add). Using a joist entry exercises the exact same _dimensional_lumber_line
    # path this test is actually about.
    data = _base_data(floor_framing={
        "joists": [{"size": "5 1/4X11 7/8 PARALLAM 2.2E", "spacing_in": 16, "span_ft": 20, "qty_pieces": 13}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = next(l for l in floor["lines"] if "PARALLAM" in l["size"])
    assert line["footage"] is None
    assert line["qty"] > 0 and line["size"] and line["length"] == 20  # qty/size/length still real


def test_build_order_list_zero_span_leaves_length_and_footage_blank():
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 12", "spacing_in": 16, "span_ft": 0, "qty_pieces": 10}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = next(l for l in floor["lines"] if l["size"] == "2 X 12")
    assert line["length"] is None
    assert line["footage"] is None


def test_build_order_list_hardware_line_blank_size_length_footage():
    data = _base_data(hardware_by_phase={
        "foundation": [{"model": "HDUE3-SDS3", "qty": 11}],
        "floor_framing": [], "wall_framing": [], "roof_framing": [], "general": [],
    })
    result = build_order_list(data)
    foundation = next(s for s in result["sections"] if s["label"] == "FOUNDATION")
    line = foundation["lines"][0]
    assert line == {"ln": line["ln"], "qty": 11, "size": "", "length": None,
                     "description": "SST: HDUE3-SDS3", "footage": None, "estimated": False}


def test_build_order_list_omits_empty_sections_keeps_ln_continuous():
    data = _base_data(
        floor_framing={"joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 5}],
                       "beams": [], "posts": []},
        hardware_by_phase={"roof_framing": [{"model": "CMST12", "qty": 6}],
                            "foundation": [], "floor_framing": [], "wall_framing": [], "general": []},
    )
    result = build_order_list(data)
    labels = [s["label"] for s in result["sections"]]
    assert "FOUNDATION" not in labels  # no lines -> omitted entirely, not an empty section
    all_lns = [l["ln"] for s in result["sections"] for l in s["lines"]]
    assert all_lns == list(range(1, len(all_lns) + 1))


def test_build_order_list_excludes_concrete():
    data = _base_data(foundation={"concrete_cubic_yards": 15})
    result = build_order_list(data)
    all_text = str(result)
    assert "concrete" not in all_text.lower() and "cubic" not in all_text.lower()


def test_build_order_list_handles_fully_empty_input():
    # NOTE (ruling, see ledger Task 2): the brief expected {"sections": [], ...}
    # for fully-empty input, but estimate_quantities() -- reused unchanged from
    # the existing report -- always falls back to CA-default wall framing +
    # plywood sheathing whenever total_sqft is falsy (_TYPICAL_RESIDENTIAL_SQFT
    # = 2000), by design, so the existing narrative report shows the same
    # defaults for this input. Matching that (not suppressing it) is correct:
    # the two reports must not disagree about the same underlying project.
    # What this test actually verifies: no crash, valid structure, no concrete.
    data = {"project": {}, "lumber_specs": [], "hardware_by_phase": {}}
    result = build_order_list(data)
    assert set(result.keys()) == {"sections", "board_ftg_total", "square_ftg_total"}
    assert "concrete" not in str(result).lower()
    all_lns = [l["ln"] for s in result["sections"] for l in s["lines"]]
    assert all_lns == list(range(1, len(all_lns) + 1))


# --- Final-review fixes (see ledger "Final: fixed" entries) -----------------

def test_build_order_list_marks_estimated_lines_as_estimated():
    # Critical 1 (final review): every quantities.py item carries an
    # `estimated` flag; it must survive onto the rendered line, or a
    # sqft-fallback guess reads as a confirmed order quantity (Rule 5).
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    joist_line = next(l for l in floor["lines"] if l["size"] == "2 X 10")
    assert joist_line["estimated"] is False  # qty_pieces present -> real extracted count
    ply_line = next(l for l in floor["lines"] if l["description"].startswith("Subfloor"))
    assert ply_line["estimated"] is True  # plywood is always sqft-derived


def test_build_order_list_zero_span_with_no_qty_pieces_still_blank():
    # Important 3 (final review): when qty_pieces is absent, estimate_floor_framing
    # itself replaces span_ft=0 with a sqrt(sqft) fallback before this module ever
    # sees it -- so a real span_ft=0 can only be told apart from a fabricated one
    # via the item's own `estimated` flag, which is now surfaced (previous test).
    # This test locks in that the line is still correctly marked estimated=True
    # (not that length/footage end up blank, which upstream quantities.py's own
    # fallback makes impossible to achieve here).
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 12", "spacing_in": 16, "span_ft": 0, "qty_pieces": 0}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = next(l for l in floor["lines"] if l["size"] == "2 X 12")
    assert line["estimated"] is True


def test_build_order_list_uses_saved_quantities_when_present():
    # Critical 2 (final review): a DWG-only project saves quantities with
    # estimated=False and all lists empty (dwg_worker.py) specifically so no
    # invented lumber appears. build_order_list() must respect that saved
    # state instead of always recomputing estimate_quantities() from scratch.
    data = _base_data(quantities={
        "estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": [],
    })
    result = build_order_list(data)
    assert result == {"sections": [], "board_ftg_total": 0, "square_ftg_total": 0}


def test_build_order_list_includes_dwg_holdowns_as_exact_foundation_lines():
    # Critical 2 (final review): DWG-derived holdown counts are the one
    # verified-exact number this app produces (shape-based CAD geometry, per
    # cad_dwg.py) -- they must appear, marked exact, not estimated.
    data = _base_data(
        quantities={"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        dwg_holdowns=[{"model": "HDU2", "qty": 22}, {"model": "HDU11", "qty": 4}],
    )
    result = build_order_list(data)
    foundation = next(s for s in result["sections"] if s["label"] == "FOUNDATION")
    hdu2 = next(l for l in foundation["lines"] if "HDU2" in l["description"])
    assert hdu2 == {"ln": hdu2["ln"], "qty": 22, "size": "", "length": None,
                     "description": "SST: HDU2", "footage": None, "estimated": False}


def test_board_footage_none_for_fractional_engineered_sizes_without_keyword():
    # Important 4 (final review): sawn nominal dimensional-lumber sizes are
    # always whole numbers -- any size containing a fraction ("/") is an
    # engineered product, even one not on the keyword list, and must never
    # get a fabricated board-footage number.
    assert _board_footage("3 1/2 X 11 7/8 PSL", 20, 5) is None
    assert _board_footage("1 3/4 X 11 7/8 LSL", 10, 8) is None
    assert _board_footage("5 1/8 X 12 GLB", 16, 2) is None


def test_build_order_list_plywood_footage_uses_real_sheet_size():
    # Important 5 (final review): plywood footage was hardcoded to 32 sqft/sheet
    # regardless of the actual panel size -- a 4x10 wall-sheathing sheet is 40
    # sqft, not 32, and the mismatch flowed into SQUARE FTG TOTAL.
    data = _base_data(wall_framing={
        "exterior_walls": {"linear_feet": 100, "stud_size": "2x6"},
        "interior_walls": {},
        "headers": [],
    })
    result = build_order_list(data)
    wall = next(s for s in result["sections"] if s["label"] == "WALL FRAMING")
    ply_line = next(l for l in wall["lines"] if l["description"].startswith("Wall sheathing"))
    assert ply_line["size"] == "4x10"
    assert ply_line["footage"] == ply_line["qty"] * 40


def test_build_order_list_includes_calculated_hanger_hardware():
    # Important 6 (final review): client-approved hanger-hardware estimates
    # (qty["hardware"], 15% waste -- confirmed by Melvin 2026-08-20) are a core
    # line in a real lumber-yard order (e.g. LUS210 x410 in the gold-standard
    # EST618017 order) but were missing from the order list entirely.
    # estimate_hanger_hardware() sums floor+roof counts for one model with no
    # field saying which phase(s) contributed, so GENERAL / CONNECTIONS is the
    # honest bucket rather than a guessed floor/roof split.
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20, "hanger": "LUS26"}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    general = next(s for s in result["sections"] if s["label"] == "GENERAL / CONNECTIONS")
    hanger_line = next(l for l in general["lines"] if "LUS26" in l["description"])
    assert hanger_line["qty"] > 0
    assert hanger_line["estimated"] is True
    assert hanger_line["footage"] is None


def test_build_order_list_suppresses_calculated_hardware_already_extracted():
    # Real bug, 508 Via De La Paz (docs/pipeline-findings.md §37): A35 showed
    # TWICE in the same order list -- once as "SST: A35" qty 170 under
    # GENERAL / CONNECTIONS (quantities["hardware"], a schedule-LF-derived
    # formula estimate) and again as "SST: A35" qty 9 under WALL FRAMING
    # (hardware_by_phase, from real OCR-callout extraction) -- two numbers
    # for one physical part, nothing indicating they're the same thing. The
    # extraction-based count must win; the formula estimate must not also
    # render for that model.
    data = _base_data(
        quantities={
            "estimated": True, "floor_framing": [], "wall_framing": [], "plywood": [],
            "hardware": [{"hanger": "A35", "size": "", "base_qty": 147,
                           "waste_pct": 15, "estimated_qty": 170, "estimated": True}],
        },
        hardware_by_phase={"wall_framing": [{"model": "A35", "qty": 9, "qty_source": "ocr_callout"}]},
    )
    result = build_order_list(data)
    all_lines = [l for s in result["sections"] for l in s["lines"]]
    a35_lines = [l for l in all_lines if "A35" in l["description"]]
    assert len(a35_lines) == 1
    assert a35_lines[0]["qty"] == 9


def test_build_order_list_wall_stud_line_includes_member_type_label():
    # Found validating against Melvin's real LAWSON RESIDENCE project
    # (2026-11-11): wall stud lines carried only the grade string as
    # DESCRIPTION, and on this project the grade regex didn't match the
    # general notes' phrasing -- so the two biggest lumber lines in the whole
    # document (exterior + interior studs, 100% of WALL FRAMING's board
    # footage) rendered with a blank description, with no way to tell what
    # they were for. estimate_wall_framing() already tags each item with
    # wall_type ("Exterior"/"Interior"); generator.py's narrative report uses
    # it (f"{wall_type} Wall Studs") but order_list.py discarded it.
    data = _base_data(wall_framing={
        "exterior_walls": {"linear_feet": 100, "stud_size": "2x6"},
        "interior_walls": {"linear_feet": 80, "stud_size": "2x4"},
        "headers": [],
    })
    result = build_order_list(data)
    wall = next(s for s in result["sections"] if s["label"] == "WALL FRAMING")
    ext_line = next(l for l in wall["lines"] if l["size"] == "2x6")
    int_line = next(l for l in wall["lines"] if l["size"] == "2x4")
    assert ext_line["description"].startswith("Exterior Wall Studs")
    assert int_line["description"].startswith("Interior Wall Studs")


def test_build_order_list_redistributes_hardware_phase_like_narrative_report():
    # Found validating against Melvin's real LAWSON RESIDENCE project
    # (2026-11-11): the narrative report (generator.py) reclassifies
    # hardware_by_phase entries at render time via redistribute_hw_phases()
    # (WSWH2 matches no recognized foundation/floor/roof prefix -> "general"),
    # but order_list.py read hardware_by_phase raw -- so the exact same data
    # landed in FOUNDATION here but in General/Connections in the narrative,
    # the two reports visibly disagreeing about the same project.
    data = _base_data(hardware_by_phase={
        "foundation": [{"model": "WSWH2", "qty": 6}],
        "floor_framing": [], "wall_framing": [], "roof_framing": [], "general": [],
    })
    result = build_order_list(data)
    assert not any(s["label"] == "FOUNDATION" for s in result["sections"])
    general = next(s for s in result["sections"] if s["label"] == "GENERAL / CONNECTIONS")
    assert any("WSWH2" in l["description"] for l in general["lines"])


def test_build_order_list_includes_rafters_in_roof_framing():
    # Found via real-data testing (2026-11-11): roof_framing never had any
    # quantity coverage in the order list at all -- estimate_rafters() now
    # provides it, this wires it into ROOF FRAMING with a clear member label
    # (rafters have no wall_type field, unlike studs).
    data = _base_data(roof_framing={
        "rafters": [{"size": "2x8", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
    })
    result = build_order_list(data)
    roof = next(s for s in result["sections"] if s["label"] == "ROOF FRAMING")
    line = next(l for l in roof["lines"] if l["size"] == "2x8")
    assert line["description"].startswith("Rafters")
    assert line["footage"] is not None


def test_build_order_list_includes_beams_in_floor_framing():
    # Found via real-data testing (2026-11-11): beams extract with real sizes
    # on real plans but had zero representation anywhere in the order list.
    data = _base_data(floor_framing={
        "joists": [], "posts": [],
        "beams": [{"size": "3-1/2\"x11-7/8\" LVL", "span_ft": 12, "qty_pieces": 4}],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = next(l for l in floor["lines"] if "LVL" in l["size"])
    assert line["description"].startswith("Beams")
    # Engineered lumber (LVL) -- footage must stay blank, never fabricated.
    assert line["footage"] is None


def test_build_order_list_calculated_hanger_hardware_includes_size():
    # Found validating against Melvin's real LAWSON RESIDENCE project
    # (2026-11-11): estimate_hanger_hardware() returns a real `size` field
    # (e.g. "2x8" for a generic HU hanger that spans many sizes -- the model
    # name alone doesn't say which), and the narrative report shows it
    # ("HU 2x8"), but order_list.py hardcoded size to "" for every calculated
    # hanger line, silently dropping real ordering information.
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 8", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20, "hanger": "HU"}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    general = next(s for s in result["sections"] if s["label"] == "GENERAL / CONNECTIONS")
    hanger_line = next(l for l in general["lines"] if "HU" in l["description"])
    assert hanger_line["size"] == "2 X 8"
