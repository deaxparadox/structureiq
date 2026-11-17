"""
Preliminary quantity estimator for residential structural framing.
Uses extracted specs + floor area → estimated piece counts.

All outputs are marked estimated=True — preliminary only, verify before ordering.
Accuracy: 50-70%. Based on standard CA residential framing practices.
Reference: docs/PLAN.md Priority 3, memory/procurement_format.md (Ganahl EST618017).
"""
import math
import re

from app.pipeline.hardware import normalise_model, is_real_model


def _as_number(val, default=0):
    """Coerce a value that should be numeric (spacing_in, qty_pieces, etc.) to
    a float, degrading to `default` instead of raising when the extractor
    handed back a string, None, or other non-numeric junk. A single malformed
    member must never be allowed to crash quantity estimation for the whole
    plan (see estimate_quantities's isolation wrapper around hardware)."""
    try:
        return float(val)
    except (TypeError, ValueError):
        return default

# "RR" (Roof Rafter) abbreviation appears in CA plans. The LLM occasionally
# places rafter specs in floor_framing.joists when the framing plan page
# also shows the lower-roof members at plate level.
_RAFTER_SIZE_RE = re.compile(r'\bRR\b', re.IGNORECASE)

# Standard CA residential waste allowances.
# Applied on top of calculated base quantities — these are what to ORDER, not what installs.
WASTE_FACTORS = {
    "lumber":   0.10,   # framing lumber + studs: cuts, rejects, miscuts
    "plywood":  0.10,   # all sheathing types: edge cuts, damaged sheets
    "concrete": 0.08,   # over-pour, spills, form blow-out buffer
    "hardware": 0.15,   # joist/rafter hanger hardware — confirmed by Melvin 2026-08-20,
                        # deliberately separate from the 10% lumber waste
}


def _round_up(val: float, to: int = 1) -> int:
    return math.ceil(val / to) * to


def _with_waste(base: float, category: str = "lumber") -> dict:
    """Return base_qty, waste_pct, and estimated_qty (order quantity) as a dict."""
    pct = WASTE_FACTORS.get(category, 0.10)
    base_int = math.ceil(base)
    order_int = math.ceil(base * (1 + pct))
    return {
        "base_qty":   base_int,
        "waste_pct":  int(pct * 100),
        "estimated_qty": order_int,
    }


def _waste(qty: float, pct: float = 0.10) -> int:
    return math.ceil(qty * (1 + pct))


def _valid_hw_tokens(raw: str) -> list[str]:
    """Split a raw hardware-model field on commas/slashes (schedules sometimes
    list several models in one cell, e.g. "LUS, LRU, SUL" or "A35, LTP4"),
    normalise each token the same way every other hardware model in this
    codebase is normalised, and keep only tokens that pass is_real_model() —
    a bare prefix like "LUS" or "HDU" with no numeric suffix is not an
    orderable SKU and must never reach the output. Order-preserving, deduped."""
    tokens: list[str] = []
    seen_tok: set[str] = set()
    for tok in re.split(r'[,/]', raw or ""):
        tok = tok.strip()
        if not tok:
            continue
        norm = normalise_model(tok)
        if not norm or not is_real_model(norm):
            continue
        if norm.upper() not in seen_tok:
            seen_tok.add(norm.upper())
            tokens.append(norm)
    return tokens


def estimate_floor_framing(floor_framing: dict, total_sqft: int) -> list[dict]:
    """
    Estimate floor joist quantities from spacing + floor area.
    Returns list of {size, spacing_in, estimated_qty, length_ft, estimated, note}
    Falls back to typical residential sqft when not extracted from plans.
    """
    if not total_sqft:
        total_sqft = _TYPICAL_RESIDENTIAL_SQFT

    results = []
    # Dedup by (size, spacing_in) — same spec can appear across multiple plan pages.
    # Keep entry with highest qty_pieces; fall back to first seen.
    seen: dict[tuple, dict] = {}
    for j in floor_framing.get("joists", []):
        key = (j.get("size", ""), j.get("spacing_in", 0))
        if key not in seen or j.get("qty_pieces", 0) > seen[key].get("qty_pieces", 0):
            seen[key] = j
    joists = list(seen.values())

    for joist in joists:
        size = joist.get("size", "")
        spacing_in = joist.get("spacing_in", 16) or 16
        span_ft = joist.get("span_ft", 0)
        qty_pieces = joist.get("qty_pieces", 0)

        if not size:
            continue
        if _RAFTER_SIZE_RE.search(size):
            continue  # rafter spec misclassified as joist — roof_framing handles it

        if qty_pieces:
            # Gemini gave us a count — use it (show waste on top of extracted count)
            w = _with_waste(qty_pieces, "lumber")
            results.append({
                "size": size, "spacing_in": spacing_in, "span_ft": span_ft,
                **w, "estimated": False,
                "note": "from plan extraction"
            })
        elif spacing_in and total_sqft:
            # Estimate: floor_width ≈ sqrt(sqft), joists = width / spacing + 2 (rim joists)
            floor_width_ft = math.sqrt(total_sqft) * 1.2  # 1.2 factor for irregular plan
            spacing_ft = spacing_in / 12
            base = floor_width_ft / spacing_ft + 2
            length = span_ft if span_ft else round(math.sqrt(total_sqft) * 0.8)
            w = _with_waste(base, "lumber")
            results.append({
                "size": size, "spacing_in": spacing_in, "span_ft": length,
                **w, "estimated": True,
                "note": f"estimated from {total_sqft} sqft floor area @ {spacing_in}\" O.C."
            })

    return results


_TYPICAL_RESIDENTIAL_SQFT = 2000  # fallback when sqft not extracted from plans


def estimate_rafters(roof_framing: dict, total_sqft: int) -> list[dict]:
    """
    Estimate roof rafter quantities -- mirrors estimate_floor_framing()'s
    logic (rafters extract with the identical shape: size/spacing_in/span_ft/
    qty_pieces). No quantity estimator existed for roof_framing at all before
    this (found via real-data testing, 2026-11-11).
    """
    if not total_sqft:
        total_sqft = _TYPICAL_RESIDENTIAL_SQFT

    seen: dict[tuple, dict] = {}
    for r in roof_framing.get("rafters", []):
        key = (r.get("size", ""), r.get("spacing_in", 0))
        if key not in seen or r.get("qty_pieces", 0) > seen[key].get("qty_pieces", 0):
            seen[key] = r
    rafters = list(seen.values())

    results = []
    for rafter in rafters:
        size = rafter.get("size", "")
        spacing_in = rafter.get("spacing_in", 16) or 16
        span_ft = rafter.get("span_ft", 0)
        qty_pieces = rafter.get("qty_pieces", 0)

        if not size:
            continue

        if qty_pieces:
            w = _with_waste(qty_pieces, "lumber")
            results.append({
                "size": size, "spacing_in": spacing_in, "span_ft": span_ft,
                **w, "estimated": False, "note": "from plan extraction",
                "member_label": "Rafters",
            })
        elif spacing_in and total_sqft:
            floor_width_ft = math.sqrt(total_sqft) * 1.2
            spacing_ft = spacing_in / 12
            base = floor_width_ft / spacing_ft + 2
            length = span_ft if span_ft else round(math.sqrt(total_sqft) * 0.8)
            w = _with_waste(base, "lumber")
            results.append({
                "size": size, "spacing_in": spacing_in, "span_ft": length,
                **w, "estimated": True,
                "note": f"estimated from {total_sqft} sqft floor area @ {spacing_in}\" O.C.",
                "member_label": "Rafters",
            })

    return results


def estimate_beams(floor_framing: dict) -> list[dict]:
    """
    Estimate beam quantities -- real extracted counts only, never a
    geometric fallback. Beams aren't evenly spaced like joists/studs, so no
    honest estimate exists without a real schedule-table count (CLAUDE.md
    Rule 5 -- no guess beats a wrong guess). Found via real-data testing
    (2026-11-11): beam sizes extract fine on real plans, but qty_pieces is
    0 on every project tested so far -- this only ever surfaces a real count
    when one eventually is extracted, never fabricates one.
    """
    seen: dict[tuple, dict] = {}
    for b in floor_framing.get("beams", []):
        key = (b.get("size", ""), b.get("span_ft", 0))
        if key not in seen or b.get("qty_pieces", 0) > seen[key].get("qty_pieces", 0):
            seen[key] = b

    results = []
    for beam in seen.values():
        size = beam.get("size", "")
        qty_pieces = beam.get("qty_pieces", 0)
        if not size or not qty_pieces:
            continue
        span_ft = beam.get("span_ft", 0)
        w = _with_waste(qty_pieces, "lumber")
        results.append({
            "size": size, "span_ft": span_ft, **w,
            "estimated": False, "note": "from plan extraction",
            "member_label": "Beams",
        })

    return results


def estimate_wall_framing(wall_framing: dict, total_sqft: int) -> list[dict]:
    """
    Estimate stud quantities from wall linear feet + spacing.
    Returns list of {size, spacing_in, wall_type, estimated_qty, length_ft, estimated}
    Falls back to a typical residential floor area when total_sqft is unavailable.
    """
    if not total_sqft:
        total_sqft = _TYPICAL_RESIDENTIAL_SQFT

    results = []

    for wall_type, key in [("Exterior", "exterior_walls"), ("Interior", "interior_walls")]:
        walls = wall_framing.get(key) or {}
        size = walls.get("stud_size", "")
        spacing_in = walls.get("stud_spacing_in", 16) or 16
        lf = walls.get("linear_feet", 0)
        height_ft = walls.get("height_ft", 9) or 9

        if not size:
            if not total_sqft:
                continue
            # Gemini didn't extract wall framing — use CA residential defaults.
            # 2-story exterior: 2x6 @ 16" O.C.; interior: 2x4 @ 16" O.C.
            size = "2x6" if wall_type == "Exterior" else "2x4"
            spacing_in = 16
            height_ft = 9

        if lf:
            # We have LF — calculate studs
            spacing_ft = spacing_in / 12
            base = lf / spacing_ft * 2.2  # ×2.2 for plates + blocking
            estimated = False
            note = f"from {lf} LF wall"
        else:
            # Estimate LF from floor area
            if wall_type == "Exterior":
                # Perimeter ≈ 4 × sqrt(sqft) × 1.3 (irregular plan factor)
                lf = round(4 * math.sqrt(total_sqft) * 1.3)
            else:
                # Interior walls ≈ 1.5× exterior perimeter for residential
                ext_lf = walls.get("linear_feet", 0) or round(4 * math.sqrt(total_sqft) * 1.3)
                lf = round(ext_lf * 1.5)
            spacing_ft = spacing_in / 12
            base = lf / spacing_ft * 2.2
            estimated = True
            note = f"estimated from {total_sqft} sqft @ {spacing_in}\" O.C."

        # Standard stud length = wall height + 0.5ft (plates)
        stud_length = _round_up(height_ft + 0.5, 2)
        w = _with_waste(base, "lumber")

        results.append({
            "size": size, "spacing_in": spacing_in, "wall_type": wall_type,
            "wall_lf": lf, "stud_length_ft": stud_length,
            **w, "estimated": estimated, "note": note
        })

    return results


def _sheathing_description(prefix: str, thickness: str, grade: str) -> str:
    """Avoid printing the thickness twice when the plan's own extracted
    `type` text already starts with it (real case: Woodlane Court's note
    reads as one continuous phrase, '3/4" T&G STURD-I-FLOOR EXPOSURE 1
    WOOD STRUCTURAL PANEL PSR 48/24' -- confirmed live on the deployed
    report/order-list PDFs, docs/pipeline-findings.md §50)."""
    if thickness and grade.strip().startswith(thickness.strip()):
        return f"{prefix} ({grade})"
    return f"{prefix} ({thickness} {grade})"


def estimate_plywood(total_sqft: int, has_floor: bool = True,
                     has_roof: bool = True, has_walls: bool = True,
                     floor_sheathing: dict | None = None,
                     wall_sheathing: dict | None = None,
                     roof_sheathing: dict | None = None) -> list[dict]:
    """
    Estimate plywood sheet counts from floor area.
    Standard 4×8 sheet = 32 sqft. Add 10% waste.
    Falls back to typical residential sqft when not extracted from plans.

    Sheet COUNT always comes from area math -- no real plan states a
    literal sheet count (that's always contractor-computed), except on the
    rare sheet that does, which then wins over the formula (same
    extraction-over-formula pattern as hardware). But the real TYPE/
    THICKNESS the plan actually calls out (e.g. 508 Via De La Paz's floor
    sheathing note: "3/4\" STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32") is
    used in the description/grade whenever present, instead of always
    showing a generic default that may not match what's really specified
    -- docs/pipeline-findings.md §46. The fixed "Subfloor"/"Wall sheathing"/
    "Roof sheathing" prefix words are never changed -- order_list.py routes
    these line items by matching that exact prefix.
    """
    if not total_sqft:
        total_sqft = _TYPICAL_RESIDENTIAL_SQFT
    floor_sheathing = floor_sheathing or {}
    wall_sheathing = wall_sheathing or {}
    roof_sheathing = roof_sheathing or {}

    results = []
    if has_floor:
        real_count = _as_number(floor_sheathing.get("sheets_4x8", 0))
        thickness = floor_sheathing.get("thickness") or "23/32"
        grade = floor_sheathing.get("type") or "CD T&G PLY 48/24"
        if real_count:
            w = _with_waste(real_count, "plywood")
            note = "from plan extraction"
        else:
            w = _with_waste(total_sqft / 32, "plywood")
            note = f"estimated from {total_sqft} sqft floor area"
        results.append({
            "description": _sheathing_description("Subfloor", thickness, grade), "size": "4x8",
            "thickness": thickness, "grade": grade,
            **w, "estimated": not bool(real_count),
            "note": note,
        })
    if has_walls:
        real_count = _as_number(wall_sheathing.get("sheets_4x8", 0))
        thickness = wall_sheathing.get("thickness") or "15/32"
        grade = wall_sheathing.get("type") or "CD STR 1 4-PLY 32/16"
        if real_count:
            w = _with_waste(real_count, "plywood")
            note = "from plan extraction"
        else:
            # Wall sheathing ≈ perimeter × avg height × 0.8 (openings)
            perimeter_ft = 4 * math.sqrt(total_sqft) * 1.3
            wall_area = perimeter_ft * 9 * 0.8
            w = _with_waste(wall_area / 32, "plywood")
            note = f"estimated from {total_sqft} sqft (perimeter × height)"
        results.append({
            "description": _sheathing_description("Wall sheathing", thickness, grade), "size": "4x10",
            "thickness": thickness, "grade": grade,
            **w, "estimated": not bool(real_count),
            "note": note,
        })
    if has_roof:
        real_count = _as_number(roof_sheathing.get("sheets_4x8", 0))
        thickness = roof_sheathing.get("thickness") or "19/32"
        grade = roof_sheathing.get("type") or "PLY SHEATHING 40/20"
        if real_count:
            w = _with_waste(real_count, "plywood")
            note = "from plan extraction"
        else:
            # Roof area ≈ floor area × 1.3 (hip/gable factor)
            roof_area = total_sqft * 1.3
            w = _with_waste(roof_area / 32, "plywood")
            note = f"estimated from {total_sqft} sqft (floor × 1.3 roof factor)"
        results.append({
            "description": _sheathing_description("Roof sheathing", thickness, grade), "size": "4x8",
            "thickness": thickness, "grade": grade,
            **w, "estimated": not bool(real_count),
            "note": note,
        })

    return results


def _member_base_qty(member: dict, total_sqft: int) -> float:
    """Base joist/rafter piece count — extracted qty_pieces when available,
    else estimated from spacing + floor/roof area. Shared only by
    estimate_hanger_hardware; intentionally NOT used by estimate_floor_framing,
    which has its own already-validated, client-confirmed inline formula."""
    qty_pieces = _as_number(member.get("qty_pieces", 0))
    if qty_pieces:
        return qty_pieces
    spacing_in = _as_number(member.get("spacing_in", 16), 16) or 16
    width_ft = math.sqrt(total_sqft) * 1.2
    spacing_ft = spacing_in / 12
    return width_ft / spacing_ft + 2


def estimate_hanger_hardware(floor_framing: dict, roof_framing: dict, total_sqft: int) -> list[dict]:
    """
    Estimate joist/rafter hanger hardware quantities (e.g. LUS) from the
    `hanger` field on joist/rafter extraction entries (sourced from a
    "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE"-style table on the plan) x 2
    ends per member, with a 15% hardware waste factor (separate from the 10%
    lumber waste — confirmed by Melvin 2026-08-20).

    Floor and roof counts for the same hanger model are SUMMED, matching a
    real Ganahl order pattern (LUS210: 380 floor + 30 roof = 410 total —
    memory/procurement_format.md). Entries without a `hanger` value are
    skipped entirely — never invents a hardware model.
    """
    if not total_sqft:
        total_sqft = _TYPICAL_RESIDENTIAL_SQFT

    def _collect(members: list[dict], is_joist: bool) -> dict[tuple, dict]:
        # Dedup WITHIN one category (floor or roof) by (hanger, size, spacing) —
        # the same run re-extracted across multiple pages should not double count.
        # Prioritize extracted counts (real data) over spacing-derived guesses.
        seen: dict[tuple, dict] = {}
        for member in members:
            tokens = _valid_hw_tokens(member.get("hanger") or "")
            if not tokens:
                # No hanger token survived validation (empty field, or every
                # token was a bare/incomplete prefix like "LUS") — never
                # invent a hardware model, skip this entry entirely.
                continue
            hanger = tokens[0]
            alternates = tokens[1:]
            size = member.get("size", "")
            if is_joist and _RAFTER_SIZE_RE.search(size):
                continue  # rafter spec misclassified into floor_framing.joists
            spacing_in = _as_number(member.get("spacing_in", 16), 16) or 16
            base = _member_base_qty(member, total_sqft) * 2  # 2 ends per member
            key = (hanger.upper(), size, spacing_in)
            extracted = bool(_as_number(member.get("qty_pieces", 0)))
            candidate = {
                "hanger": hanger.upper(), "size": size, "spacing_in": spacing_in,
                "base": base, "extracted": extracted, "alternates": alternates,
            }
            if key not in seen:
                seen[key] = candidate
            else:
                existing = seen[key]
                if extracted and not existing["extracted"]:
                    # Real extracted data beats a spacing-derived guess
                    seen[key] = candidate
                elif extracted == existing["extracted"] and base > existing["base"]:
                    # When both are extracted or both are guesses, keep the larger count
                    seen[key] = candidate
        return seen

    floor_seen = _collect(floor_framing.get("joists", []), is_joist=True)
    roof_seen = _collect(roof_framing.get("rafters", []), is_joist=False)

    totals: dict[str, dict] = {}
    for source_seen, source_label in ((floor_seen, "floor"), (roof_seen, "roof")):
        for (hanger, size, spacing_in), info in source_seen.items():
            entry = totals.setdefault(hanger, {
                "hanger": hanger, "base": 0.0, "extracted": True,
                "sources": [], "size_spacing_combos": set(), "alternates": set(),
            })
            entry["base"] += info["base"]
            entry["extracted"] = entry["extracted"] and info["extracted"]
            entry["sources"].append(source_label)
            entry["size_spacing_combos"].add((size, spacing_in))
            entry["alternates"].update(info.get("alternates", []))

    results = []
    for entry in totals.values():
        combos = sorted(entry["size_spacing_combos"])
        if len(combos) == 1:
            size, spacing_in = combos[0]
            spacing_note = f' @ {spacing_in}" O.C.'
        else:
            size, spacing_in = "multiple", 0
            spacing_note = f" (combines {len(combos)} size/spacing groups)"
        w = _with_waste(entry["base"], "hardware")
        # Always estimated=True (Fix 2): the x2-ends-per-member multiplication
        # is itself an assumption the plan never states directly, even when
        # the underlying joist/rafter piece count was a real extracted value.
        # The note distinguishes the two cases instead of the estimated flag.
        if entry["extracted"]:
            note = "derived from extracted joist/rafter count x 2 ends" + (
                spacing_note if len(combos) > 1 else ""
            )
        else:
            note = f"estimated from {total_sqft} sqft{spacing_note}, 2 ends/member ({'+'.join(sorted(set(entry['sources'])))})"
        alt_models = sorted(m.upper() for m in entry["alternates"] if m.upper() != entry["hanger"])
        if alt_models:
            note += (
                f" (schedule also lists alternate models: {', '.join(alt_models)}"
                " — verify which applies before ordering)"
            )
        results.append({
            "hanger": entry["hanger"], "size": size, "spacing_in": spacing_in,
            **w, "estimated": True, "note": note,
        })
    return results


def estimate_shear_transfer_hardware(wall_framing: dict) -> list[dict]:
    """
    Estimate shear-wall transfer-clip hardware quantities (A35/LTP4) from
    two already-extractable pieces on a shear-wall plan sheet:
    `shearwall_types` (total LF of shear wall tagged with each type number
    on the plan) and `shearwall_schedule` (the sheet's own Shearwall
    Schedule table, giving an on-center transfer-clip spacing per type).

    qty for one type = ceil(total_lf_in_inches / spacing_in). A type with
    no matching schedule row, or a schedule row with no spacing (the
    schedule's "-" meaning no transfer clip required at that wall type),
    is skipped entirely — never fabricates a count or a hardware model.
    See docs/pipeline-findings.md §32: this is a deterministic calculation
    from real plan data, not a vision-counting or agentic-reasoning problem.

    The schedule's transfer-hardware cell often lists more than one
    acceptable model (e.g. "A35, LTP4,6,8 or LTP5") with no way to tell
    which one a given field condition actually used — the first valid
    token is treated as the primary model and the total qty is reported
    under it; every other listed model is noted as an alternate, matching
    the same ambiguity-handling already used by estimate_hanger_hardware.
    """
    # Keyed by (page, type) rather than just type: different sheets reuse the
    # same type numbers (1, 2, 3...) for entirely different wall types with
    # their own spacing/hardware (confirmed on the real LHERT SONG plan set —
    # sheets S-1.1/S-2.2/S-2.3 each have their own Shearwall Schedule, all
    # reusing "1"-"4"). Without page-scoping, one sheet's type 1 silently
    # overwrites another's in a flat lookup, matching the wrong spacing.
    schedule_rows = wall_framing.get("shearwall_schedule") or []
    schedule_by_key = {
        (row.get("_page"), row.get("type", "")): row
        for row in schedule_rows
        if row.get("type")
    }

    # Cross-sheet fallback (real SVR finding): a plan sheet's shear-wall type
    # tags often reference a schedule that lives on a *different* sheet (a
    # detail callout like "SEE 2/S2.44"), so that plan page never has its own
    # co-located schedule rows at all. When the whole project contributed
    # rows from exactly ONE page, it's safe to treat that as the project's
    # single schedule and fall back to it for any type with no page-matched
    # row. With MORE than one schedule-bearing page, each sheet's numbering
    # is its own (the real LHERT SONG case) — falling back would silently
    # re-introduce the cross-contamination page-scoping was built to fix, so
    # no fallback is used in that case; an unmatched type is simply skipped.
    schedule_pages = {row.get("_page") for row in schedule_rows if row.get("type")}
    global_schedule_by_type = (
        {row.get("type", ""): row for row in schedule_rows if row.get("type")}
        if len(schedule_pages) == 1 else {}
    )

    totals: dict[str, dict] = {}
    for wt in (wall_framing.get("shearwall_types") or []):
        wtype = wt.get("type", "")
        total_lf = _as_number(wt.get("total_lf", 0))
        if not wtype or not total_lf:
            continue
        page = wt.get("_page")
        # Letter-suffixed types (real SVR finding: "2D"/"4D" for double-sided
        # walls) often have no schedule row of their own -- the schedule only
        # lists the bare numeric type. Fall back to that base type, but only
        # after an exact match fails, so a firm that *does* give the suffixed
        # type its own row (different spacing/hardware) still gets that row.
        base_type = re.sub(r"[A-Za-z]+$", "", wtype) or wtype
        row = (
            schedule_by_key.get((page, wtype))
            or schedule_by_key.get((page, base_type))
            or global_schedule_by_type.get(wtype)
            or global_schedule_by_type.get(base_type)
        )
        if not row:
            continue
        spacing_in = _as_number(row.get("transfer_spacing_in", 0))
        if not spacing_in:
            continue
        tokens = _valid_hw_tokens(row.get("transfer_hardware") or "")
        if not tokens:
            continue
        primary, alternates = tokens[0], tokens[1:]
        qty = math.ceil(total_lf * 12 / spacing_in)
        entry = totals.setdefault(primary, {
            "base": 0, "types": [], "alternates": set(),
        })
        entry["base"] += qty
        entry["types"].append(f'type {wtype}: {total_lf:g} lf @ {spacing_in:g}" o.c.')
        entry["alternates"].update(alternates)

    results = []
    for model, entry in totals.items():
        w = _with_waste(entry["base"], "hardware")
        note = "derived from shear wall LF x schedule spacing (" + "; ".join(entry["types"]) + ")"
        alt_models = sorted(m.upper() for m in entry["alternates"] if m.upper() != model.upper())
        if alt_models:
            note += (
                f" (schedule also lists alternate models: {', '.join(alt_models)}"
                " — verify which applies before ordering)"
            )
        results.append({
            "hanger": model, "size": "", "spacing_in": 0,
            **w, "estimated": True, "note": note,
        })
    return results


def estimate_quantities(result: dict) -> dict:
    """
    Main entry point. Takes the aggregated pipeline result dict and returns
    preliminary quantity estimates organized by phase.
    All items marked estimated=True.
    """
    project = result.get("project", {})
    total_sqft = project.get("total_sqft", 0)

    # `or {}` (not just a default arg) so an explicit None value in the
    # aggregated result (e.g. a malformed roof_framing) degrades to an empty
    # dict instead of propagating None into estimate_* calls below.
    floor_framing = result.get("floor_framing") or {}
    wall_framing = result.get("wall_framing") or {}
    roof_framing = result.get("roof_framing") or {}

    # Use fallback sqft for presence checks so sheathing always generates
    # even when the plan set didn't state a building area.
    effective_sqft = total_sqft or _TYPICAL_RESIDENTIAL_SQFT
    has_floor = bool(floor_framing.get("joists") or effective_sqft)
    has_roof  = bool(roof_framing.get("rafters")  or effective_sqft)
    has_walls = bool(wall_framing.get("exterior_walls") or effective_sqft)

    display_sqft = total_sqft or effective_sqft

    # Isolate the newer, less battle-tested estimators so a single malformed
    # entry can never wipe out the already-validated, client-confirmed
    # floor_framing/wall_framing/plywood estimates computed in this same
    # function.
    try:
        hardware_estimate = estimate_hanger_hardware(floor_framing, roof_framing, total_sqft)
    except Exception:
        hardware_estimate = []
    try:
        hardware_estimate = hardware_estimate + estimate_shear_transfer_hardware(wall_framing)
    except Exception:
        pass
    try:
        rafters_estimate = estimate_rafters(roof_framing, total_sqft)
    except Exception:
        rafters_estimate = []
    try:
        beams_estimate = estimate_beams(floor_framing)
    except Exception:
        beams_estimate = []

    quantities = {
        "total_sqft": display_sqft,
        "estimated": True,
        "note": "Preliminary estimates — verify quantities before ordering",
        "floor_framing": estimate_floor_framing(floor_framing, total_sqft),
        "wall_framing":  estimate_wall_framing(wall_framing, total_sqft),
        "plywood":       estimate_plywood(
            total_sqft, has_floor, has_roof, has_walls,
            floor_sheathing=floor_framing.get("sheathing"),
            wall_sheathing=wall_framing.get("sheathing"),
            roof_sheathing=roof_framing.get("sheathing"),
        ),
        "hardware":      hardware_estimate,
        "rafters":       rafters_estimate,
        "beams":         beams_estimate,
    }

    # Concrete waste — 8% buffer for spills, over-pour, and form blow-out
    concrete_cy = result.get("foundation", {}).get("concrete_cubic_yards", 0) or 0
    if concrete_cy:
        w = _with_waste(concrete_cy, "concrete")
        quantities["concrete"] = {
            **w, "estimated": True,
            "note": f"{concrete_cy} CY extracted from plans + 8% waste allowance"
        }

    return quantities
