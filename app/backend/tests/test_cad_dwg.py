import math

import ezdxf

from app.pipeline.cad_dwg import count_holdown_markers

LEGEND_ANCHOR = (0.0, 0.0)


def _hex_points(cx: float, cy: float) -> list[tuple[float, float]]:
    return [
        (cx + (5 if i % 2 == 0 else 3) * math.cos(i * math.pi / 3),
         cy + (5 if i % 2 == 0 else 3) * math.sin(i * math.pi / 3))
        for i in range(6)
    ]


def _doc_with_shapes(circles=(), hexes=(), inserts=(), legend_texts=()):
    """circles/hexes/inserts: list of (x, y) positions on layer HOLDOWN."""
    doc = ezdxf.new()
    doc.layers.add("HOLDOWN")
    if inserts:
        doc.blocks.new("DUMMY")
    msp = doc.modelspace()
    for x, y in circles:
        msp.add_circle((x, y), 2.33, dxfattribs={"layer": "HOLDOWN"})
    for x, y in hexes:
        msp.add_lwpolyline(_hex_points(x, y), dxfattribs={"layer": "HOLDOWN"})
    for x, y in inserts:
        msp.add_blockref("DUMMY", (x, y), dxfattribs={"layer": "HOLDOWN"})
    for x, y, content in legend_texts:
        msp.add_text(content, dxfattribs={"insert": (x, y)})
    return doc


def test_per_shape_breakdown_matches_real_order_pattern():
    """Mirrors 508 Via De La Paz: 1 legend example per shape, placed in the
    same row (same Y) as its own legend text -- same real layout as an
    actual legend table -- N field markers per shape (far from the
    anchor). Field counts, not raw counts, must come out per model, with
    the model name read from THIS file's own legend text, not a hardcoded
    table (see test_shape_to_model_mapping_is_read_per_file_not_hardcoded
    for why that distinction matters)."""
    circles = [(5, 10)] + [(1000 + i * 20, 1000) for i in range(22)]
    hexes = [(6, 0)] + [(2000 + i * 20, 2000) for i in range(8)]
    inserts = [(4, -10)] + [(3000 + i * 20, 3000) for i in range(4)]
    legend_texts = [
        (20, 10, "DENOTES SIMP. HDU2 HOLDOWN"),
        (20, 0, "DENOTES SIMP. HDU4 HOLDOWN"),
        (20, -10, "DENOTES SIMP. HDU11 HOLDOWN"),
    ]
    doc = _doc_with_shapes(circles, hexes, inserts, legend_texts)
    result = count_holdown_markers(doc)
    assert result["by_model"] == {"HDU2": 22, "HDU4": 8, "HDU11": 4}
    assert result["total"] == 34
    assert result["estimated"] is False


def test_shape_to_model_mapping_is_read_per_file_not_hardcoded():
    """Regression (St George, 2026-11-12): a different real project assigns
    a DIFFERENT model to the same hex shape than 508 did (HDU5, not HDU4).
    A hardcoded global shape->model table gets this wrong; the model name
    must come from THIS file's own legend text."""
    circles = [(5, 10)] + [(1000 + i * 20, 1000) for i in range(8)]
    hexes = [(6, 0)] + [(2000 + i * 20, 2000) for i in range(6)]
    legend_texts = [
        (20, 10, "DENOTES SIMP. HDU2 HOLDOWN"),
        (20, 0, "DENOTES SIMP. HDU5 HOLDOWN"),  # not HDU4, unlike 508's legend
    ]
    doc = _doc_with_shapes(circles, hexes, legend_texts=legend_texts)
    result = count_holdown_markers(doc)
    assert result["by_model"] == {"HDU2": 8, "HDU5": 6}


def test_shape_with_no_matching_legend_text_is_excluded_with_a_warning_not_guessed():
    """A shape with real field markers but no legend text this file's own
    legend can resolve to a model (e.g. the legend line doesn't match the
    expected HDU-model pattern) must not silently guess a label or vanish
    without a trace -- excluded from by_model/total, flagged in a warning
    (same discipline as analyze_shear_wall_lf's unparseable-LEN warning)."""
    circles = [(5, 10)] + [(1000 + i * 20, 1000) for i in range(3)]
    hexes = [(6, 0)] + [(2000 + i * 20, 2000) for i in range(5)]
    legend_texts = [
        (20, 10, "DENOTES SIMP. HDU2 HOLDOWN"),
        (20, 0, "DENOTES SOMETHING ELSE HOLDOWN"),  # no HDU-model token to read
    ]
    doc = _doc_with_shapes(circles, hexes, legend_texts=legend_texts)
    result = count_holdown_markers(doc)
    assert result["by_model"] == {"HDU2": 3}
    assert result["total"] == 3
    assert "hex" in result["warning"]


def test_shape_with_only_its_legend_example_counts_zero_field():
    doc = _doc_with_shapes(
        circles=[(5, 5)],
        legend_texts=[(0, 0, "DENOTES SIMP. HDU2 HOLDOWN")],
    )
    result = count_holdown_markers(doc)
    assert result["by_model"] == {}
    assert result["total"] == 0


def test_no_legend_text_returns_unlabeled_raw_total_not_a_guess():
    doc = _doc_with_shapes(circles=[(5, 5), (1000, 1000)])
    result = count_holdown_markers(doc)
    assert result["by_model"] == {}
    assert result["total"] == 2
    assert "note" in result


def test_no_holdown_layer_entities_is_zero():
    doc = ezdxf.new()
    result = count_holdown_markers(doc)
    assert result == {"by_model": {}, "total": 0, "layer": "HOLDOWN", "estimated": False}


def test_holdowns_to_hardware_list_sorts_by_model_name():
    from app.pipeline.cad_dwg import holdowns_to_hardware_list
    result = holdowns_to_hardware_list({"HDU4": 8, "HDU2": 22, "HDU11": 4})
    assert result == [
        {"model": "HDU11", "qty": 4},
        {"model": "HDU2", "qty": 22},
        {"model": "HDU4", "qty": 8},
    ]


def test_holdowns_to_hardware_list_empty_dict_is_empty_list():
    from app.pipeline.cad_dwg import holdowns_to_hardware_list
    assert holdowns_to_hardware_list({}) == []


def _doc_with_shear_text(inserts):
    """inserts: list of (hashtag, len_text) pairs, e.g. ("1", "L=7'-0\"") or ("HFX", "")."""
    doc = ezdxf.new()
    msp = doc.modelspace()
    for block_name in ("SHEAR-TEXT1", "SHEAR-TEXT2", "SHEAR-TEXT3"):
        block = doc.blocks.new(block_name)
        block.add_attdef("##", dxfattribs={"insert": (0, 0)})
        block.add_attdef("LEN", dxfattribs={"insert": (0, -1)})
    for i, (hashtag, len_text) in enumerate(inserts):
        block_name = ("SHEAR-TEXT1", "SHEAR-TEXT2", "SHEAR-TEXT3")[i % 3]
        ins = msp.add_blockref(block_name, (i * 10, 0))
        ins.add_attrib("##", hashtag, (i * 10, 0))
        ins.add_attrib("LEN", len_text, (i * 10, -1))
    return doc


def test_shear_wall_lf_sums_parsed_len_attributes():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_text([("1", "L=7'-0\""), ("1", "L=12'-11\""), ("2", "L=4'-11\"")])
    result = analyze_shear_wall_lf(doc)
    assert result == {"total_lf": 24.8, "segment_count": 3, "estimated": False, "warning": None}


def test_shear_wall_lf_excludes_blank_len_without_counting_as_zero():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_text([("1", "L=10'-0\""), ("HFX", "")])
    result = analyze_shear_wall_lf(doc)
    assert result["total_lf"] == 10.0
    assert result["segment_count"] == 1  # the HFX insert isn't counted, not counted as 0


def test_shear_wall_lf_no_shear_text_inserts_is_zero():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = ezdxf.new()
    result = analyze_shear_wall_lf(doc)
    assert result == {"total_lf": 0.0, "segment_count": 0, "estimated": False, "warning": None}


def test_shear_wall_lf_unparseable_len_warns_instead_of_guessing():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_text([("1", "not a length")])
    result = analyze_shear_wall_lf(doc)
    assert result["total_lf"] == 0.0
    assert result["segment_count"] == 0
    assert result["warning"] is not None


def test_shear_wall_lf_mixed_parseable_and_unparseable_warns_not_silent_undercount():
    """A partial parse failure must still warn -- an otherwise-exact-looking total_lf
    that silently dropped one bad insert would be an unflagged undercount
    (CLAUDE.md rule 5)."""
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_text([("1", "L=7'-0\""), ("1", "garbled"), ("2", "L=4'-11\"")])
    result = analyze_shear_wall_lf(doc)
    assert result["total_lf"] == 11.9  # only the 2 parseable inserts: 84in + 59in = 143in
    assert result["segment_count"] == 2
    assert result["warning"] is not None
    assert "1 SHEAR-TEXT insert" in result["warning"]


def test_analyze_dwg_quantities_converts_once_returns_both(tmp_path, monkeypatch):
    from app.pipeline import cad_dwg
    fake_doc = object()
    monkeypatch.setattr(cad_dwg, "dwg_to_dxf", lambda p, w: tmp_path / "f.dxf")
    monkeypatch.setattr(cad_dwg.ezdxf, "readfile", lambda p: fake_doc)
    monkeypatch.setattr(cad_dwg, "count_holdown_markers", lambda doc: {"by_model": {"HDU2": 1}, "total": 1, "layer": "HOLDOWN", "estimated": False})
    monkeypatch.setattr(cad_dwg, "analyze_shear_wall_lf", lambda doc: {"total_lf": 10.0, "segment_count": 1, "estimated": False, "warning": None})
    result = cad_dwg.analyze_dwg_quantities("fake.dwg", str(tmp_path))
    assert result == {
        "holdowns": {"by_model": {"HDU2": 1}, "total": 1, "layer": "HOLDOWN", "estimated": False},
        "shear_wall": {"total_lf": 10.0, "segment_count": 1, "estimated": False, "warning": None},
    }
