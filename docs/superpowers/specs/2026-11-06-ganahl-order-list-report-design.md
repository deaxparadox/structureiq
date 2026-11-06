# Ganahl Order-List Report — Design

## Intent and why

Melvin (the client) said, pointing at a real Ganahl Lumber order (`EST653238.PDF`,
copied into this repo at `docs/superpowers/specs/reference/EST653238.PDF` so any
builder can see the actual layout this design is modeled on) he sent as an
example: **"this is how the list looks like. because the one that is giving has
a lot of information that I don't need."** "The one that is giving"
is our existing narrative PDF report (hardware-by-phase tables, preliminary
quantities, notes). He's not asking for new data — he's asking for the data we
already extract to be reformatted into a flat, familiar materials-order list, the
shape he already works with at the lumber yard.

This branch (`feature/ganahl-order-list-report`) adds that second format without
touching the existing report, pipeline, or frontend in any way a regression could
hide in.

## Goals

- A new, downloadable PDF — a materials order list grouped into sections, each
  with `LN# | QTY | SIZE | LENGTH | DESCRIPTION | FOOTAGE` columns, a per-section
  subtotal, and document-level `BOARD FTG TOTAL` / `SQUARE FTG TOTAL` — modeled
  directly on `EST653238.PDF`'s structure.
- Computed as a pure, derived transform of the data we already extract — no new
  extraction prompts, no LLM calls, no `raw_json` schema change.
- Zero risk to the existing report, pipeline, or frontend results page.

## Non-goals

- **No pricing** (`PRICE`/`UM`/`AMOUNT` columns). Melvin's complaint was about
  format/noise, not about dollar amounts, and we don't have a reliable per-item
  cost source wired into this flow (the existing cost-estimate feature is
  separate, rate-sheet driven, and out of scope here). *My call — flag if wrong.*
- No frontend view/tab for this format. Download-only PDF, same mechanism as
  the existing "Download PDF Report" button (forces download via
  `Content-Disposition: attachment`, not inline browser viewing — confirmed by
  reading `report.py`, same behavior the existing report already has).
- No replacement of the existing report. This ships as a second option
  alongside it.
- No DB schema change. The existing report caches its generated PDF via
  `AnalysisResult.report_pdf_path`; this new PDF is cheap to regenerate (pure
  rendering from already-stored `raw_json`, no new API calls), so it is
  **not cached** — generated fresh on each request, exactly like the existing
  report's fallback path. No new column, no Alembic migration.

## Constraints

- Per `CLAUDE.md` Rule 4: validate against at least one real test PDF before
  calling this done — ideally one from the existing 6 test PDFs **and** the
  Fenton file (the real-world case that has almost no structural
  general-notes content — a good test of the mostly-empty-sections case).
- Per `CLAUDE.md` Rule 5: never present a guess as a confirmed figure. The
  concrete place this bites (resolved below): lumber grade/species text.
- Per `CLAUDE.md` Rule 6: schema changes cascade. We're deliberately avoiding
  this entirely — see "no DB schema change" above. No change to `raw_json`'s
  shape, `classify.py`, or `runner.py` is needed for this design.

## Decided design

### 1. New module: `app/backend/app/pipeline/order_list.py`

`build_order_list(data: dict) -> dict`, a pure function taking the same
aggregated `raw_json`-shaped dict `estimate_quantities()` already takes, calling
`estimate_quantities()` internally (reuses its `estimated_qty`/waste-adjusted
figures — the Ganahl list is literally an order, so we show order quantity, not
base quantity), and returning:

```python
{
  "sections": [
    {"label": "FOUNDATION" | "FLOOR FRAMING" | "WALL FRAMING" | "ROOF FRAMING", "lines": [
        {"ln": 1, "qty": 225, "size": "2 X 4", "length": "10",
         "description": "#1 & BTR DF S4S", "footage": 1500},
        ...
    ], "board_ftg": 5170, "square_ftg": 0},
    ...
  ],
  "board_ftg_total": 21990,
  "square_ftg_total": 4128,
}
```

### 2. Sections: always our existing phase categories — no Level grouping

**Revised after builder-check review surfaced two compounding problems with
the original sheet_no → Level plan:** (1) `aggregate_results()`/
`estimate_quantities()` already merge lumber/plywood/hardware **project-wide**
with no per-page or per-level provenance kept (joists deduped by
`(size, spacing_in)` across all pages; plywood driven off one project-wide
`total_sqft`) — attributing a line item back to a specific level would require
a second, parallel per-level aggregation pipeline, a much bigger build than
this feature warrants. (2) Structural sheet numbering commonly follows a
*discipline sequence* (S-1 general notes, S-2 foundation, S-3 floor framing,
S-4 roof) rather than *building story* — a single-story building's roof sheet
could be `S-4`, which a leading-number-→-Level heuristic would confidently
mislabel "LEVEL 4". That's exactly the kind of wrong-but-confident label
Rule 5 forbids.

**Decision: drop sheet_no threading and Level-grouping entirely.** Sections
always use our existing, already-validated phase categories as labels:
`FOUNDATION`, `FLOOR FRAMING`, `WALL FRAMING`, `ROOF FRAMING` — the same
categories `classify.py` already produces and the current report already
groups hardware by. This gives up the literal "LEVEL 1/2" wording from the
sample but costs nothing extra to build and never risks a wrong label. No
change to `runner.py`/`classify.py`/`_pages` is needed for this design.

### 3. Line items per section

- **Dimensional/sawn lumber** (joists, beams, posts, headers, rafters, wall
  studs — anything with a plain nominal `AxB` size, sourced from
  `estimate_quantities()`'s floor_framing/wall_framing output): `LENGTH` =
  the existing span/height rounded up to a standard stock length, reusing the
  rounding pattern already used for `stud_length_ft` in `quantities.py`
  (round up to the nearest 2ft). `FOOTAGE` = `qty × thickness_in × width_in ×
  length_ft ÷ 12` — **verified against every dimensional-lumber line in
  `EST653238.PDF`**; exact match (e.g. 225 pcs 2×4 @ 10ft → 1,500 bf).
- **Plywood/sheathing** (from `estimate_quantities()`'s plywood output):
  `LENGTH` blank (size already encodes the panel, e.g. `4x8`). `FOOTAGE` =
  `qty × 32 sqft` — also verified exact match against the sample.
  Contributes to `square_ftg_total`, not `board_ftg_total`.
- **Engineered lumber** (TJI, Parallam, Microllam/LVL — detected by product
  name keyword, not a plain `AxB` size): `FOOTAGE` left **blank**. Verified
  these use a distributor-internal conversion factor that doesn't match any
  board-footage or linear-footage formula derivable from the plan — showing a
  number here would look authoritative and be wrong. Still gets `QTY`/`SIZE`/
  `LENGTH`/`DESCRIPTION`; just no footage figure, same as how the sample
  itself leaves hardware rows' footage blank.
- **Hardware** (from `simpson_hardware`/`hardware_by_phase`, same source the
  existing report already uses): `QTY` + `DESCRIPTION` only (e.g. `SST:
  HDUE3-SDS3`), `SIZE`/`LENGTH`/`FOOTAGE` blank — matches the sample exactly.

### 4. DESCRIPTION grade/species text

We don't extract species/grade per individual framing member today, only as a
project-wide note (`lumber_specs`, e.g. "DOUGLAS FIR-LARCH #2 OR BETTER").
Apply that single most-common project-wide grade/species string as the
`DESCRIPTION` suffix on every dimensional-lumber line. This is real extracted
data, applied at project scope rather than per-member — not fabricated, just
generalized. Add one footnote on the rendered PDF (same existing pattern as
the current report's own "* AI-estimated..." disclaimers):

> "Grade/species shown is the plan's default per general notes — verify
> member-specific overrides before ordering."

### 5. Rendering + route

- New function in `app/backend/app/report/generator.py` (or a sibling module,
  builder's call) rendering the `build_order_list()` output in the flat
  ledger-table layout shown in `EST653238.PDF`: continuous `LN#` numbering
  across the whole document, per-section subtotal row, document-level
  `BOARD FTG TOTAL` / `SQUARE FTG TOTAL` at the end.
- New route, e.g. `GET /api/projects/{id}/order-list`, mirroring
  `routers/report.py`'s existing pattern (load `raw_json`, call the builder,
  render, `FileResponse` with `application/pdf`) — not cached, computed fresh
  every request (see Non-goals).
- New frontend button next to "Download PDF Report" (e.g. "Download Order
  List"), hitting the new endpoint the same way `getReportUrl()` is used
  today.

## What's left to the builder

- Exact stock-length rounding table/increment if different from the existing
  2ft-increment pattern already used for `stud_length_ft`.
- Keyword list for detecting "engineered lumber" product names (TJI,
  Parallam, Microllam, LVL, glulam, I-joist — extend as real test files
  surface more).
- Whether `build_order_list()` lives in its own file or inside
  `quantities.py`/`aggregate.py` — pick based on which keeps files focused
  per existing project conventions.
- Picking which of the 6 existing test PDFs to validate against (Fenton
  covers the thin/near-empty case; pick one richer file for the normal case).
