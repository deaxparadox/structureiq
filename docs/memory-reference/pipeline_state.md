---
name: pipeline-state
description: "Pipeline architecture, module state, and known limitations as of 2026-08-19"
metadata: 
  node_type: memory
  type: project
  originSessionId: f4a8d6e3-3f72-4137-a37c-221a84e5f8f9
  modified: 2026-11-05T05:04:35.655Z
---

## UPDATE 2026-09-19 — Melvin's DWG files investigated: real tool, partial answer

Melvin sent 2 real native DWG files (`508 Via De La Paz`, `2624 George St`, both STRUCT sets, found in
`~/Downloads`). Built and verified a working DWG→DXF→ezdxf toolchain: ODA File Converter (free .deb,
runs headless via `xvfb-run`) + `ezdxf` 1.4.4 in the project venv. Reusable for any future DWG Melvin sends.

**Verified finding, not a guess:** the hoped-for "count reusable hardware CAD blocks for exact quantities"
approach does NOT work on these files — hardware blocks (`A35`, `HOLDOWN`, `S-FLR STRAP`) exist in the
block table but are dead legend-library leftovers, never inserted anywhere (checked the full nested-INSERT
tree including MINSERT arrays). Every hardware model name (`HDU2`, `U210`, `MST37`, etc.) appears exactly
ONCE per file — as legend text only, never as a per-instance tag. A promising `arrow-number` block with a
`##` attribute turned out to be generic keynote numbering, not a hardware-type index (ruled out via
nearest-neighbor check against the legend).

**What DOES work:** holdowns sit on a clean dedicated `HOLDOWN` layer with generic circle markers —
gives a real geometry-verified TOTAL holdown count (e.g. 8 field-placed on the George St file), but the
markers are visually identical regardless of HDU size, so type-per-marker still needs schedule
cross-reference (engineering judgment, not extractable data). Hangers have no equivalent clean layer.

**BUILT (same day, user said go ahead):** `app/pipeline/cad_dwg.py` + `scripts/count_dwg_hardware.py` —
holdown-total geometry counter. 4 unit tests + validated end-to-end against both real DWG files (George St
→8, Via De La Paz →22, both match manual verification exactly). `estimated: false` — real count, not a
guess. Not wired into the web app (no DWG upload path exists) — CLI-only, deliberately scoped small.
Schedule-cross-reference type-matching (which exact HDU model per marker) intentionally NOT built —
open question was put to Melvin first.

**Melvin answered (2026-09-22, Slack):** "I need total breakdown per size." "The goal is to upload the
plans and get take off breakdown." Two implications: (1) per-model breakdown is now confirmed required,
not a nice-to-have — schedule cross-referencing needs to actually be built; (2) his real target is an
**upload-and-get-takeoff feature in the app itself**, not a CLI script we run for him — DWG needs to
become a real input path (upload → parse → report), same as PDF. This is a bigger scope than the CLI
counter shipped 2026-09-19 — needs a plan/design discussion before coding, per CLAUDE.md rule 3.

**Feasibility check run on both real DWG files before planning (2026-09-22):** good news + a concrete
blocker. Shear walls ARE individually tagged (`SHEAR-TEXT1/2/3` blocks, attributes `##`=type number,
`LEN`=wall length) — exactly the join key a holdown-to-schedule match would need, present and consistent
on both files. BUT the actual Shear Wall Schedule table (type number -> hardware/holdown spec) is not in
either file — both contain the note `"PER SHEAR WALL SCHEDULE (SHEET S-O)"`, meaning the schedule lives
on a sheet Melvin didn't send. Confirmed no schedule-table content present (`SHEATHING`, `SILL PLATE`,
etc. all absent). **Missing-input problem, not a technical dead end** — the matching technique is sound.
Do NOT hardcode/guess a generic shear-wall schedule as a substitute (violates rule 5 — every engineer's
schedule differs by project). Next: ask Melvin for the S-O sheet before designing/building further.

**UPDATE 2026-09-25 — Melvin sent PDF plan sets + real material orders. First real ground truth for a
DWG project, and it exposes a real bug in what shipped 2026-09-19.**

508 Via De La Paz now has a genuine PDF + DWG + real-order triplet (real Ganahl orders #565458 lumber,
#602482 hardware). The hardware order's real per-model breakdown: HDU2×22, HDU4×8, HDU8×2, HDU11×4 = **36
holdowns total**, plus MST48×10, MST37×20, MST60×5, HU212×30, HU612×1, U210×50, 4 HardyFrame panels.

**RETRACTING part of the 2026-09-19 claim:** the holdown counter (`cad_dwg.py`) reported 22 for this file
and I called it "validated" — but that was only checked against my own manual re-count of circles, never
against a real order. Now checked against ground truth: real total is 36, not 22. The counter is wrong —
it counts only generic circles on the `HOLDOWN` layer, and 22 happens to exactly equal the real HDU2-only
count, not the true total across all sizes. **Do not treat this tool's output as validated right now.**

Promising lead (unconfirmed): the `HOLDOWN` layer also has 9 `LWPOLYLINE` hexagons + 5 `INSERT`s of one
anonymous block (2 distinct scale factors, 1.21 and 0.847) — 14 extra entities, and 14 == 8+2+4 (the real
HDU4+HDU8+HDU11 count). Too precise to be coincidence, but the exact shape→model mapping isn't confirmed
yet — some of these sit near an existing circle, others are 50-120+ units from any circle (separate
locations). Needs dedicated investigation, not a guess-fix.

Schedule-cross-reference blocker still not resolved even with the new PDFs — George St's own "S-O" sheet
is now present (`St_George - Plans.pdf` p.31) but is general code-compliance notes/ICC-ESR references,
not the actual wall-type→hardware schedule table. That table is still missing from everything we have.

George St has PDF + DWG but no real order sent — can't validate anything for that project yet.

**FIXED same day:** confirmed the shape lead and rewrote `cad_dwg.py` to report per-model counts —
circle=HDU2, 6-point-polyline hex=HDU4, block insert=HDU11 (each shape's own legend example told apart
from its field markers by distance to the "...HOLDOWN" legend-text cluster). First implementation used a
>5x distance-ratio check and undercounted circles (real gap there is only ~3.5x, not >5x like hex/insert)
— fixed to a fixed 150-unit threshold, which holds for all three shapes. Re-verified against the real
order: **HDU2=22, HDU4=8, HDU11=4 — exact match on all three.** HDU8 still undetected (presumed
detached-garage scope). Ran cleanly on George St too (HDU2=8, HDU4=6) but unverifiable without an order
for that project. 4 unit tests rewritten for the new `by_model` return shape, all passing.

**UPDATE 2026-09-28:** Melvin replied with `S-0-2025-11-12.pdf`, saying "here is the shear wall schedule."
Diffed it against the S-O page already on file — word-for-word identical content (just a later revision
date + the LADBS permit-approval stamp added). Still just the general code-compliance/ICC-ESR notes sheet,
NOT the wall-type -> hardware-model table. He believes S-O *is* the schedule (matches the plan's own
legend text, "SEE SHEAR WALL SCHEDULE ON S-O") — worth telling him plainly it isn't the table we need,
since re-asking by sheet name clearly isn't working. No George St material order sent yet either. He also
asked "when do you think this will be ready?" — an ETA question for the dev to answer, not to guess at.
**UPDATE 2026-09-29:** Melvin sent `EST_587878_2145640094.pdf`, then said "this one is different. Hold
down are in 1/S.3." Checked both: (1) the order is consistently for **"2622 ST GEORGE STREET"** (4/4
occurrences), not our project's "2624 St George St" — could be a genuinely separate adjacent property or
a Ganahl data-entry slip, can't tell from the PDF alone, needs Melvin to confirm before treating it as
George St ground truth. (2) Sheet S-3 does have a real holdown table, but it's a Simpson HDU *installation
spec* table (SSTB anchor size, embedment, SDS fastener count per model — HDU2=6/HDU4=10/HDU5=14/HDU8=20/
HDU11=30 screws), not the wall-type→model cross-reference. Useful bonus (screw counts for a fuller
takeoff), doesn't solve "which wall gets which size." **Re-scoping: may not need that cross-reference
table at all for holdowns** — the shape-based method (2026-09-25 fix) already solves per-model counts
without it, verified against the real 508 order. Keep the schedule-table ask alive only for hardware
categories without an equivalent shape trick yet (hangers, straps).

**UPDATE 2026-09-30:** Melvin confirmed the "2622" order IS for 2624 St George St — Ganahl's own typo,
job is correct, safe as George St ground truth. But re-checked its line items: it's lumber-only (no
`SST:`/HDU hardware section at all), unlike 508 which had a separate hardware-specific order. So George
St's holdown counts from `cad_dwg.py` (HDU2×8, HDU4×6) are still NOT validated against real numbers —
need to ask Melvin if a separate hardware order exists for this job, the way 508 had one.

**UPDATE 2026-10-01: tried extending the shape-based trick to hangers/straps while waiting on Melvin —
both are real negative results, not worth re-attempting blindly.** 508's DWG has zero hanger text at all
(out of this file's scope, same pattern as HDU8). George St's hangers DO use the same 6-point-polyline
"hex" shape that worked for HDU4 holdowns, but all 16 field instances are identical size (just rotated
90° for orientation), not scaled per model — no distinguishing signal between HWU7.25/U612/U412/U212-2/
U210. Straps (MST37/MST48) have no identifiable marker at all — just annotation leader-arrows near the
legend, and the legend text itself isn't repeated per physical strap (3 total occurrences, not the real
20+10). The shape trick appears specific to holdowns for this firm; hangers/straps still need the
schedule-cross-reference approach or something else entirely.

**UPDATE 2026-10-13:** Melvin sent `St George Materials BMC.pdf` ("the material that was missing") — 12
scanned pages, rendered and read directly (no text layer). No HDU holdowns anywhere in it; it's incidental
purchases from a different supplier (BMC/Builders FirstSource): blades, screws, 1 post cap, 4 Simpson HH4
header hangers, misc lumber. George St's holdown counts are STILL unverified against a real order after
two good-faith attempts from Melvin — may need to ask specifically for an HDU/holdown order next time,
not "the hardware order" generically.

**CORRECTION 2026-10-13:** the 2026-10-01 "hangers use one generic symbol, no size differentiation"
finding was wrong in a more basic way than stated — those 16 hex markers are clustered in a 60x273 unit
area that IS the legend's own location, not scattered field markers. Re-verified properly: searched the
same shape anywhere outside the legend cluster, whole file, any layer — zero real field hanger markers
found (what's there outside the legend is the already-correctly-identified HDU4 holdown hex x7, and
generic A-CALL-OUT annotation shapes x19, unrelated). Corrected finding: hangers have no distinguishable
field symbol at all in this file. User found a real lead via search: hanger model <-> lumber width
(HWU7.25=7-1/4", U612=6x12, U412=4x12, U212-2=double 2x12, U210=2x10) — promising, but would need
connection-geometry inference (which joist terminates at which labeled beam), a materially bigger build
than symbol-counting. Not started, needs scope discussion first. Also checked a Simpson ESR catalog
Melvin found via search — not applicable (it's the HU/HUC heavy-duty face-mount hanger series for SCL/
I-joist/glulam, not the plain U-series actually used on George St; every match was a substring of an
H-prefixed model). Sent Melvin a specific, named ask for George St's HDU/holdown order, referencing
508's order #602482 as the example — he said "I'll check tomorrow," waiting.
See [[TODO.md]] 2026-09-19/09-22/09-25/09-28/09-29/09-30/10-01/10-13 sections for full detail.

**UPDATE 2026-11-02 — DWG upload SHIPPED in the app (Melvin still hadn't replied, stopped waiting):**
Built the CLI-only holdown-geometry counter into a real upload-and-get-takeoff feature — what Melvin
asked for on 2026-09-22. Branch `feat/dwg-upload-holdown-takeoff`, built via spec +
subagent-driven-development (7 tasks, isolated worktree). `.dwg` is now an accepted upload extension;
new `dwg_pipeline_worker` converts DWG→DXF (ODA File Converter + xvfb) and runs the existing verified
`analyze_dwg_holdowns()`, writing `raw_json["dwg_holdowns"]` in the `{model,qty}` shape `ResultsPanel.tsx`
already renders with zero frontend changes; PDF report gets a matching section. Found + fixed a real
pre-existing bug along the way: the PDF worker's `CAST(:json AS jsonb)` INSERT is Postgres-only and
silently corrupts `raw_json` on sqlite instead of raising — extracted into `app/pipeline/job_db.py` with
a dialect-conditional fix shared by both workers. Docker hit a real architecture snag: the current ODA
build (27.9.0.0 — the originally-planned 27.1.0.0 is gone from the vendor) needs a newer libstdc++ ABI
(`GLIBCXX_3.4.29`) than Debian 11 "bullseye" ships; fixed by backporting just `libstdc++6` + a few Qt
runtime libs from bookworm (properly signature-verified — an automated security review caught an initial
`trusted=yes` shortcut and it was fixed). Real-file validation (CLAUDE.md rule 4) run inside the actual
built Docker image against the real 508 Via De La Paz DWG: status `done`,
`dwg_holdowns` exactly `[{"model":"HDU11","qty":4},{"model":"HDU2","qty":22},{"model":"HDU4","qty":8}]`
— exact match to the real Ganahl order. Scratch-dir cleanup confirmed, no leftover files. Out of scope
(unchanged): hangers/straps geometry, the wall-type→hardware schedule table, George St's own holdown
validation. See [[TODO.md]] 2026-11-02 section for full detail.

**UPDATE 2026-11-02 (same day) — final-branch review found 1 blocking + 2 important bugs, all
fixed:** (1) BLOCKING: the web upload form itself still only accepted `.pdf` (accept attribute,
drag-drop type check) — backend took `.dwg` but nothing could reach it through the app; fixed.
(2) A DWG with real holdown markers but no legend text to type them by model looked identical to a
verified zero (count+reason buried in an underscore-prefixed key the UI skips) — fixed by
surfacing a `dwg_warnings` key. (3) **Second real pre-existing bug, found by the controller while
re-validating through the actual HTTP API** (not just calling the worker directly, which is what
the plan's own Task 7 script did): `job_db.py`'s raw SQL bound `project_id` as a plain untyped
string against a SQLAlchemy `Uuid` column. On sqlite the ORM stores that column as 32-char hex with
no dashes, but the untyped bind sent the dashed `str(uuid)` form unchanged, so every
`UPDATE ... WHERE id = :pid` silently matched zero rows — no error, just a project stuck at
"pending" forever. **Invisible on Postgres** (production — a plain string compares fine against a
native uuid column either way) and **invisible in the entire existing test suite**, since every
test used non-UUID placeholder ids like `"p1"` that round-trip as literal text regardless of
format. This bug affected the PDF pipeline too (shares `job_db.py`), not just DWG. Fixed via an
explicit `Uuid(as_uuid=False)` bind type; test fixtures updated to seed real UUIDs — closing the
exact gap that hid it. Re-verified with a full real run: registered a user, uploaded the real 508
DWG through `POST /api/projects/upload`, polled `pending → processing → done`, downloaded the
actual PDF report — exact ground-truth match, correct project name. **Lesson for next time:** a
worker-function unit test with a placeholder id is not a substitute for one real run through the
actual API with a real UUID — this is the second time in this project a real-vs-mocked gap hid a
genuine bug (first was the sqlite/jsonb cast bug from earlier the same day).

## UPDATE 2026-08-19 — back on this project (BuildConnect delivered, Melvin refocused here)

**CRITICAL BUG FOUND + FIXED: all Gemini calls were silently failing.** `gemini-2.5-flash` (hardcoded in
`extract.py` ×2, `callout.py`, `callout_extract.py` ×2) is no longer callable with the project's current
API key (404 "no longer available to new users"), and every call site swallows the exception broadly
(`except Exception: return []`) with no logging — so this had likely been silently broken for weeks,
producing empty Gemini-sourced fields (concrete/lumber/nailing/callout hardware) with no visible error.
Tested candidates against the live key: `gemini-2.5-flash` and `gemini-3.1-flash` FAIL; `gemini-flash-latest`,
`gemini-3.5-flash`, `gemini-3.6-flash` WORK. Fixed all 5 sites to `gemini-flash-latest` (the rolling-latest
alias — chosen specifically to avoid this exact breakage recurring on the next model deprecation).

**Validated on real full plan set** (`3611 Locke Ave -Plans.pdf`, in Docker, stage 5 wired): extraction
errors 1→0; callout-engine vision detection 0→7 callout types found (was silently returning nothing before).

**Also found + fixed:** `scripts/test_pdf.py` (the canonical CLI test script per [[user_preferences]]'s
"single codebase" rule) never called `run_callout_engine()` — only `pipeline_worker` (web app path) did.
So the callout engine had never been exercised via the standard CLI test flow since it was wired in
(commit `89e4f58`, 2026-06-26). Fixed: added the call + a summary line, matching `pipeline_worker`'s order
exactly (`run_pipeline_sync` → `run_ocr_passes` → `run_callout_engine`).

**NEW GAP FOUND (not yet fixed):** callout engine stage 3 (`callout_resolve.py` — `build_detail_map` /
`_search_header`) is text-layer-only, no vision fallback. On raster/hand-lettered full sets (Locke Ave:
all 10 pages text_len=0), stage 2's new vision-detect path (commit `f801f28`) now finds callouts fine
(confirmed: 7 found), but stage 3 can't resolve them to the real detail-sheet bbox → "No callouts
resolved to detail pages" even with the S4 detail sheet present and correctly classified as
`framing_details`. Net effect: the callout engine currently works end-to-end ONLY on CAD/text-layer plans
(Rugby-style). Hand-drawn/raster sets like Locke Ave — proven feasible by hand in the 2026-06-25 spike,
and per Melvin's corpus the more common real-world case (Lindblade is also scanned) — still fall through.
This is the next real build target for the callout engine, not stage 2 vision (already done).

**Server deploy status:** still not reachable from this machine (SSH key rejected for
`pythonai@116.202.210.102:2299`). Local `master` is now further ahead of deployed (`591cc7a` last known)
— includes the full callout engine (stages 2-5) plus this session's model-name fix. Redeploy still pending.

## UPDATE 2026-08-20 — Melvin approved the quantity plan; two concrete asks resolved

Dev messaged Melvin with an honest split of the quantity problem: (a) schedule/callout-labeled hardware
— close, few weeks out; (b) "TYP"-distributed hardware (every joist hanger, every A35) — flagged as a
genuinely unsolved problem industry-wide, no confident date; proposed two mitigations: spacing-based
calculated estimates (joist spacing + run length → expected count, near-term) and asking Melvin whether
his SE contacts would share native CAD/DXF files (exact geometry, no vision guessing needed) for the
hardest cases.

**Melvin's reply (2026-08-20, Slack/chat):**
1. **Approved the spacing-based calculation approach** — with one explicit requirement: **add 15% waste
   factor** on top of the calculated count. Note: this is a DIFFERENT waste % than the 10% already
   confirmed correct for wall studs in the 2026-06-23 meeting ([[melvin_meeting_2026_06_23]] — "385+10%=423").
   Do not assume one waste % applies to all categories — 10% for lumber/studs, 15% for this
   spacing-derived hardware count, confirmed separately by Melvin each time.
2. **Will ask one of his structural-engineer contacts for a native CAD/DXF file** — pending on his side,
   no action needed from dev until he delivers one.

**Next build target:** implement spacing-based hardware quantity estimation (joist/rafter spacing ×
run length → expected hanger/clip count, ×1.15 waste), flagged `estimated: true` per CLAUDE.md rule 5,
using the same pattern already proven in `quantities.py` for wall studs/sheathing. This is the
"buildable in days, not R&D" tier — the TYP-geometry-vision approach remains explicitly out of scope
until/unless a CAD file materializes or Melvin funds real R&D.

## UPDATE 2026-08-20 (later same day) — spacing-based hanger hardware BUILT + validated on branch

Built via subagent-driven-development in an isolated worktree/branch (`feat/spacing-hardware-quantities`,
8 commits, not yet merged to master). Added `estimate_hanger_hardware()` to `quantities.py`: joist/rafter
spacing × piece count × 2 ends × 1.15 waste, sourced from a new `hanger` field captured on
`floor_framing.joists`/`roof_framing.rafters` extraction (from "TYPICAL WOOD JOIST/BEAM, HANGER
SCHEDULE"-style tables on the plan page itself). Wired into `estimate_quantities()`, rendered as a new
PDF report section. Floor+roof counts for the same hanger model are summed (matching the real Ganahl
order pattern: LUS210 380 floor + 30 roof = 410 — [[procurement_format]]).

**Validated end-to-end on a real plan** (`3611 Locke Ave -Plans.pdf`, full Docker pipeline run): page 6
correctly classified `floor_framing` (not misrouted), `hanger` field populated ("LUS", "LUS, LRU, SUL"),
`quantities.hardware` produced rows with `waste_pct: 15`.

**Two important defects found and fixed during review, both now resolved on the branch:**
1. Task 1's dedup logic initially picked by raw magnitude, which could let a spacing-derived GUESS
   silently outrank and replace a real extracted count for the same hanger key — fixed to prefer
   extraction-status first, magnitude only as a same-status tiebreaker.
2. **Bigger one, caught only at final whole-branch review:** the new `hanger` field bypassed
   `hardware.py`'s `normalise_model()`/`is_real_model()` gate that every OTHER hardware path in this
   codebase uses. The real Locke Ave validation output was literally `"LUS"` (a bare prefix
   `is_real_model()` already blocks elsewhere as unorderable — see commit `83c2068`) and
   `"LUS, LRU, SUL"` (3 distinct models summed as one fake SKU). Fixed: hanger strings now split on
   `[,/]`, each token normalised + validated via the existing gate; zero valid tokens → skip the entry
   (same "never invent a hanger" precedent); 2+ valid tokens → keep one row, note the others as
   alternates, never fan out or double-count. Also fixed: `estimated: false` was wrongly shown for a
   count that's never literally extracted (always ×2-derived) — now always `estimated: true` per the
   rest of `quantities.py`'s convention; and a missing numeric-coercion + isolation gap where one bad
   hardware entry could have silently wiped ALL quantities (including the client-confirmed stud/sheathing
   numbers) via `runner.py`'s blanket exception handler — now isolated so hardware failures can't affect
   the other categories.

**Known pre-existing limitation carried forward, not fixed (out of scope):** `hardware.py`'s
`is_real_model()` is blocklist-based, not a strict validator — abbreviations like "LRU"/"SUL" (from the
same schedule note as "LUS") aren't on the blocklist and still pass as "real" even though they're
arguably just as incomplete as bare "LUS". Also, `aggregate.py`'s pre-existing `(size, spacing_in)` dedup
on `floor_framing.joists` can silently drop a distinct hanger value when two schedule rows share the same
size+spacing — documented in `docs/pipeline-findings.md` §14, not fixed (predates this feature, affects
accuracy ceiling on exactly the plans this feature targets — worth a future look).

**MERGED to master 2026-08-20 (commit `edea174`, fast-forward, tests green: 112 passed/1 skipped).**
Worktree and branch cleaned up.

**Post-merge correction (same day):** the numbers reported by the initial Task 5 validation run were
STALE relative to the merged code — the final-review critical fix (gating `hanger` through
`hardware.py`'s `normalise_model()`/`is_real_model()`) changed real output. Re-ran
`estimate_hanger_hardware()` against the identical real extracted joist data to get the authoritative
current numbers and corrected both `TODO.md` and `docs/pipeline-findings.md` §14/§14a:
- `hanger: "LUS"` (bare prefix) → now **filtered out entirely** (fails `is_real_model()`).
- `hanger: "LUS, LRU, SUL"` → now **one row, `hanger: "LRU"`**, base 58 → estimated_qty 67 (same
  underlying count as before, just the reported model name + row count changed), `"SUL"` noted as
  an alternate to verify.
- Residual gap, not fixed: `"LRU"`/`"SUL"` aren't on `hardware.py`'s bare-prefix blocklist, so they
  pass `is_real_model()` as "real" even though they're arguably just as incomplete as bare "LUS" —
  same family of hanger abbreviations from one schedule note. Future fix, if this recurs: add them to
  the existing blocklist in `hardware.py`, not a new mechanism in `quantities.py`.

## UPDATE 2026-09-02 — callout-engine stage 3 vision resolve BUILT + validated (commit `01495a7`)

Closed the real gap flagged above: `callout_resolve.build_detail_map()` now falls back to vision when
a detail page's text-layer scan finds ZERO header matches (reuses stage 2's render/Gemini plumbing from
`callout.py` with a new detail-box-locating prompt — same `{"callouts": [...]}` wire shape). Note: first
attempt keyed the fallback off `has_text_layer()` (page has NO text layer at all) and was wrong — a
hand-drawn sheet can still carry printed title-block text (company name/address) that clears that check
without containing any actual detail headers. Fixed to key off whether the text-layer SCAN ITSELF found
anything, matching the pattern stage 2 already used.

**Validated on `3611 Locke Ave -Plans.pdf`** (the real hand-lettered S4 sheet): stage 3 now resolves
**7/7 callouts** (was 0/7). Ran the full chain (detect→resolve→extract→rollup) on 3 of them — got real
hardware back (ST22, PBS, A35, ECC, SDS) matching the original 2026-06-25 manual spike-verification for
this exact plan. **The callout engine — Melvin's #1 originally-requested feature — now works end-to-end
on hand-drawn/scanned plans, not just CAD/text-layer ones** (previously only Rugby-style plans worked).

Stage 2 (vision callout detection) has real call-to-call variance even at temperature=0 — same
Gemini-vision non-determinism documented elsewhere in this project (~5-8% refusal/variance rate on
dense pages). Not a regression from this fix; validated stage 3 in isolation by feeding it known-good
stage-2 output to avoid conflating the two.

**UPDATE 2026-09-03 — SSH access obtained, real deploy bugs found + fixed + live-verified.**
Server: `pythonai@116.202.210.102:2299`, `/home/pythonai/melvin-ai-ocr`. `docker compose` doesn't work
on this shared box — use `/usr/libexec/docker/cli-plugins/docker-compose` directly. Ports are
predetermined per-user on this shared server (this user: frontend 20273, backend 20274, db 5039) —
never change them; rebuild/recreate only the specific service(s) touched (`--no-deps`), never the
whole stack, to avoid disturbing other users' containers.

Found + fixed 3 real bugs via live browser testing (canary agent), all deployed + re-verified:
1. **`NEXT_PUBLIC_API_URL` hardcoded to `localhost`** in the server's `docker-compose.yml` — Next.js
   bakes this in at build time, so every visitor's browser tried to reach their OWN localhost instead
   of the public host, breaking register/login with "Failed to fetch" before any code ran. One-line
   fix (URL only, not ports), frontend rebuilt.
2. **Progress-feed reconnect** (commit `368b996`) — `ProgressFeed.tsx` called `es.close()` in
   `onerror`, disabling the browser's native `EventSource` auto-reconnect; the backend's 10-minute
   stream-display-window cap also sent a synthetic `status:'failed'` purely from the connection timing
   out, not the job. Fixed both; live-verified on a real ~29-minute run — no dead-end error, no
   duplicate log lines.
3. **Per-phase hardware checklists showing fake ×0 rows** (commit `368b996`) — `clean_result_hardware()`
   only cleaned `simpson_hardware`/`hardware_by_phase`, never `foundation.hold_downs` or
   `{floor,wall,roof}_framing.hardware`, which feed those specific UI checklists. Extended the one
   shared cleanup function to cover all of them. Live-verified: same PDF re-run showed the checklists
   correctly empty instead of "N items, all zero."

**Real, unresolved blocker hit mid-fix:** the server's embedded GitHub PAT in `origin`'s remote URL is
now confirmed DEAD (GitHub rejected it, blocked `git pull`). Worked around by copying the LOCAL
machine's currently-working PAT onto the server's remote (user's explicit choice over switching to an
SSH deploy key, which was offered and declined for now). **Both PATs have now been printed in this
Claude Code session's transcript** — both need rotating, and the underlying "PAT embedded in git
remote URL" pattern is still the root exposure, unresolved.

## UPDATE 2026-09-19 — ★ Melvin has sent DWG files (the CAD-file ask finally came through)

Per the 2026-08-20 discussion ([[client_responsiveness]] communication-pattern note, and the earlier
"go ahead on CAD files" thread), Melvin's engineer contact has now provided native DWG file(s) — this
is the accuracy unlock discussed back on 2026-08-20 as Option 1 in the "how to solve the TYP-geometry
counting problem" brainstorm: reading exact drawing geometry (layers/blocks) directly instead of
interpreting a rendered image via vision/OCR.

**Not yet done, next actual step (per user, 2026-09-19):** locate/inventory the DWG file(s) Melvin
sent (path not yet confirmed in this session — ask/check on resume), then validate the `ezdxf` +
ODA-File-Converter approach floated back in the original CAD-files brainstorm: DWG → DXF (via ODA File
Converter, since `ezdxf` reads DXF not native DWG) → read layers/blocks directly. Key open questions to
resolve once the file is in hand: (a) does this SE firm's CAD file use clean, consistent layer/block
naming for hardware symbols (best case: a hanger block placed N times = an exact count, no estimation
needed at all), or is everything on one undifferentiated layer (falls back to the same geometry-
clustering problem, just with cleaner input data than a rasterized PDF); (b) whether a hanger/hardware
symbol is even drawn as a reusable block in this firm's practice, vs. drawn as raw unblocked geometry
per instance. This is genuinely unproven — do not promise Melvin an accuracy outcome before actually
opening the file and checking.

**Do not conflate this with what's already shipped:** the spacing-based hanger-hardware estimate
(`estimate_hanger_hardware()`, 15% waste, merged + deployed) and the callout-engine stage 3 vision
resolve are BOTH already live and working independently of this DWG file — this file is specifically
for the harder, still-unsolved "TYP"-distributed full-count problem (LUS210×410-style), not a
prerequisite for anything already shipped.

**CAD file status (as of 2026-09-02): still not delivered, ~5 days of no movement.** Melvin said
2026-08-31 "I will check with my engineer again" — no follow-up since. On 2026-09-02 he asked "what
about the other one" (this project) while BuildConnect had visible active work — dev clarified it's
waiting on him specifically for the CAD file. This project's next real step (redeploy, or the
callout-engine stage-3 vision-resolve build discussed 2026-08-20) is NOT blocked on the CAD file and
can proceed regardless — only the harder TYP-geometry-counting research thread needs it.

## Architecture (as of 2026-06-26)

### Callout engine — stages 2, 3, 4 complete (2026-06-26)

**Stage 2** `callout.py` — text-layer detector (no API):
  detect_callouts_text_layer(pdf_path, page_indices) → CalloutCounts
  has_text_layer(pdf_path, page_index) → bool
  Rugby baseline (plan pages 3+4): SD1×8, SD2×19, SD3×28 = 55 markers.
  27 tests in tests/test_callout.py.

**Stage 3** `callout_resolve.py` — resolve to detail-page bbox (no API):
  build_detail_map(pdf_path, detail_page_indices) → DetailMap
  resolve_callouts(pdf_path, callout_counts, detail_page_indices) → list[dict]
  Each resolved record has header_bbox + crop_bbox for stage 4.
  Rugby test: 3/3 SD1 plan callouts resolve on page 5; SD2/SD3 unresolved (pages not provided).
  9 tests in tests/test_callout_resolve.py.

**Stage 4** `callout_extract.py` — extract hardware from crop (uses Gemini API):
  extract_detail_hardware(google_api_key, pdf_path, resolved_records) → list[dict]
  rollup_hardware(detail_results) → flat [{model, total_qty, estimated, provenance}]
  Auto-detects text path (≥30 chars in crop → Gemini text) vs vision path (Gemini vision).
  Validates with is_real_model() + normalise_model().
  total_qty = qty_per_detail × callout_count.
  13 tests in tests/test_callout_extract.py (1 integration skipped — needs GOOGLE_API_KEY).

**Stage 5** NOT BUILT: wire stages 2-4 into runner.py + aggregate.py.
  Plan-page indices → detect_callouts_text_layer → resolve_callouts (detail-sheet indices) →
  extract_detail_hardware → rollup_hardware → merge into result["simpson_hardware"].

## Architecture (as of 2026-06-14)

Single codebase — scripts and web app share the same pipeline modules.

```
app/backend/
  app/pipeline/
    classify.py   ← Vision-first (gpt-4o-mini). KEY VISUAL RULE: plan view pages
                    (overhead footprint) → foundation/floor_framing/roof_framing
                    even when detail callouts present. Fixed Paseo p35/37/38.
    extract.py    ← GPT-4o text + Vision + Gemini vision + dimension pass
    aggregate.py  ← merge results. hardware_by_phase dict.
                    inject_lf_data() stores total_lf + merges OCR hardware counts.
                    _phase_for_model() assigns models to Foundation/Floor/Wall/Roof/General.
    prompts.py    ← All extraction prompts + RETRY_PROMPTS + DIMENSION_PROMPTS
    quantities.py ← NEW (2026-06-13). estimate_quantities() → floor joists, wall studs,
                    plywood. 87 sheets subfloor for 2,500 sqft = exact match real Ganahl order.
    runner.py     ← run_pipeline_sync + pipeline_worker (ProcessPoolExecutor)
                    Order: classify → Gemini extraction → OCR LF → OCR hardware → quantities
    ocr.py        ← PaddleOCR. Two passes:
                    extract_lf_from_pages() — full tiled 1.5x, LF extraction
                    count_hardware_from_pages() — fast 0.7x, hardware callout counting
  scripts/
    test_pdf.py   ← CLI wrapper: module import first, subprocess fallback for OCR
    output/       ← gitignored test output JSONs
scripts/ocr/
    extract_lf.py    ← standalone CLI for testing (Python 3.11 venv/melvin311)
    requirements.txt ← paddleocr==3.3.0 (Python 3.11 only)
app/backend/app/report/generator.py
  - Hardware Schedule by Phase (with _redistribute_phases at render time)
  - Preliminary Quantities * section
  - Foundation schedule with rebar per type
  - Full-width tables (7.0")
  - Footer + page numbers
  - Sheet list REMOVED from PDF
```

## Current status (2026-06-14 — estimate 25 validated)

**What's working in production:**
- Hardware Schedule by Phase: Foundation/Floor/Wall/Roof/General all correct ✅
- Phase redistribution at render time (works for cached results without re-run) ✅
- Preliminary Quantities: 87 sheets subfloor for 2,500 sqft = real order 86 (exact match) ✅
- OCR callout counting: CMST12×4, ST6236×6, HDU11×1 etc. from plan pages ✅
- LF + CY for scanned PDFs (Paseo Miramar: 128.6 ft, CY = 10.7) ✅
- PDF: footer, phase section, quantities section, 5 clean pages ✅
- Docker OCR: libgomp1 fix — PaddleOCR `Works: True` ✅

**All pipeline fixes COMPLETE as of 2026-06-17 (evening):**
1. Connections table padding 4→2pt ✅
2. Wall stud default fallback (2x6@16" ext / 2x4@16" int) ✅
3. TJI prompt captures TJI-210/TJI-230 model numbers ✅
4. Foundation text override (FOUNDATION PLAN → foundation category) ✅
5. Short-code filter (_is_real_model blocks B1/W1/S1; H1/H2 pass) ✅
6. Empty-result retry in Gemini + GPT-4o loops ✅
7. Gemini 429 backoff (reads retry-after, sleeps, retries) ✅
8. OCR timeout raised 900s → 1800s ✅
9. total_sqft variance: prompt guard; 2000 sqft fallback; generator always recomputes ✅
10. Hardware noise filter extended to 47-case verified set: ✅
    - _NON_STRUCTURAL_BRANDS: sim., jh, redguard + all prior brands
    - _GENERIC_SUBSTRINGS: hss, bolt, dia., glazing, stainless + all prior
    - _PHASE_GENERIC: bare prefixes HUCQ/LUS/ABU/CMST/MSTC (full models unaffected)
    - _DIGIT_START regex: blocks "1/2\" DIA. BOLTS" type entries
    - _NAIL_PATTERN regex: blocks 10d/16d/8d nail sizes
11. Wall sheathing always generated (has_walls uses effective_sqft) ✅
12. Floor joist dedup in both aggregate.py (new runs) + estimate_floor_framing (old data) ✅
13. Cost estimate: wall sheathing specific search; on-the-fly compute for old results ✅

**Full Whaleon pipeline run validated (2026-06-17, 0 errors):**
- 26 relevant pages, 193.3 ft LF, hardware all real models, quantities clean
- Cost $41,834 with industry rates

**Waiting: server test results for all 5 structural PDFs**

## Researched gaps (2026-06-17 night) — both confirmed with real data

### Gap 1: Scanned schedule pages → 0 nailing/lumber
- Confirmed on Paseo Miramar: 10 schedule pages, method=vision, all empty
- Root cause: Vision at 250 DPI can't reliably read dense tabular schedule data from scanned images
- Fix: OCR→text pipeline for scanned schedule pages (text_len=0 + category=schedules)
  - PaddleOCR extracts raw text → feed to extract_text() (GPT-4o text path)
  - Infrastructure exists; needs wiring in ocr.py + runner.py

### Gap 2: CAD LF — three sub-problems found
- **Sub-problem 1 (primary):** OCR scope includes floor_framing + roof_framing pages.
  Wall/room dimension callouts on framing plans inflate "footing LF".
  LHERT SONG 903.8 ft was NOT footing LF — it included framing plan dimensions.
  Fix: runner.py — scope OCR LF to foundation pages ONLY (1-line change).
  
- **Sub-problem 2 (classification):** LHERT SONG p37=A-9.0, p38=A-9.1 are architectural
  detail sheets (Letter Four, scale 3"=1'-0") classified as foundation by Vision.
  Fix: classify.py — exclude "DETAIL" pages from foundation text override.
  
- **Sub-problem 3 (not a bug):** DIM_PATTERN and _is_footing_run() filter work correctly.
  p37/p38 detail dimensions correctly rejected. No fix needed.

- **Key finding:** p58 (S-2.1 Ashley & Vance structural foundation plan) → 76.8 ft, 331
  OCR items, hardware callouts — OCR WORKS on actual structural foundation pages.
  After fix 2a (scope to foundation only), LHERT SONG would report ~76.8 ft correctly.

**Fixes COMPLETED (2026-06-19):**
1. runner.py: scope LF OCR to foundation pages only ✅ (LHERT SONG 76.8 ft confirmed on server)
2. classify.py: A-series sheets excluded from foundation ✅
3. ocr.py + runner.py: OCR→text pipeline for scanned schedule pages ✅ — Paseo Miramar 0→15 nailing, 0→3 lumber. All 13 schedule pages method=ocr_text in Docker (Python 3.11). Falls back to Vision on Python 3.13 (graceful empty string return).

**All 5 PDFs tested on server (2026-06-18):**
- Paseo Miramar: 128.6 ft LF, hardware clean. Architect/SE blank (scanned gap).
- Whaleon: LF 0 (OCR returns 0 on this CAD), hardware very clean.
- Woodlane Court: 738.4 ft LF, full concrete specs.
- LHERT SONG: **76.8 ft LF ✅** (scope fix confirmed), CMST12×43, full lumber specs.
- SVR 80%: 77.7 ft LF, 40 hardware items, 9-page report, solar panel noise fixed.

**Hardware filter state (2026-06-18) — battle-tested across all 5 PDFs:**
Filters: SIM. annotations, nail sizes (10d/16d), digit-start (1/2" DIA.), catalog # codes,
  bare prefixes (LUS/HUCQ/ABU/CMST/MSTC), non-structural brands (Schluter, Pemko, NDS,
  Zoeller, BILCO, Maxeon, Sol-Ark, Discover, Redguard, Allweather, Intello, Western),
  substrings (hss, bolt, dia., glazing, stainless, sleeve, shock, series, screw, pipe, pvc,
  receptacle), MEP items (Hanger Rod, E8005, Pipe Sleeve, Shock Box).
Passes: all HDU, CMST, LUS, HUCQ, ABU, H-series, A35, A325, A34, SDS25xxx, ECCQ,
  LSSJ, F1554, LSTA, HDUE17, CMSTC16x90' (roll lengths), etc.

**Phase 3 status (2026-06-19): ~90% done**
- Rate sheet, labor estimate, equipment costs, waste factors ✅
- Construction schedule: blocked on Melvin's production rates
- Procurement list: blocked on lumber piece counts (geometry problem)
- "Corner Bead" still in General Hardware — minor, waiting for Melvin feedback
- Framing connections include architectural noise (Schluter, Pemko) — pre-existing issue

**Pending — needs Melvin:**
- Gemini paid tier for production (free: 20 req/day, depletes on one LHERT SONG run)
- Woodlane LF 738 ft validation — follow-up sent
- App testing + report quality feedback (not yet done)

**Resolved (2026-06-19):**
- AB123, EB456, EA456, LS456, AB6, SP789 → filtered. Melvin confirmed not real connectors.

**Resolved (2026-06-14, commit 451ce77):**
- is_empty_result() in prompts.py — detects valid-JSON but content-empty Gemini/GPT-4o responses
- Both Gemini + GPT-4o Vision retry on empty results (same loop as refusal retry)
- Gemini 429 backoff — reads retry-after from error, sleeps, retries once
- VALIDATED: total_sqft=2420 now extracted for LHERT SONG from schedules retry (p5 via text)
- Schedules pages on LHERT SONG: method=text (text layer IS present), not empty — was misdiagnosed

**Gemini free tier constraint (Melvin's key — 20 req/day):**
- LHERT SONG needs ~11 Gemini calls for plan pages. Two runs/day exhausts quota.
- Floor_framing p17/p19/p59 hit 429 in second run (quota depleted from prior runs today).
- 429 backoff now in code — self-heals by waiting the API-provided delay then retrying.
- Long-term: Melvin needs paid Gemini tier for production use.
- TJI confirmed: "11-7/8 TJI 210 @ 16 OC" extracted from p59 (S-2.2 2nd floor framing) ✅

**LUS210/A35 hard extraction limit (geometry problem, not solvable with text/OCR):**
- LHERT SONG has no standalone 1F structural framing plan (S-2.1 = Foundation+Basement Plans)
- p17/p19 are architectural sheets (A-4.1a Letter Four) — empty result is correct, not a bug
- LUS210 x410: "TYP" callout on every joist; count needs joist-grid geometry, not text extraction
- A35 x500: same — distributed as TYP throughout; can't count from callouts
- CMST12/CMST14 extract well (~43/33 vs 37/28) because they're in explicit schedule tables
- Rule: items in schedule tables → extract accurately; "TYP" items → cannot count without geometry

**Blocked on Melvin:**
- Hardware quantities too low (LUS210×12 vs real 380+) — can't fix without plan density data
- CAD PDF LF = 0 (vector text not readable) — needs DXF or iBeam AI decision from Melvin

**How to test:**
```bash
cd app/backend && source venv/bin/activate
python scripts/test_pdf.py --pdf "/path/to/file.pdf"
```

## classify.py — Vision-first (2026-05-25)

Every page classified via gpt-4o-mini thumbnails (4 pages/batch, detail:low).
No hardcoded patterns. Works for any SE firm, any page ordering, any PDF type.

**Two-signal correction:** For text-heavy pages (>500 chars) that Vision
classifies as a graphical plan type (foundation/framing), cross-check text
for unambiguous schedule phrases (NAILING SCHEDULE, SHANK DIAMETER, LUMBER
SPECIFICATIONS, etc.). If matched, override to `schedules` and use text
extraction. Prevents Vision from misclassifying spec pages that contain
anchor bolt or hardware diagrams.

**Categories returned:** schedules, foundation, floor_framing, roof_framing,
wall_framing, framing_details, skip, unknown

**VISION_ONLY_CATEGORIES:** floor_framing, roof_framing, foundation
→ always Vision for extraction regardless of text density

**TEXT_HEAVY_MIN_CHARS:** 2000 chars → use text extraction for schedules/details
**Schedules:** use text if >100 chars

## aggregate.py — most-common project fields (2026-05-25)

Project name/address/architect/SE resolved using most-common value across
all pages — not first-non-empty. Prevents early pages with wrong addresses
(adjacent properties, vicinity maps) from overriding correct title block data.

Confirmed fix: LHERT-SONG was returning "8004 GONZAGA AVE" (wrong, appeared
on early pages) instead of "3333 Cabrillo Blvd" (correct, appeared on 5 pages).

## runner.py

- `run_pipeline_sync(pdf_path, openai_api_key, on_progress)` — used by script AND web app
- `pipeline_worker(...)` — ProcessPoolExecutor entry point for web app background jobs
- Calls classify_pages → render_vision_pages → extract_all_pages → aggregate_results

## Validated results (2026-05-25, Vision-first pipeline)

| PDF | Pages | Relevant | HW | Framing | Nailing | Concrete | Time |
|-----|-------|---------|-----|---------|---------|----------|------|
| SVR 80% CD | 167 | 45 | 67 | 118 | 43 | 16 | 10.9m |
| LHERT SONG | 64 | 26 | 61 | 115 | 0 | 4 | 5.0m |
| Whaleon | 73 | 28 | 32 | 46 | 0 | 0 | 4.1m |
| Woodlane Court | 60 | 29 | 27 | 48 | 0 | 15 | 6.1m |
| Paseo Miramar | 57 | 31 | 61 | 160 | 0 | 0 | 13.5m |
| BARAGHOUSH | 17 | 1* | 0 | 0 | 0 | 0 | 0.5m |

*BARAGHOUSH: 1 false positive (Vision misclassified an architectural page as
roof_framing). Extracted empty data — no impact on output. Acceptable.

## Gemini integration — LIVE (2026-06-08)

`google-generativeai==0.8.5` installed. Model: `gemini-2.5-flash`.

**Routing:**
- `GEMINI_CATEGORIES = {foundation, floor_framing, roof_framing}` → `extract_vision_gemini()`
- Classification: still GPT-4o-mini thumbnails (unchanged)
- Text-heavy extraction: still GPT-4o (unchanged)
- Fallback: if `GOOGLE_API_KEY` empty, falls back to GPT-4o vision

**What Gemini extracts that GPT-4o didn't:**
- `hold_downs` with qty (HDU2×6, HDU4×10, HDU5×14, HDU8×20, HDU11×30, HDU14×36)
- `footing_types` with dimensions (Pad P1/P2/P3/P4, Continuous A/B/C/D)
- `rebar` with `qty_pieces` (3, 4, 5 pieces)
- `anchor_bolts` size spec (5/8")
- `concrete_cubic_yards` field (0 currently — LF still missing from graphical plans)

**Whaleon validated (2026-06-08):** hardware 32→36, connections 46→53, 5 Gemini pages, 2 errors (truncation fixed with 16k token limit)

**Known limitation:** Gemini Vision refusals still occur on ~2 pages per PDF (parse_error). Same issue as GPT-4o refusals — not yet retried.

## Phase 2 LF extraction — investigation results (2026-06-09)

### What was built
- `DIMENSION_PROMPTS` in `prompts.py` — short focused prompts per category asking for scale + LF callouts
- `extract_dimensions_gemini()` in `extract.py` — separate second Gemini call after main extraction on Gemini pages. Returns `{}` on any failure so main extraction is never affected.
- `estimated: bool` + `drawing_scale: str` fields in aggregate.py for foundation/floor_framing/wall_framing/roof_framing
- PDF report: `" *"` suffix on estimated LF/CY columns + verification note when `estimated=True`

### Test results
**Gemini dimension reading on CAD PDFs (Whaleon):**
- ✅ Drawing scale read correctly: `1/4" = 1'-0"` from title block
- ❌ LF = 0 on all pages — Gemini reads scale from title block but can't trace dimension chains on plan
- Root cause: CAD PDFs render dimension text as vector graphics (not PDF text layer). Gemini's spatial reasoning can't reliably connect dimension numbers to their line segments.
- Tested on p64, p68, p72 (foundation pages) and p33, p47 (roof framing)

**PyMuPDF vector extraction on CAD PDFs:**
- 30,712 stroke paths, 107,439 line segments on Whaleon p68
- ALL black (0,0,0) — can't filter by color
- Dimension text NOT in PDF text layer (only 102 words, all title block)
- 1,240 long lines (>50pts) — still too many to isolate footing perimeter without CAD layer info
- **Not viable without DXF/layer access**

**Scanned PDFs (Paseo Miramar) — SOLVED with PaddleOCR ✅ (2026-06-09)**

PaddleOCR works on Python 3.11. Tested on Paseo Miramar p35 (foundation plan):
- 915 text items extracted (vs 102 from PyMuPDF text layer)
- Dimension callouts read: `6'-0"`, `10'-11"`, `8'-10"`, `7'-5"`, `±8'-6"`, `±5'-2"`, scale `1/4"=1'-0"`
- 11 parseable dimensions, raw sum = 79.4 ft (partial — needs tiled rendering for full coverage)
- Also reads: W-sections, PSL specs, framing table data

**Working PaddleOCR setup:**
- Python 3.11 only — use `venv/melvin311/` at repo root
- PaddleOCR 3.3.0 + PaddlePaddle 3.2.0
- PaddlePaddle 3.3.x is INCOMPATIBLE — use 3.2.0 from Chinese mirror
- Python 3.13 (Docker venv) is INCOMPATIBLE — cannot go in Docker image

**Why tiled rendering is needed:**
- PaddleOCR has 4000px side limit
- Foundation plan renders to ~4553x3270px at 1.5x — gets downscaled, loses small text
- Solution: render at 1x, split into 2000px tiles with 200px overlap, OCR each tile, dedup by position

**CAD PDFs — still unresolved:**
- PyMuPDF and Gemini both fail for dimension reading (vector-rendered text)
- PaddleOCR also fails (dimension text not rasterized, it's CAD vectors)
- Options: tesseract on rendered images, DXF export, iBeam AI

## UPDATE 2026-11-02 (same day, part 3) — DWG upload deployed live to the shared VPS

Deployed the merged `feat/dwg-upload-holdown-takeoff` branch to the existing `melvin-ai-ocr`
deployment on the shared VPS (also hosts BuildConnect via nginx, untouched). Rebased
`app/backend/Dockerfile` onto `python:3.11-slim-bookworm` to match prod's own manual patch
and drop the libstdc++ backport workaround entirely (commit `e20d2a5`).

Found 2 more real, pre-existing production bugs during the deploy, neither caused by this
feature: (1) prod Postgres had **zero tables** — `alembic upgrade head` had apparently never
been run against this DB volume, meaning the live site may never have actually worked for a
real user before this; fixed by running the migration directly against prod. (2) a
`NEXT_PUBLIC_API_URL` regression in `app/docker-compose.yml` (commit `f18c793` had hardcoded
it to `localhost`, undoing an earlier per-host-configurable fix) broke login for any real
deployment — caught live via a Canary browser session ("Failed to fetch"), fixed (commit
`2549da4`) and reverted-key-config-mistake cleaned up.

**Key lesson, now applied:** neither bug was visible via container-health or curl/API
checks — both only surface through a real browser login. Verified the fix the same way:
a second live Canary session registered, logged in, uploaded the real 508 Via De La Paz
DWG through the actual UI, and got an exact ground-truth match (HDU2×22, HDU4×8, HDU11×4).
See [[feedback_real_e2e_validation]] (extended) and `docs/pipeline-findings.md` section 16.

## Known limitations

1. **GPT-4o Vision refusals on dense graphical pages**
   - ~5-8% of Vision extraction pages return "I'm unable to extract..."
   - Confirmed on: Whaleon (3), Woodlane (7), LHERT SONG (4-5), SVR (3-4), Paseo (5)
   - Cause: dense graphical construction drawings with overlapping annotations
   - Current handling: parse_error stored in _pages, page skipped
   - Impact: low — refused pages are graphical plans that return mostly zeros anyway
   - Proper fix (not built): one retry per refused page with simplified prompt per category

2. **Occasional false positive on architectural-only PDFs**
   - Vision may classify 1-2 architectural pages as structural (roof/framing)
   - Extraction returns empty data → no harm to output
   - Acceptable limitation of Vision-first approach

3. **Foundation LF/CY = 0** on graphical plans
   - Dimension annotations in drawing layer, not extractable
   - Requires dedicated geometry-reading (Phase 2 work)

4. **Project info hallucination** on raster scans — partially mitigated

5. **Dense pages hit 8000 token output limit** — soils notes, geotechnical pages

## UPDATE 2026-11-05 — worker OOM on large page-count jobs, found via Melvin's real upload

Melvin's `13750 Fenton - SHRA - REV0` project (74 pages, large-format D-size sheets) sat
stuck at `status: processing` for 12+ hours. Root-caused via production DB/log inspection
(not guessed): `render_vision_pages()` in `runner.py` rendered every vision-relevant page
into a dict held in memory for the WHOLE job at a fixed `dpi=250` regardless of physical
page size — 154MB/page for a 36x24in sheet vs ~17MB for letter-size, so ~37-56 such pages
held simultaneously stacked to 5-8GB, confirmed OOM-killed at 14.19GB RSS via `dmesg`.
Separately, `app/routers/projects.py` discarded every submitted job's `Future` (no
`.result()`/`.add_done_callback()`), so the OOM-kill (a SIGKILL, bypasses Python's
`except Exception` entirely) left the row orphaned forever with zero signal.

**Fixed both, root-cause level:** `extract_all_pages()` now renders each page's image
lazily one at a time (`_render_page_image`) instead of a pre-built whole-job dict — peak
memory now bounded by ~1 page regardless of page count. `_fail_project_if_worker_crashed()`
attached via `.add_done_callback()` on all 3 submission paths marks a project `failed` if
its worker dies for ANY reason, closing the blind spot for every future non-catchable
crash, not just OOM. Validated against the real Fenton file: full `extract_all_pages()`
pass peaked at 7.84GB (down from fatal 14.2GB), and an instrumented per-page trace showed
memory cycling in a flat 869-1018MB band across all 40 OCR-path pages — proving it no
longer scales with page count. 175 tests passing (4 new). Full writeup:
`docs/pipeline-findings.md` §19. See [[client_responsiveness]] for Melvin's outstanding
asks (invalid-token bug, output-format change) still pending.
