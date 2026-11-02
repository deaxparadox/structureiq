# DWG Upload → Holdown Takeoff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let Melvin upload a native DWG file through the web app and get back a real, verified per-model holdown takeoff — the same way PDF uploads already work.

**Architecture:** A second background-worker entry point (`dwg_pipeline_worker`) parallel to the existing `pipeline_worker`, sharing the same `ProcessPoolExecutor`, DB tables, and job-progress mechanism. It converts the DWG to DXF and runs the already-verified `cad_dwg.count_holdown_markers()`, then writes a `raw_json` shaped so the existing generic results page and PDF report render it with no frontend changes and one small report-generator addition.

**Tech Stack:** FastAPI, SQLAlchemy (sync engine for the worker process), `ezdxf`, ODA File Converter + Xvfb (system packages), reportlab (existing report generator), pytest.

**Spec:** `docs/superpowers/plans/2026-11-02-dwg-upload-holdown-takeoff-spec.md`

## Global Constraints

- Python 3.11 (matches the backend Docker base image — `python:3.11.0-slim`).
- No new Python dependencies beyond what's already in `requirements.txt` (`ezdxf==1.4.4` is already there). ODA File Converter + `xvfb` are system (apt) packages, not pip.
- `raw_json["dwg_holdowns"]` entries must be `{"model": str, "qty": int}` — this exact shape is what `ResultsPanel.tsx`'s `formatItem()` already special-cases (no frontend code changes in this plan).
- All existing tests must keep passing unmodified — this plan only adds files and additive code paths to `projects.py`/`runner.py`/`generator.py`.
- Every worker function run in the `ProcessPoolExecutor` must end in either a `done` or `failed` project status — never leave a project stuck at `processing`.

## Review Focus

- A non-PDF, non-DWG upload (e.g. `.txt`, `.jpg`) must still be rejected with 400, not silently accepted or left to crash downstream.
- A DWG that fails to convert (corrupt file, ODA/Xvfb missing, subprocess timeout) must mark the project `failed` with a readable `job_events` message, not crash the worker process silently or leave it stuck at `processing`.
- A DWG with zero detected holdowns (no `HOLDOWN` layer, or no legend text to exclude against) must still complete as `done` with `dwg_holdowns: []` — this is a valid real answer, not a failure.
- A DWG-only `raw_json` (no `foundation`/`simpson_hardware`/etc.) must not trigger `generate_report()`'s sqft-based quantities fallback estimate — `quantities` must be set to a present-but-empty dict so `if not qty:` is false.
- The large intermediate DXF and staged DWG copy (observed 120–165MB per file) must be deleted after analysis completes, success or failure — must not accumulate on disk across uploads.

---

## Task 1: Shared job-DB helpers (DRY, needed by both worker types)

**Files:**
- Create: `app/backend/app/pipeline/job_db.py`
- Modify: `app/backend/app/pipeline/runner.py:299-382` (`pipeline_worker` — replace its inline nested `write_event`/`update_status` and the raw INSERT with calls to the new module)
- Test: `app/backend/tests/test_job_db.py`

**Interfaces:**
- Produces: `write_event(engine: Engine, project_id: str, step: str, message: str, pct: int) -> None`, `update_status(engine: Engine, project_id: str, status: str, set_completed: bool = False) -> None`, `save_result(engine: Engine, project_id: str, result_id: str, raw_json: dict) -> None` — Task 3 (`dwg_worker.py`) consumes all three.

- [ ] **Step 1: Write the failing tests**

```python
# app/backend/tests/test_job_db.py
from sqlalchemy import create_engine, text
from app.database import Base
from app.pipeline import job_db

def _engine_with_project(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, username, hashed_password) VALUES ('u1','m','x')"))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, original_filename, file_path, status) "
            "VALUES ('p1','u1','Test','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine

def test_write_event_inserts_row(tmp_path):
    engine = _engine_with_project(tmp_path)
    job_db.write_event(engine, "p1", "started", "hello", 10)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT step, message, progress_pct FROM job_events")).fetchone()
    assert row == ("started", "hello", 10)

def test_update_status_sets_completed_at_only_when_asked(tmp_path):
    engine = _engine_with_project(tmp_path)
    job_db.update_status(engine, "p1", "processing")
    with engine.connect() as conn:
        row = conn.execute(text("SELECT status, completed_at FROM projects")).fetchone()
    assert row[0] == "processing" and row[1] is None

    job_db.update_status(engine, "p1", "done", set_completed=True)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT status, completed_at FROM projects")).fetchone()
    assert row[0] == "done" and row[1] is not None

def test_save_result_round_trips_json_on_sqlite(tmp_path):
    """Regression test: the PDF worker's original INSERT used CAST(:json AS jsonb),
    which is a Postgres-only cast. On sqlite it silently corrupts the value instead
    of raising. save_result must store/retrieve the dict correctly on sqlite too,
    since that's what the test suite and local dev run against."""
    engine = _engine_with_project(tmp_path)
    job_db.save_result(engine, "p1", "r1", {"dwg_holdowns": [{"model": "HDU2", "qty": 22}]})
    with engine.connect() as conn:
        row = conn.execute(text("SELECT raw_json FROM analysis_results")).fetchone()
    import json
    stored = row[0] if isinstance(row[0], dict) else json.loads(row[0])
    assert stored == {"dwg_holdowns": [{"model": "HDU2", "qty": 22}]}
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_job_db.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.pipeline.job_db'`

- [ ] **Step 3: Implement `app/pipeline/job_db.py`**

Three functions, each opening its own `Session(engine)` and committing — same pattern as the code you're replacing in `runner.py:313-338`. For `save_result`, branch on `engine.dialect.name == "postgresql"`: only use `CAST(:json AS jsonb)` on that dialect; on every other dialect (sqlite, used by the test suite) insert the `json.dumps(...)` string directly with no cast. This is the fix the regression test above pins — without it, `test_save_result_round_trips_json_on_sqlite` fails by storing a corrupted value instead of raising, which is what made this bug invisible before (no existing test exercised this INSERT at all).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_job_db.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Refactor `pipeline_worker` (`runner.py:299-382`) to use `job_db`**

Keep `pipeline_worker`'s local `write_event(step, message, pct)` / `update_status(status, set_completed=False)` closures (callers like `run_pipeline_sync(..., on_progress=write_event)` expect that 3-arg shape) — just have their bodies call `job_db.write_event(engine, project_id, ...)` / `job_db.update_status(engine, project_id, ...)` instead of raw SQL. Replace the inline `INSERT INTO analysis_results` block with `job_db.save_result(engine, project_id, result_id, result)`.

- [ ] **Step 6: Run the full existing test suite to confirm no regression**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_runner.py tests/test_projects.py -v`
Expected: PASS, same tests as before this task (this refactor changes no observable behavior)

- [ ] **Step 7: Commit**

```bash
git add app/backend/app/pipeline/job_db.py app/backend/app/pipeline/runner.py app/backend/tests/test_job_db.py
git commit -m "refactor(pipeline): extract shared job-DB helpers, fix sqlite/jsonb bug"
```

---

## Task 2: Holdown-dict → report-shape converter

**Files:**
- Modify: `app/backend/app/pipeline/cad_dwg.py` (add one function; `count_holdown_markers` and `analyze_dwg_holdowns` already exist and are unchanged)
- Test: `app/backend/tests/test_cad_dwg.py` (add cases to the existing file)

**Interfaces:**
- Consumes: the `by_model: dict[str, int]` field of `analyze_dwg_holdowns()`'s return value (existing, e.g. `{"HDU2": 22, "HDU4": 8}`).
- Produces: `holdowns_to_hardware_list(by_model: dict[str, int]) -> list[dict]` — Task 3 consumes this directly.

- [ ] **Step 1: Write the failing tests**

```python
def test_holdowns_to_hardware_list_sorts_by_model_name():
    from app.pipeline.cad_dwg import holdowns_to_hardware_list
    result = holdowns_to_hardware_list({"HDU4": 8, "HDU2": 22, "HDU11": 4})
    assert result == [
        {"model": "HDU11", "qty": 4},
        {"model": "HDU2", "qty": 22},
        {"model": "HDU4", "qty": 8},
    ]

def test_holdowns_to_hardware_list_empty_dict_is_empty_list():
    from app.pipeline.cad_dwg import holdowns_to_hardware_list
    assert holdowns_to_hardware_list({}) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_cad_dwg.py -k holdowns_to_hardware_list -v`
Expected: FAIL with `ImportError`

- [ ] **Step 3: Implement `holdowns_to_hardware_list(by_model: dict[str, int]) -> list[dict]` in `cad_dwg.py`**

One line: `[{"model": m, "qty": q} for m, q in sorted(by_model.items())]`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_cad_dwg.py -v`
Expected: PASS (all tests in the file, including the pre-existing ones)

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/pipeline/cad_dwg.py app/backend/tests/test_cad_dwg.py
git commit -m "feat(cad): add holdowns_to_hardware_list converter for raw_json shape"
```

---

## Task 3: DWG worker entry point

**Files:**
- Create: `app/backend/app/pipeline/dwg_worker.py`
- Test: `app/backend/tests/test_dwg_worker.py`

**Interfaces:**
- Consumes: `job_db.write_event/update_status/save_result` (Task 1), `cad_dwg.analyze_dwg_holdowns` and `cad_dwg.holdowns_to_hardware_list` (Task 2, existing + Task 2).
- Produces: `dwg_pipeline_worker(project_id: str, dwg_path: str, work_dir: str, db_sync_url: str) -> None` — Task 4 (`routers/projects.py`) submits this to the executor.

- [ ] **Step 1: Write the failing tests**

```python
# app/backend/tests/test_dwg_worker.py
from unittest.mock import patch
from sqlalchemy import create_engine, text
from app.database import Base
from app.pipeline.dwg_worker import dwg_pipeline_worker

def _setup_project(tmp_path, db_path):
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO users (id, username, hashed_password) VALUES ('u1','m','x')"))
        conn.execute(text(
            "INSERT INTO projects (id, user_id, name, original_filename, file_path, status) "
            "VALUES ('p1','u1','Test','t.dwg','/tmp/t.dwg','pending')"
        ))
    return engine

def test_success_path_writes_done_status_and_sorted_holdowns(tmp_path):
    db_path = tmp_path / "test.db"
    engine = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns") as mock_analyze:
        mock_analyze.return_value = {"by_model": {"HDU4": 8, "HDU2": 22}, "total": 30, "layer": "HOLDOWN", "estimated": False}
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id='p1'")).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id='p1'")).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == [{"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}]
    assert raw["quantities"] == {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []}

def test_conversion_failure_marks_project_failed_not_stuck(tmp_path):
    db_path = tmp_path / "test.db"
    engine = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns", side_effect=RuntimeError("ODA File Converter not found")):
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id='p1'")).fetchone()[0]
        events = conn.execute(text("SELECT step FROM job_events WHERE project_id='p1'")).fetchall()
    assert status == "failed"
    assert ("error",) in events

def test_zero_holdowns_is_a_valid_done_result_not_a_failure(tmp_path):
    """A DWG with no HOLDOWN layer or no legend to exclude against is a real,
    valid answer (dwg_holdowns: []) — must not be treated as an error."""
    db_path = tmp_path / "test.db"
    engine = _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns") as mock_analyze:
        mock_analyze.return_value = {"by_model": {}, "total": 0, "layer": "HOLDOWN", "estimated": False}
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(tmp_path), f"sqlite:///{db_path}")

    import json
    with engine.connect() as conn:
        status = conn.execute(text("SELECT status FROM projects WHERE id='p1'")).fetchone()[0]
        raw = conn.execute(text("SELECT raw_json FROM analysis_results WHERE project_id='p1'")).fetchone()[0]
    raw = raw if isinstance(raw, dict) else json.loads(raw)
    assert status == "done"
    assert raw["dwg_holdowns"] == []

def test_working_directory_is_cleaned_up_on_both_success_and_failure(tmp_path):
    """dwg_to_dxf() (cad_dwg.py:34-57) writes _dwg_in/ and the converted .dxf
    directly into whatever directory it's given -- so the worker must pass it
    a PER-PROJECT subdirectory (work_dir/dwg_work/<project_id>), not a shared
    one, or two concurrent uploads would collide writing to the same _dwg_in/.
    This test pins both the per-project path and that it's removed after."""
    work_dir = tmp_path / "work"
    scratch = work_dir / "dwg_work" / "p1"
    scratch.mkdir(parents=True)
    (scratch / "leftover.dxf").write_bytes(b"x" * 1000)

    db_path = tmp_path / "test.db"
    _setup_project(tmp_path, db_path)
    with patch("app.pipeline.dwg_worker.analyze_dwg_holdowns", side_effect=RuntimeError("boom")) as mock_analyze:
        dwg_pipeline_worker("p1", str(tmp_path / "fake.dwg"), str(work_dir), f"sqlite:///{db_path}")

    assert not scratch.exists()
    # the per-project path actually passed to analyze_dwg_holdowns, not just work_dir itself
    assert mock_analyze.call_args[0][1] == str(scratch)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_dwg_worker.py -v`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: Implement `dwg_pipeline_worker` in `app/pipeline/dwg_worker.py`**

Import it as a bare name — `from app.pipeline.cad_dwg import analyze_dwg_holdowns, holdowns_to_hardware_list` at the top of `dwg_worker.py` — not `from app.pipeline import cad_dwg` + `cad_dwg.analyze_dwg_holdowns(...)`. The tests patch `app.pipeline.dwg_worker.analyze_dwg_holdowns`, which only intercepts calls if the name is bound directly in this module's namespace (standard `unittest.mock` patch-where-it's-looked-up rule).

Mirror `pipeline_worker`'s structure (`runner.py:299-382`) after Task 1's refactor: create the sync `engine`, `update_status("processing")`, `write_event("started", ...)`. Compute `scratch_dir = str(Path(work_dir) / "dwg_work" / project_id)` — a per-project subdirectory, since `dwg_to_dxf()` (`cad_dwg.py:34-57`) writes `_dwg_in/` and the converted `.dxf` directly into whatever directory it's given, and a shared `work_dir` across concurrent uploads would collide. Call `analyze_dwg_holdowns(dwg_path, scratch_dir)`, build `raw_json = {"dwg_holdowns": holdowns_to_hardware_list(result["by_model"]), "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []}, "_dwg_source": {"layer": result["layer"], "estimated": result["estimated"], "note": result.get("note")}}`, `job_db.save_result(...)`, `write_event("done", ..., 100)`, `update_status("done", set_completed=True)`. Wrap the analysis call in the same `try/except Exception` pattern as `pipeline_worker` (write an `"error"` event, `update_status("failed")`, never let an exception escape — this is what Review Focus item 2 pins). In a `finally`, `shutil.rmtree(scratch_dir, ignore_errors=True)` (Review Focus item 5).

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_dwg_worker.py -v`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/pipeline/dwg_worker.py app/backend/tests/test_dwg_worker.py
git commit -m "feat(pipeline): add dwg_pipeline_worker entry point"
```

---

## Task 4: Wire `.dwg` into the upload endpoint

**Files:**
- Modify: `app/backend/app/routers/projects.py:1-73` (extension check, new `_submit_dwg_pipeline`, dispatch in `upload_project`)
- Test: `app/backend/tests/test_projects.py` (add cases to the existing file)

**Interfaces:**
- Consumes: `dwg_worker.dwg_pipeline_worker` (Task 3).
- Produces: no new interface consumed elsewhere — this is the top of the call chain.

- [ ] **Step 1: Write the failing tests**

```python
@pytest.mark.asyncio
async def test_upload_dwg_creates_project(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.routers.projects._executor", None)
    monkeypatch.setattr("app.routers.projects._submit_dwg_pipeline", lambda *a, **kw: None)
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))

    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "DWG Test"},
        files={"file": ("test.dwg", io.BytesIO(b"fake dwg content"), "application/octet-stream")},
    )
    assert r.status_code == 200
    assert r.json()["status"] == "pending"

@pytest.mark.asyncio
async def test_upload_rejects_unsupported_extension(client: AsyncClient, auth_headers, tmp_path, monkeypatch):
    monkeypatch.setattr("app.config.settings.upload_dir", str(tmp_path))
    r = await client.post(
        "/api/projects/upload",
        headers=auth_headers,
        data={"name": "Bad"},
        files={"file": ("test.txt", io.BytesIO(b"not a plan"), "text/plain")},
    )
    assert r.status_code == 400
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_projects.py -v`
Expected: `test_upload_dwg_creates_project` FAILs (400, extension rejected); `test_upload_rejects_unsupported_extension` currently passes already (existing `.pdf`-only check already rejects `.txt`) — confirms the second test is a true regression guard, not new behavior.

- [ ] **Step 3: Implement the dispatch in `routers/projects.py`**

Replace the `.pdf`-only check with `ext = Path(file.filename).suffix.lower(); if ext not in {".pdf", ".dwg"}: raise HTTPException(400, "Only PDF or DWG files are accepted")`. Add `_submit_dwg_pipeline(project_id: str, dwg_path: str, work_dir: str, db_sync_url: str) -> None` mirroring `_submit_pipeline` (`projects.py:20-29`), submitting `dwg_pipeline_worker`. In `upload_project`, after the existing `db.commit()`/`db.refresh()`, branch on `ext == ".dwg"` to call `_submit_dwg_pipeline(..., work_dir=settings.upload_dir)` instead of `_submit_pipeline(...)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_projects.py -v`
Expected: PASS (all tests in the file, including the pre-existing `test_upload_creates_project` for `.pdf`)

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/routers/projects.py app/backend/tests/test_projects.py
git commit -m "feat(api): accept .dwg uploads, dispatch to dwg_pipeline_worker"
```

---

## Task 5: PDF report section for DWG holdowns

**Files:**
- Modify: `app/backend/app/report/generator.py` (add a section after the "Calculated Hardware" block, `generator.py:393-409`)
- Test: `app/backend/tests/test_report.py` (add a case to the existing file)

**Interfaces:**
- Consumes: `data.get("dwg_holdowns", [])` — the shape Task 3 writes.

- [ ] **Step 1: Write the failing test**

```python
def test_generate_report_renders_dwg_holdowns_section(tmp_path):
    sample_data = {
        "project": {"name": "508 Via De La Paz", "address": "508 Via De La Paz", "total_sqft": 0},
        "foundation": {},
        "simpson_hardware": [],
        "framing_details": [],
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": [], "sheathing": {}, "hardware": []},
        "floor_framing": {"joists": [], "beams": [], "posts": [], "blocking": {}, "hardware": []},
        "roof_framing": {"rafters": [], "ridge_beam": {}, "hip_valley": [], "sheathing": {}, "hardware": []},
        "quantities": {"estimated": False, "floor_framing": [], "wall_framing": [], "plywood": [], "hardware": []},
        "dwg_holdowns": [{"model": "HDU11", "qty": 4}, {"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}],
        "waste_factors": {},
        "notes": [],
    }
    output_path = tmp_path / "report.pdf"
    generate_report(sample_data, str(output_path))

    import fitz
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "HDU2" in full_text and "22" in full_text
    # The explicit present-but-empty `quantities` stub must suppress
    # generate_report()'s sqft-based fallback estimate (irrelevant to a DWG
    # takeoff with total_sqft=0) -- this is Review Focus item 4.
    assert "Preliminary Quantities" not in full_text
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_report.py -k dwg_holdowns -v`
Expected: FAIL (`AssertionError`, section doesn't exist yet) — confirms `generate_report` doesn't already crash on this sparse dict (it shouldn't, since `test_generate_report_renders_calculated_hardware_section` already proves sparse-dict tolerance for a similarly minimal shape) and that the absent `dwg_holdowns` key just produces no matching text yet.

- [ ] **Step 3: Add the section to `generate_report` (`generator.py`, right after the `hw_calc` block ending at line 409)**

Same pattern as the existing "Calculated Hardware" table (`generator.py:393-409`): `dwg_hw = data.get("dwg_holdowns", []); if dwg_hw: ...` build a two-column `["Holdown Model", "Qty"] ` table via `_std_table`, with a one-line caption noting these are exact geometry counts, not estimates (contrast with the "Calculated Hardware" section's waste-factor estimate directly above it).

- [ ] **Step 4: Run test to verify it passes**

Run: `cd app/backend && PYTHONPATH=. python -m pytest tests/test_report.py -v`
Expected: PASS (all tests in the file)

- [ ] **Step 5: Commit**

```bash
git add app/backend/app/report/generator.py app/backend/tests/test_report.py
git commit -m "feat(report): render DWG-derived holdown counts as their own section"
```

---

## Task 6: Package the DWG toolchain into the backend Docker image

**Files:**
- Modify: `app/backend/Dockerfile`

**Interfaces:** None (infra-only task).

- [ ] **Step 1: Add `xvfb` and `curl` to the existing `apt-get install` line, and a second `RUN` that downloads and installs the ODA File Converter `.deb`**

Mirror the exact command already verified working locally this project: download `https://www.opendesign.com/guestfiles/get?filename=ODAFileConverter_QT6_lnxX64_8.3dll_27.1.deb` with `curl -sL`, then `apt-get install -y` the downloaded file (resolves its own runtime deps from the already-updated apt cache), then remove the `.deb` and apt lists to keep the image small.

- [ ] **Step 2: Build the image locally to verify**

Run: `cd app/backend && docker build -t melvin-backend-dwg-test .`
Expected: build succeeds; no manual check of DWG conversion inside the container is required for this step (that's Task 7, against the real file, which can run this same image).

- [ ] **Step 3: Commit**

```bash
git add app/backend/Dockerfile
git commit -m "build: add ODA File Converter + xvfb for DWG uploads"
```

---

## Task 7: Real-file validation (no code changes — this is the gate before calling it done)

**Files:** None created or modified — this task runs the system built in Tasks 1–6 against real data per CLAUDE.md rule 4 ("pipeline changes require a test run... validated against at least one real file").

- [ ] **Step 1: Run `dwg_pipeline_worker` directly against the real file, using a throwaway sqlite DB**

```python
# one-off script, not committed — e.g. run via `python -c` or a scratch file
from sqlalchemy import create_engine, text
from app.database import Base
from app.pipeline.dwg_worker import dwg_pipeline_worker

engine = create_engine("sqlite:////tmp/dwg_validate.db")
Base.metadata.create_all(engine)
with engine.begin() as conn:
    conn.execute(text("INSERT INTO users (id, username, hashed_password) VALUES ('u1','m','x')"))
    conn.execute(text(
        "INSERT INTO projects (id, user_id, name, original_filename, file_path, status) "
        "VALUES ('p1','u1','508','508.dwg','/tmp/508.dwg','pending')"
    ))

dwg_pipeline_worker(
    "p1",
    "/home/lap-68/Downloads/508 Via De La Paz---STRUCT ---FOR MELVIN.DWG",
    "/tmp/dwg_validate_work",
    "sqlite:////tmp/dwg_validate.db",
)

with engine.connect() as conn:
    print(conn.execute(text("SELECT status FROM projects")).fetchone())
    print(conn.execute(text("SELECT raw_json FROM analysis_results")).fetchone())
```

- [ ] **Step 2: Confirm the output matches the verified ground truth exactly**

Expected `status`: `done`. Expected `raw_json["dwg_holdowns"]`: exactly `[{"model": "HDU11", "qty": 4}, {"model": "HDU2", "qty": 22}, {"model": "HDU4", "qty": 8}]` — matching the real Ganahl order (#602482) numbers already verified by hand on 2026-09-25/10-13. Any deviation means something in Tasks 1–5's wiring changed behavior versus the already-proven `cad_dwg.py` logic — stop and diagnose before proceeding, do not adjust the expected numbers to match unexpected output.

- [ ] **Step 3: Confirm cleanup worked**

Run: `ls /tmp/dwg_validate_work` — expected: empty or absent (Review Focus item 5 — the working DXF/staged DWG must not be left behind).

- [ ] **Step 4: Update `TODO.md` and memory**

Record that DWG upload is now live in the app (not just CLI), with the real validated numbers, per this project's standing convention of updating `TODO.md`/`pipeline_state.md` after every shipped change.
