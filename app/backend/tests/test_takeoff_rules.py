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


# ---------------------------------------------------------------- Ganahl format & framing rules (2026-11-21)
from app.takeoff.overrides import Overrides, recompute  # noqa: E402
from app.takeoff.rules import best_cut  # noqa: E402


def _by(lines, **kw):
    return [l for l in lines if all(getattr(l, k) == v for k, v in kw.items())]


def test_sawn_sizes_list_smaller_dimension_first():
    # header schedule '6x4' (2x6 wall) is the 4 X 6 the yard sells (real 508: '4 X 6 16' x2)
    assert norm_size("6x4") == "4 X 6" and norm_size("4x6") == "4 X 6"


def test_long_studs_are_10ft_stock_for_8_to_10ft_walls_and_precuts_are_no2():
    for h in (8, 10):
        lines = build_order([F(kind="wall", size="2x4", lf=100, height_ft=h)], ProjectSettings(levels=["1ST FLOOR"]))
        (long_,) = _by(lines, category="stud_long")
        (pre,) = _by(lines, category="stud_precut")
        assert long_.length == "10"  # kings/trimmers: 10' stock, never 12' (real 508 order)
        assert pre.description == "#2 DF S4S"  # precuts are #2 even in 2x4 ('2 X 4-92 1/4 #2 DF S4S')


def test_drawn_posts_cut_to_stud_height_and_4x6_in_2x6_walls():
    lines = build_order([
        F(kind="wall", size="2x6", lf=120, height_ft=8, exterior=True, level="2ND FLOOR"),
        F(kind="post", mark="4X4 POST", size="4x4", qty=10, method="counted", level="2ND FLOOR"),
        F(kind="post", mark="4X4 KING POST", size="4x4", qty=2, method="counted", level="ROOF"),
    ], ProjectSettings(levels=["2ND FLOOR", "ROOF"], plate_height_ft={"2ND FLOOR": 8}))
    (p,) = _by(lines, category="post", section="2ND FLOOR")
    assert (p.size, p.length, p.qty) == ("4 X 6", "8", 10)  # flush with the 2x6 wall; 8' wall -> 8' post (no bearing)
    assert p.description == "#2 & BTR DF S4S" and p.estimated
    (k,) = _by(lines, category="post", section="ROOF")
    assert k.size == "4 X 4"  # king posts aren't in a wall


def test_foundation_sill_and_holdown_posts_go_on_the_ground_floor_section_sill_first():
    lines = build_order([
        F(kind="wall", size="2x6", lf=100, height_ft=10, exterior=True),
        F(kind="other", mark="SILL", size="2x6", lf=100, level="FOUNDATION"),
        F(kind="holdown", model="HDU2-SDS2.5", qty=4, method="counted", level="FOUNDATION"),
    ], ProjectSettings(levels=["FOUNDATION", "1ST FLOOR"], plate_height_ft={"1ST FLOOR": 10}))
    assert not _by(lines, section="FOUNDATION")
    first = [l for l in lines if l.section == "1ST FLOOR"]
    assert first[0].category == "sill_plate" and first[0].length == "110"
    (post,) = _by(lines, category="post")
    assert (post.section, post.size, post.length, post.qty) == ("1ST FLOOR", "4 X 6", "10", 4)


def test_hardy_frames_get_their_own_sections_and_one_template_each():
    lines = build_order([
        F(kind="shear_panel", model="HFX-24x10", qty=3, method="counted"),
        F(kind="shear_panel", model="HFX-24x8", qty=2, method="counted"),
        F(kind="shear_panel", model="HFX-12x8", qty=2, method="counted", level="GARAGE"),
    ], ProjectSettings(levels=["1ST FLOOR", "GARAGE"]))
    (a,) = _by(lines, description="HFX2410 HARDYFRAME")
    assert (a.section, a.size, a.qty) == ("HARDYFRAMES", "24\" X 10'", 3)
    (g,) = _by(lines, description="HFX1208 HARDYFRAME")
    assert g.section == "GARAGE HARDYFRAMES"
    t = {l.description: l.qty for l in lines if "TEMPLATE" in l.description}
    assert t == {"HFXT24 HARDYFRAME TEMPLATE": 5, "HFXT12 HARDYFRAME TEMPLATE": 2}  # = real 508 hardware order
    secs = list(dict.fromkeys(l.section for l in lines))
    assert secs.index("HARDYFRAMES") < secs.index("GARAGE HARDYFRAMES") < secs.index("HARDWARE")


def test_panels_use_actual_thickness_and_ganahl_item_names():
    lines = build_order([
        F(kind="wall", size="2x6", lf=100, height_ft=10, exterior=True),
        F(kind="sheathing", mark="WALL SHEATHING SPEC", material='1/2" STRUCT I PLYWOOD', method="read"),
        F(kind="sheathing", mark="FLOOR SHEATHING", area_sqft=800, material='3/4" STRUCT I PLYWOOD T&G'),
        F(kind="sheathing", mark="ROOF SHEATHING", area_sqft=1000, material='1/2" CDX PLYWOOD', level="ROOF"),
    ], ProjectSettings(levels=["1ST FLOOR", "ROOF"], plate_height_ft={"1ST FLOOR": 10}))
    got = {(l.category, l.size, l.description) for l in lines if l.unit == "SF"}
    assert ("sheathing_wall", "4 X 10 15/32", "CD STR 1 4-PLY 32/16 (TEN)") in got
    assert ("sheathing_floor", "4 X 8 X 23/32", "CD STR 1 T&G PLY 48/24 EXP1") in got
    assert ("sheathing_roof", "4 X 8 X 15/32", "3 OR 4 PLY RATED 32/16") in got


def test_strap_gauge_and_windsor_one_fascia():
    lines = build_order([
        F(kind="strap", model="MST48", qty=10, method="counted"),
        F(kind="strap", model="MST60", qty=5, method="counted"),
        F(kind="fascia", size="2x8", lf=300, material="DF #2", level="ROOF"),
    ], ProjectSettings(levels=["ROOF"]))
    d = {l.description for l in lines}
    assert {"SST: MST48 12 GA", "SST: MST60 10 GA", "WINDSOR ONE 2 X 8 S1S2E"} <= d


def test_best_cut_buys_the_least_lumber():
    assert best_cut([6.83]) == [(8, 1)]  # a lone 6'-7" header is an 8', not a gang-cut 12'
    assert best_cut([6.67, 4.58]) == [(12, 1)]  # two short beams from one 12'


# ---------------------------------------------------------------- estimator corrections (Adjust assumptions)
def _raw(facts, **settings):
    return {"engine": "takeoff_v2", "facts": [f.model_dump() for f in facts],
            "settings": ProjectSettings(**settings).model_dump()}


def test_override_plate_height_changes_precuts_posts_and_notes():
    raw = _raw([F(kind="wall", size="2x6", lf=100, height_ft=9, exterior=True, level="2ND FLOOR"),
                F(kind="post", size="4x4", qty=4, level="2ND FLOOR")],
               levels=["2ND FLOOR"], plate_height_ft={"2ND FLOOR": 9})
    ai = recompute(raw)
    assert any(o["size"] == "2 X 6-104 5/8" for o in ai["order"])
    assert ai["assumptions"]["levels"][0]["plate_height_ft"] == 9
    out = recompute(raw, {"plate_height_ft": {"2nd floor": 8}})
    sizes = {(o["size"], o["length"]) for o in out["order"]}
    assert ("2 X 6-92 1/4", "08") in sizes and ("4 X 6", "8") in sizes
    assert out["settings_original"]["plate_height_ft"]["2ND FLOOR"] == 9  # AI's reading is kept
    assert out["assumptions"]["levels"][0] == {"level": "2ND FLOOR", "plate_height_ft": 8, "exterior_stud": "2x6",
                                               "interior_stud": "2x4", "ai": {"plate_height_ft": 9, "exterior_stud": "2x6", "interior_stud": "2x4"}}
    assert out["override_notes"] == ["2ND FLOOR: wall plate height set to 8' (AI assumed 9')"]
    # recomputing again starts from the AI's facts, not from the previous correction
    back = recompute(out, {})
    assert back["order"] == ai["order"] and back["override_notes"] == []


def test_override_exterior_stud_moves_the_ground_sill_with_it():
    raw = _raw([F(kind="wall", size="2x4", lf=60, height_ft=9, exterior=True, level="GARAGE"),
                F(kind="other", mark="SILL", size="2x4", lf=100, level="FOUNDATION")],
               levels=["FOUNDATION", "GARAGE"], plate_height_ft={"GARAGE": 9})
    out = recompute(raw, {"exterior_stud": {"GARAGE": "2x6"}, "plate_height_ft": {"GARAGE": 10}})
    sill = {o["size"]: int(o["length"]) for o in out["order"] if o["category"] == "sill_plate"}
    assert sill == {"2 X 4": round(40 * 1.1), "2 X 6": round(60 * 1.1)}
    assert any(o["size"] == "2 X 6-116 1/4" for o in out["order"])


def test_override_interior_studs_resize_partitions_and_allowance():
    raw = _raw([F(kind="wall", size="2x6", lf=100, height_ft=10, exterior=True),
                F(kind="wall", size="2x4", lf=40, height_ft=10)],
               levels=["1ST FLOOR"], plate_height_ft={"1ST FLOOR": 10})
    out = recompute(raw, {"interior_stud": {"1ST FLOOR": "2x6"}})
    plates = {o["size"] for o in out["order"] if o["category"] == "wall_plate"}
    assert plates == {"2 X 6"}  # drawn partitions + the not-drawn allowance are all 2x6 now


def test_roof_pitch_and_typical_hardware_overrides():
    raw = _raw([F(kind="rafter", size="2x10", spacing_in=16, extent_ft=20, length_ft=13.0, pitch="4:12", level="ROOF"),
                F(kind="clip", model="A35", qty=100, method="derived")],
               levels=["ROOF"], roof_pitch="4:12")
    ai = recompute(raw)
    out = recompute(raw, {"roof_pitch": "8/12", "typical_hardware": False})
    raf = lambda r: next(o for o in r["order"] if o["category"] == "rafter")["length"]
    assert raf(ai) == "14" and raf(out) == "16"  # 13' run x 1.054 vs x 1.202 (+ bearing) -> stock
    assert not any(o["section"] == "HARDWARE - TYP. (VERIFY)" for o in out["order"])
    assert out["overrides"]["roof_pitch"] == "8:12"


@pytest.mark.parametrize("bad", [{"plate_height_ft": {"1ST FLOOR": 30}}, {"exterior_stud": {"GARAGE": "2x5"}},
                                 {"roof_pitch": "steep"}])
def test_override_validation(bad):
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Overrides.model_validate(bad)
