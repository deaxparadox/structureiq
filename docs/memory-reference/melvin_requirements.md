---
name: melvin-requirements
description: "Melvin Guzman's full original requirements for the AI construction estimator — what he actually asked for vs what V1 built"
metadata: 
  node_type: memory
  type: project
  originSessionId: f4a8d6e3-3f72-4137-a37c-221a84e5f8f9
---

## Melvin's Original Requirements (verbatim)

AI construction estimator specializing in California residential foundation and rough framing projects.

Analyze the uploaded plans and provide:
1. Complete material takeoff
2. Labor estimate
3. Equipment costs
4. Waste factors
5. Simpson hardware list
6. Foundation quantities
7. Framing lumber quantities
8. Sheathing quantities
9. Procurement-ready material list
10. Suggested construction schedule

Organized by: Foundation, Floor framing, Wall framing, Roof framing

Include: Lumber sizes, Linear feet, Piece counts, Sheet counts, Concrete yardage, Rebar quantities, Hardware quantities

Output: Professional estimating format ready for client proposals and procurement.

Company: Mel's Builders Pro Systems — "On Time, On Budget, Beyond Expectations."

---

## Gap Analysis: Built vs Required

| Requirement | Status | Notes |
|---|---|---|
| Simpson hardware list | ✅ Built | Model + qty table in PDF report |
| Lumber sizes | ✅ Built | Species, grade, design values extracted |
| Foundation quantities (concrete CY, rebar) | ⚠️ Partial | Specs extracted; CY=0 on most PDFs (graphical plans) |
| Hardware quantities | ⚠️ Partial | Quantities often 0 — extracted from schedules not drawings |
| Rebar quantities | ⚠️ Partial | Grade/spacing extracted; linear feet and piece counts = 0 |
| Complete material takeoff | ❌ Not built | Requires LF + piece counts from drawings |
| Framing lumber quantities (LF, piece counts) | ❌ Not built | Needs geometry reading from framing plans |
| Sheathing quantities (sheet counts) | ⚠️ Partial | Estimated from sqft (87 sheets = real order 86 ✅) |
| Waste factors | ❌ Not built | Formula-based — can build now, no blocker |
| Procurement-ready material list | ❌ Not built | Requires accurate piece counts (Phase 2 hard wall) |
| Labor estimate | ✅ Built (2026-06-15) | Rate sheet × quantities → line items + total in PDF/results |
| Equipment costs | ✅ Built (2026-06-17) | concrete_pump, crane, scaffold rates × derived quantities |
| Suggested construction schedule | ❌ Not built | Blocked on Melvin's production rates (hrs/unit) |

**V1 covers ~3 of 10 requirements.** The remaining 7 require either:
- Geometry extraction from graphical drawings (LF, piece counts, CY, sheathing)
- Derived calculations (labor, equipment, schedule, waste)
Neither was built.

## Why the gap exists

Early sessions identified that quantities live in graphical drawing geometry (dimension lines, layout grids), not the text layer. A scope decision was made to ship "specs + hardware + connections" as V1 and defer quantity takeoff to V2. This was documented as resolved but Melvin's full requirements were never saved to memory, causing repeated context loss across sessions.

## Raster PDF Gap (blocking for real-world use)

Many real-world construction plans are scanned or stamped — no text layer. V1 silently fails on these:
- Finds 0 pages, completes in ~2 seconds, returns empty results
- No error shown to user — looks like it worked but extracted nothing
- Paseo Miramar (571 Paseo Miramar RTI Stamped Plans.pdf) confirmed this failure

**Status: ✅ DONE (2026-05-23)**
- `app/backend/app/pipeline/raster.py` created — `is_raster_pdf()` + `classify_pages_raster()`
- `runner.py` auto-detects raster and routes to Vision pipeline
- Validated on Paseo Miramar: foundation LF, rebar LF+qty extracted from scanned PDF

**Auto-detection logic:** If after classifying all pages, 0 relevant pages found AND total page text length is near zero → flag as raster PDF, switch to raster pipeline.

## Classification Architecture Problem (production blocker)

Current text pattern matching (`classify.py`) was reverse-engineered from 6 test PDFs only. Every new SE firm has a different title block format → new hardcoded pattern required → breaks in production.

**Decision: Vision-first classification is the ONLY acceptable solution.**

Reasons patch-based pattern matching is wrong:
- Every new SE firm breaks it — requires manual intervention
- Mixed PDFs (digital + raster pages) not handled
- Wrong binary raster detection (samples first 10 pages, misses structural pages at page 40+)
- Page ordering assumptions baked in
- Architectural pages before structural pages breaks raster threshold

**Real solution — Vision-first pipeline:**
- Remove `is_raster_pdf()` binary detection
- Remove all hardcoded title block patterns from `classify.py`
- Classify EVERY page via batch Vision thumbnails (4 pages/call, detail:low, ~$0.01/page)
- Per-page detection: each page assessed independently regardless of PDF type, order, or firm
- Same approach already proven in `raster.py` — just apply it universally
- Text extraction still used for extraction phase (cheaper) when text layer exists; Vision used when not

**How to apply:** Do not add new patterns to classify.py. The correct fix is replacing the classification layer entirely with Vision-first. This is the next architecture task.

## What needs to be built next

**Phase 1.5 — Raster PDF support (blocking):**
- Auto-detect raster PDFs in `runner.py`
- Route to Vision-based classification + extraction
- Show user feedback when raster detected

**Phase 2 — Quantity Takeoff (the core gap):**
- Linear feet: read dimension annotations from foundation/framing plans via Vision
- Piece counts: count members from framing plan layouts via Vision
- Concrete CY: footing LF × cross-section area (requires LF first)
- Sheathing sheets: floor/wall/roof area ÷ 32 sqft per sheet
- Rebar quantities: LF × spacing from foundation plan

**Phase 3 — Derived outputs (after quantities):**
- Waste factors: apply standard % per material type
- Procurement list: aggregate all quantities by material
- Labor estimate: quantity × labor unit rate (needs Melvin's rate sheet)
- Equipment costs: based on CY of concrete + project scope
- Construction schedule: standard residential phases with durations

**How to apply:** Always check this file at session start. Never assume V1 = complete. Melvin's full ask is a complete estimating system, not just a spec extractor.
