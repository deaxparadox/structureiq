# DWG Quantities + Combined PDF+DWG Upload: Spec

## Goal

The DWG upload path (shipped 2026-11-02, see `2026-11-02-dwg-upload-holdown-takeoff-spec.md`)
only produces holdown counts — everything else on a DWG-only project
(`quantities.floor_framing/wall_framing/plywood`) is an empty stub. Recon on
the 2 real client DWG files (508 Via De La Paz, 2624 George St) found one
more quantity type DWG geometry can give exactly: **shear wall linear
footage**, via a dedicated `S-SHEAR-WALL` layer (same "clean dedicated layer"
pattern that made the holdown counter reliable). Nothing else is reliably
extractable from DWG geometry (see Out of Scope).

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
   sum `LWPOLYLINE` segment lengths on the `S-SHEAR-WALL` layer, convert to
   feet using the DXF header's `$INSUNITS` code. Exact, not estimated — same
   trust level as the holdown counter.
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
  layer mixes `LINE`/`HATCH`/`INSERT` (architectural double-wall traces,
  not a clean centerline-per-wall layer like `S-SHEAR-WALL`) — not
  validated as reliable this round. Revisit only if a future real file
  shows it's usable.
- **Adding a second file to an existing project after creation.** Only a
  single combined upload at project-creation time is supported. No
  "attach a DWG to this already-uploaded PDF project later" flow.
- **New SE firms' DWG layer-naming conventions.** `S-SHEAR-WALL` is
  verified against this firm's 2 files only — same caveat the holdown
  counter already carries. A new firm's DWG needs re-validation before
  trusting this number for it.
- **Unrecognized drawing units.** If `$INSUNITS` isn't in the known
  conversion table (inches, feet, mm, cm, meters), the function returns no
  LF number plus a warning rather than guessing a conversion factor — per
  CLAUDE.md rule 5, never return an unverified quantity as confirmed.

## Data contract

`analysis_results.raw_json`, DWG-sourced keys (added to existing shape):

```json
{
  "dwg_holdowns": [{"model": "HDU2", "qty": 22}],
  "dwg_shear_wall_lf": {"total_lf": 804.9, "segment_count": 41, "estimated": false},
  "quantities": {"...": "unchanged — PDF-sourced, empty stub on DWG-only projects"}
}
```

If `$INSUNITS` is unrecognized: `"dwg_shear_wall_lf": {"total_lf": null, "segment_count": 41, "estimated": false, "warning": "unrecognized drawing units (INSUNITS=<n>), cannot convert to feet"}`.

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
   produces exactly: 508 Via De La Paz → `804.9` LF / 41 segments; George
   St → `389.2` LF / 24 segments (both `$INSUNITS=1`, inches→feet). These
   are deterministic geometry sums — exact match required, not "close to."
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
