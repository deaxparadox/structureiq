# Spacing-Based Hardware Quantity Estimation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Estimate Simpson hanger/clip hardware quantities (e.g. LUS joist hangers) from joist/rafter spacing + floor/roof area, for the "TYP"-distributed hardware that can't be counted from schedules or detail callouts — approved by Melvin 2026-08-20 with an explicit 15% waste factor.

**Architecture:** Extend the existing `quantities.py` calculated-estimate pattern (already proven for wall studs and sheathing — 385+10%=423 wall studs and 87 sheathing sheets both confirmed correct by Melvin) with a new `estimate_hanger_hardware()` function. It reads a new `hanger` field on joist/rafter extraction entries (sourced from the "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE"-style table visible on many framing plan pages — confirmed present on `3611 Locke Ave -Plans.pdf` page 6/S3) and multiplies the existing spacing-derived piece count by 2 (hanger per joist end), applying a new, separate 15% hardware waste factor. Floor and roof counts for the same hanger model are summed (not deduped to one), matching the real-world pattern in Melvin's own Ganahl order (`LUS210: 380 [floor] + 30 [roof] = 410`).

**Tech Stack:** Python 3.11/3.13, pytest, existing `app/backend/app/pipeline/quantities.py` / `prompts.py` / `app/report/generator.py` modules — no new dependencies.

**Spec:** This plan document is self-contained; the design was worked out directly against the current codebase (see "Design decisions" below) rather than a separate spec doc, per user + client discussion on 2026-08-20 (see `memory/pipeline_state.md` "UPDATE 2026-08-20" and `TODO.md` "2026-08-20 — Melvin approved spacing-based quantity estimation").

## Global Constraints

- **Never touch `estimate_floor_framing` / `estimate_wall_framing` / `estimate_plywood`** — these are already validated and client-confirmed (385+10%=423 studs, 87 sheathing sheets vs. real 86). The new code must be additive only, to avoid regressing a working, trusted calculation.
- **15% waste factor for this hardware category is fixed and separate from the existing 10% lumber waste** — do not reuse `WASTE_FACTORS["lumber"]` for hardware; add a distinct `"hardware": 0.15` entry.
- **Never invent a hanger model.** If a joist/rafter entry has no `hanger` value, skip it — do not default to a guessed model. This is the same "never return unverified quantities as confirmed" principle as CLAUDE.md rule 5, applied to the model name, not just the count.
- **All output items must carry `estimated: true`** when the underlying count is spacing-derived (not from an explicit `qty_pieces` extraction), consistent with the rest of `quantities.py`.
- **CLAUDE.md rule 4:** this pipeline/schema change must be validated against a real test PDF (not just unit tests) before being considered done — Task 5 covers this using `3611 Locke Ave -Plans.pdf`, which has a real, visible joist/hanger schedule table (`FJ1: 2x6@16"O.C. → LUS`, `RJ1: 2x8/2x10@24"O.C. → LUS/LRU/SUL`, etc., on page 6 / sheet S3).
- **CLAUDE.md rule 6:** schema changes cascade — this adds one field (`hanger`) to the existing `joists`/`rafters` array items and one new top-level key (`quantities.hardware`). The frontend (`ResultsPanel.tsx`) renders `quantities` generically with no hardcoded keys (verified — no `quantities`/`hardware` references exist there today), so no frontend change is required. The PDF report generator DOES need an explicit new section (Task 4) since it renders `quantities` sub-keys by name, not generically.

---

## Design decisions (context for the implementer)

1. **Where hanger data comes from:** framing plan pages often include a legend/schedule table mapping a joist/rafter mark to its hanger model (e.g. "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE": `FJ1 | 2X6@16"O.C. | LUS`). This table is usually on the SAME page as the plan itself (confirmed on Locke Ave page 6, classified as `foundation` category but containing both the framing plan and this legend). The extraction prompt for `floor_framing`/`roof_framing` already asks Gemini to read "any joist sizes, beam sizes... visible as annotations" — this plan adds one more field (`hanger`) to the existing `joists`/`rafters` JSON schema so that table gets captured when present.
2. **Why floor + roof are summed, not deduped:** `estimate_floor_framing`'s existing dedup-by-highest-qty logic exists to avoid double-counting the SAME physical run re-extracted from multiple PDF pages. Floor and roof hangers of the same model are DIFFERENT physical installations and must add together — this is exactly how Melvin's real Ganahl order works (`LUS210: 380 + 30 = 410`, `memory/procurement_format.md`). The new function dedupes within each category (floor, roof) by `(hanger, size, spacing_in)` taking the highest base count, then SUMS across floor vs. roof for the same hanger model.
3. **Why a new `_member_base_qty` helper instead of reusing `estimate_floor_framing`'s internals:** `estimate_floor_framing` has no function boundary around its base-quantity formula (it's inlined). Extracting a shared helper risks touching already-validated, client-confirmed code for no real benefit here — so the new estimator gets its own small helper, independently tested, leaving the existing function untouched.

---

### Task 1: `estimate_hanger_hardware()` in `quantities.py`

**Files:**
- Modify: `app/backend/app/pipeline/quantities.py`
- Test: `app/backend/tests/test_quantities.py` (new file)

**Interfaces:**
- Produces: `estimate_hanger_hardware(floor_framing: dict, roof_framing: dict, total_sqft: int) -> list[dict]`
  Each returned item: `{"hanger": str, "size": str, "spacing_in": int, "base_qty": int, "waste_pct": int, "estimated_qty": int, "estimated": bool, "note": str}`
- Consumes: `floor_framing["joists"]` / `roof_framing["rafters"]` — each entry may have `size: str`, `spacing_in: int`, `qty_pieces: int`, and (new) `hanger: str`. Uses existing module-level `_with_waste()`, `_TYPICAL_RESIDENTIAL_SQFT`, `_RAFTER_SIZE_RE`, and `math` (all already present in the file).

- [ ] **Step 1: Write the failing tests**

Create `app/backend/tests/test_quantities.py`:

```python
from app.pipeline.quantities import estimate_hanger_hardware


def test_extracted_qty_pieces_used_directly():
    """When qty_pieces is present, use it directly (2 ends/joist) — not estimated."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, {}, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS"
    assert item["base_qty"] == 80        # 40 joists x 2 ends
    assert item["waste_pct"] == 15
    assert item["estimated_qty"] == 92    # ceil(80 * 1.15)
    assert item["estimated"] is False
    assert item["note"] == "from plan extraction"


def test_spacing_estimated_when_no_qty_pieces():
    """No qty_pieces — derive base count from spacing + floor area, flag estimated."""
    floor_framing = {"joists": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 0, "hanger": "LUS"}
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
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
    ]}
    roof_framing = {"rafters": [
        {"size": "2x6", "spacing_in": 16, "qty_pieces": 10, "hanger": "LUS"}
    ]}
    result = estimate_hanger_hardware(floor_framing, roof_framing, total_sqft=2000)

    assert len(result) == 1
    item = result[0]
    assert item["hanger"] == "LUS"
    assert item["base_qty"] == 100        # (40*2) + (10*2)
    assert item["estimated_qty"] == 115   # ceil(100 * 1.15)
    assert item["estimated"] is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_quantities.py -v`
Expected: FAIL with `ImportError: cannot import name 'estimate_hanger_hardware'`

- [ ] **Step 3: Implement in `quantities.py`**

Add `"hardware": 0.15` to the existing `WASTE_FACTORS` dict (`app/backend/app/pipeline/quantities.py`, near the top):

```python
WASTE_FACTORS = {
    "lumber":   0.10,   # framing lumber + studs: cuts, rejects, miscuts
    "plywood":  0.10,   # all sheathing types: edge cuts, damaged sheets
    "concrete": 0.08,   # over-pour, spills, form blow-out buffer
    "hardware": 0.15,   # joist/rafter hanger hardware — confirmed by Melvin 2026-08-20,
                        # deliberately separate from the 10% lumber waste
}
```

Add the following near the end of the file, after `estimate_plywood` and before `estimate_quantities`:

```python
def _member_base_qty(member: dict, total_sqft: int) -> float:
    """Base joist/rafter piece count — extracted qty_pieces when available,
    else estimated from spacing + floor/roof area. Shared only by
    estimate_hanger_hardware; intentionally NOT used by estimate_floor_framing,
    which has its own already-validated, client-confirmed inline formula."""
    qty_pieces = member.get("qty_pieces", 0)
    if qty_pieces:
        return qty_pieces
    spacing_in = member.get("spacing_in", 16) or 16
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
        seen: dict[tuple, dict] = {}
        for member in members:
            hanger = (member.get("hanger") or "").strip()
            if not hanger:
                continue
            size = member.get("size", "")
            if is_joist and _RAFTER_SIZE_RE.search(size):
                continue  # rafter spec misclassified into floor_framing.joists
            spacing_in = member.get("spacing_in", 16) or 16
            base = _member_base_qty(member, total_sqft) * 2  # 2 ends per member
            key = (hanger.upper(), size, spacing_in)
            extracted = bool(member.get("qty_pieces"))
            if key not in seen or base > seen[key]["base"]:
                seen[key] = {
                    "hanger": hanger.upper(), "size": size, "spacing_in": spacing_in,
                    "base": base, "extracted": extracted,
                }
        return seen

    floor_seen = _collect(floor_framing.get("joists", []), is_joist=True)
    roof_seen = _collect(roof_framing.get("rafters", []), is_joist=False)

    totals: dict[str, dict] = {}
    for source_seen, source_label in ((floor_seen, "floor"), (roof_seen, "roof")):
        for (hanger, size, spacing_in), info in source_seen.items():
            entry = totals.setdefault(hanger, {
                "hanger": hanger, "size": size, "spacing_in": spacing_in,
                "base": 0.0, "extracted": True, "sources": [],
            })
            entry["base"] += info["base"]
            entry["extracted"] = entry["extracted"] and info["extracted"]
            entry["sources"].append(source_label)

    results = []
    for entry in totals.values():
        w = _with_waste(entry["base"], "hardware")
        note = (
            "from plan extraction" if entry["extracted"] else
            f"estimated from {total_sqft} sqft @ {entry['spacing_in']}\" O.C., "
            f"2 ends/member ({'+'.join(entry['sources'])})"
        )
        results.append({
            "hanger": entry["hanger"], "size": entry["size"], "spacing_in": entry["spacing_in"],
            **w, "estimated": not entry["extracted"], "note": note,
        })
    return results
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_quantities.py -v`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/pipeline/quantities.py app/backend/tests/test_quantities.py
git commit -m "feat(quantities): estimate hanger hardware from joist/rafter spacing"
```

---

### Task 2: Wire into `estimate_quantities()`

**Files:**
- Modify: `app/backend/app/pipeline/quantities.py:` the `estimate_quantities` function
- Test: `app/backend/tests/test_quantities.py` (append)

**Interfaces:**
- Consumes: `estimate_hanger_hardware` from Task 1
- Produces: `estimate_quantities(result: dict)["hardware"]` — a `list[dict]` in the same shape as Task 1's output

- [ ] **Step 1: Write the failing test**

Append to `app/backend/tests/test_quantities.py`:

```python
from app.pipeline.quantities import estimate_quantities


def test_estimate_quantities_includes_hardware_key():
    result = {
        "project": {"total_sqft": 2000},
        "floor_framing": {"joists": [
            {"size": "2x6", "spacing_in": 16, "qty_pieces": 40, "hanger": "LUS"}
        ]},
        "wall_framing": {},
        "roof_framing": {},
        "foundation": {},
    }
    quantities = estimate_quantities(result)

    assert "hardware" in quantities
    assert quantities["hardware"][0]["hanger"] == "LUS"
    assert quantities["hardware"][0]["estimated_qty"] == 92
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_quantities.py::test_estimate_quantities_includes_hardware_key -v`
Expected: FAIL with `KeyError: 'hardware'`

- [ ] **Step 3: Wire it in**

In `app/backend/app/pipeline/quantities.py`, inside `estimate_quantities()`, find:

```python
    quantities = {
        "total_sqft": display_sqft,
        "estimated": True,
        "note": "Preliminary estimates — verify quantities before ordering",
        "floor_framing": estimate_floor_framing(floor_framing, total_sqft),
        "wall_framing":  estimate_wall_framing(wall_framing, total_sqft),
        "plywood":       estimate_plywood(total_sqft, has_floor, has_roof, has_walls),
    }
```

Replace with:

```python
    quantities = {
        "total_sqft": display_sqft,
        "estimated": True,
        "note": "Preliminary estimates — verify quantities before ordering",
        "floor_framing": estimate_floor_framing(floor_framing, total_sqft),
        "wall_framing":  estimate_wall_framing(wall_framing, total_sqft),
        "plywood":       estimate_plywood(total_sqft, has_floor, has_roof, has_walls),
        "hardware":      estimate_hanger_hardware(floor_framing, roof_framing, total_sqft),
    }
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_quantities.py -v`
Expected: 6 passed

- [ ] **Step 5: Run the full existing test suite to confirm no regression**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/ --ignore=tests/test_pipeline.py -q`
Expected: all previously-passing tests still pass (92 passed, 1 skipped, plus the new tests from Tasks 1-2)

- [ ] **Step 6: Commit**

```bash
git add app/backend/app/pipeline/quantities.py app/backend/tests/test_quantities.py
git commit -m "feat(quantities): wire hanger hardware estimate into estimate_quantities()"
```

---

### Task 3: Extend extraction prompts to capture the `hanger` field

**Files:**
- Modify: `app/backend/app/pipeline/prompts.py`
- Test: `app/backend/tests/test_prompts.py` (check if this file exists first — if not, create it)

**Interfaces:**
- Produces: `EXTRACTION_PROMPTS["floor_framing"]`, `EXTRACTION_PROMPTS["roof_framing"]`, `RETRY_PROMPTS["floor_framing"]`, `RETRY_PROMPTS["roof_framing"]` — same dict, each value now includes a `"hanger": ""` field in the `joists`/`rafters` JSON schema shown to the model.

- [ ] **Step 1: Check whether `tests/test_prompts.py` already exists**

Run: `ls app/backend/tests/test_prompts.py 2>/dev/null || echo "does not exist"`

- [ ] **Step 2: Write the failing test**

If the file doesn't exist, create `app/backend/tests/test_prompts.py` with this content. If it exists, append these two test functions to it instead:

```python
from app.pipeline.prompts import EXTRACTION_PROMPTS, RETRY_PROMPTS


def test_floor_framing_prompts_request_hanger_field():
    assert '"hanger"' in EXTRACTION_PROMPTS["floor_framing"]
    assert '"hanger"' in RETRY_PROMPTS["floor_framing"]


def test_roof_framing_prompts_request_hanger_field():
    assert '"hanger"' in EXTRACTION_PROMPTS["roof_framing"]
    assert '"hanger"' in RETRY_PROMPTS["roof_framing"]
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_prompts.py -v`
Expected: FAIL (assertion error — `"hanger"` not present)

- [ ] **Step 4: Update the prompts**

In `app/backend/app/pipeline/prompts.py`, find (inside `EXTRACTION_PROMPTS`):

```python
    "floor_framing": """This is a floor framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}],
  "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}],
  "posts": [{"size": "", "height_ft": 0, "qty": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "hardware": [{"model": "", "qty": 0}],
  "notes": []
}

IMPORTANT: For TJI or engineered I-joists (e.g. 11-7/8" TJI-210 @ 16" O.C., 9-1/2" TJI-230), include them in the joists array with the exact model number as the size field (e.g. size: "11-7/8 TJI-210"). Capture spacing_in and span_ft from callouts or the framing plan.""",
```

Replace with:

```python
    "floor_framing": """This is a floor framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}],
  "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}],
  "posts": [{"size": "", "height_ft": 0, "qty": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "hardware": [{"model": "", "qty": 0}],
  "notes": []
}

IMPORTANT: For TJI or engineered I-joists (e.g. 11-7/8" TJI-210 @ 16" O.C., 9-1/2" TJI-230), include them in the joists array with the exact model number as the size field (e.g. size: "11-7/8 TJI-210"). Capture spacing_in and span_ft from callouts or the framing plan.

If a "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" or similar legend table is present (mapping a joist mark like "FJ1" to a hanger model like "LUS"), read the hanger model for each joist mark and set it as the `hanger` field on the matching joists entry. Leave `hanger` empty if no such table is visible — do not guess.""",
```

Find (inside `EXTRACTION_PROMPTS`):

```python
    "roof_framing": """This is a roof framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "rafters": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}],
  "ridge_beam": {"size": "", "linear_feet": 0},
  "hip_valley": [{"type": "", "size": "", "linear_feet": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0},
  "hardware": [{"model": "", "qty": 0}],
  "notes": []
}""",
```

Replace with:

```python
    "roof_framing": """This is a roof framing plan or detail sheet.
Extract ALL of the following as JSON:
{
  "rafters": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}],
  "ridge_beam": {"size": "", "linear_feet": 0},
  "hip_valley": [{"type": "", "size": "", "linear_feet": 0}],
  "blocking": {"size": "", "linear_feet": 0},
  "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0},
  "hardware": [{"model": "", "qty": 0}],
  "notes": []
}

If a "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" or similar legend table is present (mapping a rafter mark like "RJ1" to a hanger model like "LUS"), read the hanger model for each rafter mark and set it as the `hanger` field on the matching rafters entry. Leave `hanger` empty if no such table is visible — do not guess.""",
```

In `RETRY_PROMPTS`, find:

```python
    "floor_framing": """Structural drawing. List any joist sizes, beam sizes, hardware model numbers visible as annotations. Return JSON:
{"joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}], "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}], "posts": [{"size": "", "height_ft": 0, "qty": 0}], "blocking": {"size": "", "linear_feet": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",
```

Replace with:

```python
    "floor_framing": """Structural drawing. List any joist sizes, beam sizes, hardware model numbers visible as annotations, and any hanger model shown in a joist/hanger schedule table. Return JSON:
{"joists": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}], "beams": [{"size": "", "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}], "posts": [{"size": "", "height_ft": 0, "qty": 0}], "blocking": {"size": "", "linear_feet": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",
```

In `RETRY_PROMPTS`, find:

```python
    "roof_framing": """Structural drawing. List any rafter sizes, ridge beam size, hardware model numbers visible as annotations. Return JSON:
{"rafters": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0}], "ridge_beam": {"size": "", "linear_feet": 0}, "hip_valley": [{"type": "", "size": "", "linear_feet": 0}], "blocking": {"size": "", "linear_feet": 0}, "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",
```

Replace with:

```python
    "roof_framing": """Structural drawing. List any rafter sizes, ridge beam size, hardware model numbers visible as annotations, and any hanger model shown in a joist/hanger schedule table. Return JSON:
{"rafters": [{"size": "", "spacing_in": 0, "span_ft": 0, "linear_feet": 0, "qty_pieces": 0, "hanger": ""}], "ridge_beam": {"size": "", "linear_feet": 0}, "hip_valley": [{"type": "", "size": "", "linear_feet": 0}], "blocking": {"size": "", "linear_feet": 0}, "sheathing": {"type": "", "thickness": "", "sheets_4x8": 0}, "hardware": [{"model": "", "qty": 0}], "notes": []}""",
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_prompts.py -v`
Expected: 2 passed (or more, if the file already existed with other tests — all should pass)

- [ ] **Step 6: Run the full test suite to confirm no regression**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/ --ignore=tests/test_pipeline.py -q`
Expected: all pass

- [ ] **Step 7: Commit**

```bash
git add app/backend/app/pipeline/prompts.py app/backend/tests/test_prompts.py
git commit -m "feat(extract): capture joist/rafter hanger model from schedule tables"
```

---

### Task 4: Render the new hardware quantities in the PDF report

**Files:**
- Modify: `app/backend/app/report/generator.py`
- Test: `app/backend/tests/test_report.py`

**Interfaces:**
- Consumes: `data["quantities"]["hardware"]` — `list[dict]` from Task 1/2, each with `hanger`, `size`, `base_qty`, `waste_pct`, `estimated_qty`.

- [ ] **Step 1: Write the failing test**

Add to `app/backend/tests/test_report.py` (append a new test function; keep the existing `test_generate_report_creates_pdf` test as-is):

```python
def test_generate_report_renders_calculated_hardware_section(tmp_path):
    sample_data = {
        "project": {"name": "Test Residence", "address": "123 Main St", "total_sqft": 2000},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {
            "total_sqft": 2000,
            "estimated": True,
            "floor_framing": [],
            "wall_framing": [],
            "plywood": [],
            "hardware": [
                {"hanger": "LUS", "size": "2x6", "spacing_in": 16,
                 "base_qty": 85, "waste_pct": 15, "estimated_qty": 98,
                 "estimated": True, "note": "estimated from 2000 sqft @ 16\" O.C., 2 ends/member (floor)"},
            ],
        },
        "waste_factors": {},
        "notes": [],
    }

    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    assert output_path.exists()
    content = output_path.read_bytes()
    assert content[:4] == b"%PDF"
```

- [ ] **Step 2: Run test to verify current behavior**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_report.py::test_generate_report_renders_calculated_hardware_section -v`
Expected: PASS already (a PDF gets generated either way — this test alone can't prove the new section renders, since ReportLab output is binary). This step exists to lock in "doesn't crash with the new key present" before the visual addition. Continue to Step 3 regardless.

- [ ] **Step 3: Add the new section to `generator.py`**

In `app/backend/app/report/generator.py`, find:

```python
        # Plywood — show Base + Waste% + Order Sheets
        ply_rows = [["Plywood / Sheathing", "Grade", "Base", "+Waste", "Order Sheets"]]
        for item in qty.get("plywood", []):
            base = item.get("base_qty", item.get("estimated_qty", 0))
            wpct = item.get("waste_pct")
            ply_rows.append([
                item.get("description", ""),
                item.get("grade", ""),
                str(base),
                f"+{wpct}%" if wpct else "—",
                str(item.get("estimated_qty", 0)),
            ])
        if len(ply_rows) > 1:
            elements.append(_std_table(ply_rows, [2.5*inch, 1.8*inch, 0.9*inch, 0.9*inch, 1.9*inch]))
            elements.append(Spacer(1, 0.1 * inch))
```

Replace with (adds a new "Calculated Hardware" block right after the plywood table):

```python
        # Plywood — show Base + Waste% + Order Sheets
        ply_rows = [["Plywood / Sheathing", "Grade", "Base", "+Waste", "Order Sheets"]]
        for item in qty.get("plywood", []):
            base = item.get("base_qty", item.get("estimated_qty", 0))
            wpct = item.get("waste_pct")
            ply_rows.append([
                item.get("description", ""),
                item.get("grade", ""),
                str(base),
                f"+{wpct}%" if wpct else "—",
                str(item.get("estimated_qty", 0)),
            ])
        if len(ply_rows) > 1:
            elements.append(_std_table(ply_rows, [2.5*inch, 1.8*inch, 0.9*inch, 0.9*inch, 1.9*inch]))
            elements.append(Spacer(1, 0.1 * inch))

        # Calculated Hardware — hanger counts derived from joist/rafter spacing
        # (separate 15% waste factor from lumber/plywood — confirmed by Melvin 2026-08-20)
        hw_calc = qty.get("hardware", [])
        if hw_calc:
            hw_calc_rows = [["Hardware (calculated)", "Size", "Base Qty", "+Waste", "Order Qty"]]
            for item in hw_calc:
                base = item.get("base_qty", item.get("estimated_qty", 0))
                wpct = item.get("waste_pct")
                hw_calc_rows.append([
                    item.get("hanger", ""),
                    item.get("size", ""),
                    str(base),
                    f"+{wpct}%" if wpct else "—",
                    str(item.get("estimated_qty", 0)),
                ])
            elements.append(_std_table(hw_calc_rows, [2.2*inch, 1.3*inch, 0.9*inch, 0.9*inch, 1.6*inch]))
            elements.append(Spacer(1, 0.1 * inch))
```

Find the existing `_has_qty` line:

```python
    _has_qty = bool(qty.get("floor_framing") or qty.get("wall_framing") or qty.get("plywood"))
```

Replace with:

```python
    _has_qty = bool(qty.get("floor_framing") or qty.get("wall_framing") or qty.get("plywood") or qty.get("hardware"))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/test_report.py -v`
Expected: both tests pass (2 passed)

- [ ] **Step 5: Run the full test suite to confirm no regression**

Run: `cd app/backend && PYTHONPATH=. ../../venv/melvin311/bin/python -m pytest tests/ --ignore=tests/test_pipeline.py -q`
Expected: all pass

- [ ] **Step 6: Commit**

```bash
git add app/backend/app/report/generator.py app/backend/tests/test_report.py
git commit -m "feat(report): render calculated hanger-hardware quantities section"
```

---

### Task 5: Real-PDF validation (CLAUDE.md rule 4) + docs/memory update

**Files:**
- None modified — this is a validation + documentation task
- Modify: `TODO.md`, `docs/pipeline-findings.md`, `memory/pipeline_state.md` (record the outcome)

**Interfaces:** None — this task runs the already-implemented pipeline end-to-end.

- [ ] **Step 1: Rebuild the Docker backend image with all of Tasks 1-4's changes**

Run (from `app/`):
```bash
docker compose build backend
docker compose up -d backend
```

- [ ] **Step 2: Re-copy the test PDF into the (recreated) container**

The container gets recreated on rebuild, wiping any previously-copied file — re-copy every time:
```bash
docker cp "/home/lap-68/Downloads/3611 Locke Ave -Plans.pdf" app-backend-1:/backend/scripts/3611_locke.pdf
```

- [ ] **Step 3: Run the full pipeline via the canonical CLI script**

```bash
docker compose exec backend python scripts/test_pdf.py --pdf scripts/3611_locke.pdf
```

- [ ] **Step 4: Inspect the output JSON for the new fields**

```bash
docker exec app-backend-1 python3 -c "
import json
r = json.load(open('/backend/scripts/output/3611_locke_results.json'))
print('floor_framing joists:', json.dumps(r.get('floor_framing', {}).get('joists', []), indent=2))
print('roof_framing rafters:', json.dumps(r.get('roof_framing', {}).get('rafters', []), indent=2))
print('quantities.hardware:', json.dumps(r.get('quantities', {}).get('hardware', []), indent=2))
"
```

**Pass criteria:**
- At least one `joists`/`rafters` entry has a non-empty `hanger` field (the plan's own schedule table shows `FJ1 → LUS`, `RJ1 → LUS/LRU/SUL`, `CJ1 → LUS`, `FB1 → LUS` — confirmed visible on page 6/S3 of this exact file).
- `quantities.hardware` contains at least one row with `waste_pct: 15` and a plausible `estimated_qty` (not zero, not absurdly large — sanity-check by eye against the plan's floor area and the visible spacing callouts).

**If `hanger` comes back empty on every entry:** this means Gemini isn't reading the schedule table reliably from this prompt wording alone — do not treat this as "done" per CLAUDE.md rule 4. Escalate: either the page needs to be in the Gemini-routed categories (check `_pages` in the output to confirm page 6 was classified into `floor_framing`/`roof_framing`, not `foundation` or `schedules` — if it's landing in a category whose prompt doesn't ask for `hanger`, that's a classification-routing issue to flag, not a prompt-wording issue), or the prompt needs a follow-up iteration (e.g. a dedicated retry pass when `hanger` is empty but a schedule-looking table is visible). Do not silently ship a feature that never populates its key field.

- [ ] **Step 5: Update `TODO.md`**

Add a dated entry recording the validation outcome (pass/fail per Step 4's criteria), following the same style as the existing "2026-08-20 — Melvin approved spacing-based quantity estimation" section already in the file.

- [ ] **Step 6: Update `memory/pipeline_state.md`**

Append the outcome under a new "UPDATE" heading, following the existing convention in that file (dated section, what was built, what was validated, what — if anything — didn't work and needs follow-up).

- [ ] **Step 7: Commit the docs (code was already committed per-task)**

```bash
git add TODO.md docs/pipeline-findings.md
git commit -m "docs: record spacing-based hardware quantity validation results"
```
