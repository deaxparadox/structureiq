from app.pipeline.order_list import _board_footage, _project_grade_description, _round_to_stock_length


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
