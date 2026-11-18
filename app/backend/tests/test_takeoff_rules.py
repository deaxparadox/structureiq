"""Offline tests for the takeoff engine's deterministic parts (no LLM calls)."""
import math
import os

import pytest

from app.takeoff.evaluate import _hw_key, score
from app.takeoff.rules import Line, build_order, norm_size, parse_size, stock_len
from app.takeoff.schema import Fact, ProjectSettings
from app.takeoff.sheet import parse_scale


def F(**kw):
    base = dict(level="1ST FLOOR", page=1, method="measured", evidence="test", confidence=0.8)
    base.update(kw)
    return Fact(**base)


def test_parse_scale():
    assert parse_scale('SCALE :1/4" =1\'-0"') == 18.0
    assert parse_scale('3/16" = 1\'-0"') == 13.5
    assert parse_scale("NOT TO SCALE") is None


def test_sizes():
    assert parse_size("5 1/4x11 7/8") == (5.25, 11.875)
    assert parse_size("5.25X11.25 PSL") == (5.25, 11.25)
    assert norm_size("6x10") == "6 X 10"
    assert stock_len(8.1) == 10 and stock_len(24.5) == 26


def test_psl_rounds_drawn_span_plus_bearing_to_whole_foot():
    # 508 Via: 7x16 ridge 27'-3" -> ordered 28'; 5 1/4 flush beam 8'-7" -> 9'
    lines = build_order([
        F(kind="ridge", size="7x16", material="PSL 2.2E", length_ft=27.25, level="ROOF"),
        F(kind="beam", size="5 1/4x11 1/4", material="PSL 2.2E", length_ft=8.58),
    ], ProjectSettings(levels=["1ST FLOOR", "ROOF"]))
    got = {(l.size, l.length) for l in lines}
    assert ("7x16", "28") in got and ("5 1/4x11 1/4", "9") in got


def test_joists_from_bay_extent_and_spacing():
    # garage: 2-2x10 CJ @16" over a 20' bay -> 32 pcs (matches real order line)
    lines = build_order([F(kind="ceiling_joist", size="2x10", spacing_in=16, extent_ft=20, ply=2, length_ft=19.5, level="GARAGE")],
                        ProjectSettings(levels=["GARAGE"]))
    (ln,) = [l for l in lines if l.category == "ceiling_joist"]
    assert ln.qty == 32 and ln.length == "20" and ln.estimated


def test_walls_become_plates_precut_studs_and_posts_per_holdown():
    lines = build_order([
        F(kind="wall", size="2x6", lf=100, height_ft=10),
        F(kind="holdown", model="HDU8-SDS2.5", qty=2, method="counted", level="1ST FLOOR"),
    ], ProjectSettings(levels=["1ST FLOOR"], plate_height_ft={"1ST FLOOR": 10}))
    cats = {l.category: l for l in lines}
    assert cats["wall_plate"].qty is None and cats["wall_plate"].length == "350"
    assert cats["stud_precut"].size == "2 X 6-116 1/4" and cats["stud_precut"].qty == 75
    assert cats["post"].size == "6 X 6" and cats["post"].qty == 2
    hw = [l for l in lines if l.category == "hardware_holdown"][0]
    assert hw.qty == 2 and not hw.estimated and hw.section == "HARDWARE"


def test_typ_hardware_goes_to_verify_section():
    lines = build_order([F(kind="clip", model="A35", qty=300, method="derived")], ProjectSettings())
    assert lines[0].section == "HARDWARE - TYP. (VERIFY)"


def test_hardware_key_normalisation():
    assert _hw_key("HFX-24X10") == _hw_key("HFX2410 HARDYFRAME PN1-1/8") == "HFX2410"
    assert _hw_key("MST48 12 GA") == "MST48"
    assert _hw_key("SST: HDU2-SDS2.5") == "HDU2"


def test_score_perfect_match():
    truth = [{"section": "1", "qty": "3", "size": "2 X 12", "length": "14", "description": "#2", "footage": "84",
              "footage_unit": "BF", "category": "floor_joist", "_src": "a"}]
    lines = [Line(section="1", qty=3, size="2 X 12", length="14", description="#2", footage=84, category="floor_joist")]
    sc = score(lines, truth)
    assert sc["pieces"]["recall_bf_pct"] == 100.0 and sc["categories"]["floor framing"]["ratio"] == 1.0


PLANS_508 = "/Users/etech/Downloads/508 Via De La Paz---STRUCT 1 Plans.pdf"


@pytest.mark.integration
@pytest.mark.skipif(not os.path.exists(PLANS_508), reason="real plan set not available")
def test_sheet_tools_on_real_plans():
    import pymupdf

    from app.takeoff.tools import ToolBox

    box = ToolBox(pymupdf.open(PLANS_508))
    txt, _ = box.call("member_lengths", {"page": 4, "pattern": r"7\s*x\s*16"})
    assert "27'-" in txt or "28'-" in txt  # 7x16 PSL ridge drawn ~27'-3"
    txt, png = box.call("view", {"page": 3, "x0": 0, "y0": 0, "x1": 800, "y1": 600})
    assert png and png[:4] == b"\x89PNG"


def test_irc_span_check_swaps_reversed_span_and_bay():
    # 2x10 CJ @16 can't span 26' (IRC max ~19.8'); the 13.8' bay width fits -> swapped by the agent
    w = []
    lines = build_order([F(kind="ceiling_joist", size="2x10", spacing_in=16, length_ft=26.2, extent_ft=13.8, level="ROOF")],
                        ProjectSettings(levels=["ROOF"]), w)
    (ln,) = [l for l in lines if l.category == "ceiling_joist"]
    assert ln.length == "16" and ln.qty == math.ceil(26.2 * 12 / 16) + 1
    assert w and "swapped" in w[0]


def test_irc_span_check_flags_without_swapping_when_both_exceed():
    w = []
    build_order([F(kind="floor_joist", size="2x6", spacing_in=16, length_ft=20, extent_ft=20, level="1ST FLOOR")],
                ProjectSettings(levels=["1ST FLOOR"]), w)
    assert w and "verify" in w[0]


def test_unsized_member_is_reported_not_silently_dropped():
    w = []
    build_order([F(kind="beam", mark="B7", size=None, length_ft=12)], ProjectSettings(levels=["1ST FLOOR"]), w)
    assert any("NOT ORDERED" in x and "B7" in x for x in w)
