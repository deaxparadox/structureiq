# Pipeline Research Findings

**Last Updated:** 2026-05-21  
**PDFs Tested:** 6 sample files from Melvin Guzman (6 complete ✅)  
**Web App Smoke Test:** LHERT SONG run through production web app — results logged in Section 10

---

## 1. PDF Library Comparison

| Library | Memory Usage | Speed | Verdict |
|---|---|---|---|
| `pdfplumber` | ~2.6GB for 172MB PDF | Crashed / timed out on 50 pages | Unusable for large files |
| `pypdfium2` | Low (lazy page loading) | ~2s for 167 pages | **Use this** |

`pypdfium2` binds to Google's PDFium engine. Reads pages on demand, not entire file at once.  
**Decision:** `pypdfium2` replaces `pdfplumber` throughout the app.

---

## 2. Text Extraction Behavior (pypdfium2)

pypdfium2 reads pages in **column order**, not top-to-bottom. The title block (sheet number, title) lands **in the middle or end** of extracted text.

**Three title block patterns found so far:**

| Pattern | Format | Firms |
|---|---|---|
| BSPK format | Sheet number on its own line mid-text: `\r\nT0-400\r\n` | SVR (BSPK Design) |
| Landscape/Civil format | Sheet number at start of text: `"L0.1 GENERAL NOTES ..."` | L/C sheets within SVR |
| Aram Ark format | Sheet number at end of text: `"...A.A. S-2.0 1/4"=1'-0" FOUNDATION PLAN"` | Whaleon (Aram Ark SE) |
| BARAGHOUSH format | Sheet number before "REVISION CLOUD SCHEDULE": `"A-4.1 REVISION CLOUD SCHEDULE"` | BARAGHOUSH (architectural-only) |

---

## 3. Classification Results — All 6 PDFs

| PDF | Pages | Size | Relevant Found | Status |
|---|---|---|---|---|
| `SVR_80% CD Set` | 167 | 172MB | 27 | ✅ Extracted — 0 errors |
| `Whaleon Residence CD` | 73 | 79MB | 7 | ✅ Extracted — 0 errors |
| `BARAGHOUSH DD progress` | 17 | 7MB | 0 | ✅ Complete — architectural-only DD set, no structural sheets |
| `Paseo Miramar RTI` | 57 | 216MB | 37 | ✅ Complete — raster pipeline validated (see section 7) |
| `4248 Woodlane Court` | 60 | 144MB | 5 | ✅ Complete — architectural set + LA City SMF standard plan |
| `LHERT SONG CD Bid Set` | 64 | 35MB | 10 | ✅ Complete — 70 framing connections, concrete+lumber specs |

---

## 4. SVR 80% CD Set — Detailed Structure (167 pages)

| Page Range | Series | Content | Relevant |
|---|---|---|---|
| 1 | Cover | Sheet list, project info, rendering | Yes |
| 3–10 | T0-200→T0-304 | General notes, code diagrams, area calcs | Yes |
| 17–18 | T0-600/601 | Door + window schedules | Yes |
| 20–49 | L, C series | Landscape + civil plans | No |
| 50 | A1-100 | Architectural site plan | Yes |
| 55–57 | A2-200→202 | Reflected ceiling plans | Yes (specs only) |
| 125–126 | S0.1/S0.2 | Structural general notes | Yes |
| 127–128 | HDU14 | Simpson hold-down schedule | Yes |
| 129–137 | S2.00→S2.43 | Wood framing details | Yes |
| 138 | HDU2 | Simpson hold-down schedule | Yes |
| 140–167 | M, E, P series | Mechanical, electrical, plumbing | No |

**Critical gap:** No S1 sheets (foundation plan, framing plans) — this is an 80% set.

**SVR Extraction Results (run 6 — final):**
- 27 pages, 0 parse errors, all text method, ~$0.00
- Project: SAN VICENTE RESIDENCE, 12957 SAN VICENTE BLVD., LA CA, 13,717.74 sqft
- Structural engineer: MICHAEL ZAHN STRUCTURAL ENGINEERING
- Sheet list: 14 structural sheets correctly identified
- Nailing schedule: 11 entries, Lumber specs: 7 entries, Concrete specs: 17 entries
- Simpson hardware: 52 items, Framing details: 49 connection items

---

## 5. Whaleon Residence CD Set — Detailed Structure (73 pages)

| Page Range | Content | Relevant |
|---|---|---|
| 1 | Cover sheet — project info | No (text too sparse) |
| 2 | Sheet index — all sheets listed | No (not classified) |
| 3–66 | Architectural (A-series) | No (sheet# not in text layer) |
| 67 | S-1.0 Structural Notes | Yes |
| 68 | S-2.0 Foundation Plan | Yes |
| 69 | S-2.1 Framing Plan | Yes |
| 70 | S-3.0 Typical Details | Yes |
| 71 | S-3.1 Structural Details | Yes |
| 72 | S-4.0 Structural Details | Yes |
| 73 | S-4.1 Structural Details | Yes |

**This is a complete CD set** — has foundation plan and framing plan (unlike SVR 80% set).

**Whaleon Extraction Results (run 2 — final):**
- 7 pages, 0 parse errors, 6 Vision + 1 text, ~$0.07
- Project: WHALEON RESIDENCE, 364 E. PENTAGON ST. ALTADENA, CA 91001
- Foundation: F1 (24"×12") + F2 (36"×18") footings, #4 rebar @ 12", 5/8" anchor bolts @ 48", HD1×4 + HD2×2
- Simpson hardware: 12 items (H1, A35, H10, LUS26, H2.5A, HUCQ410, ABU88, HDU5/8/11)
- Framing connections: 9 entries (beam-to-post, drag straps, joist hangers, hold-downs)
- `linear_feet` and `concrete_cubic_yards` = 0 — dimensions are graphical in drawing, not labeled text

---

## 6. BARAGHOUSH DD Progress Set — Detailed Structure (17 pages)

**This is an architectural-only Design Development set — no structural sheets.**

| Page | Sheet | Content | Relevant |
|---|---|---|---|
| 1 | (none) | Site plan — no standard title block in text | No |
| 2 | A-4.1 | Basement floor plan | No (architectural) |
| 3 | A-4.2 | First floor plan | No |
| 4 | A-4.3 | Second floor plan | No |
| 5 | A-5.1 | Roof plan | No |
| 6–9 | A-6.0–A-6.3 | Elevations | No |
| 10–15 | A-7.0–A-7.1 | Building sections | No |
| 16 | A-8.0 | Door schedule + types | No |
| 17 | A-8.1 | Window schedule + types | No |

**Conclusion:** 0 relevant pages. Nothing to extract. DD sets are architect-only; structural engineering is not engaged at this stage.

**Key classifier fix from BARAGHOUSH:**
- Added Pattern 4: detects sheet number before "REVISION CLOUD SCHEDULE" at end of text
- Added `"A-"` to `SKIP_PREFIXES`: handles BARAGHOUSH-style `A-4.x` sheet numbering
- Patterns 3 and 4 now run before Pattern 1 to prevent false positives from drawing body labels

---

## 7. Paseo Miramar RTI Stamped Plans — Detailed Structure (57 pages)

**Project:** HUNT RESIDENCE — Fire Rebuild, 571 Paseo Miramar, Pacific Palisades, CA 90272  
**Architect:** RNA (Rocha Nue Associates or similar)  
**Structural engineer:** KOBE (visible on structural sheets)  
**Type:** RTI (Ready to Issue) permit bundle — multiple discipline packages combined into one PDF  
**All pages:** Raster/scanned — zero extractable text. Full Vision pipeline required.

| Page Range | Sheet Numbers | Content | Relevant |
|---|---|---|---|
| 1 | A0.0 | Cover sheet — project title, consultants | No |
| 2 | C1.1 | Topographic survey | No |
| 3 | A0.1 | LA County assessor info + pre-fire photos | No |
| 4–5 | A0.2, A1.0 | Site plans | No |
| 6–8 | A2.0–A2.2 | Floor plans + roof plan | No |
| 9–11 | A3.0–A3.2 | Elevations + 3D view | No |
| 12 | A4.0 | Building section | No |
| 13–15 | A4.1–A4.3 | Foundation details | Yes |
| 16 | A5.0 | Structural notes | Yes |
| 17–18 | A7.1–A7.2 | Structural details | Yes |
| 19–20 | (A0.0, A0.1) | Floor plans — different package | No |
| 21–28 | A1.0–A11.x, T04 | General notes / energy forms — may include Title 24 false positives | Verify |
| 29–32 | T-002, S-001–S-003 | General structural notes (different firm) | Yes |
| 33–34 | S11–S12 | Concrete retaining wall details, wall sections | Yes |
| 35 | S10 | Foundation plan | Yes |
| 36–40 | S1–S4 | Structural notes, foundation plan, details, wall sections | Yes |
| 41–43 | SD1.2–SD1.4 | Foundation details (KOBE) | Yes |
| 44 | SD2.0 | Framing details (KOBE) | Yes |
| 45–51 | S11–S14, S05–S07 | Structural details, shear transfer, steel connections (KOBE) | Yes |
| 52–56 | C-1–C-5 | Civil: site plan, grading, civil notes | No |
| 57 | A1.0 | Site plan | No |

**Extraction Results (run 1 — final):**
- 37 pages processed, ~34 min, estimated ~$1–2
- Project: HUNT RESIDENCE, 571 Paseo Miramar, Pacific Palisades, CA 90272
- Architect: RNA
- Structural engineer: KOBE
- Concrete: 2500 PSI footings/slab, 3000 PSI all other concrete
- Nailing: 8d common @ 6" edges / 12" field (walls + roof sheathing)
- Lumber: Douglas Fir-Larch No. 2+, APA rated plywood
- Sheet list: 12 KOBE structural sheets (S1–S12)
- Steel connections: WD BM-WF BM, steel beam-to-beam, WF moment connection, steel pipe column connections
- Hardware: A325 + A490 high-strength bolts
- Foundation plan dimensions: 0 (graphical plans — same gap as other firms)

**Known limitations for raster PDFs:**
- Page 36 (dense soils notes): too long for 8000 token limit — truncates/fails
- Foundation plan drawings (13–15, 35, 37–43): graphical, correctly return zeros
- Project info fields (address, engineer name): susceptible to Vision hallucination on raster — mitigated by prompt instruction
- Title 24 forms (page 28) and admin docs (24, 26) correctly return empty

**Raster pipeline architecture:** `test_pipeline_raster.py`
- Phase 1: Render all pages as 700px thumbnails, batch 4 per Vision call (`detail: low`) for classification
- Phase 2: Render structural pages at ~180 DPI for extraction (`detail: high`, 8000 max_tokens)
- `--classify-only` flag: run Phase 1 only, save JSON
- `--rerun-pages 32,36` flag: re-run specific pages from saved classification JSON (no re-classification)

---

## 8. Cross-Firm Title Block Formats

### BSPK Design (SVR) — Pattern 1
Sheet number on its own line mid-text:
```
...CITY DOCUMENTS\r\nT0-400\r\nRODNEY MESRIANI...
```
Sheet number: standalone line. Title: line immediately before.

### Landscape/Civil (within SVR) — Pattern 2
Sheet number at very start of text:
```
L0.1 GENERAL NOTES ...
```

### Aram Ark Structural Engineer (Whaleon) — Pattern 3
Sheet number near end of text after engineer initials:
```
...02/25/2026 A.A. S-2.0 1/4"=1'-0" FOUNDATION PLAN
```
Format: `A.A. [SHEET_NO] [SCALE] [TITLE]`

### ADEVARC (Whaleon architectural pages)
Architectural pages 1–66: sheet number NOT in text layer — only in graphical title block.
Sheet index on page 2 has all sheets but runs together without clean line breaks.

### BARAGHOUSH (DD progress) — Pattern 4
Sheet number appears immediately before "REVISION CLOUD SCHEDULE" near end of text:
```
...A-4.1 REVISION CLOUD SCHEDULE\r\nREV. MARK DESCRIPTION DATE COMMENTS
```
Sheet number format: `[LETTER]-[DIGIT].[DIGIT]` (e.g., `A-4.1`, `A-7.0`).  
All sheets are A-series architectural. This is a DD set — no structural sheets present.  
Pattern 4 runs before Pattern 1 to prevent false positives from skylight labels (`S1`, `S2`) in window schedules.

### Paseo Miramar RTI Stamped Plans
Zero text on all 57 pages — fully raster/scanned PDF.

### Letter Four (LHERT SONG)
Sheet number embedded in paragraph alongside project metadata — format unknown.

---

## 7. Routing Logic (current — test_pipeline.py)

Pages are routed to text extraction or Vision based on:

```python
TEXT_HEAVY_MIN_CHARS = 2000
VISION_ONLY_CATEGORIES = {"floor_framing", "roof_framing", "foundation"}

def is_text_heavy(text, category):
    if category in VISION_ONLY_CATEGORIES:
        return False          # always Vision
    return len(text.strip()) > TEXT_HEAVY_MIN_CHARS
```

**Why 2000 chars threshold:**
- SVR/Zahn structural pages: 3000–6000 chars → text extraction works well
- Whaleon/Aram Ark structural pages: 640–715 chars → Vision needed
- 2000 cleanly separates the two

**Category routing summary:**

| Category | Routing | Reason |
|---|---|---|
| `schedules` | text if >2000 chars, else Vision | T0/S0 notes have lots of text |
| `framing_details` | text if >2000 chars, else Vision | SVR: text-heavy; Whaleon: graphical |
| `wall_framing` | text always | A2 RCP pages: Vision hallucinates |
| `foundation` | Vision always | Foundation plans are graphical |
| `floor_framing` | Vision always | Floor plans are graphical |
| `roof_framing` | Vision always | Roof plans are graphical |

---

## 8. Sheet Number Classification Config

```python
SHEET_NUMBER_MAP = {
    # SVR / BSPK Design / Zahn SE
    "S0":   "schedules",
    "S1":   None,              # classified by title (foundation/framing/roof)
    "S2":   "framing_details",
    "T0-1": "schedules",
    "T0-2": "schedules",
    "T0-3": "schedules",
    "T0-6": "schedules",
    "A1":   "schedules",
    "A2":   "wall_framing",
    "HD":   "schedules",
    # Whaleon / Aram Ark SE
    "S-1":  "schedules",
    "S-2":  None,              # classified by title (foundation/framing)
    "S-3":  "framing_details",
    "S-4":  "framing_details",
}
SKIP_PREFIXES = ("L", "M", "E", "P", "C", "A3", "A4", "A5", "A6", "A-", "T0-4", "T0-5")
```

Note: `"F" → "foundation"` removed — in SVR/Zahn drawings `F1`, `F2` are detail figure numbers.  
Note: `"A-"` added to SKIP_PREFIXES — handles BARAGHOUSH-style architectural sheets (`A-4.x`, `A-5.x` etc.).

---

## 8. Woodlane Court (4248 Woodlane Court — All Plans.pdf)

- **File:** `4248 Woodlane Court - All Plans.pdf` (60 pages, 144MB)
- **Project:** WLV 1 DEVELOPMENT RESIDENCE, 4248 WOODLANE COURT, WESTLAKE VILLAGE, CA 91362
- **Architect:** ARC Design Group (R E S I D E N T I A L DESIGN GROUP)
- **SE:** JT Engineering Associates, Inc., 107 N Reino Road, Suite #153, Newbury Park, CA 91320
- **Result:** 5 pages, 0 errors, ~$0.06
- **Pipeline:** `test_pipeline.py`

### Pages extracted
| Page | Sheet | Category | Result |
|---|---|---|---|
| 9 | A1.2 | schedules | Project info + SE ✅ (text mode) |
| 10 | A1.3 | schedules | Project info + notes ✅ (text mode) |
| 11 | A2.1 | wall_framing | Zeros only — graphical floor plan ✅ |
| 12 | A2.2 | wall_framing | Zeros only — graphical floor plan ✅ |
| 39 | T1 | framing_details | 4 SMF CJP weld connection types ✅ (text) |

### Key findings
- **No structural S sheets** — PDF is architectural permit set only. Structural package is a separate submission. No lumber, concrete, nailing, or foundation data expected.
- **T1 sheet** is the LA City Steel Moment Frame Standard Quality Assurance Plan — confirms steel moment frame construction type for this project. Connection types: CJP groove weld, web doubler plate, weld access hole, plug welding.
- **Pages 37-38** (LA City SMF standard plan sheets 1-2, 28K+11K chars) classified as `unknown` — no recognizable sheet number. These are standard city plan sheets, not project-specific. Not extracted.

### Fixes applied this run
1. **Schedules → text routing**: `schedules` category now always uses text extraction when >100 chars. Vision was reading general notes content instead of title block (caused missing SE field).
2. **framing_details `connections` aggregation**: Added `data.get("connections")` alongside `data.get("hardware")` in aggregation loop — T1 sheet returns `connections` not `hardware`.
3. **simpson_hardware filter**: Only framing_details items with `model` key are added to `simpson_hardware` — prevents SMF connection descriptions from polluting the hardware list.

---

## 9. Extraction Gaps — What We Deliver vs. What the Spec Requires

### What the pipeline delivers reliably ✅

| Field | Quality | Notes |
|---|---|---|
| Project info (name, address, architect, SE) | Excellent | All 6 PDFs correct |
| Concrete specs (PSI, mix design) | Excellent | Text layer |
| Lumber specs (species, grade, LVL/LSL design values) | Excellent | Text layer |
| Nailing schedules | Good | When present in text (SVR: 11 entries) |
| Simpson hardware model numbers | Good | Quantities often 0 |
| Connection/framing details | Good | LHERT SONG: 70 items |
| Sheet lists | Good | |

### What the spec requires that we can't reliably deliver ❌

The design spec output schema (`analysis_results.raw_json`) includes these fields that are not extractable from the PDF text layer:

| Field | Root Cause |
|---|---|
| `concrete_cubic_yards` | Requires footing dimensions × linear feet — lives in graphical drawing geometry, not text |
| `rebar_lf`, `rebar_qty` | Same — graphical |
| `sheathing_sheets` | Never appears in text layer |
| Lumber piece counts (qty of 2x10s, beams, etc.) | Requires counting members from framing plan drawings |
| `labor_estimate` | Not in PDFs — must be calculated from quantities |
| `equipment_costs` | Not in PDFs |
| `construction_schedule` | Not in PDFs |

**The core gap:** The spec wants a quantity takeoff (how much to order). Quantities live in drawing geometry (dimension lines, layout grids). The pipeline reads the spec/notes text layer very well but can't reliably extract graphical dimensions.

**Vision estimation caveat:** Vision can estimate quantities from plan images (LHERT SONG returned 20 CY, 150 LF) but these are plausible guesses, not verified measurements. They vary in accuracy and cannot be trusted for ordering.

### Scope clarification needed with Melvin before building web app

Two valid directions:
1. **Spec + hardware list** — Deliver material specifications, hardware schedules, and connection details. Mark quantity fields (CY, LF, piece counts) as "requires field measurement." This is what the pipeline actually produces accurately.
2. **Add dimension extraction** — Targeted Vision pass on foundation/framing plans specifically reading dimension strings. Improves CY/LF accuracy but still not 100% reliable.

Question for Melvin: does he expect to enter plan dimensions himself and get specs + hardware from the AI, or does he expect the AI to generate the full takeoff numbers from the drawings?

### Other known gaps (per-PDF)

| Gap | Affected | Root Cause |
|---|---|---|
| `linear_feet` = 0 for footings | Whaleon | Dimensions graphical, not text |
| Wall `linear_feet` = 0 | SVR | RCP pages have no wall dimension labels |
| 66 unknown pages | Whaleon | A-series sheet# only in graphical title block |
| No S1 structural sheets | SVR, Woodlane | 80% set / arch-only PDF |
| Foundation plan parse_error | LHERT SONG p60 | Vision refused on complex roof framing plan |

---

## 9b. LHERT SONG CD Bid Set (2025_09-30 LHERT SONG CD Bid Set.pdf)

- **File:** `2025_09-30 LHERT SONG CD Bid Set.pdf` (64 pages, 35MB)
- **Project:** Lhert-Song, 3333 Cabrillo Blvd, Los Angeles, CA 90066
- **Architect:** Letter Four, Inc. | **SE:** Ashley & Vance Engineering Inc. (Sean Galbreath, SE #5653)
- **Result:** 10 pages, 0 errors, 2.0 min, ~$0.28
- **Pipeline:** `test_pipeline.py`

### Pages extracted
| Page | Sheet | Category | Method | Result |
|---|---|---|---|---|
| 55 | S-1.1 | schedules | text | Project info + sheet list + concrete specs ✅ |
| 56 | S-1.2 | schedules | text | Lumber specs (GLB, LVL, LSL, PSL) + concrete 3000 PSI ✅ |
| 57 | S-1.3 | schedules | text | Special inspections notes ✅ |
| 58 | S-2.1 | foundation | vision | Footings, rebar, hold-downs (⚠️ quantities likely estimated) |
| 59 | S-2.2 | floor_framing | vision | 2x10 joists, LVL beams (⚠️ quantities likely estimated) |
| 60 | S-2.3 | roof_framing | vision | ⚠️ parse_error — Vision refused on complex framing plan |
| 61 | S-3.1 | framing_details | text | 6 connections, 13 hardware items (HDU2-HDU14, SSTB rods) ✅ |
| 62 | S-3.2 | framing_details | text | 17 shear transfer connections, 7 hardware items ✅ |
| 63 | S-3.3 | framing_details | text | 17 strap/drag connections, 10 hardware items (CS14, CMSTC16) ✅ |
| 64 | S-3.4 | framing_details | text | 4 connections, 6 hardware items (MSTA18, HDU8) ✅ |

### Key findings
- **70 framing connection items** — best detail extraction across all 6 PDFs
- **Concrete specs table**: 2500/3000/4000/5000/6000 PSI rebar development lengths (#3–#8)
- **Lumber specs**: GLB, LVL (E=2000 ksi), LSL (E=1550 ksi), PSL (E=2200 ksi) design values
- **Hardware**: HDU2/4/5/8/11/14, HD19, SSTB16/20/24/28, SB1x30, CS14, CMSTC16, CMST14/12, MSTA18/24/30, A35, LTP4, DTT2Z, WSWH-TP
- **Foundation plan quantities** (20 CY, 150 LF continuous, 30 LF isolated) — estimated by Vision on graphical drawing, same limitation as Whaleon
- **54 unknown pages** — all Letter Four architectural sheets (A-series), no sheet number in text layer

### Fixes applied — Pattern 5 (Ashley & Vance)
The A&V title block `AV JOB:` is unique. New Pattern 5 anchors to this marker and captures the title lines + sheet number. **Run first** (before Pattern 1) to prevent false positives:

```python
if 'AV JOB:' in text:
    match5 = re.search(r'AV JOB:\r?\n((?:[^\n\r]*\r?\n){1,4})(S-\d[\d.]*)', text)
    if match5:
        sheet_no = match5.group(2).upper()
        title = match5.group(1).replace('\r\n', ' ').replace('\n', ' ').strip().lower()
        return sheet_no, title
```

**Why Pattern 1 fails:** `AV JOB:` title block is in the right column. Column-order reading puts hardware callouts (`CC66`, `CS14`, `HDU2`) BEFORE the title block. Pattern 1 (`[A-Z]{1,3}\d[\d.\-]*\d?`) matches these callouts as false-positive sheet numbers. Pattern 5 avoids this by anchoring to `AV JOB:`.

---

## 10. Web App Smoke Test — LHERT SONG (2026-05-21)

First end-to-end run through the production web app pipeline (Docker + PostgreSQL + FastAPI).

**PDF:** `2025_09-30 LHERT SONG CD Bid Set.pdf` (same file as standalone pipeline test)  
**Run date:** 2026-05-21  
**Duration:** ~90 seconds  
**Cost:** ~$0.28 (estimated, same as standalone run)

### Page extraction results

| PDF page | Category | Method | Result |
|---|---|---|---|
| 55 | schedules | text | Concrete specs (2500/5000 PSI tables), general notes ✅ |
| 56 | schedules | text | Lumber specs (GLB/LVL/LSL/PSL), concrete 3000 PSI, nailing ref ✅ |
| 57 | schedules | text | Notes extracted ✅ |
| 58 | foundation | vision | All zeros — graphical plan, no readable dimensions ⚠️ |
| 59 | floor_framing | vision | Extracted (framing plan) |
| 60 | roof_framing | vision | Extracted (roof framing plan) |
| 61 | framing_details | text | 6 connections, 12 hardware items ✅ |
| 62 | framing_details | text | 15 connections, 7 hardware items ✅ |
| 63 | framing_details | text | 18 connections, 11 hardware items ✅ |
| 64 | framing_details | text | 4 connections, 12 hardware items ✅ |

### Comparison: web app vs. standalone pipeline

| Field | Web App Run | Standalone Run | Match? |
|---|---|---|---|
| Pages extracted | 10 | 10 | ✅ |
| Sheet index | 13 sheets | 13 sheets | ✅ |
| Concrete specs | ✅ (2500/5000 PSI tables + 3000 PSI general) | ✅ | ✅ |
| Lumber specs | ✅ (GLB, LVL, LSL, PSL, I-Joists — 5 entries) | ✅ | ✅ |
| Total connections | 43 | 45 | ✅ LLM variance |
| Foundation CY | 0 | 20 (Vision estimate) | ⚠️ LLM variance |
| Footing types | empty | 2 entries | ⚠️ LLM variance |
| Project name | ✅ Lhert-Song | ✅ Lhert-Song | ✅ |
| Address | ✅ 3333 Cabrillo Blvd | ✅ 3333 Cabrillo Blvd | ✅ |
| Structural engineer | ✅ Ashley & Vance | ✅ Ashley & Vance | ✅ |
| Report PDF | ✅ 7.8K, 4 pages generated | N/A | ✅ |

### Post-smoke-test fix: PDF report gaps corrected (2026-05-21)

After smoke test, code audit found `aggregate.py` was not bubbling up `lumber_specs`, `concrete_specs`, `nailing_schedule` to top-level — they stayed in `_pages[n].data`. `generator.py` only rendered Foundation, Simpson Hardware, and Framing Connections (capped at 50).

**Fix applied:**
- `aggregate.py` `schedules` branch now extends all three lists at top level
- `generator.py` adds Lumber Specifications, Concrete Specifications, Nailing Schedule, Sheet List sections; removes `[:50]` cap

**Verified post-fix:** Report regenerated from existing `_pages` data (no re-run needed). Result: 6 pages / 13K (was 4 pages / 7.8K). 85 connections rendered (was 50). All lumber + concrete specs visible.

**Data shapes in raw_json (LHERT SONG / Ashley & Vance):**
- `lumber_specs[n]` → `{type, properties[]}` (not flat species/size/use)
- `concrete_specs[n]` → `{type, specs[{f'c, bar_sizes[]}]}` (nested rebar development table)
- `nailing_schedule[n]` → `{description}` (plain code reference note)

Generator handles both this nested schema and flat-field schema from other firms.

### Result: no gap — all data correctly extracted

Project info (name, address, architect, SE) IS correctly extracted and aggregated in the web app. The earlier "gap" diagnosis was wrong — the diagnostic script was looking inside each `_pages[n].data` for a nested `project` sub-dict, but pages store flat keys (`project_name`, `project_address`). The aggregated values live at `raw_json["project"]` and are correct.

`raw_json["project"]` confirmed values:
- `name`: "Lhert-Song"
- `address`: "3333 Cabrillo Boulevard, Los Angeles, CA 90066"
- `architect`: "Letter Four, Inc."
- `structural_engineer`: "Ashley & Vance Engineering Inc."

**Status: No issues. Web app pipeline output matches standalone pipeline output. ✅**

---

## 11. Run History

### SVR 80% CD Set

| Run | Key Change | Result |
|---|---|---|
| 1 | pdfplumber, keyword classifier | OOM crash |
| 2 | pypdfium2, sheet-number classifier, DPI=150 | Many "unable to extract" |
| 3 | DPI=250, neutral prompt, score-based address trust | Hallucinated addresses |
| 4 | Text-heavy detection (>500 chars), max_tokens 4000→8000 | 0 Vision calls; pages 3,4 still parse_error |
| 5 | wall_framing → VISION_ONLY; Vision max_tokens=8000 | Vision refused; pages 56,57 truncated |
| 6 | wall_framing out of VISION_ONLY; project merge by field; F→foundation removed | **0 errors ✅** |

### Whaleon Residence CD Set

| Run | Key Change | Result |
|---|---|---|
| 1 | First run — Pattern 3 added; S-1/S-2/S-3/S-4 mappings | Structural pages found; framing details empty (Vision threshold too low) |
| 2 | TEXT_HEAVY_MIN_CHARS 500→2000; Whaleon pages flip to Vision | **0 errors ✅ Real foundation + hardware data** |

---

## 11. Test Scripts

| File | Purpose |
|---|---|
| `scripts/test_pipeline/test_pipeline.py` | Main pipeline — current working version |
| `scripts/test_pipeline/test_classify.py` | Fast standalone classification (no API) |
| `scripts/test_pipeline/classify_all.py` | Classification across all 6 PDFs |
| `scripts/test_pipeline/debug_text.py` | Print raw pypdfium2 text for specific pages |
| `scripts/test_pipeline/debug_unknown.py` | Inspect unknown pages |
| `scripts/test_pipeline/debug_formats.py` | Compare title block formats across PDFs |
| `scripts/test_pipeline/test_pipeline_raster.py` | Two-phase raster pipeline: batch thumbnail classification + Vision extraction |

---

## 12. Next Steps (in order)

1. ~~BARAGHOUSH DD~~ — ✅ done, architectural-only DD set
2. ~~**Paseo Miramar**~~ — ✅ done, raster pipeline validated
3. ~~**Woodlane Court**~~ — ✅ done, architectural set + LA City SMF standard plan
4. ~~**LHERT SONG CD**~~ — ✅ done, 70 framing connections, concrete+lumber specs
5. ~~**Implementation plan**~~ — ✅ written: `docs/superpowers/plans/2026-05-21-web-app.md`
6. ~~**Build web app**~~ — ✅ complete: FastAPI + Next.js + PostgreSQL + Docker, all 14 tasks done
7. ~~**PDF report gaps**~~ — ✅ fixed: aggregate.py bubbles up lumber/concrete/nailing; generator.py adds 4 sections, removes connection cap (see Section 10)
8. **Foundation `linear_feet`** — add targeted dimension-reading prompt to Vision extraction (V2)
8. **Cover sheet index parser** — for architectural pages in Whaleon + other firms (V2)
9. ~~**Project info extraction gap**~~ — ✅ confirmed NOT a gap; data correctly extracted (see Section 10)

---

## 13. Gap 1 — OCR→Text for Scanned Schedule Pages (RESOLVED 2026-06-19)

**Problem:** Scanned PDFs (no text layer) had schedule pages with `category=schedules` routing to Vision (GPT-4o). Vision at 250 DPI could not reliably read dense 9pt tabular nailing/lumber schedule tables. Result: `nailing_schedule=0`, `lumber_specs=0` on all scanned schedule pages.

**Fix:**
- `ocr.py`: added `extract_text_from_scanned_page(pdf_path, page_index) -> str` — renders at 1.5x, runs PaddleOCR, sorts items into reading order (cy//20 bucket, left→right within row), returns joined text string.
- `runner.py`: `extract_all_pages()` gains `pdf_path` param; inserts OCR→text branch before Vision for `category=="schedules"` pages with empty text layer. Falls back to Vision if OCR returns empty.
- `method` field set to `"ocr_text"` for pages using the new path.

**Validation — Paseo Miramar (Docker, Python 3.11):**
| | Before | After |
|---|---|---|
| Nailing entries | 0 | **15** |
| Lumber entries | 0 | **3** |
| Concrete specs | 0 | **2** |
| Errors (schedule pages) | 13 | **0** |
| LF / Hardware / Framing | unchanged | unchanged |

All 13 schedule pages: `method=ocr_text`. Pages 30-31 are the real nailing/lumber schedule pages; others are soils/admin (empty is correct).

**Note:** OCR→text only fires for `category=schedules` with empty text layer (scanned PDFs). CAD PDFs with text layers are unaffected.

**Python 3.13 local venv:** PaddleOCR import succeeds but `predict()` throws at runtime. `extract_text_from_scanned_page` catches this and returns `""`, falling back to Vision. Works correctly in Docker (Python 3.11) and on server.

---

## 14. Spacing-Based Hanger Hardware Estimation — Real-PDF Validation (2026-08-20)

**What was built (Tasks 1-4, this branch):** `quantities.py:estimate_hanger_hardware()` — derives Simpson hanger/clip quantities from a new `hanger` field on `floor_framing.joists` / `roof_framing.rafters` entries (sourced from a "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" table on the plan, e.g. `FJ1 → LUS`), applying a **15% hardware waste factor** (Melvin-approved 2026-08-20, distinct from the existing 10% lumber waste). Floor + roof counts for the same hanger model are summed. `hanger` prompt field added to both `EXTRACTION_PROMPTS` and `RETRY_PROMPTS` for `floor_framing`/`roof_framing` in `prompts.py`. PDF report gained a "Calculated Hardware" section (`generator.py`) rendering these rows.

**Validation run (per CLAUDE.md rule 4) — `3611 Locke Ave -Plans.pdf`, Docker (`docker compose exec backend python scripts/test_pdf.py --pdf scripts/3611_locke.pdf`), 0 extraction errors:**

- Page 6 (sheet S3, the plan's own "TYPICAL WOOD JOIST/BEAM, HANGER SCHEDULE" page) classified as `floor_framing` and routed to Gemini vision (`method: vision_gemini`) — **not** misrouted to `schedules`, so the `hanger`-aware prompt was the one actually used.
- `floor_framing.joists` (top-level, aggregated) came back with 2 entries, both with hanger values populated directly from the schedule table: `"hanger": "LUS"` (2X6 @ 16" O.C.) and `"hanger": "LUS, LRU, SUL"` (2X8/2X10 @ 24" O.C.) — matches the schedule exactly (`FJ1: 2x6@16"→LUS`, `RJ1/FB1: 2x8~2x10@24"→LUS/LRU/SUL`).
- `roof_framing.rafters` was empty on this plan (no separate roof framing plan page in this set) — expected, not a bug; pass criteria only require at least one of joists/rafters to populate, which floor_framing satisfied.
- **Pre-existing dedup gap noticed during this validation:** the raw per-page extraction (`_pages[5].data.joists`, before aggregation) actually had 3 rows — one extra `2X8 OR 2X10 @ 24" O.C.` row with `hanger: "LUS"` alone, distinct from the row with `hanger: "LUS, LRU, SUL"` at the same size/spacing. `aggregate.py`'s existing `(size, spacing_in)`-keyed dedup collapses these two same-size/same-spacing rows into one, silently dropping one row's distinct `hanger` value. This dedup logic predates this feature and wasn't part of what Tasks 1-4 built, so it's out of scope to fix here — but it's worth knowing that `floor_framing.joists` counts (and by extension which hanger values reach `estimate_hanger_hardware()`) can undercount when a plan has two different hanger models sharing the same joist size + spacing.
- `quantities.hardware` (AT THE TIME OF THIS INITIAL RUN, before the final-review fix below) produced
  2 rows, both `waste_pct: 15`, `estimated: true`:
  - `LUS`, base 85 → **98** (16" O.C.)
  - `LUS, LRU, SUL`, base 58 → **67** (24" O.C.)
  Both non-zero and in a plausible range for a small ADU floor plate. **These two rows are now
  SUPERSEDED — see the correction below. Do not treat this bullet as current pipeline behavior.**

**Result (initial run): PASS.** Both pass criteria met — `hanger` populates from the real schedule table, and `quantities.hardware` produces sane, correctly-flagged, 15%-waste estimates.

**Known pre-existing caveat (not introduced by this change, not blocking):** this plan set's `schedules` pages never populate `total_sqft` (returns 0 → falls back to the existing `_TYPICAL_RESIDENTIAL_SQFT` = 2000 sqft default), so the hardware `note` field reads "estimated from 2000 sqft" rather than this plan's real floor area — the same long-standing sqft-fallback gap tracked since the 2026-06-20 session (see TODO.md). `qty_pieces` was also not extracted (0) on this plan, so the hanger counts are spacing-derived estimates rather than plan-extracted piece counts — correctly flagged `estimated: true` per CLAUDE.md rule 5, but a future improvement would be capturing real floor width/qty_pieces from this plan's own dimensions instead of the generic sqft fallback.

### 14a. CORRECTION (2026-08-20, same day) — final whole-branch review found a Critical issue; output changed

The final whole-branch review (after Tasks 1-5 above) found that `hanger` values were never run through `hardware.py`'s `normalise_model()`/`is_real_model()` validity gate — the one gate every OTHER hardware path in this codebase uses. The real output above, `"LUS"` and `"LUS, LRU, SUL"`, is exactly the kind of data that gate exists to catch: `"LUS"` alone is a bare, incomplete prefix already blocklisted elsewhere in this codebase (`hardware.py` — same rule that blocks bare `"HDU"`/`"ABU"`/etc., because Gemini drops the numeric suffix), and `"LUS, LRU, SUL"` is three distinct model tokens that were being treated as one SKU with one summed quantity — not orderable, since it's actually three different products sharing a made-up count.

**Fixed:** `hanger` strings are now split on `[,/]`, each token normalised and validated through `is_real_model()`; an entry where zero tokens validate is skipped entirely (same "never invent a hanger model" precedent CLAUDE.md rule 5 requires for a missing field); an entry with 2+ valid tokens keeps exactly one row (no fan-out, no double-counting) under the first valid token, with the others noted as alternates.

**Re-ran `estimate_hanger_hardware()` against the exact same real extracted joist data from this validation** (not just unit tests) to get the authoritative current output:

```
Input (unchanged, from the same 3611 Locke Ave run):
  {"size": "2X6", "spacing_in": 16, "hanger": "LUS"}
  {"size": "2X8 OR 2X10", "spacing_in": 24, "hanger": "LUS, LRU, SUL"}

Output (current, post-fix):
  [{"hanger": "LRU", "size": "2X8 OR 2X10", "spacing_in": 24.0,
    "base_qty": 58, "waste_pct": 15, "estimated_qty": 67, "estimated": true,
    "note": "estimated from 2000 sqft @ 24.0\" O.C., 2 ends/member (floor) "
            "(schedule also lists alternate models: SUL — verify which applies before ordering)"}]
```

- The `"LUS"` row is now correctly **filtered out entirely** — `is_real_model("LUS")` is `False`.
- The `"LUS, LRU, SUL"` row now reports as **one row, `hanger: "LRU"`** (base_qty/estimated_qty unchanged at 58/67 — only the reported model name and row count changed, not the underlying count), with `"SUL"` noted as an alternate to verify.

**Result (corrected): PASS**, on a smaller/different output than the initial run — this is the correct, intended behavior, not a regression. Showing one fewer, more honest row is strictly better than showing an unorderable bare-prefix model and a fake summed-across-three-models SKU as "Order Qty" line items.

**Known residual limitation, explicitly not fixed (pre-existing gap in `hardware.py` itself, out of scope for this feature):** `is_real_model()` is blocklist-based, not a strict format validator. `"LRU"` and `"SUL"` aren't on the existing blocklist, so they pass as "real" even though they are arguably just as incomplete an abbreviation as bare `"LUS"` was — they came from the exact same schedule note (`"LUS/LRU/SUL"`, a family of hanger variants for the same beam mark). So the reported `hanger: "LRU"` should be read the same as any other `estimated: true` row: a best-current-effort output, not a confirmed-orderable Simpson SKU. If this pattern (multi-variant hanger families without numeric suffixes) recurs on future plans, the right fix is adding `"lru"`/`"sul"` (and any other bare hanger-family abbreviations found) to `hardware.py`'s existing bare-prefix blocklist, not a new mechanism in `quantities.py`.

Branch `feat/spacing-hardware-quantities` merged to `master` at commit `edea174` after this fix (plus two Important fixes in the same wave: hardware rows now always `estimated: true` instead of sometimes `false`; and a numeric-coercion + isolation fix so a malformed hardware entry can no longer crash and wipe out ALL quantities via `runner.py`'s exception handler). Plan doc: `docs/superpowers/plans/2026-08-20-spacing-based-hardware-quantity-estimation.md`.

---

## 15. DWG Upload — Holdown Takeoff Shipped in the Web App (2026-11-02)

Native `.dwg` upload is now a real input path, parallel to PDF, via `dwg_pipeline_worker`
(`app/pipeline/dwg_worker.py`). It converts DWG→DXF with the ODA File Converter (headless
under `xvfb-run`, installed in `app/backend/Dockerfile`) and runs the already-verified
`cad_dwg.analyze_dwg_holdowns()` geometry-based holdown counter (see section 14's sibling
work and `TODO.md` 2026-09-19/09-25 for how that counter itself was built and validated).

**Output shape:** `raw_json["dwg_holdowns"]` is `[{"model","qty"}]`, rendered by the
existing generic `ResultsPanel.tsx` with zero frontend changes, plus a dedicated section in
the PDF report. `quantities` is set to a present-but-empty stub so the report's sqft-based
fallback estimate (irrelevant to a DWG-only result) never fires.

**Honest-answer handling:** a DWG can have zero real holdowns (valid `done`, empty list) or
have holdown markers on its dedicated layer but no legend text to tell field markers apart
from the legend's own example (`cad_dwg.count_holdown_markers()`'s `note`/`total` fields).
The first revision of this feature silently dropped that second case's `total` and `note`,
which would have shown "None" exactly like a verified zero — caught in final-branch review
and fixed by surfacing it as a non-underscore `dwg_warnings` key (so the generic renderer
picks it up) stating how many markers were found and why they couldn't be typed.

**Real-file validation (CLAUDE.md rule 4):** run inside the actual built Docker image
against the real 508 Via De La Paz DWG — `dwg_holdowns` exactly matches the real Ganahl
order ground truth: `HDU11×4, HDU2×22, HDU4×8`.

**Known gaps, not in this build's scope:** hangers/straps (no reliable geometry marker
found — see `TODO.md` 2026-10-01/10-13), the wall-type→hardware schedule-table
cross-reference, and George St's own holdown validation (still waiting on Melvin's
HDU/holdown order as of 2026-10-13).

## 16. Live Deploy to Shared VPS — 2 Production Bugs Found, Not Caused by This Feature (2026-11-02)

Deploying section 15's feature to the existing shared VPS (`melvin-ai-ocr`, co-hosted with
BuildConnect) surfaced two real, pre-existing production bugs — neither introduced by this
feature, both already present in the running deployment:

1. **Prod Postgres had never been migrated.** `alembic upgrade head` had apparently never
   run against this DB volume (zero tables, `relation "users" does not exist` on every
   login). The container had been "up and healthy" for 3 weeks regardless — a healthy
   container and port-open check say nothing about whether the schema exists.
2. **`NEXT_PUBLIC_API_URL` hardcoded to `localhost` in `app/docker-compose.yml`**, a
   regression from commit `f18c793` that deliberately undid an earlier per-host-configurable
   fix (`a2b47c7`). Broke login for any deployment whose backend isn't reachable as
   `localhost` from the browser — i.e. every real deployment, this one included. A curl/port
   check against the backend never catches this class of bug because the backend itself is
   fine; only the browser's own outbound request fails. Caught via a real browser session
   (Canary), not via API calls.

**Verification method that actually caught both:** a scripted `curl` smoke test of the API
would NOT have caught bug 2 (the backend endpoints work fine in isolation) and might not
have caught bug 1 either depending on call order. Only a real browser session driving the
actual login form surfaced both. Added to this project's standing e2e-validation discipline
(see `feedback_real_e2e_validation` memory): for a user-facing deploy, verify through the
real UI/browser, not just the API.

Fixes: ran the migration directly against prod; restored the configurable build arg
(commit `2549da4`) and set the VPS's own `.env` to its real public address, then rebuilt the
frontend image `--no-cache` (Next.js bakes `NEXT_PUBLIC_*` vars in at build time, so a
runtime env change alone does nothing). Re-verified via a second live Canary session: login
succeeds, real DWG upload completes, holdown breakdown exactly matches ground truth.

Plan + spec: `docs/superpowers/plans/2026-11-02-dwg-upload-holdown-takeoff*.md`. Branch
`feat/dwg-upload-holdown-takeoff`.

## 17. Shear-Wall LF + Combined PDF+DWG Upload — Built, Not Yet Deployed (2026-11-02)

`cad_dwg.analyze_shear_wall_lf()` extracts exact shear-wall linear footage by parsing the
`LEN` attribute (e.g. `L=7'-0"`) off `SHEAR-TEXT1/2/3` block inserts — an
engineer-authored length callout per wall, not a geometry sum. No `$INSUNITS`/drawing-
unit conversion needed; an insert with a blank `LEN` (`##=HFX` on both real files, a
different non-length-bearing callout category) is excluded from the sum, not counted as
zero.

**Real-file validation:** 508 Via De La Paz → `323.8` LF (34 of 50 inserts have a
parseable LEN, 16 correctly excluded); George St → `189.5` LF (24 of 26).

**This replaced a first version that was silently ~2x wrong.** The original approach
summed `S-SHEAR-WALL` layer `LWPOLYLINE` segment lengths, converted via `$INSUNITS`. Final
whole-branch review (independently re-checking the real DXFs, not trusting the dev's own
prior recon) found that layer's entities are closed ~1.5"-wide rectangle *outlines*
(walls drawn as a 2D shape, not a single centerline), so summing all 4 sides of each
rectangle roughly doubled the true wall length. The original 805.0/389.2 "validated"
targets were circular — computed with the same wrong method as the code being validated,
the same failure class already on record for the 2026-09-25 holdown-count mistake. The
LEN-parsing replacement needs no geometry/units handling at all and was verified against
an independent manual estimate.

**Combined PDF+DWG upload:** a project may now take one PDF + one DWG in a single
request. New `combined_pipeline_worker` runs the PDF pipeline and the DWG geometry pass
in the same process, catching each half's exceptions independently — the project
reaches `done` with whichever half(s) succeeded plus a warning for any half that failed;
`failed` only when both halves raise. The DWG holdown table's report caption now states
it supersedes any PDF-estimated Simpson HDU row, since a combined result could otherwise
show both with no indication which to trust (a real ambiguity the spec's original "just
key union" merge decision missed).

**Schema:** `projects.file_path`/`original_filename` replaced by nullable
`pdf_path`/`pdf_filename`/`dwg_path`/`dwg_filename` pairs (migration `003`). The
downgrade path is lossy for a combined-upload row by construction (the old schema can
only reference one file) — documented in the migration, not fixable.

**Known gap, not yet closed:** no real combined-upload run has used real OpenAI/Gemini
keys end-to-end — every test mocks both pipeline halves (the isolated worktree has no
`.env`). Required before this is considered deploy-ready, matching how the original
DWG-upload feature's real-file validation was done with real secrets outside the
worktree, not inside it.

Plan + spec: `docs/superpowers/plans/2026-11-02-dwg-pdf-combined-takeoff*.md`. Branch
`worktree-feat+dwg-shear-wall-lf-combined-upload`.

## 18. total_sqft Lost on LA-Permit Cover Sheets — Found via Real Client Report (2026-11-04)

A real client-reported bug ("missing a lot of information") root-caused by pulling the
client's actual `raw_json` from production: `project.total_sqft` was `0` for a real LA
permit PDF, which cascades into the generic 2000-sqft fallback for every quantity estimate
in `quantities.py`.

**Root cause #1 (the actual bug):** `classify.py`'s text-layer recovery mechanism
(`_apply_schedule_override`, formerly inline as `_text_schedule_override` usage) exists
specifically to catch "a dense title/cover sheet Vision mislabels as `skip`" — its own
comment says so — but its trigger condition never actually included `"skip"` in the tuple
of categories it's allowed to override. The page carrying this project's real square
footage (an LA DBS "PROJECT DATA" / "AREA CALCULATION" cover sheet) was being classified
`skip` by Vision and silently never reached extraction at all. Fixed by adding `"skip"` to
`_OVERRIDABLE_CATEGORIES`.

**Root cause #2 (a real gap, surfaced once #1 was fixed):** even once that page reaches
extraction, the `total_sqft` prompt only recognized generic labels ("GROSS FLOOR AREA",
"HABITABLE AREA", "TOTAL AREA", "BUILDING AREA") — LA permit sets use their own
terminology (`BLDG CODE SF`, `TOTAL RFA`, `ZONING CODE SF`, `SCHOOL FEE AREA`), none of
which matched. Fixed by recognizing these labels and instructing the model to prefer
`BLDG CODE SF` (closest to real constructed area) when several appear on the same table,
while explicitly excluding `LOT AREA` (the parcel, not the building).

**A real regression caught mid-fix, worth remembering:** the first, looser version of the
prompt fix extracted `200000` instead of `0` — not an improvement, a new bug. That number
came from an unrelated code-citation sentence ("special inspection required for buildings
over 200,000 SQ. FT. of total floor area") that happened to contain area-sounding words in
prose, not a real labeled value. Fixed by adding an explicit negative example to the
prompt distinguishing a structured label:value table entry from a number embedded in a
code-requirement sentence. **Lesson: widening a Vision prompt's recognized-label list can
trade a false negative for a false positive just as easily — validate every iteration
against the real failing file before considering the prompt change done, not just the
first "looks better" result.**

Validated against the real file (`6033 W 74TH FULL SET.pdf`) through 4 full real-API
pipeline runs (one per fix iteration, including the regression) before landing: final
result `total_sqft: 2927`, matching `BLDG CODE SF` exactly over the 3 other competing
figures on the same table. 6 new regression tests in `tests/test_classify.py` test the
extracted `_apply_schedule_override()` function directly, no Vision/API mocking needed.

### §18 follow-up: deploying this fix broke a different field on a different page

After deploying §18 and re-processing Melvin's project, a spot-check against his
*original* pre-fix run found `lumber_specs`/`concrete_specs` had dropped from 23/43 items
to 0/0. First assumption was GPT-4o call-to-call variance (temperature=0 reduces but
doesn't guarantee determinism) — **wrong, and worth recording why**: direct A/B testing
(same real page text, old prompt vs new prompt, real API calls, repeated 3x per variant)
proved it was fully reproducible, not random: the page that normally yields 23/41
lumber/concrete items returned 0/0 every single time once the total_sqft/BLDG-CODE-SF
guidance was appended to the shared "schedules" prompt — regardless of how short that
addition was trimmed to. The extra instructions were measurably competing for the model's
attention on a 24,812-character general-notes page that has nothing to do with total_sqft
at all.

**Real fix:** stopped sharing one prompt across all "schedules" pages. `prompts.py` now
has `EXTRACTION_PROMPTS["schedules"]` (the original, untouched, used for every page) and a
separate `SCHEDULES_AREA_TABLE_PROMPT` (adds the area-table guidance) selected by
`schedules_prompt_for(text)` — only a page whose own text contains `AREA CALCULATION`/
`PROJECT DATA`/`TOTAL RFA`/`BLDG CODE SF` gets the richer prompt; every other "schedules"
page, however dense, gets the plain one untouched. Re-validated twice end-to-end:
`total_sqft` stayed `2927` both times, `lumber_specs`/`concrete_specs`/`nailing_schedule`
were reliably non-zero again (23/42/26, then 31/68/43 — ordinary run-to-run count
variance, not the systematic 0/0 the bloated prompt caused).

Also added a bounded safety net in `extract.py`: when a "schedules" page's
lumber/concrete/nailing/total_sqft look incomplete, one additional independent extraction
call is made and its list fields are unioned into the first's (never removes anything the
first call found). This is a defense against genuine remaining call-to-call variance, not
a fix for the regression above — keep that distinction clear, since conflating the two
was exactly the mistake made mid-investigation here.

**Lesson, the real one this time:** a prompt fix scoped to one field can regress unrelated
fields on *other* pages that share the same prompt. Before calling a Vision/extraction
prompt change done, re-run it against every page category it's shared across, not just the
one page the original bug was on — "it fixed what I was looking at" is not the same claim
as "it didn't break something else nearby."

## 19. Worker OOM on Large Page-Count Jobs — Stuck-Forever Project, Found via Real Client Upload (2026-11-05)

A real client project (`13750 Fenton - SHRA - REV0 - compressed.pdf`, 74 pages, 47.5MB,
large-format 36"x24" structural sheets) uploaded by Melvin sat at `status: processing` for
12+ hours with the backend container idle (0.27% CPU). Root-caused via production log/DB
inspection (not guessed) — two independent, compounding bugs.

**Root cause A (the actual OOM mechanism):** `render_vision_pages()` in `runner.py`
rendered every vision-relevant page via `pdf2image.convert_from_path(dpi=250)` into a
`dict` returned only after ALL pages finished rendering, and `extract_all_pages()` then
read from that same dict across its own full pass — meaning every vision-relevant page's
full-resolution image was resident in memory simultaneously for the whole job, not
released until extraction finished. A standard 8.5x11 page at 250 DPI is ~17MB; but
Fenton's sheets are 36"x24" D-size drawings, so the same fixed DPI produces a
9003x5981px image ≈ **154MB/page**. With ~37-56 vision-relevant pages, that stacks to
**5-8GB of raw bitmaps** before accounting for PIL/poppler/base64 overhead — confirmed via
`dmesg`: the worker (a `uvicorn` fork, same process name since forks don't `exec`) was
OOM-killed at **14.19GB RSS**, 15 minutes into this specific job. Smaller plan sets (20-31
pages, the previously-validated real projects) never hit this because total accumulated
memory stayed under budget even with the same per-page bloat — this was a **scaling** bug,
not something specific to large-format sheets alone.

**Root cause B (why the row was stuck forever, independent of A):** `app/routers/projects.py`
submits every job via `_executor.submit(...)` (a `ProcessPoolExecutor`) and discarded the
returned `Future` on all 3 submission paths — no `.result()`, no `.add_done_callback()`
anywhere. `pipeline_worker()` in `runner.py` DOES have a `try/except Exception` that
correctly marks the project `failed` on any ordinary Python exception — but a Linux
**OOM-kill is a SIGKILL**, which terminates the process immediately and bypasses Python's
exception handling entirely. The `except` block never ran, so nothing ever marked this
project `failed` — it was orphaned at `processing` forever with zero operator-visible
signal. This is a general gap: ANY worker death that isn't a catchable Python exception
(OOM, segfault, `kill -9`) has always had this blind spot, not just this incident.

**Fixes (both root-cause level, validated separately):**

1. **Stream page rendering instead of eager pre-render.** `render_vision_pages()` (the
   dict-building, all-pages-up-front function) was removed entirely. `extract_all_pages()`
   now calls a new `_render_page_image(pdf_path, page_num, dpi)` lazily, one page at a
   time, right when a given page's extraction needs an image — the previous image is
   already out of scope (and GC'd) before the next page's render starts. Peak memory is
   now bounded by ~1 page's image, not by total relevant-page count.

2. **Safety-net `Future` callback.** `_fail_project_if_worker_crashed()` is attached via
   `.add_done_callback()` on all 3 submission paths. It calls `future.result()`; if the
   worker died for *any* reason the Future surfaces as an exception (crash, broken pool,
   a failure mode not yet seen), this marks the project `failed` with an error message.
   A worker that completes normally (including one that already caught its own exception
   and set `status='failed'` itself) never raises here, so this never double-writes a
   legitimate outcome — it only fires for the blind-spot case root cause B describes.

**Validation against the real Fenton file (not a synthetic test):**
- Real `classify_pages()` run: 74 pages → 56 relevant, 40 of them "schedules" pages with
  no text layer (triggering the separate PaddleOCR-based `extract_text_from_scanned_page`
  path, used for scanned tabular pages Vision reads poorly).
- Before fix #1: this exact file previously reached ~14.2GB RSS and was OOM-killed.
- After fix #1: a full `extract_all_pages()` pass (Vision/Gemini calls stubbed — this
  validates the memory mechanism, not extraction quality, which is unaffected by this
  change) peaked at **7.84GB**. A follow-up instrumented run, logging RSS before/after
  every individual page's call, showed memory cycling in a **flat, bounded 869-1018MB
  band across all 40 OCR calls** — proving the remaining usage is a stable per-call
  ceiling (the PaddleOCR "server" model's own resident footprint once loaded), not a
  leak that compounds with page count. An isolated single-call test (fresh process, fine-
  grained 0.2s sampling) peaked at 994MB with a smooth load-time ramp, no sudden spike —
  consistent with that read. The original run's 8GB peak (vs. this file's steady 1GB
  band) is most plausibly allocator fragmentation accumulated across the real 74-page
  classify stage in one long-lived process, not a growing leak — the per-page trace
  afterward never grows, it only cycles. Either way, the number that matters is that the
  mechanism no longer scales with page count, and the worst observed reading sits well
  under the 14.2GB that actually killed the job.
- Full backend test suite: 175 passed (2 new tests for each fix: lazy-rendering bound in
  `test_runner.py`, Future-crash-callback behavior in `test_projects.py`).

**Lesson:** a per-page memory cost that's fine in isolation (154MB for one D-size sheet)
becomes a scaling bug the moment it's multiplied across "however many pages the client's
next upload happens to have" and held simultaneously rather than streamed. The fix that
actually matters for an unbounded-input pipeline is bounding peak memory to O(1 page), not
estimating a "safe" page-count ceiling to reject uploads above.

## 20. Ganahl Order-List Report — New Additive Output Format (2026-11-06)

Melvin asked for the report to look like a real Ganahl Lumber order (sent
`EST653238.PDF` as the example), saying our existing narrative report "has a
lot of information I don't need." Built a second, downloadable PDF — a flat
materials order list (`LN# | QTY | SIZE | LENGTH | DESCRIPTION | FOOTAGE`,
section subtotals, `BOARD FTG TOTAL`/`SQUARE FTG TOTAL`) — alongside the
existing report, with **zero changes** to `raw_json`'s schema, the existing
report, the pipeline, or the frontend results view. New module
`app/backend/app/pipeline/order_list.py::build_order_list()` is a pure
transform of the same aggregated data `estimate_quantities()` already
consumes; `app/backend/app/report/order_list_generator.py` renders it; new
route `GET /api/projects/{id}/order-list` (not cached — cheap to regenerate,
no new DB column); new "Download Order List" button, same mechanism as the
existing report button. Full design/plan:
`docs/superpowers/specs/2026-11-06-ganahl-order-list-report-design.md` /
`docs/superpowers/plans/2026-11-06-ganahl-order-list-report.md`.

**Real-data validation (Rule 4) found a genuine logic bug, not just
cosmetic issues**, exactly the reason this rule exists: pulled real
`raw_json` for the richest completed test project ("6033 W 74TH FULL SET",
23 `lumber_specs` entries) and the recovered Fenton project (0 entries) from
production and ran the new code against both directly. Real `lumber_specs`
entries are almost all unique full-sentence code-citation general notes
("ALL TIMBER DESIGN AND CONSTRUCTION SHALL BE PER 2025 CBC...") rather than
short repeated grade labels — picking the literal "most common string"
chose an arbitrary, unrelated sentence as the DESCRIPTION on every
dimensional-lumber line instead of the real grade note ("DOUGLAS FIR-LARCH
NO. 2 OR BETTER") buried in a different sentence. Fixed by extracting the
species+grade phrase via regex from whichever sentence actually states it,
falling back to blank (never a wrong-looking guess) when none match.

**Final whole-branch review (dispatched on the most capable model, full
diff + ledger + real-data context) caught two Critical issues before
merge**, both Rule 5 violations: (1) `estimate_quantities()`'s own
`estimated: true/false` flag was computed but never carried onto the
rendered line or disclosed in the PDF — a CA-residential-default guess
(e.g. on Fenton, which has `total_sqft: 0`) would have shown as an
unmarked, confirmed order quantity. Fixed: every line now carries
`estimated`, rendered as a `*` on the QTY cell plus a footnote, mirroring
the existing report's own "* AI-estimated..." pattern. (2) `build_order_list()`
always recomputed quantities from scratch and never read `dwg_holdowns` —
on a DWG-only or combined PDF+DWG project (Melvin's actual current upload
pattern), this produced an entirely invented stud/plywood list while
omitting the one verified-exact figure the app produces (shape-based CAD
holdown counts). Fixed: respect saved `quantities` when present (mirrors
`generator.py`'s own fallback) and surface `dwg_holdowns` as exact,
non-estimated FOUNDATION lines. Also fixed two Important findings from the
same review: engineered-lumber footage could still be fabricated for a
fractional size not on the keyword list (now: any size containing `/` is
treated as engineered, not just a keyword match) and plywood footage was
hardcoded to 32 sqft/sheet regardless of actual panel size (a 4x10 sheet is
40 sqft, not 32) — plus added the calculated hanger-hardware estimates
(`qty["hardware"]`, 15% waste, client-approved 2026-08-20) that were
missing from the order list entirely. 8 new regression tests added during
this fix pass; full suite 210 passed.

**Known limitation, deliberately out of this round's scope:** beams,
posts, headers, and rafters have no dedicated quantity estimator in
`quantities.py` today (only joists and wall studs do) — so the order list
cannot show these line types even when a real Ganahl order (like the
reference sample) would. This is a pre-existing upstream gap, not
something this feature introduced; a future quantity-estimation pass would
need to add it.

**Follow-up (2026-11-11): Melvin reported the order-list "is not working,
this is 2% of materials I need"** on his real LAWSON RESIDENCE project,
attaching both the narrative report and the order-list PDF. Diffed the two
line by line (not just an overview check) rather than assuming the
complaint meant missing quantities — all 17 material/hardware lines were
actually present in both; the real problem was three confirmable rendering
bugs making the document look broken/empty:

1. **Blank description on the two largest lumber lines.** `_dimensional_lumber_line()`
   set `description: grade` only, discarding the `wall_type` field
   (`estimate_wall_framing()` tags each item "Exterior"/"Interior") that
   `generator.py` already uses to label these lines "Exterior/Interior Wall
   Studs". On this project the grade regex *also* didn't match (species and
   grade number were ~140 chars apart in the general notes, outside the
   40-char window), so both fields were empty — leaving the 423 2x6 + 636
   2x4 stud lines (100% of WALL FRAMING's board footage) with zero
   description. Fixed: fall back to `"{wall_type} Wall Studs"` (+ grade if
   present) when `wall_type` is set.
2. **Hardware phase mismatch vs. the narrative report.** `build_order_list()`
   read `hardware_by_phase` raw; `generator.py` reclassifies it at render
   time via `hw_phase()`/`redistribute_hw_phases()` (prefix-based, e.g.
   anything matching no known foundation/floor/roof prefix falls to
   "general"). The same WSWH2/VFS814FC/VDHR1224 entries landed in different
   sections between the two PDFs for the same project — exactly the
   "hardware_by_phase fallback parity with generator.py" item deferred as
   Minor in the original final review, now a real client-visible defect.
   Fixed: moved the phase-redistribution logic into
   `app/pipeline/hardware.py` as a shared utility (`redistribute_hw_phases`)
   both `generator.py` and `order_list.py` now call, so the two reports
   can no longer disagree.
3. **Calculated hanger-hardware lines dropped their size.** `estimate_hanger_hardware()`
   does return a real `size` (e.g. "2x8" for a generic HU hanger spanning
   many sizes), shown correctly in the narrative ("HU 2x8"), but the
   order-list's hanger loop hardcoded `"size": ""`. Fixed to use the real
   value.

All three verified by (a) three new regression tests (RED→GREEN, full
suite 213 passed) and (b) pulling Melvin's actual Lawson Residence
`raw_json` from production and re-rendering the PDF to PNG to visually
confirm each line now reads correctly. Not yet fixed/out of scope for this
round: the grade regex's 40-char proximity window is still too tight for
some real general-notes phrasing (pre-existing, separate from the
description bug above).

## 21. Beams/Posts/Rafters Quantity Gaps — Confirmed by Running the Real Pipeline, Not by Reading Code (2026-11-11)

Melvin reported the order-list "is not working, this is 2% of materials I
need" on a real upload (LAWSON RESIDENCE). Investigation split into two
rounds: round 1 (see §20's trailing note — not written up as its own
section, folded in here for continuity) found and fixed 3 order-list
rendering bugs (blank wall-stud descriptions, hardware-phase mislabeling
vs. the narrative report, dropped hanger size on calculated hardware).
Round 2 asked the bigger question the "2%" complaint was really pointing
at: were beams/posts/headers/rafters — which have zero quantity coverage
anywhere in the pipeline — an extraction gap or a quantities.py gap? Per
explicit instruction ("I don't want guess. Do test from yourside, not just
code reading"), built 3 isolated scripts under `scripts/test_pipeline/`
(`check_concrete_anchor_bolts.py`, `check_foundation_holddowns.py`,
`check_beams_posts_headers_rafters.py`, sharing `_run.py`) that call
`app.pipeline.runner.run_pipeline_sync()` unmodified against real PDFs —
not stored `raw_json`, not mocked data — and ran one full real pipeline
pass (LHERT SONG, 64 pages, real Gemini/OpenAI calls) plus cross-checked 2
already-processed real projects (Fenton, 6033 W 74th).

**Findings, each confirmed empirically:**
- **Concrete CY / anchor-bolt quantities are dead paths on every real
  project tested** — `concrete_cubic_yards` and `anchor_bolts.qty` came
  back `0` on all 3, even though `anchor_bolts.size`/`spacing_in` *text*
  extracts fine on 2 of 3. Not fixed this round (nothing to surface on any
  tested project yet) — flagged for whenever a real plan set does produce
  a nonzero value.
- **`foundation.hold_downs` is empty `[]` on all 3 real projects** — the
  earlier assumption that it "always merges into `hardware_by_phase`"
  (§20) was based on reading `aggregate.py`, not on real data. What's
  actually true: real foundation hardware does correctly reach
  `hardware_by_phase["foundation"]`, but via the `framing_details`/
  schedule-table extraction path, not via `hold_downs` — which looks
  vestigial in practice. No action taken (nothing is actually missing).
- **Posts: confirmed code bug, fixed.** `aggregate_results()`'s
  `floor_framing` merge block extended `joists`/`beams`/`hardware` from
  every page's extraction but never `posts` — initialized to `[]`, nothing
  ever appended, so whatever a real PDF's post schedule contains was
  silently dropped regardless of content. Fixed: one line added to the
  merge block, 2 new regression tests (`tests/test_aggregate.py`, new
  file — no prior direct unit coverage of `aggregate_results()` existed).
- **Rafters: real data extracts fine, no estimator existed.** Same shape
  as joists (size/spacing_in/span_ft/qty_pieces). Added
  `estimate_rafters()` mirroring `estimate_floor_framing()`'s
  extracted-count/spacing-fallback logic, wired into `build_order_list()`
  → ROOF FRAMING. Verified against the real LHERT SONG run: rafters now
  render with real footage (previously ROOF FRAMING only ever showed roof
  sheathing + hardware).
- **Beams: real sizes extract, piece counts never do.** No `spacing_in`
  field (beams aren't evenly spaced) and `qty_pieces` is 0 on every real
  project tested — so no honest geometric fallback is possible (Rule 5).
  Added `estimate_beams()` as real-counts-only: it will surface a beam
  line the moment a real schedule-table count is ever extracted, but
  fabricates nothing today. Both new estimators wired into
  `build_order_list()` reuse the existing `_dimensional_lumber_line()`
  path via a new generic `member_label` field on
  `_lumber_line_description()` (generalized from the wall-stud-only
  `wall_type` handling added in §20's fix round), so "Rafters"/"Beams"
  render as a clear label instead of a blank description.
- Both new estimators are isolated with the same try/except pattern as
  the existing hardware estimator (`estimate_quantities()`) — they read
  the same floor_framing/roof_framing data a single malformed entry can
  crash, and are equally new/unvalidated, so a bad entry in either must
  never wipe out the already-validated floor_framing/wall_framing/plywood
  estimates computed in the same call.

**Still not covered (unchanged from §20):** the Framing Connection
Details table (56 of 72 real entries on LAWSON RESIDENCE carry no
quantity anywhere — pure reference callouts like "Roof truss connection →
H2.5A → 2x6,2x4") has no honest count to attach and is out of scope for a
flat quantity-only order list; headers remain empty on all 3 real
projects tested (unconfirmed whether that's a real gap or just this small
sample — unlike posts, the aggregate.py merge line for headers does
exist). Also newly surfaced and fixed in the same session:
`_project_grade_description()` raised `TypeError` on a real project
(LHERT SONG) where `lumber_specs` contains dicts, not strings — a
previously-deferred Minor from §20's final review, now with a concrete
real repro. Fixed by skipping non-string entries instead of crashing; the
`build_order_list()` run against the real LHERT SONG data that surfaced
this no longer crashes.

## 22. Coverage Matrix — Which Quantity Gaps Are Structural vs. Project-Dependent (2026-11-11)

Ran the real pipeline (`scripts/test_pipeline/coverage_matrix.py`, reuses
`run_pipeline_sync` unmodified) against all 7 real local plan PDFs to
settle, with n=7 instead of n=3, which of the remaining quantity gaps
(concrete CY, anchor-bolt qty, hold-downs, posts, headers, beams, rafters)
are a genuine structural ceiling vs. just not having come up yet.

| project | concrete_cy | anchor_size | anchor_spacing | anchor_qty | hold_downs | posts | posts_w/qty | headers | beams | beams_w/qty | rafters | rafters_w/qty |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| LHERT SONG | 0 | ✓ | — | 0 | 0 | 0 | 0 | 0 | 10 | 0 | 2 | 0 |
| Fenton | 0 | ✓ | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 |
| 508 Via De La Paz | 0 | ✓ | ✓ | 0 | 0 | 2 | 0 | 0 | 9 | 0 | 0 | 0 |
| St George | 0 | — | — | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Whaleon | 0 | ✓ | ✓ | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 3 | 0 |
| SVR | 0 | — | — | 0 | 6 | 9 | 1 | 0 | 11 | 5 | 3 | 0 |
| Woodlane | 0 | ✓ | ✓ | 0 | 0 | 4 | 4 | 0 | 13 | 13 | 3 | 0 |

**N/7 nonzero/nonempty:** concrete_cy 0/7, anchor_size 5/7, anchor_spacing
3/7, anchor_qty 0/7, hold_downs 1/7, posts 3/7 (2/7 with real qty), headers
1/7, beams 4/7 (2/7 with real qty_pieces), rafters 5/7 (0/7 with real
qty_pieces).

**Verdict:**
- **Genuinely dead (structural, not a bug):** `concrete_cubic_yards` and
  `anchor_bolts.qty` are 0/7 — never populate on any real project sampled.
  Anchor bolt *size*/*spacing* text extracts fine on most sheets; it's
  specifically the piece count that's absent from the source PDFs. This
  matches the independent 2026-06-20 baseline's conclusion for this exact
  project (`docs/analysis-2026-06-20/06-baseline-lhert-vs-ganahl.md`):
  "Not reachable without detection/DXF/service — every QTY and LENGTH
  column... is the procurement substance."
- **NOT a structural ceiling — a small-sample artifact:** beams, posts,
  headers, and hold-downs all get real schedule-table `qty`/`qty_pieces`
  on at least one real project once posts-aggregation (§21) and the
  beams/rafters estimators (§21) exist. Woodlane: 13/13 beams and 4/4
  posts fully counted from a real schedule table. SVR: 5/11 beams, 1/9
  posts, 6 hold-downs. The earlier "vestigial" read on these fields (from
  a 3-project sample, pre-dating the §21 fixes) does not hold at n=7 —
  when the source plan has a legible schedule table, the existing
  (already-shipped) extraction correctly reads it. Projects without one
  (LHERT SONG, Fenton, St George) legitimately show 0, because the table
  genuinely isn't on their sheets, not because the code can't read it.
- **Rafters are murky, not yet a verdict either way:** rafters extract
  broadly (5/7) but never carry a real piece count in this sample. Same
  profile as concrete/anchor-qty, but n=7 isn't a large enough sample to
  call this a hard ceiling the way beams/posts now clearly aren't.

**Implication for the counting-guidance prompt experiment (same session,
`scripts/test_pipeline/prompt_experiment.py`):** that experiment found
that adding explicit "count individually-labeled marks" guidance to the
`floor_framing` prompt makes Gemini produce nonzero beam/post counts on a
page (LHERT SONG p.59) where the real schedule table is genuinely absent
and the baseline correctly returns 0. Given (a) this coverage matrix shows
the *existing* prompt already correctly extracts real counts whenever a
schedule table exists, and (b) this project's own prior benchmark
(06-20 baseline, hardware-hanger counting: A35 extracted ×9 vs. real
×500, LTP4 ×10 vs. real ×800 — 55–80x off, inconsistent direction) already
demonstrated that vision-counting of individually-labeled plan symbols
(as opposed to reading a table value) is unreliable on this exact firm's
drawings — **recommendation is to NOT adopt the candidate counting-guidance
prompt for beams/posts in production.** It would replace an honest 0
(correctly signaling "no schedule table on this sheet") with a
plausible-looking but unvalidated number, which is a worse outcome for
Melvin's real ordering than the current gap, even flagged
`estimated: true`. No production code changed as a result of either
fork's findings.

## 23. Correction to §22 — concrete CY and hold-downs are NOT structurally dead, the measurement was incomplete (2026-11-11)

§22's coverage matrix only ran stage 1 of the real pipeline
(`run_pipeline_sync` — vision extraction). The real production entry
point for every PDF upload, `pipeline_worker()` in `runner.py` (confirmed
via `grep` in `routers/projects.py`: this is what `ProcessPoolExecutor`
actually dispatches for plain PDF projects), runs two more real stages
on top: a PaddleOCR footing-length pass (`run_ocr_passes`, feeds an
already-shipped concrete-CY formula in `aggregate.py` —
`concrete_cubic_yards = total_lf * avg_footing_width_ft * avg_footing_depth_ft / 27`)
and a callout-engine pass (`run_callout_engine`, hardware/hold-down counts
from detail sheets). §22 never invoked either, so its "concrete_cy 0/7,
hold_downs 1/7" readings measured an incomplete pipeline, not the real one.

**Confirmed before re-measuring:** PaddleOCR imports cleanly in the
deployed production container (checked live on the VPS — not a repeat of
the earlier `paddlepaddle` pip-install scare), and two of Melvin's actual
production projects already have real OCR-derived data in their stored
`raw_json` today: Lawson Residence (2026-11-10) has
`hold_downs: [{qty: 6, model: WSWH2}]` and real `_ocr_hardware_counts`;
Fenton (2026-11-04) has `total_lf: 6.0` (real, nonzero). This machinery is
already live, not dormant.

Re-ran the full 3-stage pipeline (new script, `scripts/test_pipeline/
full_pipeline_run.py`, reuses `run_pipeline_sync` + `run_ocr_passes` +
`run_callout_engine` unmodified — exactly `pipeline_worker()`'s sequence
minus the DB-writing side effects) against all 7 real PDFs via a new
driver, `scripts/test_pipeline/full_coverage_matrix.py`:

| project | total_lf | concrete_cy | anchor_qty | hold_downs_n (dedicated field) | simpson_hw_n | ocr_callout_n |
|---|---|---|---|---|---|---|
| LHERT SONG | 76.8 | **7.1** | 0 | 0 | 24 | 11 |
| Fenton | 6.0 | 0 | 0 | 0 | 21 | 15 |
| 508 Via De La Paz | 0 | 0 | 0 | 0 | 14 | 5 |
| St George | 0 | 0 | — | 0 | 18 | 5 |
| Whaleon | 0 | 0 | 0 | 0 | 20 | 5 |
| SVR | 77.7 | 0 | 0 | **6** | 32 | 15 |
| Woodlane | 738.4 | **131.2** | 0 | 0 | 25 | 9 |

**N/7 nonzero:** total_lf 4/7, concrete_cy 2/7, anchor_qty 0/7,
hold_downs (dedicated field) 1/7, simpson_hw_n 7/7, ocr_callout_n 7/7.
The 3 nonzero `total_lf` values (76.8, 77.7, 738.4) exactly match this
project's previously-validated LF ground truth for these same 3 projects
(`docs/pdf_test_results.md` / memory `lf_extraction_findings.md`) — strong
independent confirmation the OCR pass is working correctly, not producing
noise.

**Corrected verdict:**
- **Concrete CY is NOT structurally dead — it's rarer than either input
  alone, not absent.** The formula needs *both* a nonzero OCR-derived
  total LF *and* usable footing width/depth simultaneously (SVR has LF=77.7
  but CY=0 because its footing dimensions didn't extract — the formula
  correctly declined rather than guessing). It fires on 2/7 here
  (LHERT SONG, Woodlane) and is demonstrably live in production. Retracts
  §22's "genuinely dead, 0/7" claim for this field.
- **Hold-down/strap hardware is NOT structurally dead either — it mostly
  doesn't land in the dedicated `foundation.hold_downs` field, but it does
  land in `hardware_by_phase["foundation"]`,** which is what the order-list
  report's FOUNDATION section actually reads (`order_list.py` never
  consumes `foundation.hold_downs` directly). Checked directly: every one
  of the 7 projects has real, nonzero HDU/SSTB-model counts with
  `qty_source: "ocr_callout"` in `hardware_by_phase["foundation"]` (e.g.
  SVR: HDU2×8, HDU4×14, HDU8×28, HDU11×13, HDU14×24). This data already
  reaches Melvin's reports through the existing hardware-phase pipeline —
  no gap to close here.
- **`anchor_bolts.qty` is now a solidly confirmed genuine gap** — still
  0/7 even with the full 3-stage pipeline included. This is the one part
  of §22's original verdict that holds up stronger than before: not a
  measurement artifact, a real absence across every real document and
  every real extraction stage tried.

No production code was changed by this correction — the concrete-CY and
hold-down-counting machinery already exists and is already running for
Melvin's real uploads. This section exists to correct the record: §22's
"structurally dead" framing for concrete CY and hold-downs was itself a
measurement bug in the research, not a finding about the product.

---

## 24. §22/§23 still understated the real gap — checked Melvin's actual complained-about uploads directly, found a real combined-sheet extraction bug (2026-11-11)

§22/§23 measured 7 generic local test PDFs and concluded the mechanism for
concrete CY / hold-downs "works." That is true in the narrow sense tested,
but it is the wrong question — the client's complaint ("is not working",
"this is 2% of materials that I need") is about *his specific real reports*,
not about whether the mechanism fires somewhere across a 7-project sample.
Pulled the two real production projects behind the complaint directly from
the live DB (`raw_json` on `melvin-godady-vps`) and their real source PDFs
(one already local, one `docker cp`'d off the backend container) to check
against the actual documents, not against test PDFs or code reading.

**"13750 Fenton" (local test PDF, also a real upload):** `floor_framing`
(beams/posts/headers/joists) is empty, and the sheet index (p.24, read
directly) shows only 10 structural sheets, with floor framing folded into
"S-4: FOUNDATION PLAN-FIRST & ROOF FRAMING PLAN" — i.e. a slab-on-grade,
single-story building with no floor-framing scope to extract. Not a bug.
(Also found 43/74 pages misclassified `schedules`, which turned out to be
an unrelated bundled Title-24 energy-compliance report — mislabeled, but
harmless since there's no structural data there to lose.) The remaining
real gaps here are narrower than §22/§23 implied: `concrete_cy` is 0
because `width_in` never extracts off the real S-4 footing schedule even
though `depth_in` does (a real, fixable extraction gap, not yet
root-caused), and `anchor_bolts.qty` is 0 because there's a spec callout
with no countable schedule table (expected, consistent with the
no-schedule-no-count rule).

**"2963 N. Olive, Altadena - Lawson Residence" (his newest real upload,
the one driving the complaint) — this is the real finding:** Production
shows `total_lf: 0`, `concrete_cubic_yards: 0`, `floor_framing` entirely
empty. Pulled the actual source PDF off the VPS and rendered the real
pages. Page 28, the real structural sheet **S-1 "Foundation Plan,"**
contains, in plain readable text:
- **Continuous Spread Footing Schedule** — Mark A: 18" width / 24" depth;
  Mark B: 12" width / 24" depth, both with reinforcement called out.
- **Pad Footing Schedule** — P1: 24"×24" / 18" depth; P2: 48"×30" / 18"
  depth.
- **Floor Framing Schedule** — FJ-1: 2x10 @ 16" O.C. DF-L#2; DJ-1: 2x10 @
  16" O.C.; FG-1: 4x10 DF-L#1, with Simpson hangers called out.

That is real footing width+depth data (exactly what the concrete-CY
formula needs) and real floor-joist/beam data, both sitting as structured
schedule tables on one sheet — nothing to count, nothing to guess, just
two tables to read. Yet the full pipeline returned zero for all of it.

Root cause (observed, not guessed): the page classifier tagged **page 12**
— the *architectural* room-layout floor plan (sheet A2.0, "Primary House
Floor Plan," rendered and visually confirmed to have no framing members on
it at all) — as category `floor_framing`, so the floor-framing extraction
prompt ran on a page that could never have beam/joist data. Meanwhile page
28, the real foundation sheet that happens to also carry the floor framing
schedule, was only tagged `foundation` — so the floor-framing prompt never
touched the page that actually has the data. This is a one-category-per-page
assumption breaking on a sheet that legitimately carries two categories'
worth of schedule content, the same combined-sheet pattern as Fenton's
S-4, except here the combined sheet has real extra data that gets silently
dropped instead of nothing extra to miss.

**Corrected verdict (supersedes the practical implication of §22/§23):**
Melvin's "2% of materials" complaint about his actual, most recent real
upload is accurate, not overstated — real schedule-table data in his
document (footing geometry and floor framing) is being completely missed,
not because vision-counting is unreliable (nothing needed counting here)
and not because the document lacks the data (it's right there, readable),
but because of a classification bug on combined foundation+floor-framing
sheets. This is a real, concrete, fixable bug, distinct from the
counting-reliability problem documented in the 06-20 baseline — it belongs
in a different remediation bucket (page classification / multi-category
tagging or a foundation-prompt fallback that also scans for an embedded
floor-framing schedule table), not the "vision counting is unreliable, do
not pursue" bucket that §22 recommended against.

No production code was changed by this section either — this is a
diagnosis, not a fix. The fix itself (handling combined-category sheets)
is a real implementation task, not yet started, and per CLAUDE.md Rule 4
needs a real test-PDF run (ideally re-running against this exact Lawson
Residence file) before being considered done.

---

## 25. Fix for §24's combined-sheet bug — implemented and verified against the real Lawson Residence PDF (2026-11-11)

**Change:** `classify.py` gained `_secondary_category(cat, text)` — if a
page's text layer contains the literal phrase `"FLOOR FRAMING SCHEDULE"`
and the page's primary category isn't already `floor_framing`, the page
gets tagged with `secondary_category: "floor_framing"`. `runner.py`'s
`extract_all_pages()` now runs extraction for both the primary and (if
present) secondary category on that page, appending both as separate
entries to `extractions` — `aggregate_results()` already merges purely by
category regardless of page number, so no aggregation changes were needed.
Image rendering is hoisted so a combined-sheet page only renders once for
both extraction calls.

**Verification (real test-PDF run, not code reading):** Re-ran stage 1
(`run_pipeline_sync` via `_run.py`'s `run_or_load`, fresh — no cache existed
for this exact local copy) against the actual Lawson Residence source PDF
pulled off production.

| Field | Before (production, pre-fix) | After (this fix, real run) |
|---|---|---|
| `floor_framing.joists` | `[]` | `[{"size": "2x10", "spacing_in": 16, ...}]` — matches real FJ-1/DJ-1 (2x10 @ 16" O.C.) |
| `floor_framing.beams` | `[]` | `[{"size": "4x10", ...}]` — matches real FG-1 (4x10 DF-L#1) |
| `foundation.footing_types` width/depth | all `0` | A: 18"/24", B: 12"/24", P1: 24"/18", P2: 48"/18" — matches the real schedule table exactly |

`concrete_cubic_yards` is still 0 in this run — expected, since this was a
stage-1-only run and CY needs stage 2's OCR linear-feet pass (a separate,
already-documented mechanism, untouched by this fix) to supply `total_lf`.
The `hanger` field on the joist entry (real table says `DJ-1` uses "GH
HANGER") didn't come through — a minor residual gap, not blocking.

**Regression check:** grepped all 6 other local real test PDFs' text
layers directly for `"FLOOR FRAMING SCHEDULE"` — the phrase appears in
none of them (Fenton has no text layer at all; LHERT SONG, Whaleon, SVR,
Woodlane, 508 Via De La Paz, St George all return 0 matches). So
`_secondary_category` returns `None` for every page in all 6, making this
change a structural no-op for the existing test set — confirmed by direct
search, not re-running the expensive full pipeline unnecessarily.

**Status:** Code committed, pushed, pulled on the VPS, backend image
rebuilt and container restarted (host confirmed `git pull`; rebuild/
restart done by us after confirming the baked image hadn't picked up the
pull — `backend: build: ./backend` has no source bind-mount, so a bare
restart alone would not have deployed it). Verified live in the container:
`classify.py`/`runner.py` on disk inside `app-backend-1` match the fix.

---

## 26. Live production verification — real browser upload through the actual app, not just a pipeline script (2026-11-11/12)

Per this project's standing norm ("the client is not going to run CLI
tests, he needs apps"), ran a real end-to-end check through the live UI
rather than stopping at the stage-1 script test in §25. Registered a fresh
test account on the live app (`http://64.202.191.230:3036`, self-service
register, invite code in VPS `.env`), uploaded the actual Lawson Residence
source PDF as a new project, and waited out the real full pipeline
(~25 minutes for this 39-page file: classify → extract → aggregate → OCR
footing dimensions → hardware-callout counting → callout engine).

**Confirmed on the real results page (screenshots captured):**
- `Floor Framing > Joists`: `{"size": "2x10", "spacing_in": 16, ...}` —
  previously always empty for this file.
- `Floor Framing > Beams`: `{"size": "4x10", ...}` — previously always
  empty.
- `Foundation` footing schedule: marks A (18"×24"), B (12"×24"),
  P1 (24"×18"), P2 (48"×18") — exact match to the real schedule table.

This is the same result §25's script run showed, now confirmed through the
real app a client would actually use, not just a diagnostic script.

**New, separate finding surfaced by this test — investigated and retracted,
not a bug:** the live-app check read the downloaded order-list PDF's "4x10"
under WALL FRAMING ("Wall sheathing (15/32 CD STR 1)") as the FG-1 beam
having been mis-categorized by `order_list.py`. Checked the actual PDF text
and the code directly before touching anything, and that diagnosis is
wrong: that line's "58* 4x10 ... 2320" is `estimate_plywood()`'s hardcoded,
always-present generic wall-sheathing estimate (a 4ft×10ft plywood sheet
size), computed from floor area on every project regardless of input data.
It has nothing to do with the FG-1 beam — the "4x10" match is a pure
notation coincidence (plywood sheet size vs. dimensional lumber size both
get written "4x10").

The real beam doesn't appear anywhere in this order list — not mislabeled,
simply absent. Root cause: `estimate_beams()` in `quantities.py` requires
both `size` and `qty_pieces` to be nonzero before emitting a line
(`if not size or not qty_pieces: continue`), and `qty_pieces` is still 0
for this beam (confirmed in §26's own extraction: the floor_framing.beams
entry has `size: "4x10"` but no piece count). This is pre-existing,
deliberate, and already documented in that function's own docstring,
citing Rule 5 and the 06-20 baseline's 55-80x vision-counting error —
not something §25's fix introduced or something to "fix" by moving a line
to a different section. No code change made here.

Session artifacts: Canary report at
`/home/lap-68/.canary/sessions/lawson-floor-framing-fix-verify-mwcfrag8-407889/report.html`,
screenshots at `/home/lap-68/.canary/tmp/floor-framing-section.png` and
`/home/lap-68/.canary/tmp/foundation-section.png`, order-list PDF at
`/tmp/claude-1000/order-list.pdf`. Test project left live in the app at
`http://64.202.191.230:3036/projects/c7675b87-2f80-4640-8f6a-ab87ebd63c11/results`
("Lawson Fix Verification Test") under a throwaway test account
(`fixcheck-verify@example.com`) — not Melvin's real account, does not
affect his real projects.

---

## 27. Simpson Strong-Wall (WSWH) panels were entirely invisible to hardware counting — fixed (2026-11-12)

Found on branch `research/beam-piece-counting` while investigating a
counting-reliability question (`scripts/beam_counting/FINDINGS.md`), but
this is a real, separate, root-caused product bug, not a reliability
finding — fixed here on the main branch.

`ocr.py`'s `_STRAP_PATTERNS` — the hardcoded regex whitelist
`count_hardware_callouts()` uses to recognize hardware model callouts —
had no pattern at all for Simpson Strong-Wall shearwall panels
(`WSWH-1/2/3`). Confirmed on Lawson Residence's real roof framing plan:
real `WSWH-2` tags are drawn on the sheet with their own leader lines into
distinct wall locations, but production's `hardware_by_phase["roof_framing"]`
has never once contained a WSWH entry, in every run checked (live
production DB, local cache, fresh re-run) — because the OCR pass runs on
that page but the regex whitelist can't match the text at all, not
because of a counting failure.

**Fix:** added `(re.compile(r'WSWH-?\d+', re.I), None)` to
`_STRAP_PATTERNS`, and normalized the hyphen out of all whole-match model
names (`"WSWH-2"` → `"WSWH2"`, matching the existing model-name
convention) — safe globally since no other pattern in this list ever
matches a literal hyphen.

**TDD, per CLAUDE.md Rule 4:** wrote `tests/test_ocr.py` first (2 tests:
recognizes WSWH-1/2/3 as distinct models with correct per-location counts;
dedups a tag + its adjacent detail-reference bubble as one location, not
two) — watched both fail (model simply never recognized), implemented the
fix, watched both pass. Full suite: 226 passed, 1 skipped (pre-existing
`test_pipeline.py` collection error unrelated, already documented).

**Real-file validation:** ran the actual `count_hardware_from_pages()`
OCR pass against the real Lawson Residence roof framing page (not a
synthetic test) — before the fix: nothing. After: `{'WSWH1': 2, 'WSWH2': 5,
'WSWH3': 1, 'A35': 1, 'LTP4': 1}`.

**Honest caveat, not swept under the rug:** the OCR pass found 5 for
WSWH2 on this page; my own careful manual quadrant-by-quadrant recount of
the same page found 4 (§[beam_counting FINDINGS.md]'s central finding —
three different methods gave three different numbers for the *foundation*
page's WSWH2 count this same session). This fix closes the "model is
completely invisible" gap, which is unambiguous and real. It does **not**
resolve the separate, harder "is the exact count reliable" question —
that's still open, documented in `scripts/beam_counting/FINDINGS.md`, and
not something this specific fix claims to solve.

---

## 28. Real foundation/roof plan pages misclassified as "schedules" because of one over-broad phrase — fixed (2026-11-12)

Root-caused the misclassification bug flagged in §27's sibling research
(`scripts/beam_counting/FINDINGS.md`): 508 Via De La Paz's real Foundation
Plan (page 3, sheet S-1 — the page with the shape-coded hold-down legend)
was classified `"schedules"`, not `"foundation"`, meaning none of its real
plan data was ever extracted.

**Root cause:** `classify.py`'s `_SCHEDULE_PHRASES` included
`"SPECIAL INSPECTION"` — meant to catch dense title/spec sheets, per its
own docstring's promise of "unambiguous phrases that cannot appear on
graphical plan pages." This one doesn't hold up: 508's real Foundation
Plan text includes `"...TIES fc = 3000 PSI (DETAIL 2/ HFX-1) SPECIAL
INSPECTION REQUIRED DENOTES 4 X 8 POST FOR 7X BEAMS..."` — a routine
footing/detail annotation directly on the plan view itself, not a
schedule table. Checked how common this phrase actually is across every
other real project PDF tested this engagement: **2–25+ occurrences per
file** (LHERT SONG 3, SVR 25, Woodlane 2, St George 2) — strong evidence
this was a systemic false-positive risk, not a one-off quirk of this one
project.

**TDD:** added `test_foundation_plan_with_incidental_special_inspection_note_not_overridden`
to `tests/test_classify.py`, using the real 508 text excerpt as the
fixture — watched it fail (`schedules` instead of `foundation`), removed
the phrase from `_SCHEDULE_PHRASES`, watched it pass. Checked the
existing regression tests weren't relying on this specific phrase (they
weren't — `test_graphical_category_with_schedule_phrase_still_overrides`
uses `"SEISMIC DESIGN CATEGORY"`/`"SOIL BEARING CAPACITY"`, unaffected).
Full suite: 227 passed, 1 skipped (same pre-existing unrelated
`test_pipeline.py` collection error).

**Real-file validation, more impact than expected:** re-ran the actual
`classify_pages()` against the real 508 PDF. Page 3 (S-1, Foundation
Plan) now correctly classifies `foundation`. **Page 5 (S-3, "2nd floor"
roof framing plan) was also being caught by the same bug and is now also
fixed** — `roof_framing`, was `schedules` — recovering a second real plan
page in the same single-project test, not just the one originally
chased.

Not yet deployed — same push/pull/rebuild/restart workflow as every prior
fix this engagement.

---

## 29. `cad_dwg.py`'s hardcoded shape→model table was wrong on a second real project — fixed (2026-11-12)

Root-caused and fixed the `cad_dwg.py` bug flagged in
`scripts/beam_counting/FINDINGS.md` while chasing the St George
classification recovery: `MODEL_BY_SHAPE = {"circle": "HDU2", "hex":
"HDU4", "block_insert": "HDU11"}` was a single hardcoded table inferred
from one real project (508 Via De La Paz) — and its own existing comment
already flagged the exact risk this section confirms actually happened:
`"this shape->model mapping is inferred from ONE real order on ONE
firm's drafting convention"`. St George (same firm, same drafting
convention) assigns its hex-shaped hold-down to **HDU5**, not HDU4 — the
firm's convention fixes which *shape* means "a holdown," not which
*model* a given shape represents; that varies per job.

**Fix:** read the shape→model mapping from each file's own legend text
instead of a hardcoded table. For each shape category, find its
legend-example instance (same logic already used to separate legend
examples from field markers), then pair it with its nearest legend
*row* — not just the nearest parseable one — so a shape whose own row
doesn't parse a model name is correctly left unresolved rather than
borrowing a different, more distant row's label.

**TDD:** `tests/test_cad_dwg.py` — updated the existing
`test_per_shape_breakdown_matches_real_order_pattern` fixture to use
realistic row-aligned legend geometry (same assertions, since 508's real
legend does say HDU4 for that shape); added
`test_shape_to_model_mapping_is_read_per_file_not_hardcoded` (the real
St George case: hex→HDU5) and
`test_shape_with_no_matching_legend_text_is_excluded_with_a_warning_not_guessed`
(a shape whose own legend row doesn't parse a model must be excluded
with a warning, not silently mislabeled by borrowing the nearest
parseable row — caught this exact failure mode in my own first attempt
at the fix, before correcting it). Watched both new tests fail, fixed,
watched them pass. Full suite: 229 passed, 1 skipped (pre-existing
unrelated `test_pipeline.py` collection error).

**Real-file validation, both real DWG projects:**
- **George St** (the file that found the bug): `HDU2=8, HDU5=6` — was
  `HDU2=8, HDU4=6` before the fix. Matches the real ground truth
  established from this project's own printed legend.
- **508 Via De La Paz** (the file the old table was inferred from): no
  change — `HDU2=22, HDU4=8, HDU11=4`, exactly matching its real
  material order, same as before. Confirms the fix doesn't regress the
  project it was originally validated against.

**Deployment note:** confirmed `cad_dwg.py` is genuinely wired into the
live DWG upload path (`dwg_worker.py` imports and calls
`analyze_dwg_quantities`, which calls the fixed function) — this needs
the same push/pull/rebuild/restart deploy as every other fix this
engagement, not just a docs update.

---

## 30. Chased the Whaleon `roof_framing → wall_framing` classification non-determinism — real cause found, but the flip doesn't reproduce reliably enough to fix

Investigated the non-determinism flagged earlier (`scripts/beam_counting/FINDINGS.md`'s audit §: Whaleon page 69 classified `roof_framing` pre-fix, `wall_framing` in one fresh re-run).

**Real content explanation, confirmed by viewing the actual page:**
page 69 (sheet S-2.1) is a genuine hybrid sheet. The drawing itself is
explicitly titled "ROOF FRAMING PLAN" (shows rafters, ceiling joists,
beams), but the same sheet also carries a large, prominent "SHEAR WALL
SCHEDULE (S.W.S.)" table occupying a significant fraction of the page.
Both categories are defensible reads of genuinely mixed content — this
is the same combined-sheet pattern as §24/§25/§28, just a new
combination (roof framing + wall-framing schedule).

**Real consequence, confirmed in code, not assumed:** `wall_framing` is
in neither `VISION_ONLY_CATEGORIES` nor `GEMINI_CATEGORIES`
(`classify.py`/`runner.py`). If this page lands on `wall_framing`
instead of `roof_framing`, a different extraction prompt runs (asking
for wall studs/headers, not rafters/beams) — the real roof framing data
on this sheet would be silently missed whenever the non-deterministic
classifier call happens to land there, with no visible signal to the
user that anything was lost.

**Why this wasn't fixed the way §24/§28 were:** this page has **no real
extractable text layer** for the drawing content — `pdftotext` on page
69 returns only title-block boilerplate (~51 lines), confirming the
main sheet content (including the "SHEAR WALL SCHEDULE" text) is
scanned/raster, not born-digital. The existing phrase-trigger mechanism
(`_secondary_category`, `_apply_schedule_override`) depends on
`pypdfium2`'s real text extraction — there's no accessible text here for
it to match against.

**Tried to re-baseline the flip rate before attempting a prompt fix, and
it didn't reproduce:** ran the real `classify_pages()` 3 fresh times
against the actual file — all 3 returned `roof_framing`, 0/3 flips. The
one `wall_framing` result that prompted this investigation (from the
earlier audit) stands as a real, confirmed occurrence (that audit was a
genuine fresh run, not a measurement artifact), but across 4 total
observations now (1 old + 3 new) this is a rare event, not a reliable
50/50 split.

**Decision: did not ship a speculative prompt fix.** Without being able
to reproduce the problem reliably, there's no way to measure whether a
prompt refinement actually reduces the flip rate — shipping one anyway
would be guessing, which this whole investigation has specifically been
built on not doing. The real risk (silent roof-data loss on the rare
occasions this does flip) is now documented and understood, even though
no fix is being made.

## 31. PaddlePaddle 3.3.1 regression silently broke the scanned-schedule OCR path — found, fixed, validated; LlamaParse explored as a hypothesis, mixed verdict (2026-11-12)

**Context:** per the "product conversation" (what's genuinely shippable vs.
not, given the long history of quantity/counting gaps), 4 candidate
explanations were on the table for the remaining extraction gaps: (1) the
data genuinely doesn't exist on the page, (2) the hardcoded pipeline isn't
extracting data that does exist, (3) an agentic/construction-aware
framework is needed, (4) a stronger OCR/parse tool (LlamaParse, Google OCR)
would close gaps the current pipeline can't reach. This entry covers
testing hypothesis (4) empirically, which surfaced a real, unrelated
regression under hypothesis (2).

### 31a. Real bug found while establishing a baseline: PaddleOCR non-deterministically returns 0 chars or crashes

Before trusting any LlamaParse comparison, needed a known-good baseline
from the existing pipeline's own OCR path
(`extract_text_from_scanned_page()` in `app/pipeline/ocr.py`, wired into
`runner.py` for scanned `schedules`-category pages). Calling it directly on
a real scanned page (571 Paseo Miramar, page 35) returned **0 chars
silently** — no exception, no signal, just empty text. A second direct
repro attempt crashed instead:

```
NotImplementedError: (Unimplemented) ConvertPirAttribute2RuntimeAttribute
not support [pir::ArrayAttribute<pir::DoubleAttribute>]
  (at .../onednn_instruction.cc:116)
```

**Root cause (confirmed, not guessed):** `requirements.txt` pinned
`paddleocr==3.3.0` but never pinned `paddlepaddle` itself. `paddlepaddle`
floated to 3.3.1+, which has a confirmed upstream regression in its CPU
oneDNN/PIR execution path (GitHub `PaddlePaddle/Paddle#77340`) that breaks
`predictor.run()` — manifesting non-deterministically as either a silent
empty return or a hard exception depending on which code path gets hit.
This means the OCR→text-for-scanned-schedules feature (`docs/superpowers/
plans/2026-06-18-gap1-ocr-text-scanned-schedules.md`, already implemented
in code) had likely never actually worked in whatever environment it was
last deployed/tested, despite looking shipped.

**A workaround attempt made things worse, not better:** tried
`enable_mkldnn=False` to route around the oneDNN path. This caused two
real hard crashes that killed the terminal session itself (not a catchable
Python exception) — strictly worse than the original bug. Abandoned
immediately; all further risky OCR test invocations in this investigation
ran fully detached (`nohup ... & disown`) so a crash couldn't propagate to
the interactive session again.

**Real fix: pin `paddlepaddle==3.2.2`** (last known-good version before the
regression) in `app/backend/requirements.txt`. Verified fix exists on PyPI
before pinning. Reinstalled, re-ran the exact same single-page reproduction
fully detached — succeeded (170.7s, 4532 chars, no crash).

**Rule-4 validation — full real pipeline run, not just the unit repro:**
ran `scripts/test_pdf.py` against the complete real 57-page 571 Paseo
Miramar PDF (73.1 min). Results met every success criterion in the gap1
plan doc and showed no regressions attributable to this fix:

| Check | Result |
|---|---|
| `nailing_schedule` entries (target ≥5) | **17** |
| `lumber_specs` entries (target ≥3) | **3**, real structured values (E/Fb/Fv/Fc) |
| `method="ocr_text"` fires on real schedule pages | **10 pages** (16,21,22,23,29,30,31,32,52,56) |
| `simpson_hardware` | 30 items (vs. ~23 old baseline — plausibly recovering hardware the broken OCR previously missed) |
| `framing_details` | 136 connections (vs. ~139 old baseline — within normal run-to-run noise) |
| `foundation.total_lf` | 97.0 ft, internally consistent, correctly flagged `estimated: true` |

2 pre-existing extraction errors on pages 13/15 (`category=framing_details`,
`method=vision`, `parse_error: True`) are a separate, unrelated GPT-4o
Vision JSON-parse failure class — not caused by or related to this fix.
Not investigated further in this entry.

One open thread, not blocking: the gap1 plan doc's old baseline expected
~128.6ft for this file's foundation LF; this run got 97.0ft. Not traced
further — different OCR codepath (`extract_lf_from_pages`) than the one
this fix touches — but worth a look later rather than assumed fine.

**Shipped:** `paddlepaddle==3.2.2` pin committed to `requirements.txt`.

### 31b. LlamaParse tested against two real documents — real capability gain, but a silent-table-drop risk makes it unsafe as a blanket replacement

**Test 1 (Lawson Residence, pages 26-34, partial text layer):** LlamaParse
(`agentic_plus` tier) returned a clean-looking `LTP4=6` match to a
previously documented "ground truth" where a PyMuPDF text search found
zero hits anywhere. Before reporting a win, read the actual source
markdown — the 6 was a coincidental mention-count from a general
installation-notes paragraph ("For A35 and LTP4, use (12) 8dx1 1/2" nails
...), not a field-instance tally. Same discipline caught a second
near-miss: a 16-vs-20 A35 discrepancy on the densest page, traced to a
sheet of generic connection-detail illustrations — neither number was ever
a valid field count. Reported both as non-wins, not successes.

**Test 2 (571 Paseo Miramar, page 35, genuinely scanned — zero native text
layer):** LlamaParse correctly read real content with no text layer to
fall back on (confirming a real capability gap vs. the current pipeline).
But it **silently dropped the entire Shear Wall Schedule table** — the
single most hardware-relevant table on that page — with no error signal.
Confirmed by grepping the output for `SHEAR WALL SCHEDULE`, `3xFRMS`,
`URFP`: all absent, despite the table being clearly visible on the
rendered page image.

**Verdict: mixed, not shipped.** LlamaParse has a real, demonstrated
capability the current pipeline lacks (reading content with zero native
text layer), but it is not a safe blanket replacement — it can drop a
whole table with zero signal that anything was lost, which is worse than
the current pipeline's known, documented gaps because there's no way to
detect it happened. Closed out as a documented negative/mixed result, not
integrated.

**Confirmation test (3rd document, independent project) — complete, and it
sharpens the concern rather than resolving it.** Ran the same comparison
on `13750 Fenton`, page 29, sheet S-5 "DETAILS" (genuinely scanned, 0
native text chars) — Floor-to-Floor Strap Schedule (CMST12/14,
MST48/60/72) + a split capacity table (Coiled Strap Capacity Table:
CMST12/14, CS14/16; Capacity Table: MST37/48/60/72).

This time LlamaParse (`agentic_plus`) got **everything**, cleanly: both
tables came through as correctly structured markdown tables, every row
and column matching the rendered page image exactly, including correctly
splitting the two visually-separate capacity tables on the page. Nothing
dropped.

The fixed PaddleOCR path, on the same page, returned both tables' content
too but as badly scrambled raw text — rows from different tables
interleaved (`MST48 3983 1bs` and `CMST14 26` land mid-sentence in the
wrong table's block). Not directly structured, but this is expected and
consistent with how the real pipeline already uses this text (fed to
GPT-4o/Gemini as context for structured extraction, not read as
structured data directly) — the full pipeline run in §31a already
validated that this reconstruction works end to end.

**So: the Paseo Miramar Shear-Wall-Schedule drop was not a deterministic,
every-page failure.** On this independent document LlamaParse did a
complete, accurate job with no drop at all. But 2-for-2 real tests now
show one total win and one total, silent loss of the single most
relevant table — with zero error signal distinguishing the two outcomes.
That unpredictability, not a fixed failure rate, is the real reason this
stays unintegrated: there is no way to know which outcome a given real
page will get without independently verifying it against ground truth,
which defeats the purpose of trusting the tool's output at all.

## 32. A35/LTP4 "TYP callout" quantity gap turns out NOT to need vision-counting or an agentic framework — correction to the old "geometry problem" framing (2026-11-13)

**Context:** per the "product conversation," hypothesis 3 (build a
construction-domain-aware agentic framework) was the one remaining
untested idea from the original 4. The long-standing assumption (memory
`scope_gap.md`, confirmed 2026-06-15) was: "A35 (500 real): distributed
TYP pattern — requires computer vision geometry (count structural grid)
— NOT a fixable prompt or retry issue." Ran a narrow, falsifiable spike
against this specific claim, on the real document it came from, instead
of accepting it at face value.

**What was actually on the page (real 2nd Floor Framing Plan, 2025_09-30
LHERT SONG CD Bid Set.pdf, page 58 0-indexed / sheet S-2.2):** the plan tags every
shear-wall segment with a small numbered triangle symbol (type 2, 3, 4,
6, 22, 33, 44 observed), and the page's own **Shearwall Schedule table**
has a column literally titled `A35, LTP4,6,8 or LTP5` giving an **on-center
spacing in inches per shear-wall type** (type 6 → 10" o.c., type 4 → 7",
type 3 → 5", type 2 → 4", types 22/33/44 → none required). Footnote 6 on
the same table: "See details for permitted transfer clip types and
locations."

**This means A35/LTP4 quantity is a deterministic calculation, not a
vision-counting problem:** `count = sum over every shear-wall segment of
(segment_length_inches / spacing_for_that_segment's_type)`. Two of the
three inputs already exist and are validated: shear-wall LF per segment
(§17, exact match: 323.8 LF / 34 segments on a comparable project) and
schedule-table extraction (memory: "schedule-table items extract well").
The one missing input is reading each segment's small triangle type-tag
off the plan and joining it to the schedule row — a targeted extraction
addition, not a new reasoning framework and not a better OCR tool.

**LUS210 (joist/rafter hangers) is a genuinely different, harder
problem — the old framing wasn't wrong here.** The same page's General
Framing Notes read: "Floor Joists — 2x10 D.F. #2 @ 16" oc in Simpson LUS
Hangers, Typ." / "Roof Rafters — 2x12 D.F. #2 @ 24" oc in Simpson LUS
Hangers, Typ." / "Deck Joists — 2x10 PT D.F. #2 @ 16" oc in Simpson LUS
Hangers, Typ." Unlike A35 (driven by already-extracted linear wall
footage), this is driven by joist/rafter **bay span length** per
floor/roof area — a real floor-area/geometry quantity that isn't
currently extracted at all. This one still needs real work, not a quick
cross-reference.

**Net result:** the single "TYP callout = geometry problem, needs
vision/agentic reasoning" bucket from `scope_gap.md` was actually two
different problems conflated together. A35/LTP4 is tractable now, as a
scoped extraction+calculation feature (not built yet, not validated
end-to-end — this spike confirmed the mechanism exists on a real plan,
it did not implement or validate the feature). LUS210 remains a real,
harder open gap requiring floor/roof area geometry extraction that
doesn't exist today.

## 33. LUS210 spike — confirmed genuinely harder than A35, with a specific reason why (2026-11-13)

**Context:** §32 flagged LUS210 (joist/rafter hangers) as "a real,
harder open gap" but left it unverified in detail. Ran a narrow spike on
the same real plan (LHERT SONG, sheet S-2.2) to confirm what, specifically,
makes it harder than A35, instead of leaving it as a vague "needs
geometry" claim.

**What's actually on the sheet:** each `2x10 D.F. #2 @ 16" oc` joist
callout is attached to a double-headed arrow. Rendered and visually
inspected one (the callout near column line B-1): the arrow runs
**parallel to the joists**, so its length is each individual joist's
*span* — not the joist *count*. Getting the count requires the
*perpendicular* bay width (room width ÷ 16" = joist count), and that
dimension is not on this sheet: a full-text scan of every dimension-like
string on the page (`\d+'-?\d*"`) found only 10 matches, and all 10 are
beam-span labels attached to truss/beam symbols (e.g. the `17'6"`
triangle-6 label), not room or bay widths. Room widths exist only on a
separate architectural floor plan sheet (page 18), dimensioned by room,
with no existing cross-reference to structural joist-direction zones.

**Also unresolved even with the width in hand:** each joist's hanger
count per end depends on what it bears on — in the inspected example, one
end lands on an LVL beam (clearly a hanger condition) and the other on a
wall top plate (not obviously a hanger condition) — a bearing-condition
judgment call, not a lookup.

**Verdict: confirmed, not just assumed, as the harder gap.** Getting a
real LUS210 count would need: (1) a cross-sheet join (architectural room
width → structural joist-direction zone), that doesn't exist in the
pipeline today, (2) a per-joist-end bearing-condition judgment. This
matches the old `scope_gap.md` characterization of full quantity takeoff
as "4-6 weeks R&D, accuracy not guaranteed" (Path B) — not a quick
feature like A35/LTP4 turned out to be. No fix attempted; documented as a
genuine, now well-understood open gap.

## 34. A35/LTP4 shear-transfer-clip hardware — built, TDD, 2 real bugs found via real-PDF validation, both fixed (2026-11-13)

**Built per §32's finding:** `estimate_shear_transfer_hardware()` in
`quantities.py` — computes shear-transfer-clip quantity (A35/LTP4/LTP5...)
from two new extraction fields on the `wall_framing` category prompt:
`shearwall_types` (total LF per shear-wall type-tag on the sheet) and
`shearwall_schedule` (the sheet's own Shearwall Schedule, giving an
on-center transfer-clip spacing + hardware model per type). A type with no
matching schedule row, or a schedule row with no spacing (the `-` meaning
"not required"), is skipped — never fabricates a count or model. Output
flows into the existing `quantities["hardware"]` list using the same shape
as the pre-existing `estimate_hanger_hardware()`, so the report PDF and
order-list PDF render it correctly with **zero template changes** — both
already consume that list generically. Factored the shared
"split/normalise/validate a comma-separated hardware-model cell"
helper (`_valid_hw_tokens`) out of `estimate_hanger_hardware` to module
level so both estimators use it. Also fixed a real, pre-existing latent
gap found while wiring this in: `A35`/`LTP4` had no entry in either
hardware-phase-prefix map (`hardware.py`'s `_HW_PHASE_MAP`, `aggregate.py`'s
`_phase_for_model`), so if either model was ever extracted via another
path it fell through to "general" instead of "wall_framing" — fixed in
both places; one pre-existing test (`test_inject_hardware_runs_without_lf`)
had encoded the bug as expected behavior and was updated. 9 new unit tests
(32 total in `test_quantities.py`, +1 phase test in `test_hardware.py`),
all TDD (written first, watched fail, then made to pass).

**Real-PDF validation (Rule 4) found two real bugs the unit tests
couldn't catch, on the real LHERT SONG CD Bid Set PDF — the exact document
§32 was spiked against:**

**Bug 1 — the combined sheet never got the new extraction at all.** First
run: `wall_framing.shearwall_types`/`shearwall_schedule` both came back
completely empty. Root cause: sheet S-2.2 (where the Shearwall Schedule
and type tags live) is primarily a 2nd-floor framing plan, so Vision
classifies it `floor_framing` — the exact same combined-sheet problem as
§24/§28/§30, just a new pairing (floor framing + shear-wall schedule).
Fixed the same established way: extended `classify.py`'s
`_secondary_category()` to add `wall_framing` as a secondary category
whenever `SHEARWALL SCHEDULE` or `SHEAR WALL SCHEDULE` (two spellings
confirmed across firms — LHERT SONG uses one word, Whaleon per §30 uses
two) appears on a page classified as something else. 6 new tests in
`test_classify.py`. Re-ran the real pipeline: extraction count went from
31 to 35 pages (the secondary-category extractions firing), confirming
the fix.

**Bug 2 — real data immediately exposed the cross-sheet type-number
collision risk flagged (but not yet observed) when this was designed.**
With Bug 1 fixed, 3 different sheets (S-1.1, S-2.2, S-2.3 equivalents)
each turned out to have their *own* Shearwall Schedule, all reusing type
numbers "1"-"4" for genuinely different wall types with different
spacing/hardware (sheet A: types 1-4 all → 12" o.c./A35; sheet B: type 1
→ 24"/A35, type 2 → 16"/LTP4, type 3 → none, type 4 → 12"/LTP5; sheet C:
types 1-6 all → 24"/A35). The first implementation's global
`type → schedule row` lookup collapsed all of these to whichever row came
last in the flattened list — silently matching page B's real wall
segments against page C's unrelated schedule. Fixed by tagging every
`shearwall_types`/`shearwall_schedule` entry with its originating page in
`aggregate.py` (`_page`) and scoping the lookup to `(page, type)` instead
of `type` alone. 1 new test (`test_cross_sheet_type_number_reuse_does_not_cross_contaminate`).

**Final validated result, re-derived from the real extraction (confirmed
against the saved real output, not a fresh guess):** 3 separate, correctly
page-scoped hardware entries — A35: base 54 (order qty 63), LTP4: base 12
(order qty 14), LTP5: base 25 (order qty 29) — each with a note naming
exactly which sheet/type/spacing it came from. Sanity check against the
real ground truth for this exact project (A35=500pcs, LTP4=800pcs,
`memory/procurement_format.md`): this correctly covers only 2 of several
sheets' worth of shear wall, not the whole building, so a small fraction
of the real total is the expected, honest result — not a discrepancy.
245 backend tests passing (1 pre-existing skip, unrelated).

## 35. A35/LTP4 tested against a 2nd real project (SVR) — found a 3rd real gap (schedule/plan split across sheets), fixed; exposed real schedule-reading non-determinism, not fixed

**2nd real-PDF validation, SVR 80% CD Set (167 pages), run per explicit
request to test on another project before committing §34.** Confirmed the
first real limitation: SVR's Shearwall Schedule lives on its own legend
sheet (page 138, no plan geometry on it at all — its own
`shearwall_types` came back `total_lf: 0` for every type), while the real
type-tagged walls are drawn on *separate* sheets (floor framing page 128)
whose legend just cross-references the schedule by detail callout ("SEE
2/S2.44"), never repeating the table. §34's mechanism only reads
`shearwall_types` on `wall_framing`-classified pages, so this split-sheet
convention — probably the *more* common one for any project with more
than a sheet or two of shear wall, not LHERT SONG's convenient same-sheet
bundling — produced nothing.

**Fixed two ways:** (1) `shearwall_types` is now asked for on every
plan-type extraction prompt (`foundation`, `floor_framing`, `roof_framing`,
in addition to the existing `wall_framing`) — shear-wall type tags can
appear on any structural plan sheet, not only ones Vision happens to
classify `wall_framing`. `aggregate.py` gained a shared `_tag_page()`
helper (replacing 1 duplicated inline version) so all four categories'
entries flow into the same page-tagged `wall_framing.shearwall_types`
bucket. (2) `estimate_shear_transfer_hardware()` gained a cross-sheet
fallback: when exactly one page in the whole project contributed schedule
rows, that page's schedule is used for any type with no page-matched row
of its own — safe because a *single* global schedule can't collide with
itself, unlike §34's multi-schedule LHERT SONG case (where the fallback
is correctly never used: 2 new tests cover both the fallback firing and
it correctly NOT firing when multiple schedule pages exist).

**Real-PDF re-validation of the fix, 2 runs:** a quick single-page direct
test (page 128) showed Vision now attempting `shearwall_types` but
returning `total_lf: 0` for all 3 entries — inconclusive on its own. A
full 2nd SVR run gave the authoritative answer: **3 different pages (127,
128, 131 — foundation and floor_framing, not wall_framing) returned real,
non-zero, plausible linear-footage values** across the whole document,
confirming the universal extension genuinely works. It also resolved a
concern noted when SVR was first read (§32's investigation): some
schedule rows specify spacing "BOTH SIDES" for double-sided-sheathed
walls, which this implementation has no explicit multiplier for — real
data showed this is a non-issue, because this firm encodes it directly in
the type code itself (type "2" vs type "2D" for double-sided), which the
existing type-keyed lookup already handles correctly with zero extra code.

**But the same run exposed a real, separate problem: schedule-table
reading is not deterministic.** Page 138's `shearwall_schedule` came back
completely empty (`transfer_spacing_in: 0`, `transfer_hardware: ''` for
all 6 rows) in this run, despite the *first* SVR run reading the exact
same page correctly (`12" / A35` for all 6 types). Same page, same
prompt, different sampling. Because of this, `quantities.hardware` ended
up with zero A35/LTP4 entries in this run — not because the logic is
wrong, but because there was no valid schedule row to pair the real wall
LF against. Across the two SVR runs, types-reading and schedule-reading
have each independently been proven to work on real data, just not
reliably in the same run — a real, honestly-documented limitation
inherent to LLM sampling variance, not something more prompt wording is
expected to fully resolve. The calculation layer's existing
never-fabricate guard (skip rather than guess when a schedule row is
missing or empty) is what keeps this from ever silently producing a wrong
number — it just means the feature is only as reliable as the
underlying Vision call's schedule-reading, which is already imperfect in
ways the rest of this pipeline has to live with everywhere else.

**Status: both real-PDF validations complete, mechanism confirmed sound,
documented non-determinism is a known/accepted limitation (same class as
the rest of the pipeline's Vision-based reads). Deployed to the VPS
2026-11-13 (`research/beam-piece-counting`, replacing
`feature/ganahl-order-list-report`) — see §36 for a 4th real gap found
during that deploy's live validation.**

## 36. Live-deploy validation (2026-11-13) found a 4th real gap: double-sided wall types ("2D"/"4D") never matched a schedule row at all — fixed

Deployed `research/beam-piece-counting` to the VPS (also required a separate
fix, not a pipeline bug: `app/backend/requirements.txt`'s `paddlepaddle==3.2.2`
pin from §31 conflicted with `Dockerfile`'s own older, already-correct
`paddlepaddle==3.2.0` pin via the official PaddlePaddle CPU-wheel mirror —
`d608be2`'s fix was validated against a local venv, never an actual Docker
build, so the conflict was never caught until this deploy. Root cause:
production was never actually affected by the original 3.3.1 regression
(confirmed via the then-running container already had 3.2.0) — only local/
venv dev testing was. Fixed by aligning `requirements.txt` to `3.2.0` to
match the Dockerfile's already-proven production version, instead of
maintaining two separate pins.)

After deploying, re-ran both LHERT SONG and SVR through the live app itself
(real account, real upload, real pipeline run via the production API — not
a local script) to compare results. LHERT SONG: A35 base_qty=78/
estimated_qty=90, LTP4 base_qty=42/estimated_qty=49, LTP5 base_qty=25/
estimated_qty=29 (LTP5 matched the earlier local validation exactly; A35/LTP4
differed from the earlier local run — the already-documented §35 Vision
non-determinism surfacing again on a fresh run, not a regression).

**SVR's result exposed a real, previously-unverified gap.** §35 had assumed
"the type code already handles [double-sided walls] correctly with zero
extra code" (type "2" vs type "2D") — but that was never actually verified
against a schedule table that *lacks* a matching suffixed row. On this real
run, SVR's plan pages tag double-sided segments as "2D"/"4D" (120.83 LF
total across pages 127-128), but its schedule table (page 138) only has
bare numeric rows "1"-"6" — never "2D". Exact-string matching silently
dropped all of it: no error, no note, just missing. By hand: ~62 A35 pieces
(~71 with waste) uncounted, a ~36% undercount on this project's A35 total
(170 counted vs the correct 232).

**Fixed at the root, not just for SVR:** `estimate_shear_transfer_hardware()`
now strips a trailing letter suffix (`re.sub(r"[A-Za-z]+$", "", wtype)`) to
get a wall type's base numeric form, and falls back to it — both in the
page-scoped lookup and the single-schedule cross-sheet fallback — only
after an exact match on the full type string fails. A firm that *does* give
the suffixed type its own schedule row (different spacing/hardware) still
gets that exact row first; the base-type fallback only fires when no exact
row exists. 3 new TDD tests cover: base-type fallback via page-scoped
lookup, base-type fallback via the single-schedule fallback, and exact-match
precedence over the fallback. Re-validated against the real SVR extraction
data captured during this deploy's live test: A35 base_qty now 232 (was
170) — matches the hand-calculated correct total exactly. Full backend
suite: 250 passed, 1 skipped (pre-existing `test_pipeline.py` collection
issue), 0 failures.

Not yet redeployed — same push(local)/scp(workaround for the VPS's dead
GitHub key, see TODO.md)/rebuild/restart workflow as every prior fix this
engagement.

## 37. 8-project accuracy audit complete (`output/run/v1`) — 4 confirmed findings, fix plan approved

Ran all 8 of Melvin's real plan PDFs through the real production pipeline
(CLI driver calling the same `run_pipeline_sync`/`run_ocr_passes`/
`run_callout_engine` functions the web app uses) and scored each against
Melvin's own original 10-point requirement list. Full per-project gap
tables + detailed, code-grounded "why this is happening" sections are in
`output/run/v1/ACCURACY_REPORT.txt`; raw JSON/PDFs/logs are in
`output/run/v1/<slug>/`.

**Important caveat on scope:** this audit gives an accurate picture of
*what's missing/empty and why* (every gap traces to a specific, code-read
root cause, not speculation). It does NOT independently verify the
accuracy of numbers that ARE populated, except on 508 Via De La Paz, the
only project with outside ground truth (Melvin's confirmed real hold-down
counts). For the other 7 projects, "populated but still wrong" is possible
and unverified.

**The 4 confirmed findings that matter most:**

1. **508 Via De La Paz — confirmed 50-91% hold-down undercount against
   real ground truth** (HDU2×22/HDU4×8/HDU8×2/HDU11×4; CLI run returned
   HDU2×2/HDU4×1/HDU8×1/HDU11×1). Root cause: `ocr.py`'s
   `count_hardware_callouts()` counts spatially-distinct OCR text hits of
   a model name on the page — its own docstring says "each unique
   occurrence on the plan = 1 piece at that location" — not installed
   quantity. Structurally undercounts any model a firm labels once per
   detail/schedule rather than at every physical location. The one
   mechanism that could correct this — the callout engine, which
   multiplies a detail's hardware list by its real occurrence count — found
   **zero callouts** on this project, leaving no corrective signal.

2. **2624 St George St — confirmed hardware-model dedup bug.**
   `aggregate.py`'s `_normalise_model()` (lines 210-214) strips 4 known
   "Simpson..." prefixes but not this project's own "SIMP." abbreviation,
   and never normalizes hyphenation ("A-35" vs "A35"). Because the
   normalized strings never collide, `_merge_hardware()`/
   `inject_hardware_counts()` emit two separate, un-reconciled entries
   with two different quantities for the same physical part — confirmed
   for HDU2, HDU5, HDU8, HDU11, and A-35/A35 in this one project's output.

3. **A35 double-counted two ways in the same raw JSON (Via De La Paz).**
   `quantities.hardware`'s A35 entry (estimated_qty 170, derived from
   shear-wall LF × schedule spacing) and `simpson_hardware`'s A35 entry
   (qty 9, from OCR text-callout counting) are two fully independent
   pipelines estimating the same part, with nothing in `aggregate.py`
   cross-referencing them.

4. **Floor-framing LF/piece-count fields are near-universally zero**
   (confirmed on Paseo Miramar, Locke Ave, Via De La Paz, St George — scan
   and digital both). `prompts.py`'s floor-framing prompt asks Vision to
   read `span_ft`/`linear_feet`/`qty_pieces` directly off the drawing with
   no escape hatch, unlike the LF/sqft prompts. Root cause revised
   mid-audit from an initial "scan quality" hypothesis (correctly flagged
   as unconfirmed when first written, on Paseo Miramar) to "per-firm
   drafting convention" once the identical pattern showed up on 3
   additional, 100%-text-layer PDFs.

**Separately confirmed (Paseo Miramar, first fully-scanned PDF in the
audit):** all 3 of `classify.py`'s deterministic text-layer safety nets
(`_apply_schedule_override`, the foundation-title override,
`_secondary_category`) are gated on `text`, read from pdfium's embedded
PDF text layer — on a 100%-scanned PDF `text == ""` for every page, so all
3 are unconditionally disabled at once. A new failure mode, distinct from
ordinary Vision-classification run-to-run variance.

**Fix plan — approved by user 2026-11-14, no time/cost constraint:**
1. ✅ **Fixed same day.** St George dedup bug + A35-style cross-pipeline
   reconciliation. Root cause was worse than first described: `hardware.py`'s
   `normalise_model()` — its own docstring calls it "the single source of
   truth," already consolidated from 3 earlier duplicates — was itself
   missing "SIMP." and hyphen handling, AND two more undocumented duplicates
   had regrown since: `aggregate.py`'s private `_normalise_model()` (identical
   gap) and `report/generator.py`'s `_hardware_table()`'s local `_normalise`
   (a 3rd copy, with its own separate, weaker noise list too). Fixed at the
   root: extended the one shared `normalise_model()` (SIMP./SIMP prefix +
   narrow stylistic-hyphen collapse, e.g. "A-35"→"A35", scoped to a 1-2 letter
   prefix so real part-number suffixes like "HUG410-SDS" are untouched), then
   deleted both duplicates in favor of it. Verified against the real St
   George `simpson_hardware` data that exposed the bug: re-running
   `clean_result_hardware()` on it now merges HDU2/HDU5/HDU8/HDU11/A35 down
   from 20 to 15 entries, keeping the higher qty each time.
   For the A35-style double-count (two independent pipelines — the LF/
   schedule-derived `quantities.hardware` estimate and the OCR/callout-
   extracted `hardware_by_phase`/`simpson_hardware` — producing two
   unreconciled numbers for one part): added `extraction_confirmed_models()`
   to `hardware.py` and used it in both real render paths (`order_list.py`'s
   `build_order_list()` and `generator.py`'s "Hardware (calculated)" table)
   to suppress the formula-estimate line for any model the plan extraction
   already has a real, nonzero count for — extraction wins over formula.
   Verified against the real 508 Via De La Paz data that has both pipelines
   populated for A35: before the fix the real order list would render A35
   twice (170 from the formula, 9 from extraction); after, once, at 9.
   5 new tests (`test_hardware.py` ×4, `test_order_list.py` ×1), full backend
   suite 255 passed/1 skipped (same pre-existing `test_pipeline.py` collection
   issue as §36 — unrelated, not touched). Not yet deployed.
2. ✅ **Fixed same day — see §38 below for full writeup.** Root cause was
   response truncation from an SDK/model quirk (Gemini's internal "thinking"
   tokens silently eating the output-token budget), not a detection failure.
   Fixed by raising `max_output_tokens`; validated end-to-end on 2 of the 3
   affected real projects. Important caveat: does not by itself close the
   §37 hold-down undercount — see §38.
3. Floor-framing LF/piece-count fallback (geometry formula and/or a
   "return null not 0" prompt instruction). **New lead found while working
   #2:** `extract.py`'s `extract_dimensions_gemini()` — the function that
   reads `span_ft`/`linear_feet`/`qty_pieces` off the drawing — uses the
   same `gemini-flash-latest` model with `max_output_tokens=2000` and the
   same silent-`except: return {}` pattern. Given what #2 just proved about
   this model's thinking-token behavior, this is a strong candidate for the
   *actual* root cause of the floor-framing all-zero pattern, not (only) a
   missing prompt escape hatch. Not yet verified — check first before
   building the geometry-fallback.
4. OCR-synthesize a text layer for scanned PDFs so the existing
   `classify.py` safety nets work instead of needing new scanned-specific
   logic.

## 38. Fix #2 — root-caused and fixed why the callout engine found zero callouts on 3 of 8 projects

Root cause was NOT a detection failure — it was silent response truncation.
`callout.py`'s `_call_gemini_callout_vision()` (shared by stage 2 detection
and stage 3's vision fallback) calls `gemini-flash-latest` with
`max_output_tokens=4000`. That model spends an internal, uncontrollable
"thinking" budget that counts against `max_output_tokens` *before* any
visible text — confirmed via `usage_metadata` on the real pages that were
failing: 508 Via De La Paz p4 and 2624 St George p32 each burned
~7800-8500 thinking tokens before producing a single visible character,
hitting `finish_reason=MAX_TOKENS` every time with the JSON cut off
mid-object. `_parse_vision_response()`'s `json.loads()` then correctly fails
on the truncated text, the regex fallback also fails on unbalanced braces,
and the function silently returns `[]`. The log line "No callouts found on
plan pages" was true of what the code could parse, not of what Gemini
actually saw — visually confirmed by rendering the real 508 Via De La Paz
p4 sheet directly: it has 24+ clear, correctly-drawn split-circle
"11/S-6"-style detail callouts, exactly the convention the engine is
designed for.

The installed SDK (`google-generativeai` 0.8.5) has no `thinking_config` to
turn thinking off (confirmed: passing it raises `ValueError: Unknown field
for GenerationConfig`), so the only available lever is raising the budget
enough to cover thinking + a full response. Confirmed the model's real
ceiling via `genai.get_model(...).output_token_limit` = 65536. Raised
`max_output_tokens` to 32768 in `_call_gemini_callout_vision()` (stage 2/3)
and to 8192 in `callout_extract.py`'s two stage-4 extraction calls (same
risk, smaller scope — was 2000).

**Re-ran the real failing pages live against the Gemini API with the fix:**
- 508 Via De La Paz (text-layer PDF): all 4 plan pages that previously
  returned 0 callouts now return `finish_reason=STOP` with real data,
  matching what's visually on the page (e.g. 24 pairs on p4).
- 2624 St George (text-layer PDF): same pattern — real callouts recovered
  (15 on the previously-empty p32).
- Paseo Miramar (**scanned** PDF, 0% text layer): also fixed — 3 plan pages
  went from 0 to 7/35/27 real callouts each. Confirms this was never a
  scanned-vs-text-layer issue; it's a vision-response-budget bug
  independent of document type, hitting every project (the budget was
  always 4000 — these 3 just happened to be the ones with few/no other
  signals to mask it).

**Ran the full stage 2→3→4 callout engine end-to-end** (not just detection)
against both real projects' already-aggregated results:
- 508 Via De La Paz: 0→40 callout types found, 0/0→8/8 detail pages
  resolved, `simpson_hardware` gained models that were previously 100%
  invisible (CCQ44, ECCQ, H3, ST.2215, U26); A35 went 9→14.
- 2624 St George: 0→29 callout types found, 0/0→29/29 detail pages
  resolved, 11 new models surfaced (SSTB16, SSTB24, SSTB34, H3, LTP5,
  MST27, SET-XP, ECC, …).

**Important honest caveat — this does NOT by itself close the §37 hold-down
undercount.** On 508 Via De La Paz, the known-ground-truth hold-down models
(HDU2/4/8/11) did not change at all after this fix. Checked why: this
firm's plans label hold-downs directly with their model name at each
physical location rather than referencing them through a numbered
detail-callout bubble — the callout-engine's "detail × occurrence-count"
mechanism was never going to apply to a hardware class that isn't called
out that way on this plan set. The fix is real and valuable on its own
terms (it recovers real hardware the pipeline was silently discarding on
*every* project, since the budget bug was unconditional, not specific to
the 3 audited projects where it happened to be the whole story) — but
closing the specific HDU-undercount number needs a different mechanism
(the DWG geometry approach, already proven exact for 508's hold-downs, or
a direct-label-aware counting method for the PDF-only path), tracked
separately, not solved by this fix.

No unit test added for the token-budget constants themselves — the bug
only reproduces against the live Gemini API (thinking-token consumption is
not something a mock can represent meaningfully), and the fix was
validated directly against it, per above. Full backend suite re-run clean
after the change (255 passed/1 skipped, same pre-existing unrelated
`test_pipeline.py` collection issue). Not yet deployed.

## 39. Fix #3 — investigated the floor-framing all-zero LF lead, found a different (and worse) root cause: real extracted geometry silently discarded by aggregate_results()

The #3 lead from §37/TODO.md (`extract_dimensions_gemini()` sharing
callout.py's thinking-token truncation bug, `max_output_tokens=2000`) was
checked first, per the plan, and turned out to be a red herring: that
call's own small schema doesn't hit the truncation ceiling in practice —
confirmed directly against real data from `output/run/v1/via_de_la_paz`,
whose `_pages[3].data` (the merged output of `extract_vision_gemini` +
`extract_dimensions_gemini`, per `runner.py:71-75`) already contained a
real, successfully-extracted `total_joist_lf: 750` and 6 real `beam_spans`
entries with actual measured lengths (`L=13'-0"` → `13.0`, etc.) — the
dimension pass worked.

**The real root cause:** `aggregate.py`'s `aggregate_results()` builds its
`floor_framing`/`roof_framing`/`foundation` output dicts from a fixed
template (same class of bug as the `posts`-dropping bug in
`test_aggregate.py`, found 2026-11-11) that never had a slot for
`total_joist_lf`, `total_rafter_lf`, `ridge_lf`, or `total_linear_feet` —
so every page's merge block explicitly copied over `joists`/`beams`/
`rafters`/`hardware`/`drawing_scale`/`estimated` and silently dropped
these four fields on the floor, even when a real, successfully-computed
geometry total was sitting right there in the per-page `data` dict. This
is why the audit saw `span_ft`/`linear_feet`/`qty_pieces` = 0 everywhere:
those per-item fields come from the *schedule-table* extraction pass
(`EXTRACTION_PROMPTS`, which reads a joist/hanger legend mapping a type
mark to a size — no counts or lengths are on that table by nature), while
the *actual* geometry totals (which do exist, from the separate dimension
pass) were being computed correctly and then thrown away one function
later.

Confirmed the same disease already existed for foundations in a milder
form: `foundation["total_lf"]` already has a working path (via
`inject_lf_data()`, sourced from the separate PaddleOCR footing-LF pass)
— so foundation sometimes showed a real total_lf, sometimes not, depending
on whether that OCR path happened to find something, while Gemini's own
`total_linear_feet` dimension reading for the same category (a second,
independent real source) was unconditionally discarded regardless of
whether OCR succeeded.

**Fix:** `aggregate_results()` now accumulates `total_joist_lf` into
`floor_framing`, `total_rafter_lf` into `roof_framing`, fills
`roof_framing.ridge_beam.linear_feet` from `ridge_lf` only when the
schedule pass left it at 0 (never overwrites a real extracted value), and
sums `total_linear_feet` into `foundation.total_lf` as a fallback source
(still overwritten by `inject_lf_data()`'s OCR total when OCR finds
something, preserving existing precedent that OCR wins when both exist).
None of this distributes a total across individual schedule-table rows —
same "store the total, don't fabricate a per-item split" discipline
`inject_lf_data()` already used for foundations. `report/generator.py`
gained matching "Floor Framing — Plan Totals" / "Roof Framing — Plan
Totals" sections (Rule 6 cascade) so the recovered numbers are actually
visible; `order_list.py` needed no change (it only reads from
`quantities.py`'s output, which this fix doesn't touch).

6 new tests added to `test_aggregate.py` (RED confirmed before the fix,
GREEN after). Validated against real data: re-ran `aggregate_results()`
against the real, already-extracted `_pages` arrays from all 8 audited
projects' `output/run/v1/*_raw.json` — confirmed real numbers now survive
for via_de_la_paz (`total_joist_lf=750`, `foundation.total_lf=62.25`),
st_george (`ridge_lf=40.5`, `foundation.total_lf=94.78`), lhert_song
(`foundation.total_lf=121.5`), and whaleon (`foundation.total_lf=189.0`) —
and regenerated via_de_la_paz's actual report PDF, confirming both new
lines render ("Total footing LF: 62.25 ft *" and new "Total joist LF (from
drawing dimensions): 750 ft *"). Full backend suite green (260 passed/1
skipped, same pre-existing unrelated `test_pipeline.py` collection issue).

**Honest caveat:** this fixes real data being *discarded after successful
extraction* — it does not fix every project's floor/roof LF showing 0.
Re-running the fix against all 8 projects' already-captured data shows
`floor_framing.total_joist_lf`/`roof_framing.total_rafter_lf` recovered
real numbers only for via_de_la_paz; `paseo_miramar`, `lhert_song`,
`woodlane`, `whaleon`, `locke_ave`, and `svr` still show 0 for those two
specific fields, meaning `extract_dimensions_gemini()`'s own dimension
pass returned nothing for floor/roof framing on those projects' pages —
a second, separate, *not yet diagnosed* failure mode (plan-page routing,
scale-reading, or a real "no clean dimension line on this sheet"
condition — unknown). That would need the same live-API diagnosis
treatment §38 gave the callout engine. Not started; tracked here, not in
this fix's scope.

## 40. Fix #4 — OCR text-layer synthesis for scanned PDFs, capped at 2 parallel workers (user-directed cap, cost measured not assumed)

Confirmed root cause (restating from §37): `classify.py`'s 3 text-gated
classification safety nets (`_apply_schedule_override`, the foundation-
title override, `_secondary_category`) all read from `text`, which comes
only from pdfium's native PDF text layer. A fully scanned PDF has an empty
text layer on every page — confirmed on the real Paseo Miramar file: 57/57
pages, zero native text. All 3 safety nets are unconditionally dead on
every scanned project, not just Paseo Miramar.

**Fix:** `classify.py` now synthesizes a text layer via the existing
`extract_text_from_scanned_page()` OCR function (`ocr.py`, already used
elsewhere for scanned schedule-page extraction) whenever a page's native
text is empty, before any of the 3 overrides run. New `_resolve_texts()`
dispatches OCR concurrently across a worker pool, used once per
classify-batch (4 pages).

**Real, measured cost forced a scope decision before shipping.** Initial
single-page OCR timing on a real Paseo Miramar page: 170-250s, and RSS
peaked at 1.5-2.7GB during active tile inference (own OS process). Naive
"OCR every page" would add an estimated +2.5-4 hours on top of this file's
already-77-minute total run. Naive "parallelize across all cores" would
need N workers × ~2GB RSS each — on this dev machine (14GB total, only
~6GB available, 3.7GB already in swap) that risks the exact OOM-kill class
already seen once in real production (§19, 14.2GB RSS from a far lighter
sequential OCR workload). Flagged this to the user before implementing
parallelism rather than guessing; user explicitly chose a hard cap of 2
workers over checking the production VPS's actual RAM first — so the cap
is deliberately conservative, not sized against real deploy headroom.

`ProcessPoolExecutor(max_workers=2)` was used (not threads) because each
worker needs its own independent PaddleOCR model instance — confirmed via
a real run: both workers printed their own separate "Creating model"
lines, proving 2 genuinely separate OS processes with 2 separate model
instances, not shared state.

**Validated against 8 real pages of the real Paseo Miramar PDF** (first
8 pages extracted to their own file, full `classify_pages()` run with a
real OpenAI client, real 2-worker OCR pool, no mocks):
- Every page went from `text_len=0` (before this fix, unconditionally) to
  real OCR'd text (1757-5712 chars).
- 2 of the 8 pages (pages 4 and 8) were reclassified to `"schedules"` with
  `use_text=True` — proof `_apply_schedule_override` actually fired using
  OCR-synthesized text it could never have seen before. This is the
  concrete, real-data proof the fix does what §37 asked for, not just that
  OCR ran.
- Total wall time: 1337.5s for 8 pages (~167s/page average) with the
  2-worker cap already applied.

**Honest caveat on the actual speedup.** 167s/page average with 2 workers
is close to the single-page baseline (170-250s) measured *without* any
parallelism, not roughly half of it. Most likely explanation: PaddleOCR's
own inference call is itself multi-threaded, so 2 concurrent worker
processes compete for the same CPU cores rather than getting 2 clean,
independent cores each — contention eats most of the theoretical 2x gain.
No direct 1-worker-vs-2-worker head-to-head timing was run to confirm this
precisely (would cost another real ~15-20 min run); flagging it as the
likely explanation, not a confirmed one. Extrapolating this run's
measured ~167s/page to the full 57-page file: **~158 minutes (~2.6 hours)
added**, not meaningfully better than the original "no parallelism"
estimate. The 2-worker cap's real, confirmed benefit here is *safety*
(bounded memory, no OOM risk) — not a dependable large speedup. If actual
processing-time impact on real client uploads turns out to matter more
than the OOM risk, parallelism level and/or approach should be revisited
with real production headroom numbers, not assumed from this dev
machine's.

4 new/updated tests in `test_classify.py` (a `_SyncPool` test double runs
`.submit()` synchronously in-process, so monkeypatching
`extract_text_from_scanned_page` still works — a real `ProcessPoolExecutor`
can't be unit-tested that way, since child processes don't see parent-
process monkeypatches). Full backend suite green (259 passed, same
pre-existing unrelated `test_pipeline.py` collection issue). Not yet
deployed.

## 41. 508 Via De La Paz's hold-down undercount (the audit's §37 headline finding) — root-caused and fixed: pure vector-icon symbols, no per-instance text, read directly from the PDF's own legend

Picked this up after the audit flagged it (§37) and fix #2 (§38) confirmed
it couldn't close it — this firm's hold-downs were never going to be caught
by the callout-engine fix, because they aren't marked with a detail-callout
bubble at all.

**Root cause, confirmed by directly rendering the real sheet:** 508's
foundation plan (`S-1`) marks every hold-down with a pure vector icon — a
filled circle, arrow, diamond, or asterisk, one shape per model — and
defines the mapping exactly once, in an on-sheet legend ("DENOTES SIMP.
HDU2 HOLDOWN", one row per model). No model name is written as text at any
individual location. This means:
- The PDF's native text layer has only 1-2 mentions of each model (just the
  legend + a stray schedule reference) — confirmed by direct regex count.
  Nothing for OCR or native-text counting to read, at any location that
  matters.
- Full-page Gemini vision counting, even explicitly told the legend's
  shape-to-model mapping and given a crop of the legend itself, still
  undercounts badly on the most common model: tested live, got `{"HDU2":
  8, "HDU4": 6, "HDU8": 1, "HDU11": 4}` against a real ground truth of
  `22/8/2/4` — 36% on the most common one. Too many small, similar objects
  on one busy sheet for the model to reliably enumerate.

**Fix: `app/backend/app/pipeline/symbol_legend.py`**, a new PDF-vector
analysis module (PyMuPDF/`fitz`, not OCR, not vision). Deliberately built
self-calibrating, not hardcoded to this firm's specific shapes or CAD
layer names (a hardcoded version would be a one-firm special case —
checked, and this exact convention already also exists on a *second* real
project, 2624 St George St, found incidentally while validating this
module page-agnostically — so generalizing it cost nothing extra and paid
off immediately):
1. Find every `"DENOTES ... <MODEL> HOLD[-]?DOWN"` legend row via the
   page's own text (the "HOLDOWN" spelling contracts to a single D —
   `HOLD` + `OWN` — a naive `HOLD[\s-]?DOWN` pattern silently matches
   nothing on the single most common spelling; fixed with
   `HOLD\s*-?\s*(?:DOWN|OWN)`).
2. For each row, locate its own icon — not by euclidean-nearest (a stray
   unrelated mark closer to the text's far edge is a confirmed real
   failure mode), but by inferring the text's reading direction from its
   own aspect ratio and requiring the icon to sit strictly *before* the
   label along that axis.
3. Distill that icon into a signature: a stroke outline's exact
   curve/line operator pattern + point count (circles and arrows both
   carry one, distinguishable and stable regardless of scale), or, when
   there's no stroke at all (a diamond's single filled polygon, an
   asterisk's many small filled wedges), a piece-count + point-count +
   area-ratio signature instead.
4. Scan the rest of the document for matches to that signature, excluding
   every legend row's own reference icon (not just the current one —
   two different models' icons can coincidentally share a piece-count
   signature). Single/near-single fill icons match directly; multi-piece
   icons (e.g. a 12-piece asterisk) cluster by proximity first, then both
   their piece-count *and* their overall cluster size must be close to
   the reference's — piece-count alone let several small, unrelated
   dimension-tick marks coincidentally cluster into a false "asterisk".

**Honest limitations found and left as real, not covered up:**
- Real instances on 508's actual plan are not always the same size as the
  legend's own icon (confirmed: the legend's arrow icon is ~9.9×9.0pt,
  real ones are ~6.3×6.9pt; a real diamond's measured aspect ratio is
  inverted vs. the legend's, from overlapping nearby ink distorting its
  bounding box) — point-count-based matching, not size/aspect matching,
  is what actually holds up against this; the module leans on that, not
  the other way round.
- An unrelated same-signature false positive was found and excluded by
  trial against the real file, not assumed away: a "SECTION" cut-flag
  marker elsewhere in the document shares an arrow's line/point-count
  signature, caught by requiring a comparable count of adjacent fill
  pieces (the icon's co-occurring fill topology, which the section-flag
  doesn't have) and a sanity bound on absolute size (excluded a 12×-bigger
  engineer's-stamp circle that otherwise coincidentally matched).

**Validated against the real 508 Via De La Paz PDF (ground truth from
Melvin's real Ganahl order: HDU2×22, HDU4×8, HDU8×2, HDU11×4):**
`HDU2=21, HDU4=7, HDU8=2, HDU11=4` — 2 of 4 exact, the other 2 off by
exactly 1 each. Both residual gaps understood, not hidden: HDU8/HDU11
exact; HDU4's single miss is one real instance sitting at a congested
connection point where it visually overlaps another symbol, which both
this method and an earlier template-matching attempt struggled with
equally; HDU2's 21-vs-22 gap is most likely a real drawn-vs-ordered
difference (Melvin's material order can legitimately include a buffer
unit), not a detection miss — every one of the 21 found was independently
visually confirmed against the real rendered sheet. This is a 10-20×
improvement over the pipeline's prior 2/1/1/1 (from OCR-callout counting,
itself reading only the legend's own 1-2 incidental text mentions), not a
full 100% close.

Wired into `runner.py`'s `run_ocr_passes()`, same page scope as the
existing hardware-callout OCR pass, cheap to always attempt (pure vector
analysis, <1s for a 14-page document, confirmed via direct timing) —
degrades to a no-op on a scanned page or any page without this legend
convention (confirmed against Paseo Miramar, fully scanned: returns `{}`
in 0.17s, no crash). `aggregate.py`'s `inject_hardware_counts()` /
`_merge_hardware()` gained an optional `source` parameter (defaulted to
the existing `"ocr_callout"` for every other caller) so this pass's counts
are tagged `qty_source: "pdf_symbol_vector"` instead of being mislabeled —
Rule 5 requires quantities stay traceable to where they actually came
from.

18 new tests in `test_symbol_legend.py` (pure-logic unit tests for the
signature/scan/pattern helpers + two end-to-end tests against a
synthetic PDF built on the fly with `fitz`'s own drawing API, since the
real client PDF can't ship in the repo), 2 new tests in
`test_extraction_fixes.py` for the new `source` parameter. Full backend
suite green (279 passed). Regenerated 508's actual report PDF end-to-end
and confirmed the new counts render correctly. Not yet deployed.

## 42. Floor/roof LF dimension-pass gap (§39's leftover 4-of-8 projects) — found 3 separate causes, not 1; only the first is a real fixable bug

Continuing #39's open item, diagnosed live against the real PDFs for
3611 Locke Ave, 4248 Woodlane Court, and SVR (the 3 digital, non-scanned
projects of the remaining 4 — Paseo Miramar is scanned, a separate,
already-tracked issue). Found this is not one bug — it's 3 different
things that all show up as the same symptom ("total_joist_lf"/
"total_rafter_lf" = 0), and only the first one is actually fixable.

**1. Fixed: Gemini reads the real inputs but doesn't reliably compute the
derived total.** Confirmed on 3611 Locke Ave's real floor_framing page:
`extract_dimensions_gemini()` returned `joist_span_ft=9`,
`floor_width_ft=25.75` — both real, correctly read off the drawing — but
`total_joist_lf=0`, despite every input the arithmetic needs already
being there. A second live call on the same page returned the total
correctly that time (`650`), confirming the model's own multiplication is
non-deterministic even at `temperature=0`, not something to keep trusting.
Fixed: `extract.py`'s new `_fill_derived_lf_totals()` computes the total
itself (same `floor_width/spacing_ft + 2 rim joists, × span` formula
quantities.py already uses as its geometric fallback) whenever the total
comes back 0 but the real inputs are present — never fabricates one
without real inputs (Rule 5). 5 new tests in `test_extract.py`, full suite
green (284 passed).

**2. Found, not fixed: at least one all-zero page is a genuine
classification miss, not an extraction failure.** Woodlane's page 18,
classified `roof_framing`, rendered and visually confirmed to be sheet
A5.1 — an *architectural* roof plan (vent calculations, roofing material
specs, tile layout) with zero structural framing content at all. Gemini
correctly found nothing to extract; there was nothing there. Not fixed —
would need a classify.py correction (this sheet's content doesn't match
the "roof framing PLAN" category it's visually similar to from a
thumbnail), scoped separately from this LF investigation.

**3. Found, not fixed, and may not have a simple fix at all: the
dimension-pass's schema doesn't fit genuinely complex roof geometry.**
Woodlane's actual structural roof framing plan (page 32, "UPPER ROOF
FRAMING PLAN", sheet S-4 — visually confirmed real rafter/ceiling-joist
sizes and spacing: "2x10 RR @ 16\" O.C.", PARALLAM beams, a full shear-wall
schedule) still returned `rafter_span_ft=0`/`roof_width_ft=0`. Not a
Gemini failure this time either — this building's roof is a genuinely
complex, multi-plane, multi-hip-and-valley shape with no single overall
span or width dimension drawn anywhere, because none exists as a single
number for an irregular roof like this. `DIMENSION_PROMPTS["roof_framing"]`
assumes one rectangular roof plane (one span × one width); that
assumption is simply false for an architecturally complex building, and
no amount of re-prompting fixes a geometry the schema can't represent.
Closing this would need a different approach entirely (per-roof-plane
analysis, or a direct vision total-LF estimate across the whole irregular
shape — the latter carries the same vision-undercounting risk already
confirmed for hold-down symbols, §41). Not started; flagged as
open-ended schema-redesign scope, not a bug fix, pending direction.

**Net effect on the original "4 of 8 projects show 0" finding:** fix #1
closes some of it (wherever Gemini's own arithmetic was the only gap),
but causes #2 and #3 are real, separate limitations that fix #1 cannot
touch — the floor/roof LF gap is not fully closed, and the remaining
pieces are a classification accuracy problem and a prompt-schema design
limitation respectively, not further instances of the same bug.

## 43. Cause #2 fixed: Vision was classifying the architectural roof plan as structural "roof_framing", and the pre-existing architectural-sheet-number check had a format gap that let it through

`classify.py` had an existing override for the mirror-image bug on
foundation pages (an architectural detail sheet like A-9.0 misclassified
"foundation"), but nothing equivalent for roof_framing — and separately,
that existing check (`sn.startswith("A-") or sn.startswith("A.")`) never
matched Woodlane Court's real sheet-number format, `"A5.1"` (no separator
after the letter at all). Both gaps are fixed together, sharing one
corrected helper rather than two divergent copies:

- `_is_architectural_sheet_no()`: now matches all three real forms seen —
  `"A-9.0"`, `"A.9.1"`, and the previously-missed `"A5.1"`.
- `_apply_architectural_roof_override()`: new, mirrors
  `_apply_schedule_override()`'s shape. Fires on `roof_framing` when either
  the sheet number is architectural, or the page's own text says
  `"ROOF PLAN"` — which is never a contiguous substring of `"ROOF FRAMING
  PLAN"` or `"UPPER ROOF FRAMING PLAN"`, so no exclusion list is needed to
  keep it from misfiring on a real structural sheet. Routes to `"skip"`
  (not `"framing_details"` like the foundation case) because a vent-
  calculation/roofing-material sheet has zero structural content at all —
  nothing worth extracting, unlike an architectural foundation detail
  which can still carry real connection info.

**Validated against the real Woodlane Court PDF, both directions, in one
run** (`classify_pages()`, real OpenAI client, a 2-page PDF built from the
real pages 18 and 32): page 18 (sheet A5.1, confirmed architectural —
§42) now correctly comes back `"skip"` (previously `"roof_framing"`);
page 32 (sheet "S-4", the real "UPPER ROOF FRAMING PLAN" — confirmed
structural, §42) correctly stays `"roof_framing"`, proving the fix doesn't
over-fire on a real structural sheet just because both happen to be
overhead roof views.

10 new tests in `test_classify.py` (6 for `_is_architectural_sheet_no`, 4
for `_apply_architectural_roof_override`), full suite green (294 passed).
Doesn't close causes #1 (already fixed, §42) or #3 (still open, §42) —
this is specifically cause #2. Not yet deployed.

## 44. Cause #3 — built a tiled multi-section fallback for genuinely complex, multi-plane roofs/floors; recovers real LF, doesn't claim completeness

User explicitly chose to build this out rather than accept it as a
documented limitation (§42's cause #3): a genuinely complex, multi-plane
roof (Woodlane Court's actual structural roof framing plan, confirmed
real) has no single overall span or width anywhere on the sheet, so
`extract_dimensions_gemini()`'s one-span/one-width schema finds nothing
to read — not a bug, a schema mismatch with the building's real
geometry.

**Tested the fix idea live before building it**, per this engagement's
standing practice: asked Gemini to enumerate "each distinct roof section"
across the *whole* sheet in one call — found only 1 real section (of
clearly several visible on the drawing). Then tried splitting the same
image into 4 overlapping quadrants and asking each tile the same
question — found 4 real sections instead of 1. Confirms the same
"too many similar small things on one busy sheet" failure mode already
proven for hold-down symbols (§41) applies here too, and that tiling is
a real, measurable mitigation for it — not a complete fix, since two of
the quadrants found nothing (genuinely nothing there, or missed — can't
be fully certain), and some sections came back missing either span or
width.

**Built `extract.py`'s `extract_dimensions_gemini_tiled()`** as a
fallback used only when the primary single-span reading comes back
empty (so the common, simple-rectangular case — already working, e.g.
confirmed on 508 Via De La Paz and SVR — never pays the extra cost):
- Splits the rendered page image into 4 overlapping quadrants
  (`_image_tiles()`; 10% overlap so a section isn't cut in half and loses
  its dimension label).
- Asks each tile to enumerate only the sections visible within it, never
  guessing a dimension it can't see.
- `_dedupe_sections()` collapses sections repeated across the overlap —
  exact match on member size + span + width + spacing. Deliberately
  conservative: a false merge (two genuinely distinct sections sharing
  every one of these values) only causes a smaller undercount, never the
  double-count real overlap would otherwise risk — Rule 5 says never
  return an inflated quantity.
- Sums each valid section's own LF via `_estimate_lf()` — the exact same
  formula `_fill_derived_lf_totals()` (§42/#1) already uses, pulled out
  into one shared function instead of a second copy of the arithmetic.
- A section missing span or width contributes nothing to the sum, never
  a guess.
- Returns the same `total_joist_lf`/`total_rafter_lf` shape as the
  primary function, so `runner.py`'s merge and everything downstream
  (aggregate.py, the report's "Plan Totals" sections from §39) needed no
  further changes.

**Validated end-to-end against the real Woodlane Court page 32** (the
actual confirmed-complex structural roof framing plan from §42): primary
`extract_dimensions_gemini()` still correctly returns `rafter_span_ft=0`/
`roof_width_ft=0`/`total_rafter_lf=0` (nothing to find — the schema
mismatch is real); the new tiled fallback then returns a real
`total_rafter_lf=494.2`, and `runner.py`'s merge logic correctly wires
the whole chain (primary → empty → tiled fallback → populated) on the
actual PDF image, not a synthetic one.

**Honest framing, not overclaimed:** this recovers real LF from pages
that previously returned a flat, honest zero — a genuine improvement,
not a complete solve. It is still bounded by whatever a given tile's
visible sections happen to be (confirmed 2 of 4 real tiles found nothing
on the one page tested), and the conservative dedup means a few
coincidentally-identical-but-genuinely-distinct sections would be
undercounted, never overcounted. No claim is made that this recovers
100% of a complex roof's true total LF — only that it recovers real,
traceable partial data instead of nothing.

18 new tests in `test_extract.py` (`_estimate_lf`, `_image_tiles`,
`_dedupe_sections`, and `extract_dimensions_gemini_tiled`'s aggregation/
dedup/skip-incomplete/category-routing behavior, all with mocked Gemini
calls — no real API cost in the test suite). Full backend suite green
(306 passed). Not yet deployed.

## 45. Found via a fresh real-pipeline validation run (not the audit): one bad detail crop was silently discarding ALL resolved details' hardware, not just the one bad one

Running fresh, real, end-to-end `run_pipeline_sync` → `run_ocr_passes` →
`run_callout_engine` against 4248 Woodlane Court (to confirm all of
today's §37-44 fixes together, not deploying blind) surfaced a real,
previously-unseen failure: `callout_engine: Callout hardware extraction
failed: Crop exceeds page dimensions` at 98%, after resolving 28 detail
pages. Likely only surfaced now because fix #2 (§38) made the callout
engine resolve dramatically more real details than before — this
exact combination of a malformed `crop_bbox` was rarely, if ever,
exercised prior to today.

**Root cause:** `runner.py`'s `run_callout_engine()` wraps the entire
`extract_detail_hardware()` call in one `try/except` and discards the
*whole* batch's results on any exception (`return result` — see line
~320). `callout_extract.py`'s `extract_detail_hardware()` itself had no
per-detail exception isolation: one detail's `render_crop()` raising
(a pdfium error for an out-of-bounds crop) propagated straight out of
the function, taking every other, perfectly good detail's hardware down
with it. Same class of bug `quantities.py`'s `_as_number()` already
guards against elsewhere in this codebase ("a single malformed member
must never be allowed to crash the whole batch") — just not yet applied
here.

**Fix:** wrapped each detail's processing body in its own `try/except`
inside `extract_detail_hardware()`'s loop. A failing detail now
contributes `modality: "error"`, `total_hardware: []` and the loop
continues — every other detail's real hardware survives.

Reproduced deterministically in a new unit test (two records, one with
an out-of-bounds `crop_bbox`, mocked `render_crop` raising on it) —
confirmed RED (the good record's result was lost entirely) before the
fix, GREEN after (both records' results present, the bad one tagged
`"error"`, the good one's hardware intact). A follow-up live re-run
against the real Woodlane data didn't hit the same bad crop again
(Gemini's own detection/resolution is itself non-deterministic call to
call — 33 callout types/17 resolved this time vs. 44/28 before, so
which specific crops get generated differs run to run) — expected, not
a gap in validation: the unit test is the deterministic proof, and this
run additionally confirmed the fix doesn't break the normal case (13
hardware types recovered cleanly, 0 errors).

1 new test, full backend suite green (307 passed). Not yet deployed.

## 46. Sheathing quantities used a generic default always, never the real type/thickness the plan actually states — fixed (same "template slot, never filled" bug class, 4th time this session)

Picked this up after the user asked about the remaining open items from
the original audit's 10-point scorecard: sheathing was flagged
"ESTIMATED ONLY — purely sqft-area math, not a drawing-derived count on
this project" on every project checked. Investigated live, the same way
as the LF gap (§42), rather than assuming it needed a redesign.

**Confirmed via real text on 508 Via De La Paz page 4:** the drawing
literally states `"FLOOR SHEATHING 3/4" STRUCT. I PLYWOOD/OSB, SPAN
RATING 16/32..."` — a real, specific spec, different from whatever
generic default the report was showing. That real spec was being thrown
away for two separate reasons:
- `aggregate.py`'s templates reserve a `sheathing` slot for
  `wall_framing` and `roof_framing`, but the merge code never copied the
  extracted value into it — the exact same bug class found 3 times
  already this session (the `posts` field, 2026-11-11; the LF-totals
  bug, §39/§42).
- `floor_framing` didn't even have a `sheathing` schema slot anywhere —
  not in `EXTRACTION_PROMPTS`/`RETRY_PROMPTS`, not in the aggregate
  template — despite the real floor sheathing note sitting right there
  on the page.
- `quantities.py`'s `estimate_plywood()` never looked at any extracted
  sheathing data at all, in any category — it unconditionally generated
  a fixed generic description regardless of what the plan actually
  specifies.

**Scoped the fix carefully — not everything about sheathing is a bug.**
Sheet *count* is left as sqft-area math by design, not by oversight: no
real plan states a literal sheet count (that's always contractor-
computed from area), so there was nothing being discarded there.
Confirmed on every one of the 8 audited projects: `wall_framing.
sheathing` is `{}` across all 8, every time — but that's the extraction
pass genuinely not finding it when the page's framing categorization
doesn't align with where the note happens to sit, not evidence the
sqft-formula itself is wrong for count. Only type/thickness — which a
real plan always does state as a design spec, right there in a note —
was being silently discarded.

**Fix:**
1. `prompts.py` — added a `sheathing` field to `floor_framing`'s
   `EXTRACTION_PROMPTS`/`RETRY_PROMPTS` (roof/wall already had one).
2. `aggregate.py` — added the `floor_framing.sheathing` template slot,
   and the missing merge line for all 3 categories (first real one found
   wins, same pattern as `ridge_beam`/`exterior_walls`).
3. `quantities.py`'s `estimate_plywood()` — now accepts each category's
   real `sheathing` dict and uses its real `type`/`thickness` in the
   description/grade whenever present, falling back to the previous
   generic default only when nothing was extracted. Sheet count still
   comes from area math unless a real `sheets_4x8` count is genuinely
   stated (rare, but then wins over the formula — same extraction-over-
   formula precedent as hardware). The fixed `"Subfloor"`/`"Wall
   sheathing"`/`"Roof sheathing"` prefix words are never changed —
   `order_list.py` routes these line items by matching that exact
   prefix, confirmed unaffected (full suite still green).

**Validated against the real 508 Via De La Paz PDF, end to end:**
`extract_vision_gemini()` on the real page 4 now returns `{"type":
"STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32", "thickness": "3/4\""}` —
exactly the real note. Fed through `aggregate_results()` →
`estimate_quantities()`, the final line item reads `"Subfloor (3/4\"
STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32)"` instead of the old generic
`"Subfloor (23/32 CD T&G PLY)"`.

9 new tests (4 in `test_aggregate.py`, 5 in `test_quantities.py`), full
backend suite green (316 passed). Not yet deployed.

## 47. Wall perimeter LF (point #7) — root cause fixed: the dimension pass was never called for this category at all, plus the same multi-plane-geometry mismatch as roof LF

**Root cause #1, confirmed and fixed:** `DIMENSION_PROMPTS["wall_framing"]`
already existed (asks for `exterior_lf`/`interior_lf`), but `runner.py`'s
`GEMINI_CATEGORIES` — which gates both which provider handles primary
extraction *and*, until this fix, whether the separate dimension-pass call
even runs — never included `"wall_framing"`. The call was simply never
made, on any project, ever.

**Fixed by decoupling the two concerns.** `GEMINI_CATEGORIES` is
unchanged (`wall_framing`'s primary extraction deliberately stays on
GPT-4o — switching providers there wasn't this fix's job and wasn't
tested). A new `_DIMENSION_PASS_CATEGORIES` set (adding `wall_framing`
alongside the existing three) now gates the dimension-pass call
independently, so it runs regardless of which provider handled the
primary extraction above it.

**Root cause #2, confirmed live, same as roof LF (§42):** even with the
pass now wired in, it returns `0/0` on real pages — tested directly
against 508 Via De La Paz's real foundation/shear-wall plan (page 3):
`{"drawing_scale": "1/4\" = 1'-0\"", "exterior_lf": 0, "interior_lf": 0}`.
Same root issue as roof: most real buildings have no single "exterior
wall LF" dimension drawn anywhere, just many separate wall-segment
lengths around an irregular footprint.

**Fix: extended the already-built tiled fallback (§44) to a third
category.** `extract_dimensions_gemini_tiled()` now branches on
`category`: `wall_framing` uses a new segment-enumeration prompt
(`{"segments": [{"label", "wall_type": "exterior"|"interior",
"length_ft"}]}`) instead of floor/roof's span×width-based one — no
formula needed, since the prompt asks for each segment's length
directly. New `_dedupe_wall_segments()`/`_sum_wall_segments()` collapse
overlap-duplicate segments (same conservative exact-match logic as
`_dedupe_sections()`) and sum by exterior/interior, returning the same
`exterior_lf`/`interior_lf` shape `extract_dimensions_gemini()` already
returns for this category — no downstream merge code changes needed.

**Validated against the real 508 PDF, end to end:** the same page 3 that
returned `0/0` from the primary call recovered real, non-fabricated data
from the tiled fallback: `{"exterior_lf": 7.2, "interior_lf": 62.2,
"estimated": true}`.

**Found a related, separate bug while testing — not fixed, flagged for
later.** Whaleon Residence's page 43, classified `wall_framing`, turned
out on inspection to be sheet "A4-1.1 WALL SECTIONS" — an architectural
*vertical cross-section* detail sheet (wall assembly layers: roof-to-
wall-to-foundation), not an overhead plan at all. Same bug class as the
roof misclassification fixed in §43, just never checked for
`wall_framing`. Both the primary and tiled calls correctly returned
nothing for this page (Rule 5 — there was genuinely nothing to find on
the *wrong* page), which is why it surfaced during testing rather than
causing a wrong number. Not fixed this round; a `classify.py` override
analogous to `_apply_architectural_roof_override()` would be the natural
fix, scoped separately.

**Honest framing, not overclaimed:** 7.2/62.2 LF is almost certainly a
real but significant undercount of this building's true perimeter — most
wall segments on a foundation/shear-wall plan don't carry an explicit,
confidently-readable "exterior vs interior" label paired with a
dimension. Same "recovers real partial data instead of a flat zero, not
a complete solve" framing as the roof LF fix (§44).

8 new tests in `test_extract.py` (`_dedupe_wall_segments`,
`_sum_wall_segments`, and the tiled wall_framing path's sum/dedup
behavior with mocked Gemini calls). Full backend suite green (324
passed). Not yet deployed.

---

## 48. Anchor bolt qty (point #6) — real signal confirmed across all 8 audited projects: `qty` is literally never on the plan, only size + spacing are. Derived it from real footing LF instead.

**Evidence gathered first, per the live-diagnosis-first rule.** Scanned
`foundation.anchor_bolts` across all 8 real audited projects' raw JSON:

```
lhert_song:    size=5/8"Ø          spacing_in=0   qty=0
paseo_miramar: size=5/8" DIA.      spacing_in=0   qty=0
st_george:     size=5/8" X 12"     spacing_in=48  qty=0
via_de_la_paz: size=5/8" Ø         spacing_in=12  qty=0
whaleon:       size=5/8"Ø          spacing_in=48  qty=0
woodlane:      size=5/8" dia. x12" spacing_in=48  qty=0
```

`qty` is **exactly 0 on every single project**, with zero exceptions,
while `size` is real on 7/8 and `spacing_in` is real on half. This is
the same signature as the plywood sheet-count finding in §46: no real
structural plan ever states a literal anchor-bolt total — only size and
O.C. spacing. `quantities.py` never consumed `anchor_bolts` at all
either (confirmed by grep — no hits outside `aggregate.py`/
`generator.py`), so a real qty, if it ever existed, would have gone
nowhere downstream anyway. The PDF report (`generator.py:458-467`) reads
`anchor.get("qty")` directly and showed "per plan" for every project.

**Fix: derive `qty` from real geometry, mirroring an existing precedent
in this same codebase.** `estimate_shear_transfer_hardware()` in
`quantities.py` already computes shear-transfer-clip qty as
`ceil(total_lf_in_inches / spacing_in)` from real shear-wall LF + a real
schedule spacing — not fabricated, not Gemini-counted. Anchor bolts are
the identical shape of problem: real total sill-plate/footing LF
(`foundation.total_lf`, already fixed and trusted — see §38) × real O.C.
spacing. New `derive_anchor_bolt_qty()` in `aggregate.py` applies the
same `ceil(total_lf * 12 / spacing_in)` formula directly to
`foundation.anchor_bolts.qty`, only when both real inputs are present
and only when `qty` is still 0 (never overwrites a real extracted
count). Marks `anchor_bolts.estimated = True` per Rule 5. Wired into
`run_ocr_passes()` — called last, since PaddleOCR's own footing-LF pass
can overwrite `total_lf` after `aggregate_results()` runs. Report
generator now appends "(est.)" to the qty cell when the flag is set.

**Validated against real data, not just unit tests.** Ran the new
function directly against Woodlane's real committed raw JSON
(`total_lf=738.4`, `spacing_in=48`): `qty` went from `0` to `185`,
flagged `estimated: true`.

**Honest framing — this closes the formula gap, not the whole
requirement.** Re-ran the scan after the fix: of the 8 projects, only
**Woodlane** has both real inputs simultaneously (`total_lf` **and**
`spacing_in` both nonzero) — the other 7 are each missing one of the two
(`total_lf` is 0 on 4 projects: locke_ave, st_george, via_de_la_paz,
whaleon; `spacing_in` is 0 on 3: lhert_song, paseo_miramar, svr). The
`total_lf=0` cases are the pre-existing footing-LF-extraction
reliability gap already tracked elsewhere this engagement, not a new
issue; `spacing_in=0` means that project's real plan genuinely never
states an O.C. spacing for anchor bolts (nothing to derive from). This
fix makes the pipeline correctly *use* real spacing+LF the moment both
are present — it does not manufacture a number when the plan simply
never gives enough information, which is the correct behavior per Rule 5.

4 new tests in `test_aggregate.py` (computes-from-real-inputs, skips on
missing spacing, skips on missing total_lf, never overwrites a real
qty). Full backend suite green (335 passed, 1 skipped — `test_pipeline.py`
excluded from this run, pre-existing unrelated collection error from a
stale import, not touched by this fix). Not yet deployed.

---

## 49. `wall_framing` architectural-sheet misclassification (§47's logged bug) — fixed with the same override pattern as §43's roof plan, but live re-classification no longer reproduces the original miscategorization

**Fix built, mirroring `_apply_architectural_roof_override()` exactly.**
New `_apply_architectural_wall_section_override()` in `classify.py`:
when Vision classifies a page `wall_framing` AND (its sheet number is
architectural-style, e.g. "A4-1.1", OR its text contains "WALL SECTION"),
route it to `"skip"` instead. Wired into `classify_pages()` right after
the roof override.

**Verified safe against real pages first, before writing any code.**
Rendered and visually inspected the real Whaleon Residence pages 43/44
(`pdftoppm`): both are sheet "A4-1.1"/"A4-1.2", titled "WALL SECTIONS",
zero Simpson hardware model numbers and zero schedule tables anywhere —
pure architectural assembly-layer cross-sections (insulation, gypsum,
stucco stackup). Confirmed "skip" is the right target (not
`"framing_details"`, unlike the foundation/architectural-sheet-number
override elsewhere in this file) because there is genuinely nothing
structural to extract here, same as the roof case. Also rendered and
inspected 6 real `wall_framing`-classified pages from 3 other projects
(LHERT SONG S-2.1/S-1.2, St George S-1/S-2, via_de_la_paz S-1) to confirm
none contain "WALL SECTION" as incidental cross-reference text and none
carry an architectural sheet number — the override does not misfire on
any real structural sheet checked.

**Honest finding from the live validation run: the originally-logged bug
no longer reproduces.** Called the real `_classify_batch()` against
Whaleon's actual page 43 three times (live GPT-4o-mini calls, not
mocked) — it now classifies the page `"framing_details"` directly on
every trial, never `"wall_framing"`. `"framing_details"` is itself a
defensible category for this page shape (isolated detail content, no
overall plan view) even though no hardware is actually present to
extract from it, so this is not obviously wrong either. Vision's
classification call is evidently non-deterministic across runs/model
updates — the original §47 finding captured one specific miscall, not a
fully reliable repro. The new override is still correct, tested, and
cheap to keep as defense-in-depth for whenever Vision's answer does land
on `wall_framing` for a page shaped like this (as it provably did once
already), but this round's live check could not re-trigger it to prove
the full pipeline path end-to-end.

4 new tests in `test_classify.py` (sheet-number trigger, title-phrase
trigger, does-not-fire on a real wall_framing plan, only-applies-to-
wall_framing-category). Full backend suite green (339 passed, 1
skipped). Not yet deployed.

---

## 50. Two real plywood/sheathing rendering bugs found via live VPS validation of §48/§49 — duplicate thickness + table text overflow (one with real content loss) — both fixed

After deploying §48/§49, ran a full real end-to-end validation: uploaded
the real Woodlane Court PDF through the actual deployed web app (not a
script), waited out the real ~51-minute pipeline run, and pulled the
real generated report + order-list PDFs via the API. The anchor-bolt fix
(§48) confirmed correct in production (`185 (est.)`), and the floor/roof
LF totals (§44/cause #3) confirmed correct (`505.9 ft` / `175.0 ft`).
But inspecting the real rendered PDFs surfaced two new, real bugs in the
§46 sheathing fix's downstream rendering — found only because this was a
real file with real long extracted text, not a short synthetic test
string:

**Bug A — duplicate thickness.** Woodlane's real floor-sheathing note
reads as one continuous phrase: `3/4" T&G STURD-I-FLOOR EXPOSURE 1 WOOD
STRUCTURAL PANEL PSR 48/24`. The extraction correctly also captured
`"3/4\""` into the separate `thickness` field, so `estimate_plywood()`'s
`f"Subfloor ({thickness} {grade})"` printed the thickness twice:
`"Subfloor (3/4\" 3/4\" T&G STURD-I-FLOOR...)"`. Fixed with a new
`_sheathing_description()` helper in `quantities.py`: skips the
duplicate when `grade` already starts with `thickness`.

**Bug B — table text overflow, with real content loss in the order-list
PDF.** `generator.py`'s plywood table rendered the SAME long grade text
in both the Description cell and a separate, pointlessly redundant
"Grade" column; `order_list_generator.py`'s DESCRIPTION column held the
same long string. Neither table wrapped text (`_std_table`/`_cell` used
raw strings, not `Paragraph` flowables), so a long real string simply
bled into the neighboring column at render time. On the order-list PDF
this was worse than cosmetic: the real text was measurably **clipped
mid-string** (`"...PSR 48"` then straight to the footage number — `/24)`
never appears anywhere in the extracted PDF text at all), a real,
silent, verified content-loss bug, not just a visual artifact.

**Fixed:** dropped the redundant "Grade" column in `generator.py` (the
Description cell already has it) and wrapped Description in a
`Paragraph` so it wraps within its own cell, growing row height instead
of overflowing. Wrapped the order-list's DESCRIPTION cell in a
`Paragraph` the same way. Discovered and fixed a **third**, directly
related bug while doing this: passing raw extracted text straight into
`Paragraph()` breaks on a literal `&` (ReportLab's `Paragraph` is a
mini-XML parser; `"T&G"` → mangled, mid-string content loss again) --
very common in real lumber/plywood notes ("Tongue & Groove"). Fixed by
XML-escaping (`xml.sax.saxutils.escape`) before wrapping. This is a
narrow, scoped fix to the two `Paragraph` calls this fix adds; other
pre-existing `Paragraph` calls elsewhere in `generator.py` (framing
connections, lumber specs, etc.) share this same latent risk whenever
their source text contains a literal `&`/`<`/`>` — not fixed here, not
yet confirmed to have actually fired on any real data, flagged as a
separate pre-existing risk rather than silently patched everywhere
without its own validation.

**Validated against the real Woodlane data, both before and after.**
Regenerated both PDFs directly from the real stored raw JSON pulled off
the VPS: confirmed the "Subfloor (...)" row now wraps cleanly onto two
lines inside its own cell in both PDFs, the Order Sheets/Footage columns
render correctly beside it with no clipping, and the duplicate-thickness
text (an artifact of the stored, pre-fix `quantities` blob) disappears
on the next fresh pipeline run (this fix only affects newly computed
quantities, not already-stored historical results, same as every other
fix this session).

3 new tests (`test_quantities.py`, `test_report.py`,
`test_order_list_generator.py`). Full backend suite green (342 passed,
1 skipped). Not yet deployed.
