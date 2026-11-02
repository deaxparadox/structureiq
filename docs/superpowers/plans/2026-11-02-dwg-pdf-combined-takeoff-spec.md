# DWG Quantities + Combined PDF+DWG Upload: Spec

## Goal

The DWG upload path (shipped 2026-11-02, see `2026-11-02-dwg-upload-holdown-takeoff-spec.md`)
only produces holdown counts — everything else on a DWG-only project
(`quantities.floor_framing/wall_framing/plywood`) is an empty stub. Recon on
the 2 real client DWG files (508 Via De La Paz, 2624 George St) found one
more quantity type DWG geometry can give exactly: **shear wall linear
footage**, via the `SHEAR-TEXT1`/`SHEAR-TEXT2`/`SHEAR-TEXT3` block attributes
the engineer already places on the plan. Nothing else is reliably extractable
from DWG geometry (see Out of Scope).

**Revision 2026-11-02 (final whole-branch review):** the first implementation
of this summed `LWPOLYLINE` perimeters on a `S-SHEAR-WALL` layer. The final
review inspected the real DXFs directly and found every entity on that layer
is a closed, ~1.5"-wide rectangle (a wall drawn as an outline, not a
centerline) — summing all 4 sides of a rectangle returns roughly double the
wall's actual length (2×length + 2×width), and the original "805.0 LF"/
"389.2 LF" validation targets were themselves computed the same wrong way,
making the match circular, not a real check (same failure mode as the
2026-09-25 holdown-count mistake in `TODO.md`). Investigating further found a
much better real data source already sitting in these files: each
`SHEAR-TEXT1/2/3` block insert carries a `LEN` attribute
(`L=7'-0"`-style text) the engineer typed in directly — the real per-wall
length, needing no geometry inference, no `$INSUNITS` conversion (it's
already feet-inches text), and no "which edge is the real length" guesswork.
A `##` attribute on the same block also carries the shear-wall type number —
this is the same join key `melvin_requirements`/`pipeline_state` memory noted
on 2026-09-22 as existing but blocked on Melvin sending the schedule sheet;
it isn't used by this spec (only `LEN` is), but is worth remembering for that
blocked cross-reference if it's ever revisited. The spec below reflects this
corrected approach; the original geometry-based section is replaced, not
patched.

Since DWG will only ever cover 2 item types (holdowns, shear-wall LF) and
never the full takeoff Melvin asked for, a project should be able to take
**both** a PDF and a DWG at once — DWG's exact geometry numbers plus PDF's
Vision-estimated coverage of everything else, merged into one result,
instead of forcing a choice between exact-but-partial and
complete-but-estimated.

## Decisions (confirmed, not inferred)

- **Combined upload is in scope**, despite no specific Melvin request for it
  (unlike every other item in this project's TODO/memory history, which
  traces to something he actually asked for). Confirmed explicitly: Melvin
  is non-responsive for weeks at a time (see `TODO.md` 2026-10-13, 2026-11-02
  — "Melvin went quiet, so stopped waiting"), so proceeding on dev judgment
  rather than waiting for him to ask is the accepted mode here. Risk
  (a real `projects` table migration) accepted knowingly.
- **Partial failure = `done` + warning, not total failure.** If the DWG half
  of a combined upload fails (bad conversion, missing `S-SHEAR-WALL`/
  `HOLDOWN` layer) but the PDF half succeeds, or vice versa, the project
  finishes `done` with whichever half's data is real, plus a `dwg_warnings`
  (or equivalent) entry describing the failure — never discards a
  successful multi-minute PDF run over an unrelated DWG problem. This is a
  deliberate divergence from `pipeline_worker`/`dwg_pipeline_worker`'s
  existing single-file behavior (any exception → total `failed`, nothing
  saved) — that old behavior is unchanged for single-file uploads; it only
  changes for the new combined path.

## In scope

1. **Shear wall LF from DWG geometry** (`app/backend/app/pipeline/cad_dwg.py`):
   sum the parsed `LEN` attribute (format `L=F'-I"`, e.g. `L=7'-0"` → 7.0 ft)
   off every `SHEAR-TEXT1`/`SHEAR-TEXT2`/`SHEAR-TEXT3` block insert in the
   DXF. An insert whose `LEN` attribute is blank (seen tagged `##=HFX` on
   both real files — a different, non-length-bearing callout category, not
   an error) is excluded from the sum, not treated as 0 or as a failure.
   Exact, not estimated — same trust level as the holdown counter. No DXF
   unit conversion needed: `LEN` is already feet-inches text regardless of
   the drawing's `$INSUNITS`.
2. **Combined upload**: `/api/projects/upload` accepts either one file (PDF
   or DWG, today's behavior, unchanged) or exactly one PDF + one DWG in the
   same request. One project, one `analysis_results` row, one report.
3. **Schema change**: `projects` gets `pdf_path`/`pdf_filename` and
   `dwg_path`/`dwg_filename` (all nullable; at least one PDF or DWG pair
   must be set) via an Alembic migration, replacing the single
   `file_path`/`original_filename` columns. Existing rows backfilled by
   extension.
4. **Combined worker**: when both files are present, run the existing PDF
   pipeline (`run_pipeline_sync` + OCR + callout passes, unchanged) and the
   DWG geometry pass sequentially in one worker process, merge into one
   `raw_json`, write one result. DWG-only keys (`dwg_holdowns`,
   `dwg_shear_wall_lf`, `dwg_warnings`) never collide with PDF-only keys
   (`quantities`, `simpson_hardware`, etc.) — no field-level merge logic
   needed this round, just key union.

   **Each half's failure is caught independently**, not by one outer
   try/except around both: if the DWG pass raises, catch it there, append a
   `dwg_warnings` entry with the reason, and continue with the PDF half's
   result as-is (and vice versa if the PDF half fails but DWG succeeds —
   `raw_json` is then DWG-only-shaped plus a note that PDF analysis failed).
   The project only ends up `failed` (nothing saved) if *both* halves raise.
   This is a deliberate, scoped exception to the existing
   total-failure-on-any-exception pattern — see Decisions above.
   **Revision 2026-11-02 (final review):** when a combined upload's PDF half
   succeeds and already has its own hardware/quantity estimates (e.g.
   `simpson_hardware` HDU rows from Vision), and the DWG half also succeeds
   with `dwg_holdowns`, both are present — the report/results page must say
   which one a client should trust (the DWG-sourced exact count), not leave
   two different holdown numbers sitting side by side unlabeled.
5. **Report + upload UI**: a new report section for shear-wall LF (next to
   the existing holdown section); upload page accepts a PDF and/or a DWG in
   one submission, validates client-side that the two files aren't the same
   type.

## Out of scope (explicitly not building)

- **Joist/rafter piece counts, plywood/sheathing sheet counts from DWG
  geometry.** Confirmed infeasible on both real files: `JOIST`/`RAFTER`
  appear only 2-4 times each as sparse callout text (e.g. "2x10 JOIST @ 16"
  O.C."), `PLYWOOD`/`SHEATH` appear 0-1 times — the same "named once, never
  tagged per-instance" shape that already ruled out hangers/straps
  (`TODO.md` 2026-10-01/10-13). Getting real counts would need
  connection-geometry inference, a materially bigger project. These stay
  PDF/Vision-estimated only, unchanged.
- **General (non-shear) wall framing LF** from the `WALLS` layer. That
  layer mixes `LINE`/`HATCH`/`INSERT` (architectural double-wall traces, not
  individually length-tagged like the `SHEAR-TEXT*` blocks) — not validated
  as reliable this round. Revisit only if a future real file shows it's
  usable.
- **Adding a second file to an existing project after creation.** Only a
  single combined upload at project-creation time is supported. No
  "attach a DWG to this already-uploaded PDF project later" flow.
- **New SE firms' DWG layer/block-naming conventions.** `SHEAR-TEXT1/2/3`
  with a `LEN` attribute is verified against this firm's 2 files only — same
  caveat the holdown counter already carries. A new firm's DWG needs
  re-validation before trusting this number for it.
- **Identifying what the `##=HFX` callout category means.** It's excluded
  from the LF total because it has no `LEN` value to sum (not because its
  meaning is known) — correct by construction, not because this spec
  investigated what HFX itself represents.
- **The `##` type-number attribute on `SHEAR-TEXT*` blocks.** Present and
  parseable, matches the join key `melvin_requirements` memory identified on
  2026-09-22 for the still-blocked wall-type→hardware schedule
  cross-reference — not used by this spec (only `LEN` is read), noted here
  only so a future session doesn't have to rediscover it.
- **Malformed `LEN` text this spec's test files don't exercise.** The 2 real
  files only produced the `L=F'-I"` format (plus the no-value `HFX` case);
  any other malformed text is handled by the implementation's parse
  function returning "unparseable" (excluded + logged), per CLAUDE.md rule
  5, but isn't separately validated against a third real-world example.

## Data contract

`analysis_results.raw_json`, DWG-sourced keys (added to existing shape):

```json
{
  "dwg_holdowns": [{"model": "HDU2", "qty": 22}],
  "dwg_shear_wall_lf": {"total_lf": 323.8, "segment_count": 34, "estimated": false},
  "quantities": {"...": "unchanged — PDF-sourced, empty stub on DWG-only projects"}
}
```

`segment_count` counts only the `SHEAR-TEXT*` inserts whose `LEN` was actually parsed and summed (not the total insert count including `HFX`-tagged ones). If every insert's `LEN` is blank or unparseable: `"dwg_shear_wall_lf": {"total_lf": null, "segment_count": 0, "estimated": false, "warning": "no parseable SHEAR-TEXT LEN values found"}`.

A combined-upload project's `raw_json` is the PDF pipeline's normal output
dict with `dwg_holdowns`, `dwg_shear_wall_lf`, and (if present)
`dwg_warnings` added as extra top-level keys — no existing PDF-path key is
touched or renamed.

`projects` table (replaces `file_path`/`original_filename`):

```
pdf_path          String, nullable
pdf_filename      String, nullable
dwg_path          String, nullable
dwg_filename      String, nullable
-- constraint: at least one (pdf_path, dwg_path) pair must be non-null
```

`ProjectOut` schema: `original_filename` → `pdf_filename` + `dwg_filename`
(both optional in the response; frontend shows whichever are present).

## Acceptance criteria

1. `analyze_shear_wall_lf()` (or equivalent) run against the real DXF files
   produces exactly: 508 Via De La Paz → `323.8` LF / `34` segments (16 of
   the 50 `SHEAR-TEXT*` inserts are `##=HFX` with no `LEN`, excluded);
   George St → `189.5` LF / `24` segments (2 of 26 are `##=HFX`, excluded).
   These are deterministic sums of real engineer-authored text — exact match
   required, not "close to."
2. Uploading only a DWG still works exactly as before (holdowns +
   now also `dwg_shear_wall_lf`); uploading only a PDF is byte-for-byte
   unchanged in behavior and output.
3. Uploading one real PDF + the matching real DWG for the same project in
   one request produces a `done` project whose `raw_json` contains both the
   PDF pipeline's normal keys (`simpson_hardware`, `quantities`, etc., not
   empty stubs) AND `dwg_holdowns` + `dwg_shear_wall_lf` with the same exact
   numbers as the DWG-only case.
4. Uploading two files of the same extension (two PDFs, or two DWGs) is
   rejected with a clear 400 error, not silently using one and dropping the
   other.
5. The existing Alembic migration history still applies cleanly to a fresh
   DB, and the new migration correctly backfills `pdf_path`/`dwg_path` from
   existing rows' `file_path`+extension on a DB that already has rows (test
   against a copy of the DB state from before this migration, not just a
   fresh `upgrade head`).
6. Full existing test suite (PDF path, DWG path) passes unmodified except
   for fixtures that directly reference the renamed `file_path`/
   `original_filename` columns.
7. A combined upload where the DWG half fails (e.g. a corrupt DWG) but the
   PDF half succeeds finishes `done` with full PDF results plus a
   `dwg_warnings` entry — not `failed`. The reverse (PDF fails, DWG
   succeeds) finishes `done` with DWG-only results plus an equivalent PDF
   failure note. Only both-halves-failing produces `failed`.
8. A combined upload where both halves succeed and the PDF half's own
   `simpson_hardware`/hardware estimate includes an HDU (holdown) row shows,
   on the report and the results page, a visible note that the DWG-sourced
   `dwg_holdowns` count is the one to trust — never two unlabeled,
   potentially different holdown numbers with no indication which is exact.
