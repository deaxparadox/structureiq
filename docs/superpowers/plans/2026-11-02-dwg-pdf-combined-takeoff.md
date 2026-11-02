# DWG Quantities + Combined PDF+DWG Upload Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add exact shear-wall linear-footage extraction to the DWG geometry pipeline, and let a project accept both a PDF and a DWG in one upload — DWG's exact geometry (holdowns, shear-wall LF) merged with the PDF pipeline's Vision-estimated coverage of everything else.

**Architecture:** `cad_dwg.py` gains a second geometry extractor (shear-wall LF, same "clean dedicated layer" pattern as the existing holdown counter) sharing one DWG→DXF conversion. The `projects` table gains separate nullable `pdf_path`/`dwg_path` column pairs (replacing the single `file_path`/`original_filename`) so one project row can reference both files. A new `combined_pipeline_worker` runs the existing PDF pipeline and the DWG geometry pass independently, catching each half's exceptions separately so one failing never discards the other's result.

**Tech Stack:** Python/FastAPI/SQLAlchemy/Alembic (backend), ezdxf (DWG geometry), Next.js/TypeScript (frontend) — all already in use, no new dependencies.

**Spec:** `docs/superpowers/plans/2026-11-02-dwg-pdf-combined-takeoff-spec.md`

## Global Constraints

- Shear-wall geometry lives on the `S-SHEAR-WALL` DXF layer, as `LWPOLYLINE` entities only.
- Validation targets (exact, from the spec's recon): 508 Via De La Paz → `805.0` LF / `41` segments; 2624 George St → `389.2` LF / `24` segments (both `$INSUNITS=1`, inches).
- `$INSUNITS` codes handled: `1` (inches), `2` (feet), `4` (millimeters), `5` (centimeters), `6` (meters). An unmapped code returns `total_lf: null` + a `warning` — never a guessed conversion (CLAUDE.md rule 5).
- Combined-upload partial-failure semantics are non-negotiable, confirmed: one half failing → project `done` with the surviving half's data + a warning. Both halves failing → `failed`. This only changes behavior for the new combined path — existing single-file `pipeline_worker`/`dwg_pipeline_worker` total-failure behavior is unchanged.
- No DB-level `CHECK` constraint for "at least one file" — enforced only in the upload endpoint (the only code path that creates a project).
- Single combined upload request only. No "attach a second file to an existing project later" flow (out of scope per spec).
- Existing single-file PDF-only and DWG-only upload behavior must be functionally unchanged after the schema migration.

## Review Focus

1. Two files of the same extension in one upload request (two PDFs, or two DWGs) → reject with a clear 400, never silently use one and drop the other.
2. One half of a combined upload raises (bad DWG conversion, or an exception inside the PDF pipeline) while the other succeeds → project finishes `done` with the surviving half's data plus a warning describing the failure, never `failed`.
3. `$INSUNITS` code absent from the conversion table → `dwg_shear_wall_lf.total_lf` is `null` with a `warning` field, never a plausible-looking wrong number.
4. The Alembic migration runs against a DB that already has existing project rows (not a fresh `upgrade head`) → `pdf_path`/`dwg_path`/`pdf_filename`/`dwg_filename` are correctly backfilled by the old `original_filename`'s extension, no data loss.
5. Editing `dwg_worker.py`'s `raw_json` assembly a second time doesn't regress the already-shipped `dwg_warnings`/`_dwg_source` behavior for the undetermined-holdown-markers case.

---

### Task 1: Shear-wall linear footage from DWG geometry

**Files:**
- Modify: `app/backend/app/pipeline/cad_dwg.py`
- Modify: `app/backend/app/pipeline/dwg_worker.py`
- Modify: `app/backend/app/report/generator.py`
- Test: `app/backend/tests/test_cad_dwg.py`
- Test: `app/backend/tests/test_dwg_worker.py`
- Test: `app/backend/tests/test_report.py`

**Interfaces:**
- Produces: `cad_dwg.analyze_shear_wall_lf(doc) -> dict` — `{"total_lf": float | None, "segment_count": int, "estimated": False, "warning": str | None}`.
- Produces: `cad_dwg.analyze_dwg_quantities(dwg_path: str | Path, work_dir: str | Path) -> dict` — `{"holdowns": <count_holdown_markers() return>, "shear_wall": <analyze_shear_wall_lf() return>}`. Replaces `dwg_worker.py`'s direct use of `analyze_dwg_holdowns` so there's one DWG→DXF conversion per upload, not two. `analyze_dwg_holdowns` itself stays (still covered by its own tests) — `analyze_dwg_quantities` is the new single entry point workers use.
- Consumes (Task 3): `combined_pipeline_worker` will also call `analyze_dwg_quantities`.

- [ ] **Step 1: Write the failing tests for `analyze_shear_wall_lf`**

In `test_cad_dwg.py`, following the existing `_doc_with_shapes`-style synthetic-doc pattern:

```python
def _doc_with_shear_walls(segments, insunits=1):
    """segments: list of lists of (x, y) vertices, one LWPOLYLINE each, on S-SHEAR-WALL."""
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = insunits
    doc.layers.add("S-SHEAR-WALL")
    msp = doc.modelspace()
    for pts in segments:
        msp.add_lwpolyline(pts, dxfattribs={"layer": "S-SHEAR-WALL"})
    return doc

def test_shear_wall_lf_sums_segments_converted_to_feet():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    # two straight segments: 120in (10ft) and 240in (20ft)
    doc = _doc_with_shear_walls([[(0, 0), (120, 0)], [(0, 100), (240, 100)]], insunits=1)
    result = analyze_shear_wall_lf(doc)
    assert result == {"total_lf": 30.0, "segment_count": 2, "estimated": False, "warning": None}

def test_shear_wall_lf_ignores_other_layers():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_walls([[(0, 0), (120, 0)]], insunits=1)
    doc.modelspace().add_lwpolyline([(0, 0), (1200, 0)], dxfattribs={"layer": "WALLS"})
    result = analyze_shear_wall_lf(doc)
    assert result["segment_count"] == 1
    assert result["total_lf"] == 10.0

def test_shear_wall_lf_no_layer_entities_is_zero():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 1
    result = analyze_shear_wall_lf(doc)
    assert result == {"total_lf": 0.0, "segment_count": 0, "estimated": False, "warning": None}

def test_shear_wall_lf_unrecognized_insunits_warns_instead_of_guessing():
    from app.pipeline.cad_dwg import analyze_shear_wall_lf
    doc = _doc_with_shear_walls([[(0, 0), (120, 0)]], insunits=0)  # 0 = unitless/unspecified
    result = analyze_shear_wall_lf(doc)
    assert result["total_lf"] is None
    assert result["segment_count"] == 1
    assert "INSUNITS" in result["warning"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd app/backend && pytest tests/test_cad_dwg.py -k shear_wall -v`
Expected: FAIL with `ImportError` / `AttributeError: module has no attribute 'analyze_shear_wall_lf'`.

- [ ] **Step 3: Implement `analyze_shear_wall_lf` in `cad_dwg.py`**

Add a module-level `SHEAR_WALL_LAYER = "S-SHEAR-WALL"` and an `INSUNITS_TO_FEET` dict mapping `{1: 1/12, 2: 1.0, 4: 1/304.8, 5: 1/30.48, 6: 1/0.3048}`. For each `LWPOLYLINE` on that layer: get its vertices via `e.get_points("xy")`, sum consecutive-pair distances with `math.dist`, and if `e.closed` is true also include the distance from the last vertex back to the first. Sum all segments' lengths across the layer (native drawing units). Look up `doc.header.get("$INSUNITS")` once; if the code isn't in `INSUNITS_TO_FEET`, return `total_lf: None` and a `warning` naming the unrecognized code; otherwise multiply the native-unit sum by the looked-up factor and round to 1 decimal place (matching the spec's stated precision).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && pytest tests/test_cad_dwg.py -k shear_wall -v`
Expected: PASS

- [ ] **Step 5: Real-file validation (CLAUDE.md rule 4 — manual, not a pytest test)**

Run against the real committed DXF files (not pytest — these are large real files, same precedent as the original holdown counter's Task 7):

```bash
cd app/backend && source venv/bin/activate && python3 -c "
import ezdxf
from app.pipeline.cad_dwg import analyze_shear_wall_lf
for path in ['scripts/output/dwg/508 Via De La Paz---STRUCT ---FOR MELVIN.dxf',
             'scripts/output/dwg/2624 GEORGE ST---STRUCT---FOR MELVIN.dxf']:
    doc = ezdxf.readfile(path)
    print(path, analyze_shear_wall_lf(doc))
"
```

Expected: 508 → `{'total_lf': 805.0, 'segment_count': 41, ...}`; George St → `{'total_lf': 389.2, 'segment_count': 24, ...}` (per Global Constraints). If the numbers differ, stop and investigate before continuing — this is the real-data check that keeps the synthetic unit tests honest.

- [ ] **Step 6: Write the failing test for `analyze_dwg_quantities`**

```python
def test_analyze_dwg_quantities_converts_once_returns_both(tmp_path, monkeypatch):
    from app.pipeline import cad_dwg
    fake_doc = object()
    monkeypatch.setattr(cad_dwg, "dwg_to_dxf", lambda p, w: tmp_path / "f.dxf")
    monkeypatch.setattr(cad_dwg.ezdxf, "readfile", lambda p: fake_doc)
    monkeypatch.setattr(cad_dwg, "count_holdown_markers", lambda doc: {"by_model": {"HDU2": 1}, "total": 1, "layer": "HOLDOWN", "estimated": False})
    monkeypatch.setattr(cad_dwg, "analyze_shear_wall_lf", lambda doc: {"total_lf": 10.0, "segment_count": 1, "estimated": False, "warning": None})
    result = cad_dwg.analyze_dwg_quantities("fake.dwg", str(tmp_path))
    assert result == {
        "holdowns": {"by_model": {"HDU2": 1}, "total": 1, "layer": "HOLDOWN", "estimated": False},
        "shear_wall": {"total_lf": 10.0, "segment_count": 1, "estimated": False, "warning": None},
    }
```

- [ ] **Step 7: Run test to verify it fails, then implement `analyze_dwg_quantities`, then verify it passes**

Run: `pytest tests/test_cad_dwg.py -k analyze_dwg_quantities -v` before and after implementing (one `dwg_to_dxf` + `ezdxf.readfile` call, passing the same `doc` to both `count_holdown_markers` and `analyze_shear_wall_lf`).

- [ ] **Step 8: Update `dwg_worker.py` to use `analyze_dwg_quantities` and add `dwg_shear_wall_lf`**

Replace the `analyze_dwg_holdowns` import/call with `analyze_dwg_quantities`. Update `test_dwg_worker.py`'s `patch("app.pipeline.dwg_worker.analyze_dwg_holdowns")` calls to `patch("app.pipeline.dwg_worker.analyze_dwg_quantities")`, with mock return values shaped `{"holdowns": {...}, "shear_wall": {...}}` instead of the flat holdown dict. Add `raw_json["dwg_shear_wall_lf"] = result["shear_wall"]`. If `shear_wall["warning"]` is set, append it to the existing `dwg_warnings` list (creating it if absent) rather than overwriting any holdown-note warning already added — both can be true at once. Update each existing test's mock shape and add:

```python
def test_shear_wall_lf_added_alongside_holdowns(tmp_path):
    # mock analyze_dwg_quantities to return both holdowns and shear_wall,
    # assert raw_json["dwg_shear_wall_lf"] == the mocked shear_wall dict
```

- [ ] **Step 9: Run full DWG test file, verify all pass**

Run: `pytest tests/test_cad_dwg.py tests/test_dwg_worker.py -v`
Expected: PASS, including the pre-existing `test_undetermined_markers_surface_as_warning_not_silent_zero` (Review Focus item 5 — must still pass unmodified in behavior, only its mock's call target changed).

- [ ] **Step 10: Add a report section for shear-wall LF**

In `generator.py`, next to the existing `dwg_hw`/`dwg_warnings` block: read `data.get("dwg_shear_wall_lf")`; if its `total_lf` is not `None`, add a line under the "Holdown Takeoff (from DWG geometry)" section (or its own short section if cleaner given the existing layout) stating the exact LF, captioned as exact geometry, not an estimate — same captioning convention as the holdown table. Add `test_generate_report_renders_shear_wall_lf` to `test_report.py` following the existing `test_generate_report_renders_dwg_warnings_for_undetermined_markers` pattern.

- [ ] **Step 11: Commit**

```bash
git add app/backend/app/pipeline/cad_dwg.py app/backend/app/pipeline/dwg_worker.py app/backend/app/report/generator.py app/backend/tests/test_cad_dwg.py app/backend/tests/test_dwg_worker.py app/backend/tests/test_report.py
git commit -m "feat(dwg): extract exact shear-wall linear footage from S-SHEAR-WALL layer"
```

---

### Task 2: Schema migration — `pdf_path`/`dwg_path` replace `file_path`/`original_filename`

**Files:**
- Create: `app/backend/alembic/versions/003_dual_file_columns.py`
- Modify: `app/backend/app/models.py`
- Modify: `app/backend/app/schemas.py`
- Modify: `app/backend/app/routers/projects.py` (upload column-routing, delete cleanup)
- Modify: `app/backend/app/routers/report.py` (report cache path)
- Modify: `app/frontend/src/types/index.ts`
- Modify: `app/frontend/src/components/ProjectCard.tsx`
- Test: `app/backend/tests/test_projects.py`

**Interfaces:**
- Produces: `Project.pdf_path`, `Project.pdf_filename`, `Project.dwg_path`, `Project.dwg_filename` (all `str | None`) — replace `Project.file_path`/`Project.original_filename` everywhere in the backend.
- Produces: `ProjectOut.pdf_filename: str | None`, `ProjectOut.dwg_filename: str | None` (replaces `original_filename: str`).
- Consumes (Task 4): the upload endpoint this task updates is extended there to accept a second file; this task only cuts the *existing* single-file path over to the new columns.

- [ ] **Step 1: Write the Alembic migration**

`003_dual_file_columns.py`, `down_revision = "002"`. `upgrade()`: add the four nullable columns; backfill via `op.get_bind().execute(sa.text(...))` — for each existing row, set `pdf_path`/`pdf_filename` from `file_path`/`original_filename` if `original_filename` ends in `.pdf`/`.PDF`, else set `dwg_path`/`dwg_filename` if it ends in `.dwg`/`.DWG`; then `op.drop_column("projects", "file_path")` and `op.drop_column("projects", "original_filename")`. `downgrade()`: re-add `file_path`/`original_filename` as nullable columns (a clean reverse to `NOT NULL` isn't recoverable once the column split has independent data per row), backfill each from whichever of `pdf_path`/`dwg_path` is set, then drop the four new columns.

- [ ] **Step 2: Manually verify the migration's backfill against existing data (not a pytest test — Alembic isn't exercised by the test suite, which uses `Base.metadata.create_all` directly)**

```bash
cd app/backend && cp some_existing.db /tmp/migration_test.db   # or create a fresh sqlite db and seed 2-3 rows by hand with old-style file_path/original_filename
DATABASE_SYNC_URL=sqlite:////tmp/migration_test.db alembic upgrade head
sqlite3 /tmp/migration_test.db "SELECT name, pdf_path, pdf_filename, dwg_path, dwg_filename FROM projects"
```

Expected: every pre-existing `.pdf` row has `pdf_path`/`pdf_filename` set and `dwg_path`/`dwg_filename` null; every `.dwg` row the reverse. If there's no existing deployed DB with real rows available to test against, seed 2-3 synthetic rows (one `.pdf`, one `.dwg`, one `.DWG` uppercase) into a scratch sqlite db with the pre-migration schema first, then run the migration and verify.

- [ ] **Step 3: Update `models.py`**

Replace `original_filename`/`file_path` columns on `Project` with the four new nullable `String` columns per the Interfaces block.

- [ ] **Step 4: Update `schemas.py`**

`ProjectOut`: replace `original_filename: str` with `pdf_filename: str | None = None` and `dwg_filename: str | None = None`.

- [ ] **Step 5: Update `routers/projects.py`'s existing single-file upload and delete logic**

In `upload_project`: when `ext == ".pdf"`, set `pdf_path`/`pdf_filename` on the new `Project(...)` (leave `dwg_path`/`dwg_filename` `None`); when `ext == ".dwg"`, the reverse. In `delete_project`: unlink whichever of `project.pdf_path`/`project.dwg_path` is set (both, if both — this task alone never produces both, but keep it correct for Task 4).

- [ ] **Step 6: Update `routers/report.py`'s cache-path line**

`pdf_path = f"{project.file_path}_report.pdf"` → base the cached report filename on `project.pdf_path or project.dwg_path`.

- [ ] **Step 7: Update existing `test_projects.py` fixtures/assertions that reference the old columns**

Any direct DB assertions on `file_path`/`original_filename` (check via `grep -n "file_path\|original_filename" app/backend/tests/`) move to the new column names.

- [ ] **Step 8: Run full backend test suite, verify all pass**

Run: `cd app/backend && pytest -v`
Expected: PASS (PDF-only and DWG-only upload/download/delete flows all still work against the new columns).

- [ ] **Step 9: Update frontend types and display**

`types/index.ts`: `ProjectOut` drops `original_filename`, adds `pdf_filename: string | null` and `dwg_filename: string | null`. `ProjectCard.tsx`: render `[project.pdf_filename, project.dwg_filename].filter(Boolean).join(' + ')` instead of `project.original_filename`.

- [ ] **Step 10: Commit**

```bash
git add app/backend/alembic/versions/003_dual_file_columns.py app/backend/app/models.py app/backend/app/schemas.py app/backend/app/routers/projects.py app/backend/app/routers/report.py app/backend/tests/test_projects.py app/frontend/src/types/index.ts app/frontend/src/components/ProjectCard.tsx
git commit -m "refactor(db): replace file_path/original_filename with pdf_path/dwg_path pairs"
```

---

### Task 3: Combined worker — run PDF and DWG passes independently, merge, survive one-half failure

**Files:**
- Create: `app/backend/app/pipeline/combined_worker.py`
- Test: `app/backend/tests/test_combined_worker.py`

**Interfaces:**
- Consumes: `cad_dwg.analyze_dwg_quantities(dwg_path, work_dir) -> {"holdowns": ..., "shear_wall": ...}` (Task 1). `cad_dwg.holdowns_to_hardware_list(by_model) -> list[dict]` (existing). `runner.run_pipeline_sync(pdf_path, openai_api_key, on_progress, google_api_key) -> dict`, `runner.run_ocr_passes(pdf_path, result, on_progress)`, `runner.run_callout_engine(pdf_path, result, google_api_key, on_progress)` (all existing, unchanged). `job_db.write_event`/`update_status`/`save_result` (existing).
- Produces: `combined_pipeline_worker(project_id: str, pdf_path: str, dwg_path: str, work_dir: str, db_sync_url: str, openai_api_key: str, google_api_key: str = "") -> None` — entry point for `ProcessPoolExecutor` (Task 4 submits this).

- [ ] **Step 1: Write the failing tests**

```python
# test_combined_worker.py — same _setup_project pattern as test_dwg_worker.py,
# mocking app.pipeline.combined_worker.run_pipeline_sync, .run_ocr_passes,
# .run_callout_engine, and .analyze_dwg_quantities.

def test_both_succeed_merges_pdf_and_dwg_keys(tmp_path):
    # run_pipeline_sync returns {"simpson_hardware": [...], "quantities": {...}}
    # analyze_dwg_quantities returns {"holdowns": {"by_model": {"HDU2": 22}, ...}, "shear_wall": {"total_lf": 10.0, ...}}
    # assert raw_json has BOTH "simpson_hardware" (from PDF) AND "dwg_holdowns"/"dwg_shear_wall_lf" (from DWG)
    # assert status == "done", no dwg_warnings key (nothing failed)

def test_dwg_half_fails_pdf_still_saved_as_done_with_warning(tmp_path):
    # analyze_dwg_quantities raises RuntimeError("bad dwg")
    # assert status == "done"
    # assert raw_json still has the PDF-sourced keys
    # assert "dwg_warnings" present and mentions the DWG failure reason
    # assert "dwg_holdowns" / "dwg_shear_wall_lf" NOT present (no DWG data to show)

def test_pdf_half_fails_dwg_still_saved_as_done_with_warning(tmp_path):
    # run_pipeline_sync raises; analyze_dwg_quantities succeeds
    # assert status == "done"
    # assert raw_json has "dwg_holdowns"/"dwg_shear_wall_lf"
    # assert "dwg_warnings" mentions the PDF failure reason
    # assert "quantities" present as the DWG-only empty stub (not the PDF's, since PDF failed)

def test_both_fail_marks_project_failed(tmp_path):
    # both raise -> assert status == "failed", an "error" job_event exists, nothing in analysis_results
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_combined_worker.py -v`
Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implement `combined_pipeline_worker` in `combined_worker.py`**

Mirror `dwg_worker.py`'s per-project scratch-dir and cleanup pattern (`work_dir/dwg_work/project_id`, `shutil.rmtree` in `finally`) and `runner.pipeline_worker`'s engine/`write_event`/`update_status` setup. The core algorithm, inside the outer `try` (which only catches the both-failed case):

1. Run the PDF pipeline (`run_pipeline_sync` + `run_ocr_passes` + `run_callout_engine`) in its own `try/except`, capturing the result dict or the exception message.
2. Run `analyze_dwg_quantities` in its own `try/except`, capturing its result or the exception message.
3. If both failed: `raise RuntimeError` with both messages — the outer handler marks the project `failed` (same as today's single-file workers).
4. Otherwise: start from the PDF result dict if it succeeded, else the DWG-only empty-`quantities`-stub shape (same shape `dwg_worker.py` uses). Layer in `dwg_holdowns`/`dwg_shear_wall_lf`/`_dwg_source` from the DWG result if it succeeded. Collect a `dwg_warnings` list from: the DWG failure message (if DWG failed), the PDF failure message (if PDF failed), and the existing holdown-note / shear-wall-warning cases from Task 1's `dwg_worker.py` logic — reuse that logic rather than re-deriving it (consider extracting the "build `dwg_warnings` entries from a `analyze_dwg_quantities` result" logic from `dwg_worker.py` into a small shared helper in `cad_dwg.py` if that avoids duplicating it here).
5. Save via `job_db.save_result`, write `"done"` event, `update_status("done", set_completed=True)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_combined_worker.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/pipeline/combined_worker.py app/backend/tests/test_combined_worker.py
git commit -m "feat: combined PDF+DWG worker with per-half failure isolation"
```

---

### Task 4: Upload endpoint accepts an optional second file

**Files:**
- Modify: `app/backend/app/routers/projects.py`
- Test: `app/backend/tests/test_projects.py`

**Interfaces:**
- Consumes: `combined_worker.combined_pipeline_worker` (Task 3), existing `pipeline_worker`/`dwg_pipeline_worker`.
- Produces: `POST /api/projects/upload` now accepts an optional second `file2: UploadFile | None = File(None)` form field alongside the existing `file`.

- [ ] **Step 1: Write the failing tests**

```python
async def test_upload_combined_pdf_and_dwg_creates_project(client, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routers.projects._executor", None)
    monkeypatch.setattr("app.routers.projects._submit_combined_pipeline", lambda *a, **kw: None)
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))
    r = await client.post("/api/projects/upload", headers=auth_headers, data={"name": "Combined"},
        files={"file": ("test.pdf", io.BytesIO(b"%PDF-1.4 x"), "application/pdf"),
               "file2": ("test.dwg", io.BytesIO(b"fake dwg"), "application/octet-stream")})
    assert r.status_code == 200
    assert r.json()["status"] == "pending"

async def test_upload_combined_file_order_independent(client, auth_headers, tmp_path, monkeypatch):
    # same as above but file=dwg, file2=pdf -- must still work, same result

async def test_upload_rejects_two_files_same_extension(client, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))
    r = await client.post("/api/projects/upload", headers=auth_headers, data={"name": "Bad"},
        files={"file": ("a.pdf", io.BytesIO(b"x"), "application/pdf"),
               "file2": ("b.pdf", io.BytesIO(b"y"), "application/pdf")})
    assert r.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_projects.py -k combined -v`
Expected: FAIL (`file2` not accepted / 422 unexpected field, or 200 when 400 expected).

- [ ] **Step 3: Implement the endpoint change**

Add `file2: UploadFile | None = File(None)` to `upload_project`. Determine each present file's extension; validate both are in `{".pdf", ".dwg"}` (existing check, applied to each); if both present, validate their extensions differ (400 `"Upload one PDF and one DWG, not two of the same type"` otherwise). Save each present file, set the matching `pdf_path`/`pdf_filename` or `dwg_path`/`dwg_filename` pair regardless of which of `file`/`file2` carried which type. Dispatch: both present → `_submit_combined_pipeline`; only `.pdf` → existing `_submit_pipeline`; only `.dwg` → existing `_submit_dwg_pipeline`. Add `_submit_combined_pipeline`, mirroring the existing `_submit_pipeline`/`_submit_dwg_pipeline` helpers, submitting `combined_pipeline_worker` with `(project_id, pdf_path, dwg_path, settings.upload_dir, db_sync_url, openai_api_key, google_api_key)`.

- [ ] **Step 4: Run tests to verify they pass, then run the full backend suite**

Run: `pytest tests/test_projects.py -v && pytest -v`
Expected: PASS, including every pre-existing single-file upload test unmodified.

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/routers/projects.py app/backend/tests/test_projects.py
git commit -m "feat(api): accept an optional second file for combined PDF+DWG upload"
```

---

### Task 5: Frontend — select and submit both a PDF and a DWG in one upload

**Files:**
- Modify: `app/frontend/src/components/UploadZone.tsx`
- Modify: `app/frontend/src/app/upload/page.tsx`
- Modify: `app/frontend/src/lib/api.ts`

**Interfaces:**
- Consumes: `POST /api/projects/upload` with optional `file2` (Task 4).
- Produces: `UploadZone`'s prop changes from `onFile: (file: File) => void` to `onFiles: (files: File[]) => void` (0 < length ≤ 2). `uploadProject(name: string, file: File, file2?: File): Promise<ProjectOut>` in `lib/api.ts`.

- [ ] **Step 1: Update `UploadZone.tsx` to accept up to 2 files**

Rename the prop to `onFiles: (files: File[]) => void`. Accept `multiple` on the file `<input>`. In both the drop handler and the input's `onChange`, take up to 2 files whose names match `/\.(pdf|dwg)$/i`, and if two are selected with the same extension, keep only the first and drop the rest (the page-level validation in Step 2 is what surfaces this to the user — the dropzone itself just caps at 2 candidates). Update the visible copy to mention optionally selecting both a PDF and a DWG.

- [ ] **Step 2: Update `upload/page.tsx` to hold 0-2 files and validate before submit**

Replace `const [file, setFile] = useState<File | null>(null)` with `const [files, setFiles] = useState<File[]>([])`. `handleFiles(fs: File[])` replaces a file of the same extension already selected (so dropping a second PDF swaps, rather than exceeding 2 of the same type) rather than appending unconditionally; sets `name` from the first file if `name` is still empty. Before submit: if 2 files share an extension, show an error and don't submit (mirrors the backend's 400, catches it client-side first). Call `uploadProject(name, files[0], files[1])`. Update the "Selected:" summary to list all selected files.

- [ ] **Step 3: Update `lib/api.ts`**

```typescript
export async function uploadProject(name: string, file: File, file2?: File): Promise<ProjectOut> {
  const form = new FormData()
  form.append('name', name)
  form.append('file', file)
  if (file2) form.append('file2', file2)
  return request<ProjectOut>('/api/projects/upload', { method: 'POST', body: form })
}
```

- [ ] **Step 4: Manual verification (no frontend test harness in this repo — matches existing convention)**

Run the dev server (`npm run dev` in `app/frontend`), and through the browser: upload a PDF only (unchanged behavior), a DWG only (unchanged behavior), then both a PDF and a DWG together for the same project — confirm the resulting project's results page shows both PDF-sourced sections (hardware, quantities) and DWG-sourced sections (holdowns, shear-wall LF). Try selecting two PDFs — confirm the client-side error shows before any request is sent.

- [ ] **Step 5: Commit**

```bash
git add app/frontend/src/components/UploadZone.tsx app/frontend/src/app/upload/page.tsx app/frontend/src/lib/api.ts
git commit -m "feat(upload): accept a PDF and a DWG together in one upload"
```
