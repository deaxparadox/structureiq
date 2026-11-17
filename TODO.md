# Project TODO

**Project:** AI Construction Estimator — Mel's Builders Pro Systems  
**Last Updated:** 2026-11-17 (requirement #6 anchor bolt qty fixed, §48; `wall_framing` misclassification override built, §49)

---

## 2026-11-13 (2nd) — Deployed to VPS; found + fixed a Docker pin conflict and a 4th real A35/LTP4 bug (double-sided wall types)

Deployed `research/beam-piece-counting` to the VPS, replacing the previously-live
`feature/ganahl-order-list-report` (confirmed first: every functional commit unique to
that branch already existed on `research/beam-piece-counting` too, cherry-picked
independently — no functional loss from switching).

**Docker build failed on the first attempt** — real conflict, not caught locally:
`requirements.txt`'s `paddlepaddle==3.2.2` pin (§31, `d608be2`) was never validated
against an actual Docker build, and conflicted with `Dockerfile`'s own older, already-
correct `paddlepaddle==3.2.0` pin (official CPU-wheel mirror + constraints file,
`a0c72fb`). Confirmed production was never actually affected by the original 3.3.1
regression (the then-running container already had 3.2.0) — fixed by aligning
`requirements.txt` to `3.2.0` instead of maintaining two pins. Also routed around the
VPS's already-documented dead GitHub deploy key (see below) via `scp` for this one file.

**After deploying, re-ran LHERT SONG and SVR through the live app itself** (real account,
real upload, real pipeline run via the production API) to compare results — not just a
local script. This surfaced a 4th real bug in the A35/LTP4 feature: §35 had assumed
double-sided wall types ("2D"/"4D") were already handled correctly by the type-keyed
lookup, but never verified that against a schedule table lacking a matching suffixed row.
On SVR's real plan, 120.83 LF of "2D"/"4D" segments silently dropped out of the A35 count
(~62 pieces, ~36% undercount) because the schedule only has bare numeric rows. Fixed by
falling back to the base numeric type (stripping a trailing letter suffix) only when no
exact-match row exists. 3 new TDD tests; full backend suite 250 passed/1 skipped. Full
writeup: `docs/pipeline-findings.md` §36.

**Still pending:**
- Redeploy with this fix (not yet rebuilt/restarted on the VPS).
- The VPS's GitHub deploy key is dead (`Permission denied (publickey)` on `git pull`) —
  known/pre-existing, not caused by this session. Worked around via `scp` for single-file
  fixes; a real `git pull`-based deploy will keep failing until it's rotated.
- Return to the original "product conversation" — what's shippable vs. not.
- LUS210 remains a confirmed, harder, unbuilt open gap (§33).
- The 2 pre-existing GPT-4o Vision `parse_error: True` failures on Paseo Miramar pages
  13/15 remain unrelated/uninvestigated.

## 2026-11-13 — A35/LTP4 shear-transfer-clip hardware built, validated against 2 real projects, 3 real bugs fixed

**2nd real project (SVR 80% CD Set) tested per explicit request before committing.** Found a 3rd
real bug: SVR splits the Shearwall Schedule onto its own legend sheet, cross-referenced by detail
callout from the actual type-tagged plan sheets elsewhere — a different, probably more common
convention than LHERT SONG's same-sheet bundling. Fixed by asking for `shearwall_types` on every
plan category (not just `wall_framing`) and adding a cross-sheet schedule fallback for the
single-global-schedule case. Re-validated: 3 different real pages (foundation + floor_framing)
returned real, non-zero, plausible wall LF across the whole 167-page document, and this
firm's "BOTH SIDES" double-sided-wall spacing turned out to be a non-issue (encoded in the type
code itself, e.g. "2" vs "2D" — already handled by the existing type-keyed lookup).

**Also surfaced a real, separate limitation: schedule-table reading is not deterministic.**
The same schedule page read correctly in SVR's 1st run, empty in its 2nd. Types-reading and
schedule-reading have each independently been proven to work on real data, just not reliably in
the same run. The calculation layer's never-fabricate guard means this can't silently produce a
wrong number — it just limits real-world reliability to whatever that run's Vision calls happened
to get right. Documented as a known, accepted limitation (same class of risk the rest of the
Vision-based pipeline already lives with), not something more prompt wording is expected to fix.
Full writeup: `docs/pipeline-findings.md` §35.

### Original build (1st real project, LHERT SONG)

Built the feature §32 (2026-11-12) found a mechanism for: `estimate_shear_transfer_hardware()`
in `quantities.py`, reading a sheet's shear-wall type tags + its own
Shearwall Schedule spacing column, flowing into the existing
`quantities.hardware` list (zero report/frontend template changes needed
— Rule 6 satisfied by reuse). TDD, 32+1 new unit tests.

Real-PDF validation (Rule 4, against LHERT SONG — the document §32 was
spiked against) found 2 real bugs unit tests couldn't catch: (1) the
combined sheet carrying the schedule classified as `floor_framing`, so
the new extraction never ran on it — fixed via `classify.py`'s existing
combined-sheet mechanism, extended for `SHEARWALL SCHEDULE`/`SHEAR WALL
SCHEDULE`; (2) once that was fixed, real data showed 3 different sheets
each reuse type numbers 1-4 for different wall types with different
spacing/hardware — a global type→schedule lookup was silently cross-
contaminating sheets. Fixed by page-scoping the lookup. Final validated
result: 3 correctly-separated hardware entries (A35, LTP4, LTP5), each
sanity-checked as a plausible partial-building fraction of the real
Ganahl order ground truth (A35=500pcs, LTP4=800pcs). Full writeup:
`docs/pipeline-findings.md` §34.

Also fixed a related latent bug while wiring this in: A35/LTP4 had no
phase-prefix mapping at all (fell through to "general" instead of
"wall_framing" if ever extracted via another path) — fixed in
`hardware.py` and `aggregate.py`.

247 backend tests passing (1 pre-existing skip, unrelated).

**Done since:** committed (`0476cfb`) and deployed to the VPS — see the
2026-11-13 (2nd) entry above for the deploy itself and a 4th real bug it
surfaced.

## 2026-11-12 — "Product conversation" detour: paddlepaddle regression fixed; LlamaParse tested as a 4th hypothesis for the counting gaps

During the product-scope conversation about what's genuinely shippable,
tested whether a stronger parse tool (LlamaParse) could close the
remaining quantity/counting gaps. Found a real, unrelated production bug
along the way: `paddlepaddle` floated to a broken 3.3.1 (unpinned
transitive dependency), silently breaking the existing OCR→text-for-
scanned-schedules feature (returns 0 chars or crashes, non-deterministically).
Fixed by pinning `paddlepaddle==3.2.2`; validated with a full real
73.1-min pipeline run against 571 Paseo Miramar (17 nailing entries, 3
lumber specs, `method="ocr_text"` firing on 10 real schedule pages, no
regressions). Full writeup: `docs/pipeline-findings.md` §31.

LlamaParse tested against 3 real documents total (2 here + 1 confirmation
test): real capability (reads scanned pages with zero text layer) but a
real, confirmed-inconsistent risk (clean win on one page, silently
dropped the entire Shear Wall Schedule table with no error signal on
another) — not integrated. `docs/pipeline-findings.md` §31b has the full
3-document result.

**Done since:** `paddlepaddle==3.2.2` pin committed (2026-11-12).

**Still pending:**
- Deploy the paddlepaddle fix (and the 2026-11-13 A35/LTP4 feature above)
  to the live VPS (not yet raised with the user) — same cherry-pick
  pattern as other fixes on this branch.
- Return to the original "product conversation" — what's shippable vs.
  not — once this fix/tooling detour is closed out.
- The 2 pre-existing GPT-4o Vision `parse_error: True` failures on Paseo
  Miramar pages 13/15 are a separate, unrelated issue class — noted, not
  investigated.

## 2026-11-11 — Ganahl order-list report shipped; Melvin's "2% of materials" complaint root-caused and fixed

Resolves the "Open: output format" item below — Melvin's `EST653238.PDF` request is now
built as a second, additive "Download Order List" PDF button alongside the existing
narrative report (zero changes to the existing report/schema/frontend view). Full
design/plan/review trail: `docs/superpowers/specs/2026-11-06-ganahl-order-list-report-design.md`,
`docs/superpowers/plans/2026-11-06-ganahl-order-list-report.md`, `docs/pipeline-findings.md` §20-21.

Deployed, Melvin tried it on a real project (LAWSON RESIDENCE) and reported "this is 2% of
materials I need." Diffed line-by-line against the narrative report for the same project
rather than assuming — found and fixed, each with TDD + real-data validation:
- Round 1 (3 rendering bugs): blank wall-stud descriptions, hardware miscategorized vs. the
  narrative report (phase-redistribution logic now shared between both reports), calculated
  hanger hardware missing its size.
- Round 2 (ran the real pipeline against real PDFs, not just stored data, per explicit
  instruction not to guess): confirmed a real aggregation bug (`floor_framing.posts` was
  silently dropped, fixed), added missing `estimate_rafters()`/`estimate_beams()` quantity
  estimators (zero coverage existed before), and fixed a real crash
  (`_project_grade_description()` on non-string `lumber_specs` entries).

All fixed/deployed/verified live via real browser QA against production (not just curl) —
see `docs/pipeline-findings.md` §20-21 for full technical detail and what's still open.

**Still pending:**
- Reply to Melvin confirming the order-list fixes + explaining the remaining known gaps
  (concrete/anchor-bolt quantities not yet seen on any real project; Framing Connection
  Details and beams-without-a-schedule-count have no honest quantity to show). Not yet sent.
- 7 deferred Minor polish items from the order-list final review (none block real usage):
  subtotal row hides one of board/square footage when a section has both; `hardware_by_phase`
  lacks a `None`-crash guard; PDF table has no `repeatRows=1` (page 2 loses column headers);
  long SIZE text can overflow its column; no page numbers/footer; `/order-list` route has no
  request-level locking; a dimensional line with no grade match and no member-type label
  (plain joists) still renders a blank DESCRIPTION.
- Headers quantity gap unconfirmed (empty on all 3 real projects tested so far — small
  sample; unlike posts, the aggregate.py merge code path for headers does exist, so this
  isn't confirmed as a bug yet).
- Pre-existing, unrelated to this feature: `app/backend/tests/test_pipeline.py` fails to
  collect (imports `classify_page` from `classify.py`, a function that no longer exists —
  stale test file, never addressed).

---

## 2026-11-05 — Melvin's second real project got stuck forever; root-caused two compounding bugs, fixed + validated

Melvin tested the DWG/combined-upload feature announcement, hit a vague "missing
information" issue (see 2026-11-04 entry below — traced to an old pre-fix cached report,
not a new bug) and separately uploaded a new project, `13750 Fenton - SHRA - REV0 -
compressed.pdf` (74 pages, 47.5MB, large-format D-size structural sheets). He also hit an
"invalid token" error viewing results, and sent `EST653238.PDF` as an example of the output
format he actually wants (a Ganahl-lumber-order-style list by Level/Section, not our
narrative report — see "Open: output format" below).

**Found via production DB/log inspection (not guessed):** the Fenton project had been
stuck at `status: processing` for 12+ hours with the backend container idle (0.27% CPU).
Two independent, compounding root causes — full technical writeup in
`docs/pipeline-findings.md` §19:

1. **The OOM itself:** `render_vision_pages()` rendered every vision-relevant page into a
   dict held in memory for the whole job, at a fixed `dpi=250` regardless of physical page
   size. Fenton's 36"x24" sheets became 154MB/page at that DPI (vs ~17MB for a normal
   letter page); with ~37-56 such pages resident simultaneously, that's 5-8GB of raw
   bitmaps — confirmed via `dmesg` that the worker was OOM-killed at 14.19GB RSS, 15
   minutes into the job. This is a *scaling* bug: smaller real projects (20-31 pages)
   never hit it because total memory stayed under budget even with the same per-page
   bloat.
2. **Why the row never updated:** `app/routers/projects.py` discarded every submitted
   job's `Future` — no `.result()`, no `.add_done_callback()`. The worker's own
   `except Exception` correctly handles ordinary crashes, but an OOM-kill is a SIGKILL,
   which bypasses Python exception handling entirely — so nothing ever marked the project
   `failed`. A silent, permanent blind spot for *any* non-catchable worker death, not
   specific to OOM.

**Fixes, both root-cause level (not a page-count limit, not a retry):**
1. `extract_all_pages()` now renders each page's image lazily, one at a time
   (`_render_page_image`), right when needed — `render_vision_pages()` (the eager,
   whole-job dict) was removed entirely. Peak memory is now bounded by ~1 page, not by
   how many pages the client's file happens to have.
2. `_fail_project_if_worker_crashed()`, attached via `.add_done_callback()` on all 3
   submission paths, marks a project `failed` if its worker dies for any reason the
   `Future` surfaces as an exception — closes the blind spot for good, independent of
   whatever caused the crash.

**Validated against the real Fenton file** (not synthetic): a full `extract_all_pages()`
pass (Vision/Gemini calls stubbed to isolate the memory mechanism) peaked at 7.84GB, down
from the fatal 14.2GB. A follow-up instrumented run logging RSS before/after every page
showed memory cycling in a flat 869-1018MB band across all 40 pages that hit the OCR path
— proving the remaining usage is a stable per-call ceiling, not a leak that grows with
page count. Full backend suite: 175 passed (4 new tests).

**Done (2026-11-05/06):** invalid-token fix (`api.ts` 401 guard, commit `6a628e0`) and the
OOM/stuck-job fix (commit `e4a579e`) both deployed to the VPS (backend+frontend rebuilt,
no migration needed). Melvin's stuck Fenton project manually re-run in-container via
`pipeline_worker()` — reached `status: done` after ~2.5h real processing, memory bounded
throughout (see pipeline-findings.md §19).

**Investigated separately:** why the recovered Fenton project's `total_sqft`/
`lumber_specs`/`concrete_specs`/`nailing_schedule` came back empty. Root cause confirmed
via direct evidence (per-page extraction data, full-text search, visual rendering of 3
sample pages) — **not a pipeline bug**. The uploaded 74-page PDF is architectural + Title 24
energy-compliance content for a 10-lot subdivision; it contains no structural general-notes
sheet anywhere. Secondary, non-blocking finding: Vision's page-classification categories
have no bucket for "irrelevant Title 24 tabular doc," so ~40 such pages default into
`"schedules"` and get OCR'd/Vision'd for nothing — wasted effort, not wrong output.

**Still pending:** reply to Melvin (drafted, waiting on user to send/edit) covering the two
fixes + the missing-general-notes-sheet flag on Fenton. He has not responded since his last
message as of 2026-11-06.

**Output format: DONE (2026-11-11).** Melvin's `EST653238.PDF` request (lumber-yard order
list by section, QTY/SIZE/LENGTH/DESCRIPTION/FOOTAGE, board/sq-footage totals) shipped as
an additive "Download Order List" PDF — see the dated entry at the top of this file.

---

## 2026-11-04 — Melvin's first real post-deploy bug report, root-caused and fixed

Melvin tested the live app with a real new project (`6033 W 74TH FULL SET.pdf`, PDF-only
upload, no DWG) and reported "missing a lot of information." Pulled his actual project's
`raw_json` directly from the production DB to diagnose instead of guessing — his quantities
section was thin (`quantities.hardware: []`, `foundation.hold_downs: []`, etc.) because
`project.total_sqft` came back `0`, which cascaded into every downstream quantity estimate
falling back to the generic 2000-sqft default.

**Real root cause, found by inspecting his actual PDF (an LA DBS permit set):** the
project's real square footage lives on page 1's "PROJECT DATA" / "AREA CALCULATION" table
(`BLDG CODE SF: 2,927 SF`, `TOTAL RFA: 2,800 SF`, etc.) — LA-specific permit terminology,
not the generic "GROSS FLOOR AREA"/"TOTAL AREA" labels the extraction prompt recognized.
Worse: that whole page was being classified `"skip"` by Vision and **never reached
extraction at all** — a pre-existing text-layer recovery mechanism
(`classify.py::_apply_schedule_override`, née `_text_schedule_override`) was supposed to
catch exactly this ("dense title sheet Vision mislabels skip"), but its trigger condition
never actually included `"skip"` in the tuple of overridable categories — a real,
previously-undetected bug, not new.

**Two-part fix, each one validated independently against his real file with real OpenAI
calls (not mocked) before moving to the next:**
1. `classify.py`: added `"skip"` to the override's category tuple (the actual bug) and
   added `AREA CALCULATION`/`PROJECT DATA`/`TOTAL RFA`/`BLDG CODE SF` to the phrase list
   that triggers it, so this sheet type gets reclassified to `schedules` instead of
   silently dropped.
2. `prompts.py`: tightened the `total_sqft` extraction instruction to recognize these
   LA-permit labels and explicitly exclude `LOT AREA` (the parcel, not the building) and
   generic code-citation prose that merely mentions an area threshold (e.g. "special
   inspection required for buildings over 200,000 SQ. FT." is a code rule, not the
   project's size) — caught as a real regression from the first attempt at this fix,
   where a looser wording extracted `200,000` from exactly that kind of boilerplate
   sentence.

**Validated:** `project.total_sqft` → `2927` (was `0`), correctly preferring `BLDG CODE SF`
over `LOT AREA` (6,240), `TOTAL RFA` (2,800), `ZONING CODE SF` (2,750), and
`SCHOOL FEE AREA` (3,016) — all present on the same table. Downstream
`quantities.total_sqft` now also `2927`, and every estimate note reads
`"estimated from 2927 sqft"` instead of the generic fallback. Bonus: the sheet list and
architect name also came back complete now that page 1 is actually processed. Added 6
regression tests (`tests/test_classify.py`) covering the extracted
`_apply_schedule_override()` function directly — the `"skip"`-recovery case, the no-phrase
case, the too-short-text case, and confirming pre-existing graphical-category override
behavior is unchanged. Full suite: 162 passed.

**Deployed, then found a real side effect of the fix itself:** after deploying and
re-processing Melvin's project, spot-checked the result against his *original* run and
found `lumber_specs`/`concrete_specs` had gone from 23/43 items to **0/0** — not random
model variance as first assumed, but a reproducible regression confirmed via direct A/B
testing (same page text, old prompt vs new prompt, real API calls): **adding the
total_sqft/BLDG-CODE-SF guidance to the shared "schedules" prompt measurably suppressed
extraction of unrelated fields on other, denser "schedules" pages** (one 24,812-character
general-notes page went from 23/41 lumber/concrete items with the original prompt to 0/0
with the area-table guidance added — reproduced 3x, not sampling noise). The extra
instructions were competing for the model's attention on pages that have nothing to do
with total_sqft at all.

**Real fix:** split into two prompt variants (`prompts.py`) — the original plain
"schedules" prompt (untouched) for every page, and a new `SCHEDULES_AREA_TABLE_PROMPT`
(same schema + the area-table guidance) used **only** for a page whose text actually looks
like an LA-permit project-data/area-calculation sheet (`schedules_prompt_for()` picks by
checking for `AREA CALCULATION`/`PROJECT DATA`/`TOTAL RFA`/`BLDG CODE SF` in that specific
page's text). Validated twice end-to-end against the real file: `total_sqft` stays `2927`
on both runs, `lumber_specs`/`concrete_specs`/`nailing_schedule` are reliably non-zero
again (23/42/26 and 31/68/43 across 2 runs — normal count variance between runs, not the
systematic 0/0 the bloated prompt caused). Also added a bounded safety-net retry
(`extract.py`) that unions a second independent extraction call's list fields into the
first's when a "schedules" page's lumber/concrete/nailing/total_sqft look incomplete —
kept as a defense against genuine call-to-call variance, not the fix for this specific bug.
4 new tests (`test_prompts.py`, `test_extract.py`). Full suite: 172 passed.

**Lesson:** a one-field prompt fix can regress unrelated fields on *other* pages that share
the same prompt — always re-check sibling fields on the same category's other real pages,
not just the field you changed, before calling a prompt edit done.

**Not yet done:** fix not yet re-deployed to the VPS with this correction, and not yet
re-sent to Melvin.

---

## 2026-11-02 (3rd) — Shear-wall LF extraction + combined PDF+DWG upload (built, not deployed)

Branch `worktree-feat+dwg-shear-wall-lf-combined-upload`, built via
`docs/superpowers/plans/2026-11-02-dwg-pdf-combined-takeoff.md` (spec +
subagent-driven-development, 5 tasks + 1 final-review fix wave). Dev-judgment call, not
a specific Melvin ask (he's been non-responsive for weeks — see 2026-10-13/11-02) —
explicitly confirmed acceptable in the spec's Decisions section.

**Shipped:**
- `cad_dwg.analyze_shear_wall_lf()`: exact shear-wall linear footage, parsed from the
  `LEN` attribute on `SHEAR-TEXT1/2/3` block inserts (e.g. `L=7'-0"`) — an
  engineer-authored length callout, not a geometry sum. Real-file validation: 508 Via De
  La Paz → `323.8` LF (34 of 50 inserts have a parseable LEN); George St → `189.5` LF (24
  of 26). **Correction from the original approach**, caught by final-branch review: the
  first version summed `S-SHEAR-WALL` layer `LWPOLYLINE` perimeters, but those are closed
  ~1.5"-wide rectangle outlines, not centerlines — summing all 4 sides roughly doubled
  the real length (805.0/389.2, the original "validated" targets, were circular: my own
  recon used the same wrong method). The LEN-parsing approach needs no `$INSUNITS`
  conversion at all and is independently verified against the reviewer's own estimate.
- **Combined PDF+DWG upload**: `/api/projects/upload` now also accepts one PDF + one DWG
  in a single request (two files of the same extension → 400, clear error). New
  `combined_pipeline_worker` runs both pipelines, catching each half's exceptions
  independently — one half failing finishes the project `done` with the surviving
  half's data plus a warning; only both-halves-failing produces `failed`. Report caption
  states DWG holdown counts supersede any PDF-estimated Simpson HDU rows, since a
  combined project could otherwise show both without saying which to trust.
- **Schema**: `projects.file_path`/`original_filename` replaced with nullable
  `pdf_path`/`pdf_filename`/`dwg_path`/`dwg_filename` pairs (migration `003`, backfilled
  by extension; downgrade is lossy for combined rows by construction — documented in the
  migration file, not fixable).
- Final-branch review (opus) also caught: a mislabeled report heading (a shear-wall-only
  warning was rendering under "Holdown Takeoff"), stale `$INSUNITS`/layer-name copy left
  over from the algorithm correction, vague exception messages in
  `combined_worker.py` (`str(e)` → `f"{type(e).__name__}: {e}"`), and a stale `804.9`
  test fixture — all fixed in the same fix-wave as the algorithm rewrite.

**Not yet done:**
- No real end-to-end combined-upload run with real OpenAI/Gemini keys (every test mocks
  both halves — isolated worktree has no `.env`). Required before deploy, same as the
  original DWG-upload feature's own real-file validation step.
- Not deployed. When it is: back up the VPS's Postgres first, run `alembic upgrade head`
  as part of the same deploy (the "zero tables" bug from the last deploy was exactly a
  forgotten-migration risk), and re-verify via a real browser session afterward — not
  just a port/curl check (see `feedback_real_e2e_validation` memory).

---

## 2026-11-02 (same day) — DWG upload deployed to the shared VPS, 2 more real bugs found

Deployed the merged `feat/dwg-upload-holdown-takeoff` branch (commit `e20d2a5`, later
`2549da4`) to the existing `melvin-ai-ocr` deployment on the shared VPS (also hosts
BuildConnect via nginx, untouched). Rebased `app/backend/Dockerfile` onto
`python:3.11-slim-bookworm` (prod had already manually patched its base image the same
way — matched it properly instead of leaving a drifted Dockerfile) — this also fully
superseded the libstdc++ backport workaround above with a real supported base.

**Two more real, pre-existing production bugs found and fixed during the deploy itself
(neither caused by this feature; both would have blocked any user regardless):**
1. **Production Postgres had zero tables.** `alembic upgrade head` had apparently never
   been run against this DB volume — every login/register was a 500
   (`UndefinedTableError: relation "users" does not exist`), even though the `db`
   container had been healthy for 3 weeks. This means the live site may never have
   actually worked for a real end user before this fix. Fixed by running the migration
   (`001_initial_schema`, `002_rate_sheet`) directly against prod.
2. **`NEXT_PUBLIC_API_URL` regression.** `app/docker-compose.yml`'s frontend build arg had
   been hardcoded to `"http://localhost:8037"` by commit `f18c793`, which deliberately
   undid an earlier fix (`a2b47c7`) that made it configurable per-host — breaking login
   for any deployment whose backend isn't reachable as `localhost` from the browser (i.e.
   every real deployment). Caught live via a Canary browser session: login visibly failed
   with "Failed to fetch" / `ERR_CONNECTION_REFUSED`. Fixed (commit `2549da4`) by restoring
   `${NEXT_PUBLIC_API_URL:-http://localhost:8037}` and setting the VPS's own `.env` to its
   real public address; rebuilt the frontend image `--no-cache` so the new value actually
   gets baked in (Next.js inlines `NEXT_PUBLIC_*` at build time, not at runtime).

**Verified live, end-to-end, via a real browser (Canary), not curl/API:** registered demo
account, logged in, uploaded the real 508 Via De La Paz DWG through the actual upload UI,
waited for background processing, opened the results page. Exact ground-truth match:
HDU2×22, HDU4×8, HDU11×4 (HDU8×2 correctly absent — known pre-existing gap, not a
regression). Report PDF button present and renders the project name correctly.

**Lesson, worth remembering for future deploys to this or any other host:** "the container
is up and the port responds" is not the same claim as "a real user can log in and use it."
Both bugs here were invisible to a port/health check and only surfaced through an actual
login attempt from a real browser.

---

## 2026-11-02 — DWG upload is now a real feature in the app, not just a CLI script

Melvin went quiet after the 2026-10-13 "I'll check tomorrow" on George St's HDU order, so
rather than keep waiting, built the already-verified holdown-geometry counter
(`cad_dwg.py`, CLI-only since 2026-09-19) into an actual upload-and-get-takeoff path —
what Melvin asked for on 2026-09-22 ("the goal is to upload the plans and get take off
breakdown"). Branch `feat/dwg-upload-holdown-takeoff`, built via
`docs/superpowers/plans/2026-11-02-dwg-upload-holdown-takeoff.md` (spec +
subagent-driven-development, 7 tasks, full ledger in
`.superpowers/sdd/2026-11-02-dwg-upload-holdown-takeoff/progress.md`).

**Shipped:**
- `.dwg`/`.DWG` is now an accepted upload extension alongside `.pdf` (`routers/projects.py`).
- New `dwg_pipeline_worker` (`app/pipeline/dwg_worker.py`) converts DWG→DXF (ODA File
  Converter + xvfb) and runs the existing verified `analyze_dwg_holdowns()`, writing
  `raw_json["dwg_holdowns"]` as `[{"model","qty"}]` — the shape `ResultsPanel.tsx` already
  renders with zero frontend changes.
- PDF report gets a new "Holdowns (from DWG Geometry)" section, captioned as exact counts,
  not an estimate.
- Found + fixed a real pre-existing bug along the way: the PDF worker's `CAST(:json AS
  jsonb)` INSERT is Postgres-only and silently corrupts `raw_json` on sqlite (the test
  suite's DB) instead of raising — extracted into `app/pipeline/job_db.py` with a
  dialect-conditional fix, shared by both workers now.
- Docker: added `xvfb`/`curl`/ODA File Converter to `app/backend/Dockerfile`. Hit a real
  architecture-level snag — the current ODA build (27.9.0.0; the originally-planned
  27.1.0.0 is no longer downloadable from the vendor) needs a newer libstdc++ ABI
  (`GLIBCXX_3.4.29`) than the Debian 11 "bullseye" base image ships. Fixed by backporting
  just `libstdc++6` + a few Qt runtime libs from Debian 12 "bookworm" (properly signature-
  verified, not `trusted=yes` — caught and fixed by automated security review) rather than
  rebasing the whole base image.
- **Real-file validation (Task 7, per CLAUDE.md rule 4):** ran `dwg_pipeline_worker`
  against the real 508 Via De La Paz DWG inside the actual built Docker image. Status
  `done`, `dwg_holdowns` exactly `[{"model":"HDU11","qty":4},{"model":"HDU2","qty":22},
  {"model":"HDU4","qty":8}]` — matches the real Ganahl order ground truth exactly.
  Per-project scratch dir cleanup confirmed (no leftover DXF/DWG accumulation).

**Final whole-branch review caught a blocking gap + 2 important issues, all fixed:**
- **Blocking:** the upload *form* still only accepted `.pdf` (file-picker `accept`,
  drag-drop type check, copy) — the backend took `.dwg` but there was no way to actually
  get one to it through the app. Fixed (`UploadZone.tsx`, `upload/page.tsx`).
- **Important:** a DWG with real holdown markers but no legend text to type them by model
  was silently indistinguishable from a verified zero (the count and reason were buried in
  an underscore-prefixed key the UI skips). Fixed: surfaced as a `dwg_warnings` key.
- **Important:** a second real pre-existing bug, found while re-validating Task 7 through
  the actual HTTP API (not just calling the worker directly): `job_db.py`'s raw SQL bound
  `project_id` as a plain untyped string against a `Uuid` column. On sqlite the ORM stores
  that column as 32-char hex with no dashes, but the untyped bind sent the dashed
  `str(uuid)` form, so every `UPDATE ... WHERE id = :pid` silently matched zero rows — no
  error, the project just stuck at "pending" forever. Invisible on Postgres (production,
  where a plain string compares fine either way); invisible in the existing test suite too,
  since every test used non-UUID placeholder ids like `"p1"` that round-trip as literal
  text. **This affected the PDF pipeline too** (shares `job_db.py`), not just DWG — fixed
  by binding with an explicit `Uuid(as_uuid=False)` type, test fixtures updated to seed
  real UUIDs. Re-verified end-to-end: registered a user, uploaded the real 508 DWG through
  `POST /api/projects/upload`, polled `pending → processing → done`, downloaded the actual
  PDF report — exact ground-truth match, correct project name.
- Minor fixes: Dockerfile keyring URL pinned to a permanent `snapshot.debian.org` link
  (was the live pool, which drops old point releases); a Dockerfile comment corrected
  (the libstdc++6 backport does transitively pull bookworm's glibc too); DWG-only report
  header now shows the real project name instead of "—"; stale `cad_dwg.py` docstrings
  updated.
- **Deferred, not fixed:** a latent concurrency/orphan-process risk in `cad_dwg.py`'s
  `xvfb-run` subprocess handling under 2 concurrent executor workers (pre-existing code,
  fails cleanly rather than corrupting data — ruled out of scope for this plan).

**Not in this scope** (see spec's explicit out-of-scope list): hangers/straps (no reliable
geometry marker found, per 2026-10-01/10-13 findings), the wall-type→hardware
schedule-table cross-reference (still blocked on Melvin sending the right sheet), George
St's own holdown validation (still waiting on his HDU/holdown order).

**Next:** scoped re-review of the fix round, then merge via
`superpowers:finishing-a-development-branch`.

---

## 2026-09-19 — Melvin's DWG files investigated: partial win, not a full solve

Two real files, found in `~/Downloads`: `508 Via De La Paz---STRUCT ---FOR MELVIN.DWG` (17MB) and
`2624 GEORGE ST---STRUCT---FOR MELVIN.dwg` (23MB). Both AutoCAD 2018/2019/2020 native DWG.

**Toolchain proven:** installed ODA File Converter (free, `.deb`, headless via `xvfb-run`) + `ezdxf`
1.4.4 in the project venv. `xvfb-run -a ODAFileConverter <in_dir> <out_dir> ACAD2018 DXF 0 1` batch-converts
DWG→DXF cleanly; `ezdxf.readfile()` then reads it fully (679–715 layers, 1683–2553 block defs per file).
This is a reusable, working pipeline step for any future DWG Melvin sends.

**What we hoped for (exact block-instance counting) does NOT hold.** Both files DO contain named
hardware blocks (`A35`, `a35-f`, `HOLDOWN`, `S-FLR STRAP`, `Hardware`) — but verified these are dead
legend-symbol-library blocks, never actually inserted anywhere in the drawing (traced the full nested-
INSERT tree, including MINSERT arrays — zero placements). Don't count these; would silently under-report.

**What's actually true of these files (verified directly):**
- Every hardware model callout (`HDU2`, `HDU5`, `HDU8`, `HDU11`, `MST37`, `U210`, `U412`, `HWU7.25`, etc.)
  appears in the DXF text layer **exactly once per file** — as the legend/key definition only
  (`"DENOTES SIMP. HDU2 HOLDOWN"`). Zero per-instance model tagging anywhere on the actual plan.
- Holdowns DO have a clean dedicated `HOLDOWN` layer with generic circle markers (radius ~2.33, one
  outlier at ~3.33 which is the legend's own icon) — e.g. 2624 George St has 8 real field-placed holdown
  markers on this layer. This gives a **real, geometry-verified TOTAL holdown count**, not an estimate.
  But every marker is visually identical regardless of which HDU size it actually is — type is NOT
  encoded in the geometry, only inferable by cross-referencing the shear-wall schedule + grid location
  (real engineering judgment, not a data-extraction problem).
- Hangers have no equivalent clean dedicated layer (mixed into a generic layer named `"1"`) — no reliable
  geometric bucket found yet for a hanger total count without further shape-signature work.
- Ruled out a candidate `arrow-number` block (has a `##` attribute, looked promising) — confirmed via
  nearest-neighbor mapping that its numbers are generic keynote references shared across unrelated
  legend items (posts, footings, holdowns all reuse the same numbers), not a hardware-type index.

**Bottom line for Melvin:** DWG geometry is a real accuracy upgrade for *totals* of geometrically-
distinct hardware (holdowns first), but does not by itself solve "which exact model goes where" for
TYP-distributed hardware — that gap is unchanged from the PDF-based problem.

- [x] **BUILT: holdown-total geometry counter** (`app/pipeline/cad_dwg.py`, `scripts/count_dwg_hardware.py`).
      DWG→DXF (ODA File Converter + xvfb, local/dev tool, not in Docker yet) → count real field-placed
      holdown circles on the dedicated `HOLDOWN` layer, excluding the legend's own example icon (told
      apart by radius — legend icon is a different, larger radius than every field marker on both real
      files). 4 unit tests (`tests/test_cad_dwg.py`) + validated end-to-end against both real DWG files:
      2624 George St → 8 (matches manual count), 508 Via De La Paz → 22 (matches manual count). Returns
      `estimated: false` — this is an exact geometry count, not a guess.
      **Not wired into the web app** (no DWG upload path exists yet) — CLI-only for now, by design.
- [x] **Melvin answered (2026-09-22):** "I need total breakdown per size." "The goal is to upload the
      plans and get take off breakdown." Two things confirmed: (1) per-model breakdown is required, not
      optional — the schedule-cross-reference build is now in scope, not speculative; (2) his actual
      target is an **upload-and-get-takeoff workflow in the app**, not a CLI script run by us — DWG needs
      to become a real input path (upload → parse → report), same as PDF already is. Scope is bigger than
      "run a script locally" — needs a plan before coding starts (see CLAUDE.md rule 3).

- [x] **Feasibility check run before planning (2026-09-22), on both real DWG files — good news + a
      blocker, both concrete:**
  - **Good news:** shear walls ARE individually tagged on the plan with exactly the join key we'd need.
    Each wall segment has a `SHEAR-TEXT1`/`SHEAR-TEXT2`/`SHEAR-TEXT3` block with two real attributes:
    `##` = shear-wall **type number** (schedule row reference) and `LEN` = wall length. Present and
    consistent on both files (508: 50 tagged segments across 3 block variants; George St: 26 tagged).
    This is exactly the structure needed to eventually match "this holdown sits at the end of wall type
    3" → "schedule row 3 says HDU5."
  - **Blocker:** the actual Shear Wall Schedule *table* (the thing that turns "type 3" into "HDU5") is
    not in either file. Both files contain the note `"PER SHEAR WALL SCHEDULE (SHEET S-O)"` — i.e. the
    schedule lives on a different sheet ("S-O"/S-0, likely the general-notes sheet), which Melvin didn't
    send. Confirmed by searching for schedule-table content (`SHEATHING`, `SILL PLATE`, `TYPE 1`, etc.)
    — none present in either file.
  - **This is a missing-input problem, not a technical dead end.** The matching technique (holdown
    location → nearest wall segment → its `##` type tag → schedule row → hardware model) is sound and
    the data supports it — we're just missing one sheet. **Do not guess/hardcode standard shear-wall
    schedule values instead** — every engineer's schedule differs project to project (violates rule 5,
    unverified quantities).
  - **Next step: ask Melvin for the S-O sheet** (as DWG, same as the other two) before designing/building
    anything further. Once we have it, this becomes a real, scoped, buildable feature.

- [x] **Melvin sent PDF plan sets + real material orders (2026-09-25)** — first real ground truth we've
      had for a DWG project. Files: `508 Via de la Paz #1.pdf` (real Ganahl order #565458, lumber),
      `508 Via de la paz #2.pdf` (real Ganahl order #602482, **hardware section with full per-model
      breakdown**), `508 Via De La Paz---STRUCT 1 Plans.pdf` (14-page PDF plan set for 508), `St_George
      - Plans.pdf` (38-page PDF plan set for 2624 St George St, LA 90027 — confirmed real address, no
      real order sent for this one).
  - **508 Via De La Paz now has a genuine PDF + DWG + real-order triplet.** Real order #602482 hardware
      section: HDU2×22, HDU4×8, HDU8×2, HDU11×4 (36 holdowns total), plus MST48×10, MST37×20, MST60×5,
      HU212×30, HU612×1, U210×50, and 4 HardyFrame prefab panels (HFX2410/2408/2110/1208).
  - **CRITICAL — retracting part of the 2026-09-19 "validated" claim.** The holdown-total counter shipped
      that day reported 22 for this file, and I called it "validated" based on my own manual re-count of
      circles — which was *self-consistent*, not checked against a real order. Now that we have one: the
      real total is 36, not 22. **The shipped counter is wrong** — it only counts generic circles on the
      `HOLDOWN` layer, and coincidentally 22 (its output) exactly equals the real HDU2-only count, not the
      true total. Do not treat `cad_dwg.py`'s current output as validated until this is fixed.
  - **Promising lead, not yet confirmed:** the `HOLDOWN` layer has more than circles — 9 `LWPOLYLINE`
      hexagons + 5 `INSERT`s of one anonymous block (`A$C7E765986`, at 2 distinct scale factors: 1.21 and
      0.847), 14 extra entities total. 14 == 8+2+4 (the real HDU4+HDU8+HDU11 count) — too precise to be
      coincidence, but the exact shape→model mapping (which shape/scale = which HDU size) is NOT yet
      confirmed. Some of these sit right on top of an existing circle (~6-20 units away); others are
      50-120+ units from any circle (clearly separate locations). Needs careful, dedicated investigation
      before any code changes — do not guess-fix `cad_dwg.py` based on this alone.
  - **Schedule-cross-reference blocker is still NOT resolved, even with the new PDFs.** George St's own
      sheet "S-O" *is* now present (`St_George - Plans.pdf` page 31, titled "STRUCTURAL OBSERVATION /
      NOTES") — but it turned out to be general code-compliance notes and ICC-ESR reference numbers, not
      the actual wall-type → hardware-model schedule table. That table still isn't in anything we have,
      for either project.
  - **George St has PDF + DWG, no real order** — still can't validate anything for that project against
      ground truth, only 508 can be checked right now.

- [x] **FIXED (2026-09-25): `cad_dwg.py` now reports per-model holdown counts, verified exact against
      the real order.** Confirmed the shape lead: circle=HDU2, 6-point-polyline hex=HDU4, block insert
      (distinguished from its own legend example by scale)=HDU11 — each shape's legend example is reliably
      within 150 units of the "...HOLDOWN" legend-text cluster, every real field marker 240+ units away.
      **First attempt used a >5x distance-ratio check and undercounted circles** (67→240 unit gap is only
      ~3.5x, not >5x — the ratio that worked for hex/insert didn't hold for circles). Fixed to a fixed
      150-unit threshold instead, re-verified against the real order: **HDU2=22, HDU4=8, HDU11=4 — exact
      match on all three.** HDU8 still not detected on this layer (presumed detached-garage scope, not in
      this file — unverified). Also ran cleanly on George St's DWG (HDU2=8, HDU4=6, total 14) — can't
      verify those numbers without a real order for that project. 4 unit tests updated for the new
      per-model return shape, all passing. `by_model`-shaped output replaces the old flat `total`.

- [ ] **Melvin's reply (2026-09-28): sent `S-0-2025-11-12.pdf`, no George St material order yet.**
      Checked it directly (diffed against the S-O page we already had from `St_George - Plans.pdf`):
      **word-for-word identical content**, just a later revision (3/12/2025 vs 1/8/2025) with the LADBS
      permit-approval stamp added. Still the general code-compliance/ICC-ESR notes sheet — still NOT the
      wall-type → hardware-model table we're actually missing. He hasn't sent the George St material
      order either. He also asked "when do you think this will be ready?" — needs a real answer from the
      dev, not something to guess at; likely worth clarifying to him that "S-O" (as this engineer draws
      it) may not contain a separate table at all, and asking more precisely instead of by sheet name.

- [x] **Melvin sent `EST_587878_2145640094.pdf`, then flagged "this one is different. Hold down are in
      1/S.3" (2026-09-29).** Checked both parts:
  - **The order is for a different address.** Consistently says "2622 ST GEORGE STREET" (4/4 occurrences,
      never "2624") — not the same address as our project ("2624 St George St, Los Angeles, CA 90027").
      Same customer (MEL'S BUILDERS AND DESIGN INC), same street, house number off by 2 — could be a
      genuinely separate adjacent property Melvin is also building, or a data-entry slip on Ganahl's end.
      Can't tell which from the PDF alone — **needs Melvin to confirm**, don't use this as George St
      ground truth until he does.
  - **Sheet S-3 ("DETAILS") does have a real holdown table** — but it's a Simpson HDU *installation spec*
      table (anchor/SSTB bolt size, embedment depth, edge distance, SDS screw fastener count per model:
      HDU2=6 SDS, HDU4=10, HDU5=14, HDU8=20, HDU11=30), not the wall-type→model cross-reference we were
      hunting for. Useful bonus data (screw quantities per holdown, for a fuller takeoff) but doesn't
      solve "which wall gets which HDU size."
  - **Re-scoping: we may not need that cross-reference table at all for holdowns anymore.** The shape-based
      geometry method (2026-09-25 fix) already gives exact per-model holdown counts without it — verified
      against the real 508 order. The schedule table would still help for hardware categories where no
      equivalent shape trick exists yet (hangers, straps) — worth keeping the ask alive for those, but the
      holdown piece specifically is no longer blocked on it.

- [x] **Melvin confirmed (2026-09-30): "It's the same one. They made a mistake with the number."** The
      `EST_587878_2145640094.pdf` order IS for 2624 St George St — Ganahl's own address field has a typo
      (2622 vs 2624); the job itself is correct. Safe to use as George St ground truth.
  - **But re-checked the order's actual line items: it's lumber-only** (`Section #1 MATERIAL` —
      2x4/2x6/2x10/parallam/plywood, 3 pages total) — **no `SST:`/HDU hardware section**, unlike 508 which
      had a separate 2nd order specifically for hardware (`#602482`). So George St's holdown counts (our
      tool currently reports HDU2×8, HDU4×6) are **still not validated against a real order**. Worth
      asking Melvin directly: is there a separate hardware/HDU order for this job, like 508 had?

- [ ] **Unrelated, different project: Melvin reported 2 BuildConnect bugs (2026-10-01)** — can't delete+
      replace a project photo (delete option missing), and clicking a photo in the Feed view doesn't do
      anything further (can only swipe through). BuildConnect is being handled in a separate Claude
      session now — not actioned here, logged for reference only.

- [x] **Investigated extending the shape-based method to hangers and straps (2026-10-01), while waiting
      on Melvin's reply. Neither panned out — real, useful negative result, not a dead end to re-try
      blindly:**
  - **508's DWG has zero hanger data at all** — exhaustively checked (`U210`/`U212`/`U612`/`HU212`/
      `HU612`/`HWU` all return 0 text occurrences). This file doesn't include whatever sheet shows the
      floor/roof framing hanger callouts — same "out of this file's scope" pattern as HDU8.
  - **George St's hangers use ONE generic symbol regardless of model.** Found the same 6-point-polyline
      "hex" shape type that worked for HDU4 holdowns — but all 16 field instances on layer `1` are
      identical in size (18.12×4.61, just rotated 90° in 4 of them) rather than scaled per hanger model.
      No shape/size signal distinguishes HWU7.25 vs U612 vs U412 vs U212-2 vs U210 in this file.
  - **Straps (MST37/MST48) have no identifiable field marker at all.** Checked geometry near both legend
      entries in 508 — only annotation leader-line arrows (`A-CALL-OUT` layer), the same thing every
      legend label has. Also confirmed via exhaustive text search that the legend sentence itself isn't
      repeated per physical strap (only 3 total occurrences of "MST37"/"MST48" text, not the real
      20+10 — consistent with straps being simple line segments with no distinct symbol, much harder to
      isolate from the hundreds of other framing lines on the sheet).
  - **Conclusion: the shape-based trick is specific to holdowns** (this firm apparently uses distinct
      symbols only for that one category). Hangers/straps still need either the schedule-cross-reference
      approach or a different technique entirely — not pursuing further without new input.
  - **CORRECTION (2026-10-13):** the "16 generic hex markers, no size differentiation" claim above was
      wrong in a more basic way than stated — verified those 16 are clustered in a 60×273 unit area that
      IS the legend's own location, not scattered across the plan. Re-checked properly: searched for the
      same 6-point-polyline shape anywhere OUTSIDE the legend cluster, in the whole file, any layer.
      Found zero as a real field hanger marker. (What IS there outside the legend: `HOLDOWN` layer ×7 —
      that's the already-correctly-identified HDU4 holdown hex, not a hanger — and `A-CALL-OUT` ×19,
      generic detail-bubble/leader shapes, unrelated.) **Corrected finding: hangers have no distinguishable
      field symbol in this file at all**, not even an undifferentiated one.
  - User found a real, useful lead via search: each hanger model corresponds to a specific lumber width
      (HWU7.25=7-1/4" member, U612=6x12, U412=4x12, U212-2=double 2x12, U210=2x10). Promising in principle
      — but since there's no hanger symbol to anchor a search on, using this would mean inferring hanger
      locations from where a joist/rafter line actually terminates against a labeled beam (connection-
      geometry inference), a materially bigger build than symbol-counting. Not started — needs a scope
      discussion first, not a quick attempt.
  - Also checked a Simpson ESR catalog Melvin found via search — not applicable: it's the ESR for the
      HU/HUC heavy-duty face-mount hanger series (SCL/I-joist/glulam), not the plain U-series
      (U210/U412/U612/U212-2) actually used on George St. Every apparent match was a substring of an
      H-prefixed model (`HU412`, `HU612`, etc.), confirmed by checking context around each occurrence.

- [ ] **Sent a specific, named ask for George St's HDU/holdown order (2026-10-13)** — referenced 508's
      order #602482 as the exact example of what's needed. Melvin: "I'll check tomorrow." Waiting.

- [x] **Melvin sent `St George Materials BMC.pdf` (2026-10-12), "the material that was missing for St.
      George."** 12 pages, fully scanned (no text layer) — rendered and read each page directly.
      **No HDU holdowns anywhere in it.** It's a collection of smaller/incidental purchases from Builders
      FirstSource/BMC (a different supplier than the Ganahl lumber order), not the main hardware package:
      sandpaper, bottled water, 3 separate saw-blade purchases, assorted dimensional lumber (2x4/4x12/
      plywood/treated posts), a drill combo kit, gun nails, wedge anchors, 1 Simpson PC4Z post cap, 50
      generic SDS25300 screws, and 4 Simpson HH4 header hangers. None of these are HDU holdowns, and HH4
      doesn't even match George St's own hanger legend (HWU7.25/U612/U412/U212-2/U210). **George St's
      holdown counts (HDU2=8, HDU4=6 from our tool) remain unverified against a real order** — this file
      doesn't close that gap. May need to ask Melvin directly and specifically for an HDU/holdown order,
      rather than "the hardware order" generically, since two good-faith attempts have both missed it.

**Independent of this — already shipped, not blocked on the DWG file:** spacing-based hanger-hardware
estimate (`estimate_hanger_hardware()`, 15% waste) and callout-engine stage 3 vision resolve are both
live and working. The DWG file is specifically for the harder full-count problem (e.g. LUS210×410-style
counts), not a prerequisite for anything already built.

---

## 2026-08-19 — back on this project (Melvin: BuildConnect delivered, refocus here)

- [x] **CRITICAL FIX: `gemini-2.5-flash` deprecated/uncallable with current key** — every Gemini call site
      (`extract.py` ×2, `callout.py`, `callout_extract.py` ×2) hardcoded this model name. Calls were
      404-ing silently (broad `except Exception: return []` swallowed the error everywhere) — likely
      broken for weeks. Fixed: all 5 sites now use `"gemini-flash-latest"` (confirmed callable with the
      live key; `gemini-2.5-flash`/`gemini-3.1-flash` do not work, `gemini-3.5-flash`/`gemini-3.6-flash`
      do). Validated: full pipeline run on `3611 Locke Ave -Plans.pdf` — extraction errors 1→0, callout
      vision-detection 0→7 callout types found (was silently failing before).
- [ ] **NOT FIXED — real gap found:** callout engine stage 3 (`callout_resolve.py` /
      `build_detail_map`/`_search_header`) is text-layer-only. On raster/hand-lettered full sets (3611
      Locke Ave: 10 pages, all text_len=0), stage 2 vision-detect now finds callouts fine, but stage 3
      can't resolve them to the detail-sheet bbox (no vision fallback) → "No callouts resolved to detail
      pages" even with a real detail sheet present. This is the same multi-modal gap noted in the
      2026-06-25 spike, and it means the callout engine currently only works end-to-end on CAD/text-layer
      plans (e.g. Rugby), not on hand-drawn sets like Locke Ave — which is the harder, more common
      real-world case per Melvin's sample corpus.
- [ ] Also confirmed: `test_pdf.py` (the canonical CLI test script) never called `run_callout_engine()` —
      only `pipeline_worker` (web app path) did. Fixed: added the call + summary line to `test_pdf.py` so
      the CLI and web app exercise identical pipeline stages (no scope drift).
- [x] **DONE 2026-09-02: built the vision-based stage 3 (resolve) for raster plans**
      (`callout_resolve.py:build_detail_map()`). Falls back to vision per-page when that page's
      text-layer scan finds ZERO detail headers (not simply "no text layer" — a hand-drawn sheet can
      still carry printed title-block text that clears a naive text-layer check without containing any
      actual detail headers; first version of this fix used `has_text_layer()` and wrongly routed to
      the text path for exactly this reason — fixed to key off the scan's own result instead).
      Reuses stage 2's render/Gemini-call plumbing (`callout.py`) with a new detail-box-locating prompt.
      **Validated end-to-end on `3611 Locke Ave -Plans.pdf`** (the real hand-lettered S4 detail sheet):
      stage 3 now resolves **7/7 callouts** (was 0/7), and running stages 2→3→4→rollup on 3 of them
      produced real hardware — ST22, PBS, A35, ECC, SDS — matching the original 2026-06-25 manual spike
      verification for this exact plan. The callout engine (Melvin's #1 originally-requested feature)
      now works end-to-end on hand-drawn/scanned plans, not just CAD/text-layer ones.
- [x] **DEPLOYED + LIVE-TESTED 2026-09-03**, server `pythonai@116.202.210.102` (`/home/pythonai/melvin-ai-ocr`,
      port 20273 frontend / 20274 backend / 5039 db — already on `origin/master` @ `81952bf`, includes
      today's stage-3 fix). Found + fixed a real deploy bug: `docker-compose.yml`'s `NEXT_PUBLIC_API_URL`
      build arg was hardcoded to `http://localhost:20274` — since it's a Next.js build-time-only var, the
      compiled frontend was calling `localhost` on every visitor's own machine instead of the public host,
      so register/login failed with "Failed to fetch" before any code even ran. Fixed to
      `http://116.202.210.102:20274` (the one line only — ports untouched), rebuilt + recreated ONLY the
      frontend container (`--no-deps`), backend/db never restarted.
      **Full real-plan test after the fix, LHERT SONG CD Bid Set through the live UI:** register → login
      → upload → full pipeline (~20 min) → results, all working. 22 real Simpson hardware items, 76.8 ft
      foundation LF (matches known-good baseline), lumber/concrete specs populated, PDF report downloads
      (200 OK). **The new spacing-based Calculated Hardware quantity feature confirmed live and correct**
      in production: `{"hanger": "ITS", "base_qty": 85, "waste_pct": 15, "estimated_qty": 98, "estimated":
      true}` (85×1.15=97.75→98, correct rounding).
- [ ] **NEW bug found (live test):** the results-page live progress feed (SSE) drops mid-run on long
      jobs ("[timeout] Connection lost. Please refresh the page.") and does not auto-reconnect or fall
      back to polling — the pipeline keeps running fine server-side, but the UI looks dead until the user
      manually reloads. Not data loss, but will read as "it crashed" to a real user. Needs a
      reconnect/backoff or polling fallback on the frontend.
- [ ] **NEW data-completeness gap found (live test, pre-existing, not from today's changes):** the
      per-framing-section "Hardware" checklists (Foundation → Hold Downs, Roof Framing → Hardware, Floor
      Framing → Hardware) all show every listed model at ×0 — look like static reference lists never
      wired to real extracted counts, separate from the working flat "Simpson Hardware" list and
      "Hardware By Phase" breakdown (which do show correct non-zero counts). Worth deciding whether to
      populate or remove these — showing "×0" for hardware that's actually needed could read as "you
      need zero of this."
- [x] **DONE 2026-09-03: fixed + deployed + live-verified both bugs found above** (commit `368b996`,
      redeployed same day, backend+frontend rebuilt, db never touched).
  - **Progress-feed reconnect fix:** root cause was `ProgressFeed.tsx`'s `onerror` handler calling
    `es.close()`, which disables the browser's native `EventSource` auto-reconnect; combined with the
    backend's 10-minute stream cap sending a synthetic `status: 'failed'` purely because the *display
    connection* timed out (not the job). Fixed: client no longer force-closes on error (escalates to a
    real error only after 5 consecutive failures, ~15s); server closes quietly on its display-window
    deadline instead of claiming failure; client dedupes replayed events on reconnect (server has no
    client-side cursor, so a fresh connection always replays from the start).
    **Live-verified:** watched a real ~29-minute LHERT SONG run continuously — "Connection lost" never
    appeared (old bug triggered at ~10 min), no duplicate log lines.
  - **Per-phase hardware checklist fix:** `clean_result_hardware()` only ever cleaned `simpson_hardware`
    and `hardware_by_phase` — extended it to also run `clean_hardware_list()` over
    `foundation.hold_downs` and `{floor,wall,roof}_framing.hardware`, which feed these specific
    checklists and were previously left with every raw zero-qty/duplicate schedule-variant entry.
    **Live-verified:** re-ran the same PDF fresh — the three checklists came back genuinely empty
    (correct, since showing an empty list beats showing 5 fake-zero entries) rather than repeating the
    old "5 items, all ×0" pattern; the separate "Hardware By Phase" section (already-cleaned) showed
    real non-zero counts for the same plan in the same run, confirming the fix didn't just empty
    everything out.
- [ ] **New minor observations from this live test (not blockers, not investigated further yet):**
      (a) this run took ~29 min total and sat at "94% Counting hardware callouts" for ~10 min — possibly
      just this run's variance, not necessarily a regression; (b) the results page showed a loading
      spinner for ~10s before a manual reload displayed data instantly — worth a look if it recurs.
- [ ] Not yet done: rotate exposed GitHub PAT. Update: the server's OWN embedded PAT is now confirmed
      **dead** (GitHub rejected it, blocking `git pull` until fixed) — worked around today by copying
      the *local* machine's working PAT onto the server's remote (same exposed-credential-in-git-config
      pattern, just a currently-valid token). Both tokens have now been printed in a Claude Code session
      transcript. Rotate both; consider switching the server to an SSH deploy key instead of an embedded
      HTTPS PAT to remove this class of exposure permanently (proposed to the user, they chose the quick
      copy-token fix instead for now).

## 2026-08-20 — Melvin approved spacing-based quantity estimation

Messaged Melvin an honest split: schedule/callout hardware (close) vs. "TYP"-distributed hardware
(unsolved industry-wide, no date) — proposed spacing-based calculated estimates as a near-term
mitigation for the latter, plus asked if he can get a native CAD/DXF file from one of his SE contacts.

**Melvin's reply:**
1. Approved spacing-based estimation — **add 15% waste factor** on the calculated count (NOTE: this is
   different from the 10% waste already confirmed for wall studs — do not conflate the two).
2. Will ask an SE contact for a native CAD/DXF file — pending, no action yet.

- [x] **NEXT BUILD:** spacing-based hardware quantity estimation — joist/rafter spacing × run length →
      expected hanger/clip count × 1.15 waste, `estimated: true` flag, same pattern as existing
      `quantities.py` wall-stud/sheathing estimation. Needs a real test-PDF run before "done" (rule 4).
- [ ] TYP-geometry vision/CV approach remains out of scope unless a CAD file arrives or R&D is funded.

**2026-08-20 — Real-PDF validation PASSED (branch `feat/spacing-hardware-quantities`, Task 5/5):**
Ran full Docker pipeline (`docker compose build backend` + `test_pdf.py`) against
`3611 Locke Ave -Plans.pdf` — 0 extraction errors. Page 6/S3 (the plan's own "TYPICAL WOOD
JOIST/BEAM, HANGER SCHEDULE" table) classified correctly as `floor_framing` (not misrouted to
`schedules`), so the new `hanger`-aware prompt fired. `floor_framing.joists` came back with
`hanger: "LUS"` and `hanger: "LUS, LRU, SUL"` populated straight from the schedule table.
**Both CLAUDE.md-rule-4 pass criteria met** (hanger field populated; `quantities.hardware`
non-empty with `waste_pct: 15`). Pre-existing (not this feature's bug): this plan's `schedules`
pages don't populate `total_sqft`, so the hardware note falls back to the generic 2000 sqft
default rather than this plan's real floor area — same long-standing gap as the 2026-06-20
sqft-fallback note above.

**2026-08-20 — Final whole-branch review found + fixed a Critical issue, branch MERGED to master
(commits `617d6e8..edea174`):** the `hanger` field bypassed `hardware.py`'s existing
`normalise_model()`/`is_real_model()` validity gate that every OTHER hardware path in this codebase
uses. Fixed: hanger strings now split on `[,/]`, each token normalised + validated through that same
gate; entries where zero tokens validate are skipped (never invent a hanger model); entries with 2+
valid tokens keep one row (no double-counting) with alternates noted. **This changed the real Task-5
output** — re-ran `estimate_hanger_hardware()` against the exact same real extracted data
post-fix to confirm the corrected numbers (not just unit-tested in isolation):
- `hanger: "LUS"` (bare prefix, 2X6@16"OC) → **filtered out entirely** (fails `is_real_model()`,
  same rule that already blocks bare "HDU"/"ABU"/etc. elsewhere in this codebase).
- `hanger: "LUS, LRU, SUL"` (2X8 OR 2X10@24"OC) → **one row, `hanger: "LRU"`**, base_qty 58 →
  **estimated_qty 67**, `waste_pct: 15`, `estimated: true`, note flags `"SUL"` as an alternate model
  from the same schedule entry.
- **Known residual limitation, not fixed (pre-existing, out of scope):** `is_real_model()` is
  blocklist-based, not a strict validator — "LRU" and "SUL" aren't on the existing blocklist and pass
  as "real" even though they're arguably just as incomplete an abbreviation as bare "LUS" was. So the
  reported `hanger: "LRU"` is the best current output, not a confirmed-orderable Simpson SKU — treat
  it the same as any other `estimated: true` row (verify before ordering). Worth adding "LRU"/"SUL" to
  `hardware.py`'s bare-prefix blocklist in a future pass if this pattern recurs on other plans.
Also fixed in the same review: `estimated: false` was wrongly shown for hanger counts that are never
literally extracted (now always `estimated: true`), and a missing numeric-coercion + isolation gap
where one bad hardware entry could have silently wiped ALL quantities via `runner.py`'s blanket
exception handler (now isolated so hardware failures can't affect the other categories). Full detail:
`docs/pipeline-findings.md` §14. Plan doc: `docs/superpowers/plans/2026-08-20-spacing-based-hardware-quantity-estimation.md`.

---

## In Progress

- [x] Test pipeline on all 6 input PDFs ✅ COMPLETE
- [x] Scope resolved — V1 = specs + hardware + connections (what pipeline delivers). Quantity takeoff (CY, LF, counts) is V2. ✅
- [x] Write implementation plan → `docs/superpowers/plans/2026-05-21-web-app.md` ✅

---

## Pipeline — SVR 80% CD Set ✅ COMPLETE

Full extraction pipeline validated on `2026-03-31_SVR_80% CD Set.pdf`.

**Results (27 pages, 0 parse errors, 0 Vision calls, ~$0.00):**
- Project: SAN VICENTE RESIDENCE, 12957 SAN VICENTE BLVD., LA, CA, 13,717.74 sqft
- Structural engineer: MICHAEL ZAHN STRUCTURAL ENGINEERING
- Sheet list: 14 structural sheets (S0.1–S2.44)
- Nailing schedule: 11 entries (8d/10d/16d/20d/40d specs + header table)
- Lumber specs: 7 entries (Douglas Fir #2/#1, sheathing PS1-09)
- Concrete specs: 17 entries (2500 PSI foundations/slab)
- Simpson hardware: 52 items (HDU2/4/14, CMSTC straps, SDS screws, A34/A35, LSTA, LUS)
- Framing details: 49 connection items

**Known gap:** No S1 sheets — 80% set, foundation/framing plans not finalized yet.  
Wall `linear_feet` = 0 (A2 RCP pages, no labeled dimension annotations).

---

## Pipeline — Whaleon Residence CD Set ✅ COMPLETE

Full extraction pipeline validated on `2026-03-03 Whaleon Residence - CD Issue Set.pdf`.

**Results (7 pages, 0 parse errors, 6 Vision + 1 text, ~$0.07):**
- Project: WHALEON RESIDENCE, 364 E. PENTAGON ST. ALTADENA, CA 91001
- Architect/Structural engineer: Aram Arakelyan
- **Foundation data (first real foundation extraction!):**
  - F1 footing: 24" wide × 12" deep
  - F2 footing: 36" wide × 18" deep
  - Rebar: #4 @ 12" OC
  - Anchor bolts: 5/8" @ 48" OC
  - Hold-downs: HD1 ×4, HD2 ×2
- Simpson hardware: 12 unique items (H1, A35, H10, LUS26, H2.5A, HUCQ410, ABU88, HDU5/8/11)
- Framing connections: 9 entries across 3 detail sheets

**Known gaps:**
- `linear_feet` for footings = 0 (foundation plan dimensions are graphical, not labeled text)
- `concrete_cubic_yards` = 0 (same reason — needs dimension annotations in drawing)
- 66/73 architectural pages still unknown (A-series title block not in text layer)
- S-2.1 framing plan returned only notes (floor plan, graphical content)

**Key learning:** Whaleon structural pages (Aram Ark) have ~640 chars text (title block only) vs SVR pages (Zahn) with 3000–6000 chars. Threshold at 2000 chars correctly routes Whaleon to Vision and SVR to text.

---

## Pipeline — Other PDFs (do one by one)

### 1. BARAGHOUSH DD Progress ✅ COMPLETE
- [x] Run classification — 17 pages, all A-series architectural
- [x] DD set confirmed — architectural-only, no structural sheets
- **Result:** 0 relevant pages — nothing to extract
- **Key fix:** Added Pattern 4 (BARAGHOUSH title block: sheet# before "REVISION CLOUD SCHEDULE") and `"A-"` skip prefix. Patterns 3+4 now run before Pattern 1 to prevent false positive `S1`/`S2` skylight label matches.

### 2. Paseo Miramar RTI Stamped Plans ✅ COMPLETE
- [x] Confirmed zero text on all 57 pages
- [x] Built `test_pipeline_raster.py` — two-phase raster pipeline (batch thumbnail classify + Vision extract)
- [x] Classification: 37/57 structural pages flagged (includes some admin docs — harmless)
- [x] Extraction complete — concrete specs, nailing, steel connections, sheet list extracted
- **File:** `571 Paseo Miramar RTI Stamped Plans.pdf` (57 pages, 216MB)
- **Project:** HUNT RESIDENCE — Fire Rebuild, 571 Paseo Miramar, Pacific Palisades CA 90272
- **Structural engineer:** KOBE (pages 29–51)
- **Results:** `output/571_Paseo_Miramar_RTI_Stamped_Plans_results.json`
- **Key learnings:**
  - Raster pipeline works — real specs extracted from scanned plans
  - Dense soils notes pages (>8000 output tokens) fail silently — accepted limitation
  - Project info hallucination mitigated by targeted prompt instruction
  - `--rerun-pages` flag added for targeted re-runs without re-classification

### 3. Woodlane Court — All Plans ✅ COMPLETE
- [x] Run classification — 5 relevant pages
- [x] Extraction complete — 0 errors, ~$0.06
- **File:** `4248 Woodlane Court - All Plans.pdf` (60 pages, 144MB)
- **Project:** WLV 1 DEVELOPMENT RESIDENCE, 4248 WOODLANE COURT, WESTLAKE VILLAGE, CA 91362
- **SE:** JT Engineering Associates, Inc.
- **Result:** Architectural permit set only — no structural S sheets. T1 sheet confirms steel moment frame construction. 4 SMF CJP weld connection types extracted.
- **Fixes applied:**
  - Schedules → text routing (Vision was missing SE field by reading content instead of title block)
  - framing_details aggregation now pulls `connections` in addition to `hardware`
  - simpson_hardware filter: only items with `model` key included (prevents SMF weld descriptions from polluting hardware list)

### 4. LHERT SONG CD Bid Set ✅ COMPLETE
- [x] Run classification — 10 relevant pages (first run: 1 page, wrong — false positives)
- [x] Extraction complete — 0 errors, 2.0 min, ~$0.28
- **File:** `2025_09-30 LHERT SONG CD Bid Set.pdf` (64 pages, 35MB)
- **Project:** Lhert-Song, 3333 Cabrillo Blvd, Los Angeles, CA 90066
- **SE:** Ashley & Vance Engineering Inc. (Sean Galbreath, SE #5653)
- **Result:** 70 framing connections (best yet), concrete/lumber specs, foundation footings + rebar
- **Fix applied:** Pattern 5 — anchors to `AV JOB:` title block marker. Pattern 1 was matching `CC66`, `CS14`, `HDU2` hardware callouts as false-positive sheet numbers (column-order reading puts them before the title block)

---

## Pipeline — Cross-Firm Fixes (after testing all PDFs)

- [ ] **Cover sheet index parser** — architectural pages (A-series) for Whaleon and others
  - Strategy: extract text from pages 1–3 → find `[sheet_no] [title]` pairs → build page map
- [ ] **Foundation `linear_feet`** — GPT-4o reads footing type/size but not plan dimensions
  - Possible fix: add targeted prompt asking model to read dimension strings from drawing
- [ ] **Raster PDF pipeline** — Paseo Miramar (zero extractable text)
  - Vision-only classification + extraction for all pages
- [ ] **Test complete S1 structural set** — validate foundation/framing quantity extraction

---

## Pipeline — Code State (test_pipeline.py)

Current logic as of Paseo Miramar classification run:
- `TEXT_HEAVY_MIN_CHARS = 2000` — pages with >2000 chars use text extraction (raised from 500)
- `VISION_ONLY_CATEGORIES = {"floor_framing", "roof_framing", "foundation"}`
- `wall_framing` uses text (A2 RCP pages)
- `framing_details`: text if >2000 chars (SVR/Zahn style), Vision if <2000 chars (Aram Ark style)
- Text extraction: `max_tokens=8000`
- Vision extraction: `max_tokens=8000`
- Pattern 3 (Aram Ark): `"...A.A. S-2.0 1/4"=1'-0" FOUNDATION PLAN"` at end of text
- Pattern 4 (BARAGHOUSH): `"A-4.1 REVISION CLOUD SCHEDULE"` at end of text
- Patterns 3+4 run before Pattern 1 to prevent false positives from drawing body labels
- `"A-"` added to SKIP_PREFIXES — BARAGHOUSH-style `A-X.Y` architectural sheets
- Sheet mappings: `S-1 → schedules`, `S-2 → None (by title)`, `S-3/S-4 → framing_details`
- **New script:** `test_pipeline_raster.py` — raster-only pipeline using batch thumbnail classification (4 pages/call, `detail:low`) + full-res Vision extraction

---

## App Build ✅ COMPLETE (2026-05-21) — PDF report fully verified + post-launch fixes (2026-05-22)

- [x] Set up project with Docker + docker-compose (`app/` dir, docker-compose.yml, Dockerfiles)
- [x] FastAPI backend skeleton (main.py, config.py, database.py, lifespan handler)
- [x] PostgreSQL schema + Alembic migrations (User, Project, JobEvent, AnalysisResult; migration 001)
- [x] JWT auth (PyJWT[crypto] + pwdlib/bcrypt; POST /api/auth/login; get_current_user dep)
- [x] PDF upload endpoint (POST /api/projects/upload; path traversal fix; list/get/delete)
- [x] Background processing with ProcessPoolExecutor (pipeline_worker in separate OS process)
- [x] SSE progress stream (GET /api/projects/{id}/stream; own session; explicit SELECT; token query param)
- [x] GPT-4o Vision extraction pipeline (classify/extract/aggregate/prompts ported to app/backend)
- [x] PDF report generation (reportlab black/yellow brand; GET /api/projects/{id}/report)
- [x] Next.js 14 frontend (black+yellow theme, TypeScript, Tailwind 3)
- [x] Login page, dashboard, upload page, progress page (SSE live feed), results page
- [x] Docker compose wiring (db:5432, backend:8037, frontend:3036)
- [x] End-to-end smoke test (LHERT SONG: 10 pages, 43 connections, 7.8K PDF report ✅)

**Implementation plan:** `docs/superpowers/plans/2026-05-21-web-app.md`
**App directory:** `app/` (backend + frontend + docker-compose.yml)
**To start:** `cd app && docker compose up -d` then run migrations with `docker compose exec backend python -m alembic upgrade head`
**Note:** No `/api/auth/register` — create users via `docker compose exec backend python -c "...create_user()..."`

---

## Design / Spec Docs

- [x] Architecture design spec → `docs/superpowers/specs/2026-05-20-ai-construction-estimator-design.md`
- [x] Pipeline findings → `docs/pipeline-findings.md`
- [x] Findings + feasibility report → `docs/findings-and-feasibility.md`
- [x] Implementation plan → `docs/superpowers/plans/2026-05-21-web-app.md` ✅

---

## Post-Launch Fixes ✅ (2026-05-22 / 2026-05-23)

- [x] `docker-compose.yml` healthcheck: `pg_isready -d postgres` — stops FATAL DB spam in logs
- [x] React hydration errors #418/#423 — removed inline `typeof window` guards in progress/results pages
- [x] `ProgressFeed.tsx` fallback port: `8000` → `8037`
- [x] `report_pdf_url` always exposed for done projects — removed `report_pdf_path` gate in `routers/projects.py`
- [x] `generator.py` string guard for `lumber_specs`, `concrete_specs`, `nailing_schedule` (SVR stores as plain strings)
- [x] `generator.py` hardware table: zero-qty filter + dedup by model name
- [x] `generator.py` framing connections: Paragraph wrapping for proper word-wrap, column widths fixed
- [x] `ResultsPanel.tsx` empty value display: `[]`/`{}` → "None", arrays show "N items ▸" expandable
- [x] `generator.py` hardware dedup: normalise "Simpson " / "Simpson Strong-Tie " prefix so "Simpson H1" and "H1" merge into one row
- [x] `generator.py` empty section suppression: Foundation and Simpson Hardware headers only render when data exists (were always rendering even when empty)

## SVR 80% CD Set — Web App Run (2026-05-22)

- Uploaded via web app, processed correctly (~3 min)
- 55 hardware items, 95 framing connections, 45 nailing, 25 lumber, 17 concrete specs, 14 sheets ✅
- Foundation empty (0 footings, 0 rebar) — expected: 80% CD set, S1 foundation plans not finalized by SE
- This is a PDF gap, NOT a pipeline gap. 100% CD set will extract foundation data automatically.
- PDF report generates and downloads correctly (7 pages)

## Blocked / Waiting

- None — all known gaps resolved ✅

## ⚠️ CRITICAL GAP — Melvin's Full Requirements Not Met

V1 covers ~3 of 10 of Melvin's original requirements. Full requirements documented in `memory/melvin_requirements.md`.

**What Melvin asked for that is NOT built:**
- [ ] Framing lumber quantities — linear feet, piece counts (requires geometry reading from framing plans)
- [ ] Sheathing quantities — sheet counts (requires area calculation from floor/roof plans)
- [ ] Concrete yardage — CY (requires footing LF × cross-section, currently 0 on all PDFs)
- [ ] Rebar quantities — LF and piece counts (grade/spacing extracted but not quantities)
- [ ] Waste factors — field in schema always empty
- [ ] Procurement-ready material list — requires complete takeoff first
- [ ] Labor estimate — not in PDFs, must be calculated from quantities + rate sheet
- [ ] Equipment costs — not in PDFs, must be calculated
- [ ] Suggested construction schedule — derived output, not built

**What IS built (V1):**
- [x] Simpson hardware list (model + qty)
- [x] Lumber species/grade/design values (specs only, not quantities)
- [x] Foundation specs (PSI, rebar grade/spacing — not quantities)
- [x] Nailing schedule
- [x] Framing connection details
- [x] Project info, sheet list, SE

---

## Completed Tasks

- [x] Register endpoint for self-service user creation ✅ (2026-05-22) — `POST /api/auth/register` with invite code (`REGISTER_SECRET` in `.env`, default `melvin2026`). Register page at `/register`. Login page has "Need an account?" link.
- [x] ~~**Fix project info extraction**~~ — ✅ confirmed NOT broken. Data correctly extracted at `raw_json["project"]`. Earlier diagnosis used wrong lookup path. See `docs/pipeline-findings.md` Section 10.

## Remaining V2 Work

- [x] **Raster PDF support ✅ (superseded by Vision-first 2026-05-25):** Was Phase 1.5. `raster.py` deleted — Vision-first classification in `classify.py` handles raster and digital PDFs identically. Paseo Miramar: 31 relevant pages, 61 hardware, 160 connections extracted.
- [x] **Step 1 — Restructure ✅ (2026-05-25):** `app/backend/scripts/test_pdf.py` imports from `app.pipeline.runner` directly. Old `scripts/test_pipeline/` deleted. One codebase, no drift.

- [x] **Step 2 — Vision-first classification ✅ (2026-05-25):** `classify.py` replaced with Vision thumbnail classification (gpt-4o-mini, 4 pages/batch, detail:low). Firm-agnostic, handles mixed PDFs and any page ordering. `raster.py` deleted. Two-signal text cross-check prevents schedule page misclassification.

- [x] **aggregate.py most-common fix ✅ (2026-05-25):** Project name/address/SE now use most-common value across all pages. Fixes LHERT-SONG returning wrong address from early-page outliers.

- [ ] **GPT-4o Vision refusal handling (known limitation — not yet fixed):**
  - ~5-8% of Vision extraction pages return a refusal
  - Confirmed across all PDFs: Whaleon (3), Woodlane (7), LHERT SONG (4-5), SVR (3-4), Paseo (5)
  - Current behaviour: page silently skipped, `parse_error: True` in `_pages`
  - Proper fix: one retry per refused page with simplified prompt targeted at the category
  - Do NOT add a generic fallback — tune prompts per category
  - Low priority: refused pages are dense graphical drawings that return mostly zeros anyway

## Session 2026-06-08 — Keys received, next phase planned

- [x] **Melvin's API keys received and deployed ✅ (2026-06-08)**
  - OpenAI key: switched from dev key to Melvin's key (costs now bill to him)
  - Gemini key: added to `.env` + `docker-compose.yml` (`GOOGLE_API_KEY`)
  - Both keys confirmed live in running container
  - NOTE: Melvin should rotate both keys — they were sent over plain chat

- [x] **Gemini integration for Vision extraction ✅ (2026-06-08)**
  - `google-generativeai==0.8.5` added to requirements.txt, Docker image rebuilt
  - `GOOGLE_API_KEY` added to `config.py`, `docker-compose.yml`, `.env`
  - `extract_vision_gemini()` added to `extract.py` using `gemini-2.5-flash`
  - `GEMINI_CATEGORIES = {foundation, floor_framing, roof_framing}` in `runner.py`
  - Foundation/framing plan pages now route to Gemini, all other pages unchanged
  - `test_pdf.py` updated: `override=True` on dotenv, passes `google_api_key`
  - Whaleon validated: hardware 32→36, connections 46→53, 5 Gemini pages
  - Gemini extracts: hold_downs with qty, footing types P1-P4, rebar piece counts, anchor bolts

- [x] **PDF report quality improvements ✅ (2026-06-08)**
  - Footer on every page: company name (left) · generated date (centre) · page number (right) · yellow rule
  - Summary block under project header: "X hardware · X connections · X pages analyzed"
  - Header font 22→16pt (was wrapping to 2 lines)
  - New sections: Floor Framing Joists, Floor Framing Beams, Wall Framing, Roof Framing Rafters, Ridge Beam, Anchor Bolts
  - Filtered generic hardware names (Nails, Bolts, Strong-Tie, Holdown, etc.) from hardware table
  - Filtered blank connection rows (no hardware + no lumber sizes) from connections table
  - `_std_table()` helper refactored to remove repeated TableStyle code

- [x] **Frontend ResultsPanel improvements ✅ (2026-06-08)**
  - `_pages` hidden from results view (was showing "35 items" of internal debug data)
  - Sheet list: `S0.1 — Structural Notes` instead of raw JSON
  - Hardware: `HDU4 ×10` instead of raw JSON
  - Connections: show description field directly

- [x] **Vision refusal retry ✅ (2026-06-08)**
  - `is_refusal()` + `RETRY_PROMPTS` in `prompts.py` — 15 refusal phrases detected
  - Both `extract_vision()` (GPT-4o) and `extract_vision_gemini()` retry once on refusal
  - Retry prompt is short + annotation-focused per category
  - Whaleon: 2-3 errors → 0 errors. Refusal pages now recover data.

## Session 2026-06-09 — Phase 2 LF extraction investigation

- [x] **Gemini dimension extraction attempt ✅ (investigated, partially works)**
  - Added `DIMENSION_PROMPTS` in `prompts.py` — short focused prompts asking for scale + LF
  - Added `extract_dimensions_gemini()` in `extract.py` — separate second Gemini call on Gemini pages
  - Added `estimated`/`drawing_scale` fields to foundation/floor_framing/wall_framing/roof_framing in aggregate.py
  - Added `" *"` suffix on estimated columns in PDF report + verification note
  - **Result: Gemini reads drawing scale correctly (1/4"=1'-0") but returns 0 for all LF fields**
  - **Root cause: dimension callouts on CAD PDFs are vector-rendered graphical text — not in PDF text layer, not readable by Gemini's spatial reasoning**
  - The dimension architecture (separate pass, estimated flag, PDF display) is complete and correct

- [x] **PyMuPDF vector extraction investigation ✅ (investigated, not viable for these PDFs)**
  - `pymupdf` installed in venv
  - Tested on Whaleon p68 (foundation plan): 30,712 stroke paths, 107,439 line segments, 1,240 long lines
  - ALL lines are black (0,0,0) — can't filter by color to isolate footing lines
  - Dimension text NOT in PDF text layer (only 102 words on page, all title block)
  - Too many undifferentiated lines to reliably identify footing perimeter without CAD layer info
  - **Not viable for these specific CAD-generated PDFs without DXF/layer access**

- [x] **PaddleOCR + full LF pipeline ✅ (2026-06-09)**
  - Docker backend is `python:3.11-slim` → PaddleOCR works in Docker ✅
  - `app/backend/app/pipeline/ocr.py` — PaddleOCR module (tiled rendering, dedup, feet-inches parsing, footing filter, graceful fallback)
  - `scripts/ocr/extract_lf.py` — standalone CLI for testing (Python 3.11 venv/melvin311)
  - `aggregate.py inject_lf_data()` — distributes LF to footing types, calculates CY from LF × avg footing cross-section
  - `runner.py pipeline_worker` — calls OCR after main extraction, injects LF data
  - `requirements.txt` + `Dockerfile` — PaddleOCR 3.3.0 + PaddlePaddle 3.2.0 + pymupdf + libgl1
  - Docker image rebuilt and verified: `PaddleOCR available: True` ✅
  - PDF report already shows: LF* in footing table, CY* estimate, `" *"` estimated flag, verification note
  - Full run validated: 128.6 LF from Paseo Miramar p35/37/38, CY = 14.3 ✅

## Session 2026-06-12 — Web app test, PDF fixes, honest gap assessment

- [x] **classify.py prompt fix ✅ (2026-06-12)**
  - Added KEY VISUAL RULE: plan view pages (overhead building footprint) → foundation/floor_framing/roof_framing even with detail callouts
  - Result: Paseo Miramar p35/37/38 now correctly classified. 4 OCR-eligible pages found vs 0 before.

- [x] **End-to-end web app test ✅ (2026-06-12)**
  - Uploaded Paseo Miramar via localhost:3036
  - Pipeline ran: 34 relevant pages, 154 framing connections, 23 hardware items, GBM1/GBM2 footings, anchor bolts, PSL beams
  - OCR triggered (3 pages) but returned {} due to Docker libpaddle.so conflict
  - PDF generated and downloaded — 9 pages, all sections rendering

- [x] **PDF report: full-width tables + remove sheet list ✅ (2026-06-12)**
  - All tables now sum to 7.0" (usable page width) — hardware, footing, rebar, anchor bolts, framing sections
  - Sheet list removed from PDF (was 9 pages of S1-S100 in Paseo set, not useful in print)
  - PDF cache cleared, generator deployed to container

- [x] **Docker OCR — libgomp1 was the root cause ✅ (2026-06-12)**
  - Real error was `libgomp.so.1: cannot open shared object file` — OpenMP not in python:3.11-slim
  - Added `libgomp1` to apt-get install in Dockerfile
  - Pinned `python:3.11.0-slim` + pip constraints to prevent paddlepaddle version conflict
  - PaddleOCR now loads in Docker: `OCR instance: PaddleOCR, Works: True`
  - Full test: Paseo Miramar LF = 128.6 ft, CY = 10.7 ✅ showing in PDF report

- [x] **Summary count bug ✅ (2026-06-12)**
  - Fixed: `hw_count` now checks `qty_mentioned` as fallback — shows "45 hardware items" correctly

- [x] **Beam table bloat ✅ (2026-06-12)**
  - Fixed: joists/beams/rafters pre-filtered to only rows with at least one non-zero numeric value

- [ ] **Hardware table: "OHAGIN ROOF VENT" and generic items**
  - "OHAGIN ROOF VENT" is not structural hardware — should be in non-Simpson blocklist
  - "SIMPSON CMSTC16" etc — normalizer strips "Simpson " but not "SIMPSON " (uppercase)
  - Fix: add uppercase prefix normalization + "OHAGIN", "ROOF VENT" to GENERIC blocklist

## Current honest gap assessment (2026-06-12)

**Fully done:**
- Simpson hardware list (models + quantities) ✅
- Lumber specifications (species, grade, design values) ✅
- Concrete PSI specs ✅
- Rebar grade/spacing ✅
- Foundation specs (footing types + dimensions, anchor bolts, hold-downs) ✅
- Nailing schedules ✅
- Framing connection details ✅
- Floor/wall/roof framing sections in PDF (sizes, spacing, spans) ✅
- Web app end-to-end (upload → process → PDF download) ✅
- PDF branding, footer, page numbers ✅

**Partially done (quantities = 0 or partial):**
- Footing LF — works via test script on scanned PDFs only; 0 on CAD PDFs and 0 in web app (Docker OCR)
- Concrete CY — calculated when LF > 0; 0 everywhere in web app
- Rebar piece counts — extracted correctly; LF still 0
- Joist/beam spans extracted; piece counts and LF = 0

**Not built:**
- Sheathing sheet counts
- Procurement-ready material list
- Waste factors
- Labor estimates (Phase 3 — needs RSMeans)
- Equipment costs (Phase 3)
- Construction schedule (Phase 3)

## Session 2026-06-13 — Melvin's procurement list received (CRITICAL)

- [x] **Received Ganahl Lumber estimate #618017 ✅ (2026-06-13)**
  - Job: LHERT-SONG (3333 Cabrillo Blvd) | Total: $125,665.15
  - This is the GOLD STANDARD for what Phase 2 output must produce
  - Saved to memory/procurement_format.md — read before every Phase 2 session

**Key findings from the real order:**

- **Format**: Qty | Size | Length | Grade | Board Footage | Price | Amount
- **Organized by construction phase**: Material → 1st Floor → 2nd Floor → Ceiling (NOT by data type like our current report)
- **Simpson hardware quantities**: LUS210=410pcs, HDU4=27pcs, HDU8=19pcs, A35=500pcs, LUS28=200pcs, CMST12=10pcs, DTT2Z=10pcs, HGA10KT=30pcs — our extraction captures the RIGHT models but undercounts quantities
- **Lumber counts we don't have**: 195 pcs 2x6x10, 80 pcs 2x6x12, 300 ITS2.06 I-joist hangers, etc.
- **TJI I-joists**: 300+ pieces of 11-7/8" TJI-210/230 — not extracted anywhere
- **Plywood**: 86 sheets 4x8 23/32 subfloor, 104 sheets 4x8 19/32 sheathing — not calculated
- **Fasteners**: foundation bolts, wedge anchors, all-thread rods, nails — not in scope

**What this tells us about Phase 2 priority:**
1. Lumber piece counts by size/length/floor — highest value
2. Plywood/sheathing sheet counts — second priority
3. Reorganize output BY FLOOR (not by type)
4. Hardware quantities are directionally right but need improvement

## Phase 2 Plan (from docs/PLAN.md)

- [x] **Priority 1 — Hardware schedule extraction ✅ (2026-06-13)**
  - OCR callout counting from plan pages: CMST12×4, ST6236×6, HDU11×1 etc.
  - Fast low-res pass (0.7x, ~5s/page) for hardware counting
  - Full tiled pass (1.5x) for LF extraction
  - Both wired into pipeline_worker + test_pdf.py (module import + subprocess fallback)

- [x] **Priority 2 — Phase-based output reorganization ✅ (2026-06-13)**
  - `hardware_by_phase` dict in aggregate.py + _phase_for_model() heuristics
  - Render-time redistribution in generator.py (_redistribute_phases, _hw_phase)
  - Works on cached results too — no re-run needed
  - PDF now shows: Foundation / Floor Framing / Wall Framing / Roof Framing / General
  - Generic items filtered (OHAGIN ROOF VENT, Nails, HSS, etc.)
  - Old redundant Simpson Hardware Schedule hidden when phase section present
  - Validated: estimate (23) — HDU foundation, LUS floor, CMST wall, H1/H2.5A roof ✅
  - Remaining: B1/W1/S1/AB123 uncertain codes — ask Melvin to verify

- [ ] **Priority 1 — Hardware schedule extraction** (HIGH VALUE, START HERE)
  - Read hold-down + strap + joist hanger SCHEDULE TABLES from plan pages via OCR
  - Evidence: Paseo p35 has GRADE BEAM SCHEDULE with HDU4×13, HDU8×14 — readable
  - This is why real order has HDU4=13 but we extract ~3 (we read callouts, not schedules)
  - Files: ocr.py (schedule table parser), aggregate.py (merge schedule + Gemini hardware)

- [x] **Priority 2 — Phase-based output reorganization ✅ (see above)**

- [ ] **Priority 3 — Quantity estimation module (NEXT)**
  - Use extracted specs (stud size/spacing, joist spacing) + total_sqft → estimated piece counts
  - Standard CA residential factors: studs per LF wall, joists per sqft floor, plywood sheets
  - New file: app/pipeline/quantities.py
  - Mark all as estimated: true, organized by phase to match Ganahl format
  - Reference: memory/procurement_format.md (Ganahl EST618017 gold standard)

## Current State — 2026-06-14 (post estimate 25 validation)

### What's working in production
- Hardware Schedule by Phase: Foundation/Floor/Wall/Roof/General all correct ✅
- Phase redistribution at render time (works for cached results) ✅
- Preliminary Quantities: 87 sheets subfloor vs real order 86 — essentially exact ✅
- OCR callout counting: CMST12×4, ST6236×6, HDU11×1 etc. from plan pages ✅
- LF + CY for scanned PDFs (Paseo Miramar: 128.6 ft) ✅
- PDF: footer, phase section, quantities section, 5 clean pages ✅

### Remaining — Short Term (code changes, no external dependency)

- [x] **#1 INDEPENDENT — Page 5 waste ✅ (2026-06-14)**
  - connections table TOPPADDING/BOTTOMPADDING 4→2pt; 5-page PDF → 4-page PDF

- [x] **#2 INDEPENDENT — Wall stud default fallback ✅ (2026-06-14)**
  - quantities.py: when Gemini doesn't return stud_size, default to 2x6@16" ext / 2x4@16" int
  - 472 exterior studs + 708 interior studs now generated for 2,509 sqft
  - Floor joist quantities still 0 (Gemini extracts joist sizes inconsistently)

- [x] **#3 INDEPENDENT — TJI prompt ✅ (2026-06-14)**
  - prompts.py floor_framing: added explicit TJI/I-joist instruction with model capture
  - Effect: next fresh run should return size="11-7/8 TJI-210" instead of generic "TJI"

- [x] **#4 INDEPENDENT — Foundation classification override ✅ (2026-06-14)**
  - classify.py: if text layer has FOUNDATION PLAN/FOOTING PLAN, override to foundation
  - Doesn't fire if already schedules or skip (schedule override takes precedence)

- [x] **#5 INDEPENDENT — B1/W1/S1 filter ✅ (2026-06-14)**
  - generator.py _is_real_model(): 2-char non-H codes filtered; H1/H2 still pass

- [ ] **#6 NEEDS MELVIN — Hardware quantities still low**
  - LUS210×12 extracted vs real order LUS210×380+
  - "TYP." connections repeated throughout plans not captured by callout counting
  - Solution requires plan digitization or Melvin confirming counts manually
  - Cannot fix without knowing plan density

- [ ] **#7 NEEDS MELVIN — B1/W1/S1/AB123/JH456/SP789 unknown codes**
  - Ask Melvin: are these real model numbers or placeholders?

- [ ] **#8 NEEDS MELVIN — CAD PDF LF = 0**
  - Whaleon, LHERT-SONG, SVR, Woodlane all show 0 LF (vector text not readable)
  - Options: DXF export from engineer, iBeam AI, tesseract OCR
  - Defer until Melvin confirms accuracy threshold

### Session 2026-06-15 — empty-result retry + 429 backoff + full run validation

- [x] **Empty-result retry ✅** — is_empty_result() in prompts.py; both Gemini + GPT-4o retry on {}
- [x] **Gemini 429 backoff ✅** — reads retry-after from error, sleeps, retries once
- [x] **TJI extraction confirmed ✅** — `11-7/8 TJI 210 @ 16" OC` extracted from LHERT SONG p59
- [x] **OCR timeout fix ✅** — raised from 900s → 1800s (12 pages × ~90s LF pass)
- [x] **total_sqft classification variance ✅ (2026-06-17)** — root cause: LHERT SONG p5 is an
  architectural notes sheet; "2420" on it is the job number, not sqft. Gemini misread it.
  Fix: schedules prompt now requires explicitly labeled area field. Quantities fall back to
  2,000 sqft default so wall/plywood estimates always compute regardless of sqft extraction.

**Hardware accuracy vs real Ganahl order (LHERT SONG):**
  CMST12: 43 vs 37 ✅close | CMST14: 33 vs 28 ✅close | LUS210: 0 vs 410 ❌
  HDU4: 2 vs 27 ❌ | A35: 4 vs 500 ❌ | DTT2Z: 1 vs 10 ❌
  p17/p19 are ARCHITECTURAL sheets (A-4.1a Letter Four) — no structural data, empty is correct
  S-2.1 = "Foundation and Basement Plans" — there is NO standalone 1F structural framing plan
  LUS210 = "TYP" callout on every joist — requires joist-grid counting, not text extraction
  A35 = similarly distributed as TYP throughout plans — same counting problem

### Gaps investigated (2026-06-14 LHERT SONG run)

- [x] **total_sqft = 0 on CAD PDFs — RESOLVED ✅ (2026-06-17)** — fixed with prompt guard + fallback
- [~] **Gemini silent empty on floor_framing pages** — p17/p19 are architectural sheets (A-4.1a),
  not structural. Empty result is CORRECT. p59 (S-2.2) extracts TJI successfully.
  Not a bug — architectural sheets have no structural data to extract.

## Session 2026-06-15 (afternoon) — Phase 3 Rate Sheet + Security Fix + Flow Testing

- [x] **Phase 3 rate sheet ✅** — DB model (rate_sheets), migration 002, GET/PUT /api/rates,
  cost_estimate.py (quantities × rates → line items), PDF cost section, /settings/rates UI,
  dashboard nav link. Validated: $21,671 estimate on mock LHERT SONG data.
- [x] **Security fix ✅** — REGISTER_SECRET not injected into Docker container; anyone could
  register. Fixed in docker-compose.yml. Wrong invite code now returns 403.
- [x] **Full flow test ✅** — All 8 routes verified, auth guard, rate isolation per user,
  cost section appears in live PDF download, empty rates → no cost section.
- [x] **Client update written** — 3-day breakdown sent to Melvin covering Phase 2 fixes,
  pipeline reliability, TJI extraction, rate sheet, and blocking items.

### Phase 3 — what's built vs remaining

**Built:**
- Rate sheet: storage, UI, API, PDF section ✅
- Labor cost estimate: quantities × user rates → line items + total ✅

## Session 2026-06-17 — Fixes 1a/1b/1c + Equipment Costs

- [x] **Fix 1a: total_sqft variance ✅** — prompt guard (no job numbers as sqft) + quantities
  fall back to 2,000 sqft so wall/plywood always compute. Structural title sheet phrases
  added to _SCHEDULE_PHRASES in classify.py.
- [x] **Fix 1b: hardware noise ✅** — _PHASE_GENERIC + _NON_STRUCTURAL_BRANDS prefix check +
  _GENERIC_SUBSTRINGS contains check. 18 noise items filtered, 16 real models pass.
- [x] **Fix 1c: cost inline on results page ✅** — GET /api/projects/{id}/cost-estimate endpoint;
  ResultsPanel fetches on mount and renders labor + equipment table. No PDF download needed.
  "Set your rate sheet" prompt with link shown when no rates configured.
- [x] **Equipment costs ✅** — concrete_pump_per_cy (× CY), crane_per_sqft (× sqft),
  scaffold_per_sqft (× wall area). 10-field rate sheet, two-section UI (Labor / Equipment).
  Response has labor_items/equip_items/labor_total/equip_total split.

### Phase 3 — what's built vs remaining

**Built ✅:**
- Rate sheet: DB, UI (Labor + Equipment sections), GET/PUT API
- Labor cost estimate: quantities × rates → line items
- Equipment cost estimate: derived quantities × rates
- Cost section in PDF report
- Cost inline on results page (no PDF download required)

**Remaining in Phase 3:**
- [x] Waste factors ✅ (2026-06-19) — Base → +Waste% → Order Qty visible in PDF. Lumber/plywood +10%, concrete +8%.
- [ ] Construction schedule — blocked on Melvin's production rates (hrs/unit)
- [ ] Full procurement list (Ganahl format) — blocked on lumber piece counts

### Remaining — independent code work
- "Corner Bead" still showing in General Hardware — minor, waiting for Melvin feedback before filtering
- Framing connections include architectural noise (Schluter, Pemko) — pre-existing, Melvin to flag

### Blocking Melvin from using today
1. Gemini key on free tier (20 req/day) — needs paid tier for production

### Most valuable next step
Get Melvin into the app (credentials sent), have him fill rate sheet and review estimate (25).
His feedback on hardware model accuracy > more engineering right now.

## Session 2026-06-17 (evening) — PDF Verification findings (estimate 26, Paseo Miramar)

PDF reviewed: estimate (26), Hunt Residence, 671 Radcliffe Ave, Pacific Palisades, CA 90272
6 pages, 34 hardware, 139 framing connections, $31,142 total estimate with industry rates.

### Bugs found

- [x] **"SIM. A35" filtered ✅** — added "sim." and "sim. " to _NON_STRUCTURAL_BRANDS
- [x] **"10d" nail sizes filtered ✅** — _NAIL_PATTERN regex added to _is_real_model()
- [x] **Wall sheathing now generated ✅** — has_walls uses effective_sqft; cost_estimate
  searches "wall sheathing" specifically; generator always calls estimate_quantities
- [x] **Floor joist dedup ✅** — dedup in aggregate.py (new runs) AND estimate_floor_framing
  (old cached data at render time), keyed by (size, spacing_in)
- [x] **Quantities note ✅** — shows "2,000 sqft" (effective sqft) not "0 sqft"

**Verified in estimate (28):** total $29,017.60 | wall sheathing 58 sheets | note "2,000 sqft"
| 10d/SIM. gone | floor joists 4→3 rows on next download

### Needs Melvin confirmation (unknown codes in General)
AB123, LS456 — still appearing; AB6, JH456, SP789, BP3, PSS1 — from earlier runs

### estimate (30) — server run, Paseo Miramar (scanned PDF)
- Inline cost estimate on results page ✅ ($28,250.60, Melvin's rates)
- HUC210/HUC212/LSTA24/LSTA36 new models extracted and passing filter ✅
- Nailing schedule: 4 entries (was 0 in local runs — scanned Vision doing better)
- New noise found + fixed: Pipe Sleeve, Shock Box (sleeve+shock to _GENERIC_SUBSTRINGS)
- Remaining known gaps (scanned PDF): Architect/SE blank, Address city-only,
  Concrete PSI values missing, Total Area blank → all from Gap 1 (scanned schedules)

## Session 2026-06-17 (night) — estimate (29) server run + extended filter + full local test

**estimate (29) — server run, Hunt Residence, Paseo Miramar, fresh pipeline:**
- Total Area: 2,500 sqft ✅ | SE: Kobe Engineers ✅ (blank in local runs)
- LUS210 in Floor Framing ✅ | 3 unique joist rows ✅ | all 3 plywood types ✅
- No labor estimate (rates not configured on server — expected)

### New noise found in estimate (29) + full pipeline Whaleon run

- [x] **1/2" DIA. BOLTS ✅** — _DIGIT_START pattern (no Simpson model starts with digit)
- [x] **HSS1 ✅** — "hss" added to _GENERIC_SUBSTRINGS (HSS = steel section)
- [x] **JH1/JH2 ✅** — "jh" added to _NON_STRUCTURAL_BRANDS
- [x] **Redguard ✅** — waterproofing brand added to _NON_STRUCTURAL_BRANDS
- [x] **Stainless steel glazing clip ✅** — "glazing"+"stainless" in _GENERIC_SUBSTRINGS
- [x] **HUCQ/LUS/ABU/CMST/MSTC bare prefixes ✅** — added to _PHASE_GENERIC exact match
  (full models HUCQ410, LUS26, CMST12 etc unaffected — not exact matches)

**Filter validated: 47 test cases — 18 noise filtered, 29 real models pass**
**Full Whaleon pipeline run (0 errors, 25.8 min): hardware clean, 193.3 ft LF, cost $41,834**

### Server test results — estimates 30-35 (2026-06-18)

**Estimates verified:**
- Est 30: Paseo Miramar — LF 128.6ft ✅, hardware clean, cost $28,251
- Est 31: Whaleon run 1 — before fixes deployed, NDS/Zoeller/HUCQ series present
- Est 32: Woodlane Court run 1 — LF 738.4ft ✅, CY 140.6, SD81/4x screws noise
- Est 33: Whaleon run 2 — after fixes, very clean, LF 0 (pre-runner.py fix)
- Est 34: Whaleon run 3 — E8005 noise found, LF still 0
- Est 35: Woodlane run 2 — LF 738.4ft ✅, CY 76 (different footing types extracted),
  BILCO/Hanger Rod/Pipe Clamp/PVC noise fixed

**Filter now blocks** (tested against 20+ real models with no regressions):
NDS, Zoeller, BILCO, HUCQ series, SD8x SCREWS, E8005, Hanger Rod,
Pipe/PVC items — all filtered. H2.5A, HDU series, HUCQ410, LUS26, ABU88,
A325, H10A, MST48 all passing correctly.

**Unknown codes — message sent to Melvin:** AB123, EB456, EA456, LS456, AB6, SP789
**Woodlane LF question — sent to Melvin:** 738.4 ft, does that seem right?

**All 5 PDFs tested (2026-06-18):**
- Est 36: LHERT SONG — LF=76.8ft ✅ (scope fix confirmed), CMST12×43, CMST14×33, TJI 210, full lumber specs
- Est 37: SVR 80% CD Set — LF=77.7ft ✅, 40 hardware, 9-page report, solar panels/catalog codes filtered
- New noise filtered: MAXEON/SOL-ARK/DISCOVER HELIOS solar brands, #xxx catalog codes, GFI Receptacle
- BARAGHOUSH: not yet run (architectural only, expected: 0 structural data)

**Filter state (2026-06-18): tested against 22+ real models, all pass**

**Remaining work:**
- [ ] Deploy latest generator.py + ocr.py + runner.py to server (solar/#/Gap1 fixes)
- [ ] BARAGHOUSH negative test (optional)
- [x] Fix #4: OCR→text for scanned schedule pages ✅ (2026-06-19) — 15 nailing + 3 lumber from Paseo
- [x] Unknown codes AB123, EB456, EA456, LS456, AB6, SP789 filtered ✅ — Melvin confirmed not real (2026-06-19)
- [ ] Wait for Melvin: Woodlane LF validation, API billing, app testing feedback

---

## Research: Pipeline Gap Investigation (2026-06-17 night)

### Gap 1 — Scanned schedule pages extract 0 nailing/lumber

**Evidence:**
- Paseo Miramar (fully scanned PDF): 10 schedule pages classified, all method=vision
- All 10 pages returned empty for nailing_schedule and lumber_specs
- Only sqft was extracted (from title block pages via Vision)
- Aggregated: nailing=0, lumber=0

**Root cause:**
Vision extraction (GPT-4o) reads dense tabular schedule data from scanned images at 250 DPI
and misses entries. At this resolution a 9pt font row in a 50-row nailing schedule table
renders to ~31px tall. Vision models internally downsample images, making small structured
tables unreliable.

**Fix — OCR → text pipeline for scanned schedule pages:**
- Detect: category=schedules AND text_len=0 (no PDF text layer)
- Run PaddleOCR on the rendered page image → extract raw text string
- Feed text string to extract_text() (GPT-4o text extraction) — same quality as CAD
- Infrastructure already exists: PaddleOCR reads scanned text well (331 items on LHERT SONG
  structural page, 915 items on Paseo Miramar foundation page)
- Files to change: ocr.py (add extract_text_from_page()), runner.py (wire new path)
- Effort: Medium. Low risk — new code path for edge case only.

**Note:** CAD PDFs (LHERT SONG, Whaleon) have text layers on schedule pages so they use
text extraction already (method=text). This gap only affects fully scanned PDFs.

### Gap 2 — CAD LF = 0 (actually three sub-problems)

**Evidence from research:**
- OCR ran on p58 (S-2.1, Ashley & Vance structural foundation plan) alone → 76.8 ft, 331
  text items, hardware callouts (A35×3, LTP4×3, HDU4/8/14) — OCR WORKS on structural page
- Same run on p37 alone (A-9.0 architectural slab detail) → 100 items, 0 LF (correct)
- Pipeline-reported total for LHERT SONG: 903.8 ft — INCORRECT (see root cause 1)
- Pipeline ran OCR on 11-12 pages: foundation(3) + floor_framing(3) + roof_framing(5)

**Root cause 1 — OCR scope too broad (primary fix):**
Pipeline runs OCR on foundation + floor_framing + roof_framing pages combined.
Floor_framing and roof_framing pages have many dimension callouts (joist spans, room widths,
wall lengths) that match DIM_PATTERN and get summed as "footing LF".
The reported 903.8 ft for LHERT SONG was wall/room dimensions from framing plans, NOT
footing perimeter. The actual footing LF from p58 (S-2.1) alone is 76.8 ft.
Fix: scope LF OCR to foundation pages ONLY in runner.py. One line change.
  Change: category in ("foundation", "floor_framing", "roof_framing")
  To:     category == "foundation"

**Root cause 2 — Misclassified architectural detail sheets:**
LHERT SONG:
  p37 = A-9.0 (Letter Four, architectural) — "TYPICAL PATIO SLAB DETAIL", scale 3"=1'-0"
  p38 = A-9.1 (Letter Four, architectural) — "BASEMENT FOUNDATION DETAIL 01", scale 3"=1'-0"
  p58 = S-2.1 (Ashley & Vance, structural) — "FOUNDATION AND BASEMENT PLANS" ← correct
Vision classifies A-9.0/A-9.1 as "foundation" because they contain foundation-related
drawings. These are cross-section details, not plan views. The text override in classify.py
does not distinguish them from structural plans.
Fix: Add "DETAIL" exclusion to foundation text override — if sheet title contains "DETAIL"
(A-9.0, A-9.1, typical connection details) do not override to foundation.
  OR: require "PLAN" in the title for foundation text override.

**Root cause 3 — DIM_PATTERN format mismatch (secondary, per-SE-firm):**
p37/p38 return 100 OCR items but 0 dimension matches. These are detail sheets with small
dimensions (6", 1'-0", 3'-0" slab thicknesses) which match DIM_PATTERN but are correctly
filtered by _is_footing_run() as too small.
p58 (S-2.1) returns 76.8 ft from dimensions like 17'6", 11'0", 17'0", 12'0" — these ARE
footing dimensions and pass the filter.
No fix needed for this — the existing filter works correctly.

**Whaleon 193.3 ft note:**
Whaleon's 193.3 ft came from p68 (foundation) only (1 foundation page). This may include
wall/room dimensions too, but for a residential foundation plan 193 ft is plausible.
After scoping OCR to foundation-only, this number would be re-validated on next run.

**Fixes — priority order:**
- [x] **Fix 2a: scope OCR LF to foundation pages only** ✅ (2026-06-20) — done as part of the OCR-orchestration unification below (CLI was still on the broad scope).
- [ ] **Fix 2b (medium): exclude architectural detail sheets from foundation** — classify.py
- [ ] **Fix 1 (medium): OCR→text for scanned schedule pages** — ocr.py + runner.py

---

## Session 2026-06-20 — Analysis + extraction-accuracy fixes (branch `fix/extraction-accuracy-2026-06-20`)

**Full independent engineering analysis** in `docs/analysis-2026-06-20/` (00 README, 01 requirements, 02 findings/risks, 03 decisions, 04 open-questions, 05 method-improvements, 06 captured LHERT baseline vs Ganahl EST618017). Ground-truthed all 6 PDFs + the real $125k Ganahl order. Web-researched SOTA (table-structure OCR, vision/counting benchmarks).

**Captured baseline (LHERT, current code, CLI):** address WRONG (8004 Gonzaga), footing LF 903.8 (CLI scope bug), nailing 0, ~8 noise items in raw_json, sqft 0→2000 fallback. Concrete/lumber/Rule-5 flags GOOD (better than the stale committed JSONs — there is no reproducible baseline on disk; capture one in Docker before trusting results).

**Fixed + committed (spec → implement → commit, tests green, validated on real LHERT data):**
- [x] **OCR orchestration unified** → `runner.run_ocr_passes()` shared by CLI + web app. Footing-LF scoped to FOUNDATION pages only. LHERT **903.8 → 76.8 ft** ✅
- [x] **Hardware pass revived** → `inject_hardware_counts()` split from `inject_lf_data()` (combined version early-returned on LF==0, leaving the all-structural pass dead). LHERT now scans 21 pages; counts flagged `qty_source=ocr_callout` (still callout≠order-qty — geometry ceiling).
- [x] **Project address from title block** → `_resolve_project_field()` prefers pages carrying an SE. LHERT **8004 Gonzaga → 3333 Cabrillo** ✅
- [x] Fixed 2 stale `test_runner.py` assertions (classify rewrite leftovers). Added `tests/test_extraction_fixes.py` (7).

**Known stale (not this session's scope):** `tests/test_pipeline.py` imports `classify_page`/`extract_sheet_info` (deleted in vision-first rewrite) — needs a rewrite to the current API.

**Documented follow-ups (docs/analysis-2026-06-20/05):** sqft-fallback honesty, noise→data-layer allowlist, native JSON mode, ≥200 DPI tiling, PP-Structure table recognition (needs network for model download), model upgrade (Gemini-2.5-Pro/Claude), counting via YOLO+SAHI detection or specialist service (the only routes past the count ceiling).

---

## Session 2026-06-25 — client feedback shipped + detail-callout engine validated

**👉 NEXT SESSION START: read `docs/analysis-2026-06-20/RESUME-HERE.md` first.** (Switch to Sonnet; reserve Opus for hard design.)

**Melvin engaged 2026-06-23–25** (first feedback; funded Gemini key; asked "when ready?"). Scope locked: **takeoff-only, per-trade apps, no pricing/labor**; output Qty|Size|Length|Description; quantities are the point. Sent ~10 plans + ~8 supplier EST lists (`~/Downloads/`). Full notes: `docs/analysis-2026-06-20/07-melvin-meeting-2026-06-23.md`.

**Shipped/committed this session (master `badfe8a..de2ed24`, 11 commits):**
- [x] Takeoff-only report (pricing/labor removed; cost code dormant)
- [x] Foundation-only LF OCR + unified `run_ocr_passes`; native JSON mode; title-block address fix
- [x] Hardware cleaned at data layer (new `app/pipeline/hardware.py`; dedup/noise/zero-qty; `HDU11*`==`HDU11`)
- [x] Report crash hardening (LLM shape variance) — was 500-ing on new plans
- [x] Detail/ICC noise filter (`947c69a` — **NOT yet deployed**)
- **Deployed = `591cc7a`; master ahead by 2** (`947c69a` code needs redeploy + `de2ed24` docs). Deploy: push → server `git pull` + `docker compose build --no-cache backend frontend && up -d`.

**Detail-callout engine (Melvin's #1 ask) — feasibility PROVEN end-to-end** (`docs/analysis-2026-06-20/08-detail-callout-engine-design.md`). Multi-modal (CAD text-layer + raster vision/OCR). **Next build step (no API): text-layer callout detector**, validate on 8603 Rugby.

**Constraints:** Claude Code usage limit reached 2026-06-25 (Opus-1M high context — use Sonnet + fresh sessions; project OpenAI/Gemini budget is fine, runs NOT blocked); installs venv-only; rotate exposed GitHub PAT + 1-day security hardening (app is public); validate fresh runs (no reproducible baseline).

**Asks of Melvin:** full plan sets **incl. detail sheets**; **which EST pairs with which plan** (for scoring).

## 2026-11-11 — Coverage matrix across 7 real projects: which quantity gaps are structural vs. not

Ran `scripts/test_pipeline/coverage_matrix.py` (real pipeline, no shortcuts) against all 7 real local plan PDFs. **Confirmed structurally dead (0/7, not a bug):** `concrete_cubic_yards`, `anchor_bolts.qty`. **NOT structural — fixed by §21's posts/beams/rafters work, now measured working:** beams/posts/headers/hold-downs all get real counts on at least one project (Woodlane: 13/13 beams + 4/4 posts; SVR: 6 hold-downs). Evaluated (and rejected) a candidate prompt change that would vision-count individual beam/post marks to fill the remaining gap — this project's own prior hardware-counting benchmark (06-20 baseline) already showed that technique is 55-80x off on this firm's drawings; not adopted. Full matrix + verdict in `docs/pipeline-findings.md` §22.

**Correction (same day):** §22's "concrete_cubic_yards/hold-downs structurally dead" claim was wrong — that matrix only ran stage 1 of the pipeline. The real production worker runs 2 more stages (PaddleOCR footing-LF pass feeding an already-shipped CY formula; callout-engine hardware pass) that were never invoked. Re-ran the real full 3-stage pipeline (`scripts/test_pipeline/full_pipeline_run.py` + `full_coverage_matrix.py`) against all 7 PDFs: concrete CY now computes on 2/7 (LHERT SONG 7.1, Woodlane 131.2) and hold-down hardware (HDU/SSTB) shows up with real counts on all 7 via `hardware_by_phase["foundation"]` (which is what the order-list report actually reads). Confirmed this machinery is already live in production — two of Melvin's real recent projects already have real OCR-derived data in their stored `raw_json`. Only `anchor_bolts.qty` remains a confirmed genuine gap (0/7 even with the full pipeline). See `docs/pipeline-findings.md` §23.

**Second correction (same day) — this one matters more:** §22/§23 still understated the real problem by testing generic PDFs instead of Melvin's actual complained-about uploads. Checked his 2 real production projects directly (live DB + real source PDFs pulled off the VPS). Fenton's empty floor-framing is real document scope (slab-on-grade, no floor framing sheet — confirmed by reading the real sheet index) — not a bug. But **Lawson Residence (his newest upload, the one behind the "2%" complaint) has a real, confirmed, fixable bug:** its real foundation sheet (S-1, page 28) has a complete, readable Continuous Spread Footing Schedule (width+depth for every mark) and a Floor Framing Schedule (FJ-1/DJ-1/FG-1 joist+beam sizes) — exactly the data needed for concrete CY and floor framing — but production shows zero for both. Root cause: the page classifier tagged the *architectural* floor-plan page (12, no framing data at all) as category `floor_framing`, while the real foundation sheet with the embedded floor-framing schedule only got tagged `foundation`, so the floor-framing extraction prompt never ran on the page that actually has the data. This is a one-category-per-page assumption breaking on a legitimately combined foundation+floor-framing sheet — a real classification/extraction bug, not a vision-counting-reliability problem, and not covered by the "don't pursue vision-counting" conclusion in §22. See `docs/pipeline-findings.md` §24.

**Fixed and verified (same day):** `classify.py`/`runner.py` now detect the `"FLOOR FRAMING SCHEDULE"` phrase on a page and run the floor_framing extraction prompt on it too, alongside its primary category. Re-ran against the real Lawson Residence PDF: `floor_framing.joists`/`beams` now populate with the real FJ-1/DJ-1 (2x10 @ 16" O.C.) and FG-1 (4x10) values, and `foundation.footing_types` width/depth now match the real schedule table exactly. Confirmed zero regression risk on the other 6 real test PDFs (the trigger phrase appears in none of them). **Deployed and verified live (2026-11-12):** User pushed + pulled on the VPS; backend image rebuilt and container restarted (bare pull wasn't enough — image is baked, not bind-mounted) and confirmed the running container has the fix. Then verified end-to-end through the real app (not just a script): registered a test account, uploaded the real Lawson Residence PDF, waited out the full ~25-min pipeline run, and confirmed on the actual results page that `floor_framing.joists`/`beams` and the foundation footing schedule now populate correctly. See `docs/pipeline-findings.md` §25/§26.

**"Mislabeled beam" lead retracted after checking the real PDF/code:** the order-list's "4x10" under Wall Framing is `estimate_plywood()`'s generic, always-present wall-sheathing estimate (a 4ft×10ft plywood sheet), unrelated to the FG-1 beam — pure string coincidence, not a routing bug. The real beam is simply absent from the order list (not mislabeled): `estimate_beams()` requires a nonzero `qty_pieces`, which is still 0 for this beam — a pre-existing, deliberate, already-documented limitation (Rule 5 + the 06-20 baseline's vision-counting-reliability finding), not something today's fix introduced. No code change. See `docs/pipeline-findings.md` §26.

## 2026-11-14 — 8-project accuracy audit complete (`output/run/v1`); fix plan approved (user: no time/cost constraint)

All 8 of Melvin's real plan PDFs (LHERT SONG, SVR, Whaleon, Woodlane, Paseo Miramar, 3611 Locke Ave, 508 Via De La Paz, 2624 St George St) run through the real production pipeline and scored against Melvin's original 10-point requirement list. Full gap tables + code-grounded "why" sections per project in `output/run/v1/ACCURACY_REPORT.txt`. Full writeup of the 4 confirmed, highest-value findings: `docs/pipeline-findings.md` §37.

**Fix priority order approved by user** (full freedom on time/cost):
- [x] **#1 — done, same day.** St George hardware dedup bug fixed at the root (`hardware.py`'s shared `normalise_model()` extended with "SIMP."/hyphen handling; 2 regrown duplicate copies in `aggregate.py` and `generator.py` deleted) + A35-style cross-pipeline double-count reconciled (`extraction_confirmed_models()` added, used in `order_list.py` + `generator.py` to suppress the formula estimate when a real extracted count exists for the same model). Validated against the real St George and 508 Via De La Paz data that exposed both bugs. 5 new tests, full suite green. See `docs/pipeline-findings.md` §37. Not yet deployed.
- [x] **#2 — done, same day.** Root cause was NOT a detection failure: `gemini-flash-latest`'s internal "thinking" tokens silently ate the `max_output_tokens` budget (4000) before any visible JSON, truncating every callout-detection response mid-object on pages with many callouts (confirmed via `usage_metadata`: ~8000+ thinking tokens burned before output on real failing pages). Fixed by raising the budget (32768 for detection/resolve, 8192 for per-detail extraction — old SDK has no way to disable thinking directly). Validated live against the real Gemini API on all 3 affected projects' real pages (Paseo/Via De La Paz/St George all recovered real callout data) and ran the full engine end-to-end on 2 of them (Via De La Paz: 0→40 callout types, 8/8 details resolved; St George: 0→29 types, 29/29 resolved). **Caveat: does not close the #2-motivating hold-down undercount by itself** — this firm labels hold-downs directly rather than via detail-callout bubbles, so a different mechanism is still needed for that specific number. See `docs/pipeline-findings.md` §38.
- [x] **#3 — done, same day (but only partly closes the original finding).** The `extract_dimensions_gemini()` truncation lead was checked first and retracted — it actually succeeds (confirmed `total_joist_lf=750` on real 508 Via De La Paz data). The real root cause: `aggregate.py`'s `aggregate_results()` template never had a slot for `total_joist_lf`/`total_rafter_lf`/`ridge_lf`/`total_linear_feet`, so real, successfully-computed geometry totals were silently discarded every time (same bug class as the 2026-11-11 `posts`-dropping bug). Fixed: these 4 fields now flow through into `floor_framing`/`roof_framing`/`foundation`, surfaced in the report as new "Plan Totals" sections. 6 new tests, full suite green (260 passed). Validated against all 8 real projects' already-captured data: recovered real numbers for via_de_la_paz/st_george/lhert_song/whaleon; confirmed via a real regenerated report PDF. **Caveat: 4 of 8 projects still show 0** for these two specific fields even after the fix — the dimension pass itself returns nothing for them, a second, separate, not-yet-diagnosed issue (would need the same live-API diagnosis #2 got). See `docs/pipeline-findings.md` §39.
- [x] **#4 — done, same day (cost/risk flagged and resolved with user before shipping).** `classify.py` now synthesizes OCR text for any page with an empty native text layer (confirmed 57/57 empty on real Paseo Miramar), feeding the 3 safety nets real text instead of "". Real measured per-page OCR cost (170-250s, 1.5-2.7GB RSS/worker) meant naive "OCR every page" would add ~2.5-4 hrs to this file's already-77-min run, and naive full-core parallelism risked the same OOM-kill class already seen in production (§19) — flagged to user before implementing; user chose a hard cap of 2 workers over checking the production VPS's real headroom first. Validated against 8 real Paseo Miramar pages with a real OpenAI client + real 2-worker `ProcessPoolExecutor`: every page got real OCR'd text, and 2 of 8 pages were actually reclassified to "schedules" by `_apply_schedule_override` using that OCR text — concrete proof the fix works, not just that OCR ran. **Caveat: the 2-worker cap's measured benefit is mainly safety, not speed** — real timing (167s/page avg) suggests CPU contention between the 2 workers ate most of the theoretical 2x speedup; extrapolated full-file cost (~2.6 hrs) is not meaningfully better than running with no parallelism at all. 4 new/updated tests, full suite green (259 passed). See `docs/pipeline-findings.md` §40.

## 2026-11-16 — 508 Via De La Paz hold-down undercount (audit's §37 headline finding) — root-caused and fixed

User explicitly reprioritized after fixes #1-4: "time is not the issue, quality of app is" — directed to dig into whichever remaining audit gap mattered most for real output quality, chose the hold-down undercount over the floor/roof LF dimension-pass gap.

**Root cause:** this firm marks every hold-down with a pure vector icon (filled circle/arrow/diamond/asterisk, one shape per model) and writes the model name as text exactly once, in the sheet's own legend — never at the individual locations. Confirmed: native PDF text has only 1-2 mentions of each model; full-page Gemini vision counting (even told the legend's mapping) still only got 8/22 on the most common model.

**Fix:** new module `app/backend/app/pipeline/symbol_legend.py` — finds the legend, learns each row's own icon's exact vector signature (not hardcoded to this firm's shapes), scans the rest of the document for matches. Self-calibrating by design, not a one-firm special case: confirmed the same legend convention incidentally also exists on 2624 St George St.

**Validated against real ground truth** (Melvin's Ganahl order: HDU2×22/HDU4×8/HDU8×2/HDU11×4): got `21/7/2/4` — 2 of 4 exact, other 2 off by exactly 1 (one real congested-overlap miss on HDU4; HDU2's gap most likely a real ordered-vs-drawn buffer, not a detection miss — all 21 found were independently visually confirmed). 10-20× improvement over the prior 2/1/1/1. Wired into `runner.py`'s `run_ocr_passes()`; `inject_hardware_counts()`/`_merge_hardware()` gained a `source` param so these counts are tagged `qty_source: "pdf_symbol_vector"`, not mislabeled `"ocr_callout"`. 20 new tests (18 in `test_symbol_legend.py`, 2 in `test_extraction_fixes.py`), full suite green (279 passed). See `docs/pipeline-findings.md` §41.

## 2026-11-16 — Floor/roof LF dimension-pass gap (§39's leftover 4-of-8 projects): 3 separate causes found, only 1 fixable

- [x] **Cause #1 — fixed.** Gemini reads real span/spacing/width off the drawing but doesn't reliably self-compute the derived total (confirmed non-deterministic across 2 live calls on the same real page: one returned 0, the next computed it correctly). `extract.py`'s new `_fill_derived_lf_totals()` computes it ourselves (same formula quantities.py already uses as a fallback) whenever Gemini leaves the total 0 but the real inputs are present. 5 new tests, full suite green (284 passed).
- [x] **Cause #2 — fixed.** Woodlane p.18 (A5.1) was being classified "roof_framing" by Vision (an overhead architectural roof plan, zero structural content — vent calcs, tile specs) instead of excluded. New `_apply_architectural_roof_override()` in classify.py routes it to "skip" (sheet-number pattern or "ROOF PLAN" title phrase, never a false match on "ROOF FRAMING PLAN"). Also fixed the pre-existing architectural-sheet-number check (foundation's A-/A. override) to match the no-separator "A5.1" format it was silently missing. Validated both directions in one real `classify_pages()` run against the actual PDF: p.18 → "skip" (was "roof_framing"), p.32 (the real "UPPER ROOF FRAMING PLAN") stays "roof_framing", confirming no over-firing. 10 new tests, full suite green (294 passed). See `docs/pipeline-findings.md` §43.
- [x] **Cause #3 — built (user chose to invest rather than accept the gap).** Woodlane's real structural roof framing plan has no single overall span/width anywhere on the sheet — a genuine schema mismatch (one-rectangle assumption) with the building's real multi-plane geometry, not a bug. Tested live first: asking the whole sheet to enumerate sections found 1 of several real ones; splitting into 4 overlapping tiles and asking each found 4. Built `extract.py`'s `extract_dimensions_gemini_tiled()` — tried only when the primary single-span call comes back empty, sums each tile's own sections' LF via the same `_estimate_lf()` formula as cause #1, dedupes sections repeated across tile overlap (conservative: a false merge only undercounts, never double-counts). Validated end-to-end on the real Woodlane p.32 image: primary pass still correctly returns 0 (genuinely nothing to find), tiled fallback then returns a real `total_rafter_lf=494.2`. **Honest framing: recovers real partial data, not a complete solve** — 2 of 4 tiles on the one page tested found nothing, so this is better than zero, not guaranteed exhaustive. 18 new tests, full suite green (306 passed). See `docs/pipeline-findings.md` §44.

**Net effect:** all 3 causes behind the original "4 of 8 show 0" finding have real fixes now (#1, #2) or a real, measured mitigation (#3, not claimed complete). See `docs/pipeline-findings.md` §42-44.

## 2026-11-16 — Fresh end-to-end re-validation (508 Via De La Paz + Woodlane Court) found and fixed one more real bug

- [x] Ran the real, full production pipeline (`run_pipeline_sync` → `run_ocr_passes` → `run_callout_engine`) fresh (cache cleared, old results preserved as `*_baseline_pre_todays_fixes.json`) against both projects, to confirm every §37-44 fix works together before anything deploys. 508: confirmed `HDU2=21/HDU4=7/HDU8=2/HDU11=4` (all `pdf_symbol_vector`) and a real non-zero `total_joist_lf=411.7` through the actual pipeline, not just isolated function calls. Woodlane: confirmed real non-zero `total_joist_lf=393.2` and `total_rafter_lf=175.0` (both were 0 before today).
- [x] **Found + fixed a new bug in the process** (not part of §37-44, found only because this was a real full run, not a targeted test): one malformed detail crop during Woodlane's callout engine stage threw `"Crop exceeds page dimensions"`, uncaught, which discarded *all* 28 resolved details' hardware, not just the bad one — likely only surfaced now because fix #2 (§38) makes the engine resolve far more details than before. Fixed with per-detail exception isolation in `callout_extract.py` (same `_as_number()`-style defense-in-depth already used elsewhere). 1 new test (reproduces the exact failure deterministically), full suite green (307 passed). See `docs/pipeline-findings.md` §45.

## 2026-11-16 — Point 4 from the "what's remaining" review: sheathing quantities fixed (point 3 — labor/equipment/schedule — already resolved as a scope decision, not a bug)

- [x] **Sheathing (type/thickness, not sheet count) — fixed.** Confirmed via real text on 508 Via De La Paz p.4 ("FLOOR SHEATHING 3/4\" STRUCT. I PLYWOOD/OSB...") that a real, specific sheathing spec exists on real plans and was being thrown away — 4th instance this session of the same "aggregate.py template reserves the slot, merge code never fills it" bug, plus `floor_framing` didn't even have the schema slot at all, plus `quantities.py`'s `estimate_plywood()` never looked at any extracted sheathing data regardless. Fixed all 3: added the missing schema/merge/consumption wiring; sheet *count* deliberately stays sqft-area math (no real plan states a literal count — confirmed that part isn't a bug) but type/thickness now reflects the real spec when the plan states one. Validated end-to-end on the real 508 PDF: final report line now reads `"Subfloor (3/4\" STRUCT. I PLYWOOD/OSB, SPAN RATING 16/32)"` instead of the old generic default. `order_list.py`'s prefix-based routing confirmed unaffected. 9 new tests, full suite green (316 passed). See `docs/pipeline-findings.md` §46.
- [x] **Wall LF (exterior_lf/interior_lf) — fixed.** `runner.py`'s `GEMINI_CATEGORIES` never included `"wall_framing"`, so the existing `DIMENSION_PROMPTS["wall_framing"]` was never even called — fixed by decoupling the dimension-pass trigger from that set (primary extraction provider stays GPT-4o, untouched). Confirmed the same multi-plane-geometry issue as roof LF live on 508 Via De La Paz's real plan (0/0 from the single-shot call) — extended the already-built tiled fallback (§44) with a wall-segment-enumeration prompt + `_dedupe_wall_segments()`/`_sum_wall_segments()`. Validated end-to-end: same real page recovered `exterior_lf=7.2, interior_lf=62.2` instead of 0/0. **Honest caveat: likely still a real undercount**, not a complete solve — most wall segments don't carry a confidently-readable exterior/interior label + dimension pair. 8 new tests, full suite green (324 passed). See `docs/pipeline-findings.md` §47.
- [ ] **New bug, logged, not fixed: `wall_framing` misclassification.** Found while validating the wall-LF fix above. Whaleon Residence's real page 43 (sheet "A4-1.1 WALL SECTIONS", `(c) Anand Devarajan Architecture Inc.`) is classified `wall_framing` by Vision but is actually an *architectural vertical cross-section detail sheet* (roof-to-wall-to-foundation assembly cuts) — not an overhead structural plan at all. Confirmed by direct visual inspection (`pdftoppm`) of the real PDF page. Same bug class as the roof-plan misclassification already fixed in §43 (`_apply_architectural_roof_override()`) — Vision confuses an architectural sheet that happens to show "wall" content with the structural `wall_framing` category it visually resembles. No wrong *number* resulted this time only because both the primary dimension call and the tiled fallback correctly found nothing on the wrong page (Rule 5 saved us here) — but the page's real structural extraction (whatever Vision/GPT-4o pulled from it as "wall_framing" schedule data) is still presumably wrong/empty-but-silently-accepted, unverified. **Fix would mirror §43 exactly**: an architectural-sheet-number + title-phrase override (e.g. "WALL SECTIONS" title, or sheet numbers under an architectural firm's own A-series) routing to `"skip"`, analogous to `_apply_architectural_roof_override()`. Not started — needs its own investigation into what distinguishing signal (title phrase? sheet number pattern? firm-specific?) reliably separates this from a real wall/shear-wall framing plan, the same way `"ROOF PLAN"` vs `"ROOF FRAMING PLAN"` did for roofs. See `docs/pipeline-findings.md` §47.
- [x] **Anchor bolt qty (point #6) — fixed, same "derive from real LF + spacing" pattern already proven for A35/LTP4 shear-transfer clips.** Re-scanned all 8 audited projects first: `anchor_bolts.qty` is exactly 0 on every single one, with zero exceptions, while `size`/`spacing_in` are real on most — no real plan ever states a literal anchor-bolt total (same signature as §46's plywood sheet-count finding), and `quantities.py` never consumed the field downstream at all regardless. New `derive_anchor_bolt_qty()` in `aggregate.py` computes `qty = ceil(total_lf * 12 / spacing_in)` from `foundation.total_lf` (the real, already-trusted footing LF) whenever both real inputs are present and qty is still 0 — never overwrites a real extracted count, flags `estimated: true` per Rule 5. Wired into `run_ocr_passes()`, run last since PaddleOCR's own LF pass can still override `total_lf` after it. Report now shows "(est.)" on a derived qty. Validated against Woodlane's real committed data: `qty` went from `0` to `185` (738.4 LF @ 48" o.c.). **Honest caveat: only Woodlane has both real inputs simultaneously today** — the other 7 projects are each missing one of total_lf (pre-existing LF-extraction gap, 4 projects) or spacing_in (plan genuinely never states it, 3 projects); this fix makes the pipeline correctly *use* real data the moment both exist, it doesn't manufacture a number when the plan doesn't give enough to derive one. 4 new tests, full suite green (335 passed, 1 skipped — unrelated pre-existing `test_pipeline.py` collection error, not touched by this fix). See `docs/pipeline-findings.md` §48. Not yet deployed.
- [x] **`wall_framing` architectural-sheet misclassification (logged above) — fixed, same override pattern as §43's roof plan.** New `_apply_architectural_wall_section_override()` in `classify.py`: a page classified `wall_framing` with an architectural sheet number (e.g. "A4-1.1") or a "WALL SECTION" title phrase now routes to `"skip"`. Verified safe first: visually inspected the real Whaleon pages 43/44 (confirmed zero Simpson hardware/schedule content — "skip" is correct, not "framing_details") and 6 other real `wall_framing` pages across 3 projects to confirm no false-positive risk. **Honest finding: live re-classification (3 real GPT-4o-mini calls) no longer reproduces the original bug** — Whaleon p.43 now classifies `"framing_details"` directly every time, never `"wall_framing"`, so Vision's call is evidently non-deterministic across runs/model updates and the fix could not be proven end-to-end this round. Keeping it anyway as cheap, tested defense-in-depth for whenever Vision's answer does land on `wall_framing` again. 4 new tests, full suite green (339 passed, 1 skipped). See `docs/pipeline-findings.md` §49. Not yet deployed.
- [x] **2 real rendering bugs (+ 1 related fix) found via live VPS validation of §48/§49 — fixed.** Deployed §48/§49, then ran a REAL end-to-end validation: uploaded Woodlane Court through the actual deployed app, waited out the real ~51-min pipeline run, pulled the real generated PDFs via the API. Confirmed §48 live (`185 (est.)` anchor bolts) and §44 live (`505.9`/`175.0 ft` plan totals) — but found 2 new bugs in the PDFs themselves: (A) `estimate_plywood()` printed the real plan's thickness twice (`"3/4\" 3/4\" T&G STURD-I-FLOOR..."`) when the plan's own type/grade text already started with it; (B) neither `generator.py`'s plywood table nor `order_list_generator.py`'s DESCRIPTION column wrapped long text — it bled into neighboring columns, and on the order-list PDF this was a real, verified **content-loss** bug (`".../24)"` never rendered anywhere, silently truncated). Fixed all 3: `_sheathing_description()` dedup helper; dropped the redundant "Grade" column + wrapped Description in a `Paragraph` in both PDFs; found + fixed a 3rd bug surfaced by that fix itself — unescaped `&` breaks ReportLab's `Paragraph` XML parser (`"T&G"` → mangled) — fixed with `xml.sax.saxutils.escape`. Validated by regenerating both PDFs from the real stored Woodlane data: confirmed clean wrapping, no overlap, no clipping. 3 new tests, full suite green (342 passed, 1 skipped). See `docs/pipeline-findings.md` §50. Not yet deployed.
