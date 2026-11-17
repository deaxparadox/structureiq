import pytest

from app.pipeline.quantities import (
    estimate_beams, estimate_hanger_hardware, estimate_plywood, estimate_rafters,
    estimate_shear_transfer_hardware,
)


def test_extracted_qty_pieces_used_directly():
    """When qty_pieces is present, use it directly (2 ends/joist).
    Fix 2: the x2-ends multiplication is itself an assumption the plan never
    states directly, so the row is always estimated=True — the note text is
    what distinguishes "derived from a real count" from "guessed from spacing"."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS26"
    assert item["base_qty"] == 80        # 40 joists x 2 ends
    assert item["waste_pct"] == 15
    assert item["estimated_qty"] == 92    # ceil(80 * 1.15)
    assert item["estimated"] is True
    assert item["note"] == "derived from extracted joist/rafter count x 2 ends"


def test_spacing_estimated_when_no_qty_pieces():
    """No qty_pieces — derive base count from spacing + floor area, flag estimated."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 0, "hanger": "LUS26"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["base_qty"] == 85         # ceil(84.4985...)
    assert item["estimated_qty"] == 98    # ceil(84.4985 * 1.15)
    assert item["estimated"] is True
    assert "estimated from 2000 sqft" in item["note"]


def test_missing_hanger_field_is_skipped():
    """Never invent a hanger model — entries without one produce no row."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": ""}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)
    assert result == []


def test_roof_rafters_included():
    roof_framing = {"rafters": [
        {"size": "2x8", "spacing_in": 24, "qty_pieces": 30, "hanger": "LUS28"}
    ]}
    result = estimate_hanger_hardware({}, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS28"
    assert item["base_qty"] == 60         # 30 rafters x 2 ends
    assert item["estimated_qty"] == 69    # ceil(60 * 1.15)


def test_floor_and_roof_same_hanger_model_are_summed():
    """Matches Melvin's real Ganahl order pattern: LUS210 380 (floor) + 30 (roof) = 410."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"}
    ]}
    roof_framing = {"rafters": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 10, "hanger": "LUS26"}
    ]}
    result = estimate_hanger_hardware(floor_framing, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS26"
    assert item["base_qty"] == 100        # (40*2) + (10*2)
    assert item["estimated_qty"] == 115   # ceil(100 * 1.15)
    assert item["estimated"] is True


def test_extracted_count_beats_spacing_derived_guess():
    """Extracted real data must never be silently replaced by a spacing-derived guess.
    Same (hanger, size, spacing_in) appears twice: once with small extracted count (qty_pieces=5),
    once with qty_pieces=0 where the spacing-derived guess (per-member ≈42.25, x2 ends ≈84.4985)
    would exceed the extracted total if it won."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 5, "hanger": "LUS26"},  # Real: 5*2=10
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 0, "hanger": "LUS26"},  # Guess: ≈84.4985 (x2 ends)
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    # Must keep the extracted count (5*2=10), NOT the spacing guess (≈84.4985 base / ≈97.17 with waste)
    assert item["base_qty"] == 10         # 5 joists x 2 ends (extracted, NOT spacing-derived)
    assert item["estimated_qty"] == 12    # ceil(10 * 1.15)
    assert item["estimated"] is True
    assert item["note"] == "derived from extracted joist/rafter count x 2 ends"


def test_same_hanger_different_size_spacing_marked_multiple():
    """When same hanger spans different sizes/spacings, size='multiple' and spacing_in=0.
    This handles the real case where, e.g., floor uses LUS26 on 2x6@16"OC, roof uses same
    model on 2x8@24"OC."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"}
    ]}
    roof_framing = {"rafters": [
        {"size": "2x8", "spacing_in": 24, "qty_pieces": 10, "hanger": "LUS26"}
    ]}
    result = estimate_hanger_hardware(floor_framing, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS26"
    assert item["size"] == "multiple"          # Different sizes/spacings
    assert item["spacing_in"] == 0             # Placeholder when multiple
    assert item["base_qty"] == 100             # (40*2) + (10*2) summed correctly
    assert item["estimated_qty"] == 115        # ceil(100 * 1.15)
    assert item["estimated"] is True
    # Note should reflect the combination
    assert "combines" in item["note"]


def test_estimate_quantities_includes_hardware_key():
    from app.pipeline.quantities import estimate_quantities

    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {"joists": [
            {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"}
        ]},
        "wall_framing": {},
        "roof_framing": {},
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    assert "hardware" in quantities
    assert quantities["hardware"][0]["hanger"] == "LUS26"
    assert quantities["hardware"][0]["estimated_qty"] == 92


# ── Fix 1: hanger model strings must be validated/normalised ────────────────

def test_bare_prefix_hanger_alone_is_filtered_out():
    """A bare/incomplete prefix code like 'LUS' (no numeric suffix) fails
    is_real_model() and must not produce a row — it's not an orderable SKU."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)
    assert result == []


def test_normalised_models_dedup_instead_of_double_counting():
    """Regression check for the pre-fix bug: 'Simpson LUS26' and 'LUS26' were
    treated as two distinct dedup keys and BOTH counted, doubling the total.
    After normalisation they're the same model and must collapse to ONE row,
    with base_qty reflecting only ONE of the two entries (the existing
    max-preferring dedup logic), not their sum."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "Simpson LUS26"},
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"},
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS26"
    # Same qty_pieces on both (40) -> base stays 80 (40*2), NOT doubled to 160.
    assert item["base_qty"] == 80
    assert item["estimated_qty"] == 92


def test_multiple_models_in_one_field_use_first_and_note_alternates():
    """A schedule cell listing several distinct real models in one string
    (e.g. 'LUS26, LUS28') must produce exactly ONE row — not one row per
    model (that would double-count the same underlying piece count across
    SKUs) — using the first surviving token, with the others surfaced in
    the note as alternates to verify before ordering."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26, LUS28"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS26"
    assert "alternate models" in item["note"]
    assert "LUS28" in item["note"]


def test_mixed_valid_and_invalid_tokens_keeps_only_valid():
    """A field like 'LUS, LUS26' has one bare-prefix junk token and one real
    model — only the real one should survive and be used."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS, LUS26"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS26"
    assert "alternate models" not in item["note"]


# ── Fix 3a: numeric coercion for string-typed spacing_in/qty_pieces ────────

def test_string_typed_spacing_and_qty_pieces_are_coerced():
    """spacing_in/qty_pieces arriving as strings (e.g. Gemini returned "16"
    instead of 16) must not crash — they should coerce to the same result
    as the int-typed equivalent."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": "16", "qty_pieces": "40", "hanger": "LUS26"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["base_qty"] == 80
    assert item["estimated_qty"] == 92
    assert item["estimated"] is True


# ── Fix 3b: a hardware-estimator failure must not wipe out other quantities ─

def test_estimate_hanger_hardware_raises_on_malformed_member():
    """Demonstrates the failure mode Fix 3b guards against: a non-dict entry
    in the members list (e.g. roof_framing['rafters'] containing a bare
    string instead of a dict) still crashes estimate_hanger_hardware directly
    — the isolation has to live in estimate_quantities's wrapper, not here."""
    roof_framing = {"rafters": ["not-a-dict"]}
    with pytest.raises(AttributeError):
        estimate_hanger_hardware({}, roof_framing, total_sqft=2000)


def test_estimate_quantities_isolates_hardware_failure():
    """A malformed roof_framing that crashes hardware estimation must not
    take down floor_framing/wall_framing/plywood, which have nothing to do
    with hardware and are already validated/client-confirmed. estimate_rafters()
    reads the same roof_framing.rafters data -- it's equally new/unvalidated
    and must be isolated the same way, not just hardware."""
    from app.pipeline.quantities import estimate_quantities

    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {"joists": [
            {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"}
        ]},
        "wall_framing": {},
        "roof_framing": {"rafters": ["not-a-dict"]},
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    assert quantities["hardware"] == []
    assert quantities["rafters"] == []
    assert len(quantities["floor_framing"]) == 1
    assert len(quantities["wall_framing"]) == 2
    assert len(quantities["plywood"]) == 3


def test_estimate_quantities_survives_none_roof_framing():
    """roof_framing arriving as None (instead of a dict) must not crash
    estimate_quantities — floor_framing/wall_framing/plywood should still
    be populated."""
    from app.pipeline.quantities import estimate_quantities

    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {"joists": [
            {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS26"}
        ]},
        "wall_framing": {},
        "roof_framing": None,
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    assert isinstance(quantities, dict)
    assert len(quantities["floor_framing"]) == 1
    assert len(quantities["wall_framing"]) == 2
    assert len(quantities["plywood"]) == 3


# ── Fix 4: dedupe sources so "floor+floor" reads "floor" ────────────────────

def test_same_category_multiple_groups_dedupe_source_label():
    """Two different (size, spacing) floor joist groups sharing the same
    hanger model, both spacing-derived (not extracted), must not produce a
    'floor+floor' note — sources should be deduped to a single 'floor'."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 0, "hanger": "LUS26"},
        {"size": "2x8", "spacing_in": 24, "qty_pieces": 0, "hanger": "LUS26"},
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert "(floor+floor)" not in item["note"]
    assert "(floor)" in item["note"]


# ── estimate_rafters: roof_framing had zero quantity coverage (2026-11-11) ──
# Found via real-data testing (scripts/test_pipeline/check_beams_posts_headers_rafters.py):
# rafters extract with the identical shape as joists (size/spacing_in/span_ft/
# qty_pieces) on real plans, but no estimator existed for them at all.

def test_estimate_rafters_uses_real_extracted_qty_pieces():
    roof_framing = {"rafters": [
        {"size": "2x8", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}
    ]}
    result = estimate_rafters(roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["size"] == "2x8"
    assert item["span_ft"] == 14
    assert item["estimated_qty"] == 22  # ceil(20 * 1.10)
    assert item["estimated"] is False
    assert item["note"] == "from plan extraction"
    assert item["member_label"] == "Rafters"


def test_estimate_rafters_falls_back_to_spacing_derived_estimate():
    roof_framing = {"rafters": [
        {"size": "2x8", "spacing_in": 16, "span_ft": 0, "qty_pieces": 0}
    ]}
    result = estimate_rafters(roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["estimated"] is True
    assert "estimated from 2000 sqft" in item["note"]


def test_estimate_rafters_empty_when_no_rafters():
    assert estimate_rafters({"rafters": []}, total_sqft=2000) == []


# ── estimate_beams: real counts only, never a geometric fallback ───────────
# Beams aren't evenly spaced like joists/studs, so no honest estimate exists
# without a real schedule-table count (CLAUDE.md Rule 5).

def test_estimate_beams_uses_real_extracted_qty_pieces():
    floor_framing = {"beams": [
        {"size": "3-1/2\"x11-7/8\" LVL", "span_ft": 12, "qty_pieces": 4}
    ]}
    result = estimate_beams(floor_framing)

    assert len(result) == 1
    item = result[0]
    assert item["size"] == "3-1/2\"x11-7/8\" LVL"
    assert item["span_ft"] == 12
    assert item["estimated_qty"] == 5  # ceil(4 * 1.10)
    assert item["estimated"] is False
    assert item["note"] == "from plan extraction"
    assert item["member_label"] == "Beams"


def test_estimate_beams_never_fabricates_a_count_without_qty_pieces():
    # The real-data test found qty_pieces is always 0 on every project tested
    # so far (beams aren't evenly spaced -- no geometric fallback is honest).
    floor_framing = {"beams": [
        {"size": "3-1/2\"x11-7/8\" LVL", "span_ft": 0, "qty_pieces": 0}
    ]}
    assert estimate_beams(floor_framing) == []


def test_estimate_beams_empty_when_no_beams():
    assert estimate_beams({"beams": []}) == []


def test_estimate_quantities_includes_rafters_and_beams_keys():
    from app.pipeline.quantities import estimate_quantities

    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {"beams": [
            {"size": "3-1/2\"x11-7/8\" LVL", "span_ft": 12, "qty_pieces": 4}
        ]},
        "wall_framing": {},
        "roof_framing": {"rafters": [
            {"size": "2x8", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}
        ]},
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    assert quantities["rafters"][0]["size"] == "2x8"
    assert quantities["beams"][0]["size"] == "3-1/2\"x11-7/8\" LVL"


# ── estimate_shear_transfer_hardware (docs/pipeline-findings.md §32) ───────
# Shear-wall transfer clips (A35/LTP4) are driven by shear-wall LF per type
# x the Shearwall Schedule's spacing-per-type column -- NOT a sqft guess and
# NOT a vision-counting problem. See §32 for the real-plan mechanism.

def test_basic_type_schedule_match_computes_qty():
    wall_framing = {
        "shearwall_types": [{"type": "6", "total_lf": 100}],
        "shearwall_schedule": [
            {"type": "6", "transfer_spacing_in": 10, "transfer_hardware": "A35"}
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "A35"
    assert item["base_qty"] == 120       # ceil(100ft * 12 / 10")
    assert item["waste_pct"] == 15
    assert item["estimated_qty"] == 138  # ceil(120 * 1.15)
    assert item["estimated"] is True
    assert "shear wall" in item["note"].lower()


def test_type_with_no_matching_schedule_row_is_skipped():
    """A wall type with no corresponding Shearwall Schedule row must never
    invent a spacing or a hardware model."""
    wall_framing = {
        "shearwall_types": [{"type": "99", "total_lf": 50}],
        "shearwall_schedule": [
            {"type": "6", "transfer_spacing_in": 10, "transfer_hardware": "A35"}
        ],
    }
    assert estimate_shear_transfer_hardware(wall_framing) == []


def test_dash_spacing_means_no_transfer_required_and_is_skipped():
    """Schedule rows where the transfer column is '-' (no clip required at
    that wall type) extract as transfer_spacing_in=0 -- must not fabricate
    a count."""
    wall_framing = {
        "shearwall_types": [{"type": "44", "total_lf": 30}],
        "shearwall_schedule": [
            {"type": "44", "transfer_spacing_in": 0, "transfer_hardware": ""}
        ],
    }
    assert estimate_shear_transfer_hardware(wall_framing) == []


def test_multiple_types_same_primary_model_are_summed():
    wall_framing = {
        "shearwall_types": [
            {"type": "6", "total_lf": 50},
            {"type": "4", "total_lf": 30},
        ],
        "shearwall_schedule": [
            {"type": "6", "transfer_spacing_in": 10, "transfer_hardware": "A35, LTP4"},
            {"type": "4", "transfer_spacing_in": 7, "transfer_hardware": "A35, LTP4"},
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "A35"
    # type 6: ceil(50*12/10)=60 ; type 4: ceil(30*12/7)=52 -> base 112
    assert item["base_qty"] == 112
    assert item["estimated_qty"] == 129  # ceil(112 * 1.15)


def test_alternate_hardware_models_are_noted_not_double_counted():
    wall_framing = {
        "shearwall_types": [{"type": "6", "total_lf": 100}],
        "shearwall_schedule": [
            {"type": "6", "transfer_spacing_in": 10, "transfer_hardware": "A35, LTP4"}
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    assert result[0]["hanger"] == "A35"
    assert "LTP4" in result[0]["note"]
    assert "verify which applies" in result[0]["note"]


def test_bare_prefix_transfer_hardware_is_filtered_out():
    wall_framing = {
        "shearwall_types": [{"type": "6", "total_lf": 100}],
        "shearwall_schedule": [
            {"type": "6", "transfer_spacing_in": 10, "transfer_hardware": "A3"}
        ],
    }
    assert estimate_shear_transfer_hardware(wall_framing) == []


def test_missing_shearwall_data_returns_empty():
    assert estimate_shear_transfer_hardware({}) == []
    assert estimate_shear_transfer_hardware(
        {"shearwall_types": [], "shearwall_schedule": []}
    ) == []


def test_cross_sheet_type_number_reuse_does_not_cross_contaminate():
    """Real LHERT SONG finding: different sheets each have their own
    Shearwall Schedule and reuse the same type numbers (1-4) with genuinely
    different spacing/hardware per sheet. Each shearwall_types/
    shearwall_schedule entry carries its originating page (_page, set by
    aggregate.py) -- lookups must be scoped per page, not collapse to a
    single global type->row map."""
    wall_framing = {
        "shearwall_types": [
            {"type": "1", "total_lf": 11, "_page": 58},
            {"type": "1", "total_lf": 20, "_page": 59},
        ],
        "shearwall_schedule": [
            {"type": "1", "transfer_spacing_in": 12, "transfer_hardware": "A35", "_page": 58},
            {"type": "1", "transfer_spacing_in": 24, "transfer_hardware": "LTP4", "_page": 59},
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    models = {item["hanger"]: item for item in result}
    # page 58's type 1: ceil(11*12/12) = 11
    assert models["A35"]["base_qty"] == 11
    # page 59's type 1: ceil(20*12/24) = 10
    assert models["LTP4"]["base_qty"] == 10


def test_single_project_wide_schedule_used_as_fallback_for_uncoscheduled_page():
    """Real SVR finding: the Shearwall Schedule lives on its own legend sheet
    (no plan geometry on it, so its shearwall_types entries are absent or
    total_lf=0), while the actual type-tagged walls are drawn on a SEPARATE
    floor-framing sheet that has no schedule of its own -- the plan sheet's
    legend just says "SEE 2/S2.44" (a detail cross-reference). When exactly
    ONE page in the whole project contributed a schedule, it's safe to use
    as a fallback for any type with no co-located schedule row."""
    wall_framing = {
        "shearwall_types": [
            {"type": "6", "total_lf": 40, "_page": 128},  # plan sheet, no schedule of its own
        ],
        "shearwall_schedule": [
            {"type": "1", "transfer_spacing_in": 12, "transfer_hardware": "A35", "_page": 138},
            {"type": "6", "transfer_spacing_in": 12, "transfer_hardware": "A35", "_page": 138},
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    assert result[0]["hanger"] == "A35"
    assert result[0]["base_qty"] == 40  # ceil(40*12/12)


def test_fallback_not_used_when_multiple_pages_have_their_own_schedule():
    """Real LHERT SONG finding (test_cross_sheet_type_number_reuse_...):
    when MORE than one page contributes a schedule, each sheet's numbering
    is its own -- falling back to "the" global schedule would silently
    re-introduce the cross-contamination bug that page-scoping fixed. A
    type with no co-located schedule row must be skipped, not guessed."""
    wall_framing = {
        "shearwall_types": [
            {"type": "9", "total_lf": 40, "_page": 99},  # no schedule row anywhere for page 99
        ],
        "shearwall_schedule": [
            {"type": "1", "transfer_spacing_in": 12, "transfer_hardware": "A35", "_page": 58},
            {"type": "1", "transfer_spacing_in": 24, "transfer_hardware": "LTP4", "_page": 59},
        ],
    }
    assert estimate_shear_transfer_hardware(wall_framing) == []


def test_double_sided_suffix_type_falls_back_to_base_numeric_type_row():
    """Real SVR finding (live-deploy validation, 2026-11-13): plan sheets tag
    double-sided shear walls with a letter-suffixed type ("2D", "4D"), but
    the schedule table only has bare numeric rows ("1"-"6") -- no "2D" row
    exists at all. Exact-string matching silently dropped these segments
    (120.83 LF / ~62 pieces undercounted on the real plan). §35's assumption
    that "the type code already handles it" was never actually verified
    against a schedule missing the suffixed row -- it wasn't. A type with no
    exact-match row must fall back to its base numeric type before giving up."""
    wall_framing = {
        "shearwall_types": [
            {"type": "2D", "total_lf": 24, "_page": 128},
        ],
        "shearwall_schedule": [
            {"type": "2", "transfer_spacing_in": 12, "transfer_hardware": "A35", "_page": 128},
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    assert result[0]["hanger"] == "A35"
    assert result[0]["base_qty"] == 24  # ceil(24*12/12)


def test_double_sided_suffix_type_uses_base_type_via_single_schedule_fallback():
    """Same gap, but through the cross-sheet single-schedule fallback path
    (the exact real-SVR shape: schedule on its own page, "2D" plan tags on a
    different page with no schedule of its own)."""
    wall_framing = {
        "shearwall_types": [
            {"type": "2D", "total_lf": 36, "_page": 127},
        ],
        "shearwall_schedule": [
            {"type": "2", "transfer_spacing_in": 24, "transfer_hardware": "A35", "_page": 138},
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    assert result[0]["hanger"] == "A35"
    assert result[0]["base_qty"] == 18  # ceil(36*12/24)


def test_exact_match_row_for_suffixed_type_is_preferred_over_base_type_fallback():
    """If the schedule DOES have its own row for the suffixed type (e.g. a
    firm that gives double-sided walls their own spacing/hardware), that
    exact row wins -- the base-type fallback only applies when no exact
    match exists."""
    wall_framing = {
        "shearwall_types": [
            {"type": "2D", "total_lf": 24, "_page": 128},
        ],
        "shearwall_schedule": [
            {"type": "2", "transfer_spacing_in": 12, "transfer_hardware": "A35", "_page": 128},
            {"type": "2D", "transfer_spacing_in": 6, "transfer_hardware": "LTP4", "_page": 128},
        ],
    }
    result = estimate_shear_transfer_hardware(wall_framing)

    assert len(result) == 1
    assert result[0]["hanger"] == "LTP4"
    assert result[0]["base_qty"] == 48  # ceil(24*12/6), using the exact "2D" row


def test_estimate_quantities_merges_shear_transfer_into_hardware_key():
    from app.pipeline.quantities import estimate_quantities

    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {},
        "wall_framing": {
            "shearwall_types": [{"type": "6", "total_lf": 100}],
            "shearwall_schedule": [
                {"type": "6", "transfer_spacing_in": 10, "transfer_hardware": "A35"}
            ],
        },
        "roof_framing": {},
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    models = [item["hanger"] for item in quantities["hardware"]]
    assert "A35" in models


# --- estimate_plywood --------------------------------------------------------

def test_plywood_uses_generic_defaults_without_real_sheathing_data():
    results = estimate_plywood(2000)
    by_desc = {r["description"]: r for r in results}
    assert by_desc["Subfloor (23/32 CD T&G PLY 48/24)"]["estimated"] is True
    assert by_desc["Wall sheathing (15/32 CD STR 1 4-PLY 32/16)"]["estimated"] is True
    assert by_desc["Roof sheathing (19/32 PLY SHEATHING 40/20)"]["estimated"] is True


def test_plywood_uses_real_floor_sheathing_type_and_thickness():
    # Regression: real case (508 Via De La Paz p.4) -- the real drawing
    # states 'FLOOR SHEATHING 3/4" STRUCT. I PLYWOOD/OSB, SPAN RATING
    # 16/32', but the report always showed the generic "23/32 CD T&G PLY"
    # default regardless, since estimate_plywood() never looked at any
    # extracted sheathing data at all.
    results = estimate_plywood(2000, floor_sheathing={
        "type": "STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32", "thickness": '3/4"', "sheets_4x8": 0,
    })
    floor = next(r for r in results if r["description"].startswith("Subfloor"))
    assert floor["thickness"] == '3/4"'
    assert "STRUCT. I PLYWOOD/OSB" in floor["grade"]
    # Sheet count still comes from area math -- no real count was stated.
    assert floor["estimated"] is True
    assert "sqft" in floor["note"]


def test_plywood_prefix_stays_fixed_for_order_list_routing():
    """order_list.py routes these lines by description.startswith(prefix) --
    the fixed prefix word must never change even when real type/thickness
    data is substituted in."""
    results = estimate_plywood(2000, floor_sheathing={"type": "X", "thickness": "Y", "sheets_4x8": 0})
    floor = next(r for r in results if "Subfloor" in r["description"])
    assert floor["description"].startswith("Subfloor")


def test_plywood_uses_real_sheet_count_when_explicitly_stated():
    results = estimate_plywood(2000, roof_sheathing={"type": "PLY 40/20", "thickness": "19/32", "sheets_4x8": 50})
    roof = next(r for r in results if r["description"].startswith("Roof sheathing"))
    assert roof["base_qty"] == 50
    assert roof["estimated"] is False
    assert roof["note"] == "from plan extraction"


def test_plywood_none_sheathing_dicts_use_generic_defaults():
    results = estimate_plywood(2000, floor_sheathing=None, wall_sheathing=None, roof_sheathing=None)
    assert len(results) == 3
    assert all(r["estimated"] for r in results)


def test_plywood_description_does_not_duplicate_thickness_already_in_grade_text():
    # Real case: Woodlane Court's real extraction put the thickness into BOTH
    # `thickness` AND the start of `type`'s own text (the plan's note reads as
    # one continuous phrase: '3/4" T&G STURD-I-FLOOR EXPOSURE 1 WOOD
    # STRUCTURAL PANEL PSR 48/24'), so the naive f"{thickness} {grade}" format
    # printed the thickness twice -- confirmed live on the deployed report PDF
    # and order-list PDF (docs/pipeline-findings.md §50).
    results = estimate_plywood(2000, floor_sheathing={
        "type": '3/4" T&G STURD-I-FLOOR EXPOSURE 1 WOOD STRUCTURAL PANEL PSR 48/24',
        "thickness": '3/4"', "sheets_4x8": 0,
    })
    floor = next(r for r in results if r["description"].startswith("Subfloor"))
    assert floor["description"].count('3/4"') == 1
    assert floor["description"] == 'Subfloor (3/4" T&G STURD-I-FLOOR EXPOSURE 1 WOOD STRUCTURAL PANEL PSR 48/24)'
