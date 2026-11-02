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
    """Mirrors 508 Via De La Paz: 1 legend example per shape (close to the
    legend text), N field markers per shape (far from it) -- field counts,
    not raw counts, must come out per model."""
    circles = [(5, 5)] + [(1000 + i * 20, 1000) for i in range(22)]
    hexes = [(6, 4)] + [(2000 + i * 20, 2000) for i in range(8)]
    inserts = [(4, 6)] + [(3000 + i * 20, 3000) for i in range(4)]
    legend_texts = [
        (0, 2, "DENOTES SIMP. HDU2 HOLDOWN"),
        (0, -2, "DENOTES SIMP. HDU4 HOLDOWN"),
        (0, 4, "DENOTES SIMP. HDU11 HOLDOWN"),
    ]
    doc = _doc_with_shapes(circles, hexes, inserts, legend_texts)
    result = count_holdown_markers(doc)
    assert result["by_model"] == {"HDU2": 22, "HDU4": 8, "HDU11": 4}
    assert result["total"] == 34
    assert result["estimated"] is False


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


def _doc_with_shear_walls(segments, insunits=1):
    """segments: list of lists of (x, y) vertices, one LWPOLYLINE each, on S-SHEAR-WALL."""
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = insunits
    doc.layers.add("S-SHEAR-WALL")
    msp = doc.modelspace()
    for pts in segments:
        msp.add_lwpolyline(pts, dxfattribs={"layer": "S-SHEAR-WALL"})
    return doc


def test_shear_wall_lf_sums_segments_converted_to_feet():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    # two straight segments: 120in (10ft) and 240in (20ft)
    doc = _doc_with_shear_walls([[(0, 0), (120, 0)], [(0, 100), (240, 100)]], insunits=1)
    result = analyze_shear_wall_lf(doc)
    assert result == {"total_lf": 30.0, "segment_count": 2, "estimated": False, "warning": None}


def test_shear_wall_lf_ignores_other_layers():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_walls([[(0, 0), (120, 0)]], insunits=1)
    doc.modelspace().add_lwpolyline([(0, 0), (1200, 0)], dxfattribs={"layer": "WALLS"})
    result = analyze_shear_wall_lf(doc)
    assert result["segment_count"] == 1
    assert result["total_lf"] == 10.0


def test_shear_wall_lf_no_layer_entities_is_zero():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 1
    result = analyze_shear_wall_lf(doc)
    assert result == {"total_lf": 0.0, "segment_count": 0, "estimated": False, "warning": None}


def test_shear_wall_lf_unrecognized_insunits_warns_instead_of_guessing():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_walls([[(0, 0), (120, 0)]], insunits=0)  # 0 = unitless/unspecified
    result = analyze_shear_wall_lf(doc)
    assert result["total_lf"] is None
    assert result["segment_count"] == 1
    assert "INSUNITS" in result["warning"]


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
