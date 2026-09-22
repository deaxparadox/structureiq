# The Hardware Quantity Problem — Explained Simply

**Date:** 2026-09-19
**Audience:** Anyone who needs to understand, in plain English, the one problem this
project has not yet solved — what it is, why it's hard, what files and methods we've
already tried, and what's actually working today.

---

## 1. The problem, in one paragraph

When a structural engineer draws a building plan, they don't write "install 43 joist
hangers" anywhere on the page. Instead, they draw **one** typical connection detail,
label it once (e.g. "LUS210 hanger"), and write **"TYP."** next to it — short for
"typical." That one label is meant to apply to *every* similar connection scattered
across the whole framing plan, sometimes dozens of times, without ever being counted
or re-labeled at each location. A human estimator reading the plan is expected to look
at the framing layout, recognize every spot where that same condition repeats, and
count them by eye. Our software has to do the same thing — find every place the "TYP."
label silently applies, and count it — and that is the part we have not fully solved.

Everything else about the pipeline (reading schedules, tables, notes, extracting named
counts that ARE written explicitly) already works well. This is specifically about
hardware whose real quantity is never written down anywhere — it has to be inferred
from the drawing's geometry.

---

## 2. Why this is hard, in simple terms

Think of the plan like a floor covered in furniture, but the drawing only labels one
chair and writes "same everywhere" next to it. To know how many chairs are in the
room, you have to visually recognize every chair shape on the floor, not just read
the one label.

Concretely, there are two different ways this shows up, depending on what kind of
file we're given:

- **On a scanned/PDF plan:** the "chair shapes" are pixels — hand-drawn or printed
  lines and hatching. There is no structured data at all, only an image. We need
  computer vision (or a human) to visually recognize the repeated shape and count it.
- **On a native CAD (DWG) file:** the underlying drawing IS structured data — every
  line, circle, and text label is a distinct, queryable object. This should, in
  theory, make counting easier — a repeated symbol is a real, distinct object we
  can query for, not a blur of pixels. **We tested this hope directly this week
  (see Section 5) and confirmed it only partially holds:** some hardware types are
  drawn as a clean, distinct, dedicated symbol (holdowns) and genuinely are countable
  by geometry. Other hardware types are not drawn distinctly at all, or the software
  we use to open the CAD file doesn't preserve enough structure to identify them
  separately from surrounding drawing clutter (see Section 6.4).

So the honest current answer is: **CAD data is a real improvement for some hardware
categories, not a universal fix for all of them.** Which category you're asking about
determines whether we can give you an exact count, an estimate, or nothing at all.

---

## 3. What "solved" looks like for each hardware category

To avoid over-promising, here's the plain-English state of play, hardware type by
hardware type, as of this document's date:

| Hardware type | Can we get an exact count today? | How |
|---|---|---|
| Items written in a schedule table (nailing schedules, lumber specs, concrete PSI, named hardware counts in a table) | **Yes** | Direct text/table extraction — this was never the hard part. |
| Items behind a resolvable detail-callout bubble (a numbered circle pointing to a specific detail sheet, even hand-drawn) | **Yes** | The callout-engine (Section 6.2) follows the circle to its detail and reads the hardware named there. |
| Hardware distributed by spacing rules ("hanger @ 16" o.c." along a known linear-foot run) | **Estimated, clearly flagged** | We calculate an estimate from the run length and stated spacing, with a waste factor, and mark it `estimated: true` — never presented as a confirmed count. See Section 6.3. |
| Holdowns on a native DWG file with a clean, dedicated symbol layer | **Yes, for the total count.** Not yet for which exact model (HDU2 vs HDU5, etc.) sits at each location. | Geometry-based symbol counting — see Section 5. |
| "TYP." hardware repeated across a plan with no schedule, no callout bubble, and no clean CAD symbol layer (most joist hangers, clips, straps) | **No — this is the unsolved case** | This is the actual open problem this document is about. |

---

## 4. The two input formats we've worked with

### 4a. PDF plan sets (scanned or vector)
Most of what Melvin sends us. Two flavors, which behave very differently:
- **Text-layer / vector PDFs** — the PDF has selectable text and clean vector lines
  (usually plans exported directly from AutoCAD). Callout labels, schedules, and
  detail markers can often be found by pattern-matching the text layer directly.
- **Raster/scanned or hand-lettered PDFs** — the PDF is effectively a picture (a
  scanned sheet, or hand-drawn detail markups). There is no text layer to search;
  everything must go through computer vision (Gemini Vision) to even read the labels.

### 4b. Native DWG (AutoCAD) files
What Melvin sent for the first time this week (2026-09-19) — the actual CAD source
files, not an exported PDF. The hope was that having the real CAD data (not a
flattened picture of it) would let us count hardware symbols directly, the way you'd
query a database, instead of visually guessing from pixels. We tested this hope
directly — see Section 5.

---

## 5. What we found testing the real DWG files (2026-09-19)

Two real files from Melvin, both native AutoCAD 2018/2019/2020 format:
- `508 Via De La Paz---STRUCT ---FOR MELVIN.DWG` (17 MB)
- `2624 GEORGE ST---STRUCT---FOR MELVIN.dwg` (23 MB)

**Tooling built and verified working:** DWG isn't directly readable by our Python
CAD library (`ezdxf`), so we installed the free **ODA File Converter** and ran it
headlessly (`xvfb-run`) to convert each DWG to DXF, then opened the DXF with `ezdxf`.
This step worked cleanly on both files (679–715 CAD layers, 1,600–2,500+ named
symbol definitions each) and is now a reusable step for any future DWG Melvin sends.

**What we hoped to find:** that hardware symbols (Simpson hangers, holdowns, straps)
are stored as reusable named "blocks" (like a stamp you can query "how many times was
this stamp used"), which would give an exact count for free.

**What we actually found, verified directly against the file contents:**

1. **The obvious named hardware blocks are dead weight.** Both files do contain
   blocks literally named `A35`, `HOLDOWN`, `S-FLR STRAP` — exactly what we hoped
   for. But we traced every place those blocks are used in the file (including
   blocks nested inside other blocks, and arrayed copies) and confirmed: **they are
   never actually placed anywhere on the drawing.** They're leftover symbol-library
   definitions, not real hardware placements. If we had naively counted these, we
   would have reported completely wrong (near-zero) quantities.

2. **Every hardware model name appears exactly once per file.** We searched all text
   in both files for model codes like `HDU2`, `HDU5`, `HDU8`, `HDU11`, `MST37`,
   `U210`, `U412`, `HWU7.25` — each one appears **exactly one time**, in the drawing's
   legend/key (e.g. the text literally says `"DENOTES SIMP. HDU2 HOLDOWN"`). Nowhere
   else on the actual framing plan is any specific location tagged with its model
   name. The DWG file, like the PDF, relies on the reader recognizing an unlabeled
   symbol and matching it to the legend by eye.

3. **Holdowns are the one bright spot — a real, working example of geometry-based
   counting.** Holdowns are drawn as small circles on their own dedicated CAD layer
   named `HOLDOWN`. We counted these directly: the George St file has 8 real,
   field-placed holdown markers (plus 1 larger circle that turned out to be the
   legend's own example icon, correctly excluded). This is a **verified exact total**
   pulled straight from the drawing geometry — no vision, no guessing, no `estimated:
   true` flag needed for the *total*. The catch: every holdown marker looks visually
   identical regardless of which specific model (HDU2 vs HDU5 vs HDU8) it represents.
   Telling them apart still requires cross-referencing the shear-wall schedule and
   which grid line / wall each one sits on — real engineering judgment, not something
   sitting in the file as data.

4. **Hangers have no equivalent clean layer.** Unlike holdowns, joist/beam hangers
   in these files are not isolated onto their own dedicated CAD layer — they're mixed
   in among generic drawing layers (e.g. a layer literally just named `"1"`), so we
   don't yet have a reliable way to isolate "count of hanger symbols" the way we can
   for holdowns.

5. **A promising lead that turned out to be a dead end:** we found a block called
   `arrow-number` that carries a numeric tag (an "attribute," like a fillable field
   on a stamp) and is placed multiple times around the plan — we hoped this was a
   hardware-type index (e.g., "tag 1 = HDU2, tag 2 = HDU5"). We checked this directly
   by matching each tag's position to the nearest legend text, and found the same
   numbers get reused for completely unrelated legend items (posts, footings,
   holdowns all share "tag 3"). It's a generic keynote-reference system, not a
   hardware identifier. We're recording this so nobody re-investigates it later
   expecting a different answer.

**Bottom line on the DWG files:** the toolchain (DWG → DXF → structured data) is a
real, reusable win. It gave us one genuinely new capability — exact geometry-based
totals for holdowns. It did **not** hand us a general solution for "TYP."-distributed
hardware. That remains the open problem, on PDF and DWG alike.

**Update (2026-09-19):** the holdown-total counter described above has been built —
`app/backend/app/pipeline/cad_dwg.py` (+ `scripts/count_dwg_hardware.py` to run it).
It's validated against both real files: 8 holdowns on 2624 George St, 22 on 508 Via
De La Paz, both matching manual verification exactly. It's a CLI tool only — there's
no DWG upload path in the web app yet, and wiring one up is a separate decision.

**Update (2026-09-22) — Melvin's answer, and a feasibility check on the per-model
question:** asked whether a verified total (Section 5/8) was enough, or whether he
needed the exact model breakdown. Melvin: *"I need total breakdown per size,"* and
*"the goal is to upload the plans and get take off breakdown"* — so this needs to
become a real per-model, in-app feature, not just a total.

Before planning that build, we checked directly whether it's even possible on the
real files — same rigor as everything else in this document, no guessing:

- **Good news:** shear wall segments on the plan ARE individually tagged with a
  type number and length (`SHEAR-TEXT1`/`SHEAR-TEXT2`/`SHEAR-TEXT3` blocks — each
  one placed on the plan carries an attribute `##` = the wall's type number, and
  `LEN` = its length). This is present and consistent on both files (50 tagged
  segments on 508 Via De La Paz, 26 on George St) — and it's exactly the piece we'd
  need to eventually connect "this holdown sits at the end of wall type 3" to
  "the schedule says type 3 uses an HDU5."
- **The blocker:** the actual Shear Wall Schedule *table* — the thing that turns
  "type 3" into an actual hardware model — isn't in either file. Both plans contain
  the note `"PER SHEAR WALL SCHEDULE (SHEET S-O)"`, meaning the schedule lives on a
  different sheet that wasn't included in what Melvin sent. We confirmed this by
  searching for schedule-table content directly (terms like "SHEATHING," "SILL
  PLATE," "TYPE 1") — none of it is present in either file.

**This is a missing-input problem, not a technical dead end.** The matching
approach itself checks out — the data we'd need to join on is really there. We're
just missing one sheet. The honest next step is to ask Melvin for that schedule
sheet (as DWG, like the other two), rather than guessing at typical shear-wall
schedule values as a substitute — every engineer's own schedule differs project to
project, and guessing here would violate the project's own rule against returning
unverified quantities.

---

## 6. Techniques we've tried, and what happened

### 6.1 Text/pattern matching (schedules, tables, title blocks)
**What it is:** search the PDF's text layer for known patterns — schedule table rows,
title block sheet numbers, note callouts.
**Status:** Works well and has for a long time. This is how nailing schedules, lumber
specs, concrete strength callouts, and named hardware counts are extracted today.
**Limit:** only works when the number is actually written down somewhere. Doesn't
help with "TYP." hardware, by definition — the whole point of "TYP." is that the
count is never written.

### 6.2 Detail-callout engine (Stage 1–5 pipeline)
**What it is:** follows a numbered circle or diamond marker on a plan sheet ("detail
callout") to the specific detail drawing it references, then reads the hardware
named in that detail. Built to handle both clean vector-text PDFs and hand-drawn/
scanned plans (added a computer-vision fallback path on 2026-09-02, since some of
Melvin's real plans are hand-lettered and have no searchable text at all).
**Status:** Working end-to-end, validated on a real hand-lettered plan set
(`3611 Locke Ave -Plans.pdf`) — went from resolving 0 of 7 real callouts to 7 of 7
after the vision fallback was added.
**Limit:** this solves "what hardware does detail X specify," not "how many times
does detail X's condition occur on the plan." A callout tells you the recipe; it
doesn't tell you how many times to cook it.

### 6.3 Spacing-based quantity estimation
**What it is:** for hardware that's called out with an explicit spacing rule (e.g.
"hanger @ 16" o.c." along a wall or joist run of known length), calculate an estimated
count from (run length ÷ spacing) + a waste factor, rather than leaving it blank.
**Status:** Built and merged (15% waste factor, Melvin-approved). Every number this
produces is explicitly marked `estimated: true` in the output — per the project's
rule that an unverified quantity must never be presented as a confirmed measurement.
**Limit:** only works when there's a known run length and an explicit spacing note to
calculate from. Doesn't apply to hardware placed at irregular, non-spaced locations
(most individual hanger/clip connections on a framing plan).

### 6.4 CAD block/symbol counting (DWG native files)
**What it is:** open the real CAD file (not a flattened PDF picture of it) and count
how many times a named hardware symbol was actually placed.
**Status:** Tooling works (see Section 5). The technique itself only succeeded for
one hardware category so far (holdown *totals*, not *types*) on the two files tested.
**Limit:** requires the CAD drafter to have used a dedicated, consistently-named layer
or block per hardware category — and per-model differentiation still isn't encoded in
the geometry at all (see Section 5, point 2). Only as good as the source file's own
drafting discipline, which varies firm to firm.

### 6.5 Computer vision / Gemini Vision on raster plan pages
**What it is:** when there's no text layer to search (scanned or hand-lettered pages),
send the rendered page image to Gemini's vision model to read labels and locate
markers.
**Status:** Working, used by the callout-engine's vision path (6.2) and the original
dimension/hardware extraction passes.
**Limit:** vision models are good at reading a *label* on an image; they are not
reliable at visually counting a repeated shape scattered across a dense, cluttered
technical drawing (framing plans are visually busy — lots of look-alike lines).
Nobody has attempted "ask Gemini Vision to count every hanger symbol on this framing
plan" as a serious approach yet, because the failure mode (silently wrong counts fed
into a real material order) is exactly what the project's rules are built to prevent.

---

## 7. Files used for testing, tagged by what they proved

| File | Format | What it's used for / proved |
|---|---|---|
| `2026-03-31_SVR_80% CD Set.pdf` (San Vicente Residence, 167 pages) | PDF, text-layer | Core validation set — schedule extraction, foundation hardware (HDU14/HDU8/HDU4/HDU11), wall hardware with roll lengths, noise filtering (solar/electrical false positives). |
| `2026-03-03 Whaleon Residence - CD Issue Set.pdf` (73 pages) | PDF, mixed | Vision-first + Gemini extraction test; proved CAD dimension text (linear feet) is often vector-rendered graphics absent from the text layer — a distinct, still-open gap from the TYP-hardware problem. Hold-down counts (HDU2/4/5/8/11/14) extracted cleanly here. |
| `2026_05-14 BARAGHOUSH DD progress.pdf` (17 pages) | PDF, architectural-only | Negative-case test — confirmed the pipeline correctly finds *zero* relevant structural pages on an architect-only Design Development set, and doesn't false-positive on architectural sheet numbering. |
| `571 Paseo Miramar RTI Stamped Plans.pdf` (Hunt Residence, 57 pages) | PDF, scanned schedules | Proved OCR→text extraction on scanned schedule pages (PaddleOCR); nailing/lumber/concrete went from 0 to real extracted values after that fix. Also the source of the first linear-feet estimate methodology. |
| `4248 Woodlane Court - All Plans.pdf` (60 pages) | PDF, architectural permit set | Negative/edge case — confirmed correct behavior when a PDF is architectural-only with no structural (S-series) sheets at all. |
| `2025_09-30 LHERT SONG CD Bid Set.pdf` | PDF, text-layer | **Gold-standard comparison file** — Melvin's real Ganahl Lumber material order (`EST618017`, $125k) exists for this exact project, so pipeline output could be checked against a real-world purchase order. This is where the TYP-geometry gap was first quantified precisely: pipeline found LUS210×4, the real order was ×410 — a 100x undercount, purely because the hardware is TYP-distributed with no schedule table backing it. |
| `3611 Locke Ave -Plans.pdf` | PDF, hand-lettered/raster | The callout-engine's hand-drawn/scanned validation file. Proved the Stage-3 vision fallback (Section 6.2) — went from resolving 0/7 to 7/7 real detail callouts, closing out Melvin's original #1 requested feature. |
| `508 Via De La Paz---STRUCT ---FOR MELVIN.DWG` | Native DWG | First real native CAD file tested (2026-09-19). Confirmed the DWG→DXF→structured-data toolchain works; holdown layer gave a real geometry-based count; hardware-name-blocks confirmed unused/dead. |
| `2624 GEORGE ST---STRUCT---FOR MELVIN.dwg` | Native DWG | Second DWG file, same findings — used to cross-check that the holdown-layer pattern and "model name appears once, in the legend only" pattern weren't a fluke of just one file. |

*(Historical per-file results above for the 6 PDF files are drawn from prior test-run
notes — they reflect pipeline behavior as tested at the time, not necessarily the
exact current code state. Today's DWG findings, in Section 5, were verified directly
in this session.)*

---

## 8. What the open problem actually needs, restated simply

To fully close the "TYP." hardware gap, in plain terms, one of these has to become
true:
1. **The source file itself has to distinguish each hardware type visually or
   structurally** (a distinct symbol per hardware model, or a distinct CAD layer
   per model, not just per category) — and so far, the real files we've tested
   don't do this for anything except holdown *totals*.
2. **Or, we build a system that cross-references the schedule with the geometry** —
   e.g., "this holdown sits on grid line 4, the shear-wall schedule says grid line 4
   uses HDU5" — which means teaching the software to match spatial location to
   schedule data, a meaningfully bigger and less certain undertaking than anything
   built so far.
3. **Or, some hardware categories simply stay an acknowledged estimate** (clearly
   flagged, per the project's existing rule), rather than an exact count — which may
   be an acceptable trade-off for some hardware types and not others, and is a
   business decision for Melvin, not just a technical one.

No code has been written yet toward closing this gap — this document is the result of
investigation and testing only, so that the next decision (which of the above paths,
if any, to invest in) can be made with full information rather than a guess.
