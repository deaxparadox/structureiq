import ezdxf

from app.pipeline.cad_dwg import count_holdown_markers


def _doc_with_circles(circles: list[tuple[float, float, float]], texts: list[tuple[float, float, str]] = ()):
    """circles: list of (x, y, radius) on layer HOLDOWN. texts: (x, y, content)."""
    doc = ezdxf.new()
    doc.layers.add("HOLDOWN")
    msp = doc.modelspace()
    for x, y, r in circles:
        msp.add_circle((x, y), r, dxfattribs={"layer": "HOLDOWN"})
    for x, y, content in texts:
        msp.add_text(content, dxfattribs={"insert": (x, y)})
    return doc


def test_majority_radius_bucket_is_the_real_count():
    """Mirrors both real files tested: 1 legend icon at a distinct (larger)
    radius, N field markers at a smaller shared radius -- field bucket wins."""
    circles = [(0, 0, 3.33)] + [(i * 50, i * 50, 2.33) for i in range(8)]
    doc = _doc_with_circles(circles)
    result = count_holdown_markers(doc)
    assert result == {"total": 8, "layer": "HOLDOWN", "legend_icon_excluded": True, "estimated": False}


def test_single_circle_near_holdown_legend_text_is_zero_real_holdowns():
    doc = _doc_with_circles(
        circles=[(0, 0, 3.33)],
        texts=[(10, 10, "DENOTES SIMP. HDU2 HOLDOWN")],
    )
    result = count_holdown_markers(doc)
    assert result == {"total": 0, "layer": "HOLDOWN", "legend_icon_excluded": True, "estimated": False}


def test_single_circle_far_from_any_legend_text_counts_as_one_real_holdown():
    doc = _doc_with_circles(
        circles=[(0, 0, 3.33)],
        texts=[(5000, 5000, "DENOTES SIMP. HDU2 HOLDOWN")],
    )
    result = count_holdown_markers(doc)
    assert result == {"total": 1, "layer": "HOLDOWN", "legend_icon_excluded": False, "estimated": False}


def test_no_holdown_layer_circles_is_zero():
    doc = ezdxf.new()
    result = count_holdown_markers(doc)
    assert result == {"total": 0, "layer": "HOLDOWN", "legend_icon_excluded": False, "estimated": False}
