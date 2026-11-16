import fitz

from app.pipeline.symbol_legend import (
    _LEGEND_PATTERN,
    _rects_overlap,
    _scan_for_signature,
    _signature,
    _union_rect,
    extract_symbol_legend_counts,
)


# ── Pure helpers ──────────────────────────────────────────────────────────

def test_legend_pattern_matches_the_contracted_holdown_spelling():
    # Regression: "HOLD" + "OWN" (single D) is the common real spelling --
    # a naive HOLD[\s-]?DOWN pattern assumes a doubled D and matches nothing.
    m = _LEGEND_PATTERN.search("DENOTES SIMP. HDU2 HOLDOWN")
    assert m is not None
    assert m.group(1) == "HDU2"


def test_legend_pattern_matches_hold_dash_down_variant():
    m = _LEGEND_PATTERN.search("DENOTES HDU4 HOLD-DOWN")
    assert m.group(1) == "HDU4"


def test_legend_pattern_matches_without_simp_prefix():
    m = _LEGEND_PATTERN.search("DENOTES HDU8 HOLD DOWN")
    assert m.group(1) == "HDU8"


def test_legend_pattern_ignores_unrelated_text():
    assert _LEGEND_PATTERN.search("DENOTES 4X4 POST U.N.O.") is None


def test_rects_overlap_true_when_touching_within_pad():
    r1 = fitz.Rect(0, 0, 10, 10)
    r2 = fitz.Rect(10.5, 0, 20, 10)
    assert _rects_overlap(r1, r2, pad=1.0)
    assert not _rects_overlap(r1, r2, pad=0.0)


def test_union_rect_spans_all_items():
    items = [{"rect": fitz.Rect(0, 0, 5, 5)}, {"rect": fitz.Rect(10, 10, 15, 15)}]
    u = _union_rect(items)
    assert (u.x0, u.y0, u.x1, u.y1) == (0, 0, 15, 15)


def _item(kind, ops, rect):
    return {"type": kind, "items": [(op, None, None) for op in ops], "rect": rect}


def test_signature_curve_stroke_detected():
    group = [_item("s", ["c", "c", "c", "c"], fitz.Rect(0, 0, 10, 10))]
    sig = _signature(group)
    assert sig["kind"] == "curve_stroke"
    assert sig["point_count"] == 4


def test_signature_line_stroke_detected():
    group = [_item("s", ["l", "l", "l", "l", "l"], fitz.Rect(0, 0, 10, 9))]
    sig = _signature(group)
    assert sig["kind"] == "line_stroke"
    assert sig["point_count"] == 5


def test_signature_fill_only_when_no_stroke_present():
    group = [_item("fs", ["l"] * 6, fitz.Rect(0, 0, 9, 14))]
    sig = _signature(group)
    assert sig["kind"] == "fill_only"
    assert sig["piece_count"] == 1


def test_signature_mixed_ops_stroke_is_rejected():
    # Neither pure curve nor pure line -- not a shape this module recognises.
    group = [_item("s", ["l", "c", "l"], fitz.Rect(0, 0, 10, 10))]
    assert _signature(group) is None


def test_scan_for_signature_curve_stroke_matches_real_instances():
    ref = _item("s", ["c", "c", "c", "c"], fitz.Rect(0, 0, 10, 10))
    ref_fill = _item("fs", ["l"] * 6, fitz.Rect(0, 0, 10, 10))
    sig = _signature([ref, ref_fill])

    real1 = _item("s", ["c", "c", "c", "c"], fitz.Rect(100, 100, 109, 109))
    real1_fill = _item("fs", ["l"] * 6, fitz.Rect(100, 100, 109, 109))
    real2 = _item("s", ["c", "c", "c", "c"], fitz.Rect(200, 200, 208, 208))
    real2_fill = _item("fs", ["l"] * 6, fitz.Rect(200, 200, 208, 208))
    all_drawings = [ref, ref_fill, real1, real1_fill, real2, real2_fill]

    instances = _scan_for_signature(all_drawings, sig, [ref["rect"]])
    assert len(instances) == 2


def test_scan_for_signature_excludes_mismatched_point_count():
    # A stroke with a different point count is a different shape entirely
    # (confirmed real false-positive class: unrelated "SECTION" cut markers
    # sharing the same op-kind but a different point count).
    ref = _item("s", ["l"] * 5, fitz.Rect(0, 0, 10, 9))
    sig = _signature([ref])
    other_shape = _item("s", ["l"] * 4, fitz.Rect(50, 50, 60, 59))
    instances = _scan_for_signature([ref, other_shape], sig, [ref["rect"]])
    assert instances == []


def test_scan_for_signature_fill_only_single_piece_matches_by_area():
    ref = _item("fs", ["l"] * 6, fitz.Rect(0, 0, 9, 14))
    sig = _signature([ref])
    real = _item("fs", ["l"] * 6, fitz.Rect(100, 100, 110, 114))  # similar area
    too_big = _item("fs", ["l"] * 6, fitz.Rect(200, 200, 260, 300))  # way bigger
    instances = _scan_for_signature([ref, real, too_big], sig, [ref["rect"]])
    assert len(instances) == 1


def test_scan_for_signature_clusters_multi_piece_fill_icon():
    # Reference: a 3-piece icon (e.g. a simplified star) in a tight cluster.
    ref_pieces = [
        _item("fs", ["l"] * 6, fitz.Rect(0, 0, 4, 4)),
        _item("fs", ["l"] * 6, fitz.Rect(3, 0, 7, 4)),
        _item("fs", ["l"] * 6, fitz.Rect(0, 3, 4, 7)),
    ]
    sig = _signature(ref_pieces)
    assert sig["kind"] == "fill_only" and sig["piece_count"] == 3

    # One real instance: same 3-piece cluster shape, elsewhere on the page.
    real_pieces = [
        _item("fs", ["l"] * 6, fitz.Rect(100, 100, 104, 104)),
        _item("fs", ["l"] * 6, fitz.Rect(103, 100, 107, 104)),
        _item("fs", ["l"] * 6, fitz.Rect(100, 103, 104, 107)),
    ]
    all_drawings = ref_pieces + real_pieces
    instances = _scan_for_signature(all_drawings, sig, [_union_rect(ref_pieces)])
    assert len(instances) == 1


# ── End-to-end (synthetic PDF, built with fitz's own drawing API) ─────────

def _draw_icon(page, shape_kind, x, y):
    shape = page.new_shape()
    if shape_kind == "circle":
        shape.draw_circle((x, y), 4)
    else:  # "square" -- a visibly different icon shape (different point count)
        shape.draw_rect(fitz.Rect(x - 4, y - 4, x + 4, y + 4))
    shape.finish(color=(0, 0, 0), fill=(0, 0, 0))
    shape.commit()


def _build_pdf(path, legend_rows, field_instances_by_model):
    """legend_rows: [(model, shape_kind, (x, y))] -- one small filled icon +
    its "DENOTES SIMP. <model> HOLDOWN" label, laid out left-to-right so
    each row's icon sits unambiguously before its own label.
    field_instances_by_model: {model: (shape_kind, [(x, y), ...])} -- real
    plan locations, far from the legend, using that model's own icon shape."""
    doc = fitz.open()
    page = doc.new_page(width=800, height=600)
    for model, shape_kind, (ix, iy) in legend_rows:
        _draw_icon(page, shape_kind, ix, iy)
        page.insert_text((ix + 15, iy + 3), f"DENOTES SIMP. {model} HOLDOWN", fontsize=8)
    for model, (shape_kind, positions) in field_instances_by_model.items():
        for (x, y) in positions:
            _draw_icon(page, shape_kind, x, y)
    doc.save(path)
    doc.close()


def test_extract_symbol_legend_counts_end_to_end(tmp_path):
    pdf_path = str(tmp_path / "synthetic.pdf")
    _build_pdf(
        pdf_path,
        legend_rows=[("HDU2", "circle", (50, 500))],
        field_instances_by_model={"HDU2": ("circle", [(100, 100), (300, 150), (500, 200)])},
    )
    result = extract_symbol_legend_counts(pdf_path, [0])
    assert result == {"HDU2": {"qty": 3, "qty_source": "pdf_symbol_vector", "estimated": True}}


def test_extract_symbol_legend_counts_two_models_dont_cross_contaminate(tmp_path):
    pdf_path = str(tmp_path / "synthetic2.pdf")
    _build_pdf(
        pdf_path,
        legend_rows=[("HDU2", "circle", (50, 500)), ("HDU4", "square", (50, 520))],
        field_instances_by_model={
            "HDU2": ("circle", [(100, 100), (300, 150)]),
            "HDU4": ("square", [(600, 300), (650, 350), (700, 400)]),
        },
    )
    result = extract_symbol_legend_counts(pdf_path, [0])
    assert result["HDU2"]["qty"] == 2
    assert result["HDU4"]["qty"] == 3


def test_extract_symbol_legend_counts_returns_empty_without_a_legend(tmp_path):
    pdf_path = str(tmp_path / "no_legend.pdf")
    doc = fitz.open()
    page = doc.new_page(width=800, height=600)
    page.insert_text((50, 50), "FOUNDATION PLAN -- NO LEGEND HERE")
    doc.save(pdf_path)
    doc.close()
    assert extract_symbol_legend_counts(pdf_path, [0]) == {}


def test_extract_symbol_legend_counts_bad_path_returns_empty():
    assert extract_symbol_legend_counts("/no/such/file.pdf", [0]) == {}
