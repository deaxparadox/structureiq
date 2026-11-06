# Ganahl Order-List Report Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a second, downloadable PDF report — a flat materials order list styled
after a real Ganahl Lumber order — alongside the existing narrative report, with
zero changes to the existing report, pipeline, raw_json schema, or frontend
results view.

**Architecture:** A pure transform (`build_order_list()`) derives the order-list
shape from the same aggregated pipeline result `estimate_quantities()` already
consumes. A dedicated renderer turns that shape into a PDF. A new route exposes
it, generated fresh on every request (no caching, no DB column). A second
button on the existing results page triggers the download.

**Tech Stack:** Python/FastAPI/SQLAlchemy backend (existing), ReportLab for PDF
rendering (existing, reused), Next.js/TypeScript frontend (existing).

**Spec:** `docs/superpowers/specs/2026-11-06-ganahl-order-list-report-design.md`
(reference file the design is modeled on:
`docs/superpowers/specs/reference/EST653238.PDF`)

## Global Constraints

- No `raw_json` schema change, no Alembic migration — the new route regenerates
  its PDF fresh on every request instead of caching a path on `AnalysisResult`.
- No change to the existing `/report` route, `generate_report()`, or the
  existing frontend results view's current content.
- No pricing (`PRICE`/`UM`/`AMOUNT` columns) and no concrete line items —
  Ganahl is a lumber yard; concrete isn't a line item in the reference sample.
- Never present a guess as confirmed (CLAUDE.md Rule 5): engineered lumber
  (TJI/Parallam/Microllam) gets blank `FOOTAGE`, never a fabricated number; a
  dimensional-lumber line with no real extracted span/height gets blank
  `LENGTH`/`FOOTAGE` rather than an invented length; the grade/species text is
  a real project-wide note applied uniformly, disclosed via one footnote.
- No frontend tab/view beyond one additional download button, using the exact
  same download mechanism the existing "Download PDF Report" button already
  uses.
- CLAUDE.md Rule 4: validate against at least one real test PDF plus the
  Fenton project (the real near-empty-structural-data case) before this is
  considered done (Task 6).
- This project has no frontend test suite (verified: zero `*.test.*`/`*.spec.*`
  files exist) — frontend changes (Task 5) are verified via a real Canary
  browser session, not an invented unit-test framework.

## Review Focus

- A project with `total_sqft: 0` and no `lumber_specs` at all (e.g. Fenton)
  must still render a valid, if mostly-empty, PDF — not crash. (Task 2 step 8,
  Task 3 step 9, Task 6)
- Engineered-lumber size strings must never produce a fabricated footage
  number, even though the board-footage regex could otherwise false-match
  the fractional digits in e.g. `"5 1/4X11 7/8 PARALLAM 2.2E"`. (Task 1 steps
  1-4, Task 2 step 8)
- A dimensional-lumber entry whose extracted `span_ft`/`height_ft` is `0`
  (real data gap, not a missing-size case) must show blank `LENGTH`/`FOOTAGE`,
  never a fabricated length. (Task 2 step 11)
- `LN#` numbering must stay continuous (`1..N`, no gaps, no restarts) across
  sections, including when one or more sections are empty and omitted
  entirely. (Task 2 steps 12-14)
- The "Download Order List" button must only ever render when
  `order_list_pdf_url` is actually present, mirroring the existing button's
  conditional-render guard — never a dead link on an incomplete project.
  (Task 5 step 6)

---

### Task 1: Pure helpers — board footage, stock length, grade default

**Files:**
- Create: `app/backend/app/pipeline/order_list.py`
- Test: `app/backend/tests/test_order_list.py`

**Interfaces:**
- Produces: `_is_engineered(size: str) -> bool`,
  `_board_footage(size: str, length_ft: float, qty: int) -> int | None`,
  `_round_to_stock_length(span_ft: float) -> int`,
  `_project_grade_description(lumber_specs: list[str]) -> str`
- Consumes: nothing beyond the standard library (`re`, `math`, `collections.Counter`)

- [ ] **Step 1: Write the failing tests for `_board_footage`**

```python
from app.pipeline.order_list import _board_footage

def test_board_footage_matches_real_ganahl_lines():
    # Verified by hand against EST653238.PDF — qty * thickness_in * width_in * length_ft / 12
    assert _board_footage("2 X 4", 10, 225) == 1500
    assert _board_footage("2 X 6", 10, 105) == 1050
    assert _board_footage("6 X 6", 10, 48) == 1440
    assert _board_footage("8 X 8", 22, 18) == 2112

def test_board_footage_none_for_engineered_lumber():
    assert _board_footage("5 1/4X11 7/8 PARALLAM 2.2E", 20, 13) is None
    assert _board_footage("1 3/4x9 1/2 MICROLLAM 2.0E", 10, 8) is None

def test_board_footage_none_for_unparseable_size():
    assert _board_footage("14\" TJI-230", 20, 8) is None
    assert _board_footage("", 10, 5) is None
```

- [ ] **Step 2: Run `pytest app/backend/tests/test_order_list.py -v`, verify FAIL** (module doesn't exist yet)

- [ ] **Step 3: Implement `_is_engineered` and `_board_footage` in `order_list.py`**

`_is_engineered(size)`: case-insensitive substring check against a keyword
list (`TJI`, `PARALLAM`, `MICROLLAM`, `LVL`, `GLULAM`, `I-JOIST`, `I JOIST`).
`_board_footage`: return `None` if `_is_engineered(size)`; else regex-match a
plain nominal pattern `r'(\d+(?:\.\d+)?)\s*[xX]\s*(\d+(?:\.\d+)?)'` against
`size`; return `None` if no match; else
`round(qty * thickness_in * width_in * length_ft / 12)`.

- [ ] **Step 4: Run tests, verify PASS**

- [ ] **Step 5: Write the failing tests for `_round_to_stock_length`**

```python
from app.pipeline.order_list import _round_to_stock_length

def test_round_to_stock_length_rounds_up_to_even():
    assert _round_to_stock_length(9.3) == 10
    assert _round_to_stock_length(10.0) == 10
    assert _round_to_stock_length(19.1) == 20

def test_round_to_stock_length_zero_stays_zero():
    # 0 means "no real span extracted" — must not become a fabricated minimum.
    assert _round_to_stock_length(0) == 0
```

- [ ] **Step 6: Run, verify FAIL; implement** (`0 if span_ft <= 0 else max(2, math.ceil(span_ft / 2) * 2)`); **run, verify PASS**

- [ ] **Step 7: Write the failing tests for `_project_grade_description`**

```python
from app.pipeline.order_list import _project_grade_description

def test_project_grade_description_picks_most_common():
    specs = ["DOUGLAS FIR-LARCH #2 OR BETTER", "DOUGLAS FIR-LARCH #2 OR BETTER", "SOME OTHER NOTE"]
    assert _project_grade_description(specs) == "DOUGLAS FIR-LARCH #2 OR BETTER"

def test_project_grade_description_empty_list_returns_empty_string():
    assert _project_grade_description([]) == ""
```

- [ ] **Step 8: Run, verify FAIL; implement with `collections.Counter`** (same most-common pattern `aggregate.py::_most_common` already uses — a small local equivalent here, not a cross-module import of a private helper); **run, verify PASS**

- [ ] **Step 9: Commit**

```bash
git add app/backend/app/pipeline/order_list.py app/backend/tests/test_order_list.py
git commit -m "feat: add pure helpers for Ganahl-style order list (board footage, stock length, grade default)"
```

---

### Task 2: `build_order_list()` — assemble sections, lines, totals

**Files:**
- Modify: `app/backend/app/pipeline/order_list.py`
- Test: `app/backend/tests/test_order_list.py`

**Interfaces:**
- Consumes: Task 1's four helpers; `app.pipeline.quantities.estimate_quantities(data) -> dict`;
  `app.pipeline.hardware.normalise_model(m: str) -> str`,
  `app.pipeline.hardware.is_real_model(m: str) -> bool`.
- Produces: `build_order_list(data: dict) -> dict`:
  ```python
  {
    "sections": [
      {"label": "FOUNDATION" | "FLOOR FRAMING" | "WALL FRAMING" | "ROOF FRAMING" | "GENERAL / CONNECTIONS",
       "lines": [{"ln": int, "qty": int, "size": str, "length": int | None,
                  "description": str, "footage": int | None}],
       "board_ftg": int, "square_ftg": int},
      ...
    ],
    "board_ftg_total": int,
    "square_ftg_total": int,
  }
  ```
  Sections with zero lines are omitted entirely. `ln` is a single counter
  incrementing across all included sections in the fixed order above.

- [ ] **Step 1: Write the failing test for a dimensional-lumber line**

```python
from app.pipeline.order_list import build_order_list

def _base_data(**overrides):
    data = {
        "project": {"total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []},
        "hardware_by_phase": {},
    }
    data.update(overrides)
    return data

def test_build_order_list_dimensional_lumber_line():
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = floor["lines"][0]
    assert line["size"] == "2 X 10"
    assert line["length"] == 14  # already an even stock length, no rounding needed
    assert line["description"] == "DOUGLAS FIR-LARCH #2 OR BETTER"
    assert line["qty"] > 0  # waste-adjusted estimated_qty from estimate_quantities()
    assert line["footage"] == line["qty"] * 2 * 10 * 14 // 12
```

- [ ] **Step 2: Run, verify FAIL**

- [ ] **Step 3: Implement `build_order_list()`'s lumber path**

Call `qty = estimate_quantities(data)`. Resolve
`grade = _project_grade_description(data.get("lumber_specs", []))`. For each
item in `qty["floor_framing"]`: `length = _round_to_stock_length(item.get("span_ft", 0))`;
if `length == 0`, emit the line with `length=None, footage=None`; else
`footage = _board_footage(item["size"], length, item["estimated_qty"])`. Build
the line dict and append to a `FLOOR FRAMING` working list. Same pattern for
`qty["wall_framing"]`, using the already-rounded `stud_length_ft` directly
(no re-rounding) as `length`. `ROOF FRAMING`'s dimensional-lumber list starts
empty (`estimate_quantities()` has no roof-lumber estimator today — a
pre-existing gap, not introduced here; only plywood/hardware populate this
section, added in later steps).

- [ ] **Step 4: Run, verify PASS**

- [ ] **Step 5: Write the failing test for a plywood line**

```python
def test_build_order_list_plywood_contributes_to_square_ftg_not_board_ftg():
    data = _base_data()  # total_sqft=2000 triggers estimate_plywood() defaults
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    ply_line = next(l for l in floor["lines"] if l["description"].startswith("Subfloor"))
    assert ply_line["size"] == "4x8"
    assert ply_line["length"] is None
    assert ply_line["footage"] == ply_line["qty"] * 32
    assert result["square_ftg_total"] > 0
    assert result["board_ftg_total"] == 0  # no dimensional lumber in this fixture
```

- [ ] **Step 6: Run, verify FAIL**

- [ ] **Step 7: Implement plywood bucketing** — for each item in `qty["plywood"]`,
  route by `description` prefix (`"Subfloor"` → FLOOR FRAMING, `"Wall sheathing"`
  → WALL FRAMING, `"Roof sheathing"` → ROOF FRAMING); `length=None`,
  `footage = item["estimated_qty"] * 32`; accumulate into the section's
  `square_ftg` and the document's `square_ftg_total` (a separate accumulator
  from `board_ftg`/`board_ftg_total`, which only dimensional lumber feeds).

- [ ] **Step 8: Run, verify PASS**

- [ ] **Step 9: Write the failing test for engineered lumber (blank footage) and zero-span (blank length+footage)**

```python
def test_build_order_list_engineered_lumber_blank_footage():
    data = _base_data(floor_framing={
        "joists": [], "posts": [],
        "beams": [{"size": "5 1/4X11 7/8 PARALLAM 2.2E", "span_ft": 20, "qty_pieces": 13}],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = next(l for l in floor["lines"] if "PARALLAM" in l["size"])
    assert line["footage"] is None
    assert line["qty"] > 0 and line["size"] and line["length"] == 20  # qty/size/length still real

def test_build_order_list_zero_span_leaves_length_and_footage_blank():
    data = _base_data(floor_framing={
        "joists": [{"size": "2 X 12", "spacing_in": 16, "span_ft": 0, "qty_pieces": 10}],
        "beams": [], "posts": [],
    })
    result = build_order_list(data)
    floor = next(s for s in result["sections"] if s["label"] == "FLOOR FRAMING")
    line = next(l for l in floor["lines"] if l["size"] == "2 X 12")
    assert line["length"] is None
    assert line["footage"] is None
```

- [ ] **Step 10: Run, verify FAIL; fix the lumber-line builder from Step 3 to route through `_board_footage`'s existing engineered-detection (already correct via Task 1) and to emit `length=None` instead of `0` when `_round_to_stock_length` returns `0`; run, verify PASS**

- [ ] **Step 11: Write the failing test for hardware lines**

```python
def test_build_order_list_hardware_line_blank_size_length_footage():
    data = _base_data(hardware_by_phase={
        "foundation": [{"model": "HDUE3-SDS3", "qty": 11}],
        "floor_framing": [], "wall_framing": [], "roof_framing": [], "general": [],
    })
    result = build_order_list(data)
    foundation = next(s for s in result["sections"] if s["label"] == "FOUNDATION")
    line = foundation["lines"][0]
    assert line == {"ln": line["ln"], "qty": 11, "size": "", "length": None,
                     "description": "SST: HDUE3-SDS3", "footage": None}
```

- [ ] **Step 12: Run, verify FAIL; implement** — for each of the five
  `hardware_by_phase` keys (`foundation`, `floor_framing`, `wall_framing`,
  `roof_framing`, `general` → section labels `FOUNDATION`/`FLOOR FRAMING`/
  `WALL FRAMING`/`ROOF FRAMING`/`GENERAL / CONNECTIONS`), for each item with
  `is_real_model(normalise_model(item["model"]))` true and `qty > 0`: append
  `{"qty": qty, "size": "", "length": None, "description": f"SST: {normalise_model(model)}", "footage": None}`.
  **Run, verify PASS**

- [ ] **Step 13: Write the failing test for section omission + continuous `LN#`**

```python
def test_build_order_list_omits_empty_sections_keeps_ln_continuous():
    data = _base_data(
        floor_framing={"joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 5}],
                       "beams": [], "posts": []},
        hardware_by_phase={"roof_framing": [{"model": "CMST12", "qty": 6}],
                            "foundation": [], "floor_framing": [], "wall_framing": [], "general": []},
    )
    result = build_order_list(data)
    labels = [s["label"] for s in result["sections"]]
    assert "FOUNDATION" not in labels  # no lines -> omitted entirely, not an empty section
    all_lns = [l["ln"] for s in result["sections"] for l in s["lines"]]
    assert all_lns == list(range(1, len(all_lns) + 1))
```

- [ ] **Step 14: Run, verify FAIL; implement** — assemble sections in the fixed
  order `FOUNDATION, FLOOR FRAMING, WALL FRAMING, ROOF FRAMING, GENERAL / CONNECTIONS`,
  skip any whose `lines` list ends up empty, then assign `ln` via one counter
  across the final, filtered section list. **Run, verify PASS**

- [ ] **Step 15: Write the failing test for excluded concrete and fully-empty input**

```python
def test_build_order_list_excludes_concrete():
    data = _base_data(foundation={"concrete_cubic_yards": 15})
    result = build_order_list(data)
    all_text = str(result)
    assert "concrete" not in all_text.lower() and "cubic" not in all_text.lower()

def test_build_order_list_handles_fully_empty_input():
    data = {"project": {}, "lumber_specs": [], "hardware_by_phase": {}}
    assert build_order_list(data) == {"sections": [], "board_ftg_total": 0, "square_ftg_total": 0}
```

- [ ] **Step 16: Run, verify FAIL; add `.get(..., {})`/`.get(..., [])` defensive
  guards throughout (matching `quantities.py`'s existing `or {}` convention) so
  missing keys degrade to empty instead of raising; concrete is simply never
  read by any code path here. Run, verify PASS**

- [ ] **Step 17: Run the full file** (`pytest app/backend/tests/test_order_list.py -v`), confirm all green

- [ ] **Step 18: Commit**

```bash
git add app/backend/app/pipeline/order_list.py app/backend/tests/test_order_list.py
git commit -m "feat: build_order_list() aggregates sections/lines/totals for the Ganahl-style order list"
```

---

### Task 3: PDF rendering

**Files:**
- Create: `app/backend/app/report/order_list_generator.py`
- Test: `app/backend/tests/test_order_list_generator.py`

**Interfaces:**
- Consumes: `app.pipeline.order_list.build_order_list(data: dict) -> dict` (Task 2);
  reuses `_styles()` and `_header_block()` from `app.report.generator` (DRY —
  do not duplicate branding/header code).
- Produces: `generate_order_list_report(data: dict, output_path: str) -> None`
  — same call signature convention as the existing `generate_report()`.

- [ ] **Step 1: Write the failing smoke test**

```python
from app.report.order_list_generator import generate_order_list_report

def test_generate_order_list_report_creates_pdf(tmp_path):
    data = {
        "project": {"name": "Test Residence", "total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    assert output_path.exists()
    assert output_path.read_bytes()[:4] == b"%PDF"
```

- [ ] **Step 2: Run, verify FAIL** (module doesn't exist)

- [ ] **Step 3: Implement `generate_order_list_report`** — a `SimpleDocTemplate`
  rendering: project header (reuse `_header_block` from `generator.py`), then
  for each section in `build_order_list(data)["sections"]` a table with header
  row `LN# | QTY | SIZE | LENGTH | DESCRIPTION | FOOTAGE` (blank cell for any
  `None` field), a subtotal row showing whichever of `board_ftg`/`square_ftg`
  is nonzero for that section, and after all sections a final block showing
  `BOARD FTG TOTAL` and `SQUARE FTG TOTAL`, plus the grade/species disclaimer
  footnote from the design doc.

- [ ] **Step 4: Run, verify PASS**

- [ ] **Step 5: Write the failing test asserting real line-item content renders**
  (same `fitz`-based pattern already used in `tests/test_report.py`)

```python
import fitz

def test_generate_order_list_report_renders_real_line_items(tmp_path):
    data = {
        "project": {"name": "Test", "total_sqft": 2000},
        "lumber_specs": ["DOUGLAS FIR-LARCH #2 OR BETTER"],
        "foundation": {}, "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []},
        "floor_framing": {"joists": [{"size": "2 X 10", "spacing_in": 16, "span_ft": 14, "qty_pieces": 20}],
                          "beams": [], "posts": []},
        "hardware_by_phase": {"foundation": [{"model": "HDUE3-SDS3", "qty": 11}],
                              "floor_framing": [], "wall_framing": [], "roof_framing": [], "general": []},
    }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "2 X 10" in full_text
    assert "SST: HDUE3-SDS3" in full_text
```

- [ ] **Step 6: Run, verify FAIL; fix table-building so these values actually
  appear as cell text; run, verify PASS**

- [ ] **Step 7: Write the failing test for grand totals rendering**

```python
def test_generate_order_list_report_shows_grand_totals(tmp_path):
    data = { ... same floor_framing fixture as Step 5 ... }
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))
    doc = fitz.open(str(output_path))
    full_text = "".join(page.get_text() for page in doc)
    doc.close()
    assert "BOARD FTG TOTAL" in full_text
```

- [ ] **Step 8: Run, verify FAIL; implement; run, verify PASS**

- [ ] **Step 9: Write the failing test for the fully-empty case**

```python
def test_generate_order_list_report_handles_empty_input(tmp_path):
    data = {"project": {}, "lumber_specs": [], "hardware_by_phase": {}}
    output_path = tmp_path / "order_list.pdf"
    generate_order_list_report(data, str(output_path))  # must not raise
    assert output_path.read_bytes()[:4] == b"%PDF"
```

- [ ] **Step 10: Run, verify FAIL; add a graceful "No materials extracted"
  message for the zero-sections case instead of rendering an empty/broken
  document; run, verify PASS**

- [ ] **Step 11: Run the full file, confirm all green**

- [ ] **Step 12: Commit**

```bash
git add app/backend/app/report/order_list_generator.py app/backend/tests/test_order_list_generator.py
git commit -m "feat: render the Ganahl-style order list as a PDF"
```

---

### Task 4: Backend route + schema field

**Files:**
- Modify: `app/backend/app/schemas.py` (`ProjectDetail`)
- Modify: `app/backend/app/routers/report.py`
- Modify: `app/backend/app/routers/projects.py` (`get_project`)
- Test: `app/backend/tests/test_order_list_route.py`

**Interfaces:**
- Consumes: `app.report.order_list_generator.generate_order_list_report` (Task 3)
- Produces: `GET /api/projects/{id}/order-list` (PDF `FileResponse`);
  `ProjectDetail.order_list_pdf_url: str | None`

- [ ] **Step 1: Write the failing route test**, reusing this repo's existing
  `client`/`db_session`/`create_user` fixtures (see `test_projects.py`'s
  `auth_headers` fixture for the exact pattern):

```python
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import create_user
from app.models import AnalysisResult, Project

@pytest.mark.asyncio
async def test_order_list_route_returns_pdf(client: AsyncClient, db_session: AsyncSession, tmp_path):
    user = await create_user(db_session, "melvin2", "pass123")
    project = Project(user_id=user.id, name="Test Proj", status="done",
                       pdf_path=str(tmp_path / "plan.pdf"))
    db_session.add(project)
    await db_session.flush()
    db_session.add(AnalysisResult(project_id=project.id, raw_json={
        "project": {"name": "Test Proj", "total_sqft": 2000},
        "lumber_specs": [], "foundation": {},
        "floor_framing": {"joists": [], "beams": [], "posts": []},
        "wall_framing": {"exterior_walls": {}, "interior_walls": {}, "headers": []},
        "roof_framing": {"rafters": []}, "hardware_by_phase": {},
    }))
    await db_session.commit()

    r = await client.post("/api/auth/login", json={"username": "melvin2", "password": "pass123"})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    resp = await client.get(f"/api/projects/{project.id}/order-list", headers=headers)
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content[:4] == b"%PDF"
```

- [ ] **Step 2: Run, verify FAIL (404 — route doesn't exist)**

- [ ] **Step 3: Implement the route in `report.py`**, mirroring
  `download_report`'s structure exactly (look up `Project` + `AnalysisResult`,
  404 if either missing, 400 if `project.status != "done"`), but writing to
  `pdf_path = f"{project.pdf_path or project.dwg_path}_order_list.pdf"` and
  calling `generate_order_list_report` via `run_in_executor` on **every**
  request — no `if not exists` cache check (per the design's non-goal: cheap
  to regenerate, no new DB column).

- [ ] **Step 4: Run, verify PASS**

- [ ] **Step 5: Write the failing test for `order_list_pdf_url` on `GET /api/projects/{id}`**

```python
@pytest.mark.asyncio
async def test_get_project_includes_order_list_pdf_url(client: AsyncClient, db_session: AsyncSession, tmp_path):
    # ... same setup as Step 1 ...
    resp = await client.get(f"/api/projects/{project.id}", headers=headers)
    assert resp.json()["order_list_pdf_url"] == f"/api/projects/{project.id}/order-list"
```

- [ ] **Step 6: Run, verify FAIL; add `order_list_pdf_url: str | None = None` to
  `ProjectDetail` in `schemas.py`, and one line in `projects.py::get_project`
  alongside the existing `out.report_pdf_url = ...` assignment:
  `out.order_list_pdf_url = f"/api/projects/{project_id}/order-list"`. Run, verify PASS**

- [ ] **Step 7: Write the failing test confirming the existing done-check still applies**

```python
@pytest.mark.asyncio
async def test_order_list_route_400_when_not_done(client: AsyncClient, db_session: AsyncSession):
    user = await create_user(db_session, "melvin3", "pass123")
    project = Project(user_id=user.id, name="Test Proj", status="processing")
    db_session.add(project)
    await db_session.commit()
    r = await client.post("/api/auth/login", json={"username": "melvin3", "password": "pass123"})
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    resp = await client.get(f"/api/projects/{project.id}/order-list", headers=headers)
    assert resp.status_code == 400
```

- [ ] **Step 8: Run — should already PASS given Step 3's implementation; confirm it does**

- [ ] **Step 9: Run the full backend suite**
  (`pytest app/backend/tests --ignore=tests/test_pipeline.py` — the latter has
  a pre-existing, unrelated failure on `master`, per project memory), confirm
  all green including the existing `/report`-adjacent tests

- [ ] **Step 10: Commit**

```bash
git add app/backend/app/schemas.py app/backend/app/routers/report.py app/backend/app/routers/projects.py app/backend/tests/test_order_list_route.py
git commit -m "feat: add GET /api/projects/{id}/order-list endpoint"
```

---

### Task 5: Frontend — Download Order List button

**Files:**
- Modify: `app/frontend/src/types/index.ts` (`ProjectDetail`)
- Modify: `app/frontend/src/components/ResultsPanel.tsx`
- Modify: `app/frontend/src/app/projects/[id]/results/page.tsx`

**Interfaces:**
- Consumes: `order_list_pdf_url` field from Task 4's `GET /api/projects/{id}` response.
- Produces: a second button on the results page, same download mechanism as
  the existing "Download PDF Report" button.

(No new test file — this repo has no frontend test suite (verified: zero
`*.test.*`/`*.spec.*` files exist anywhere under `app/frontend`); verification
here is a real Canary browser session, Step 6.)

- [ ] **Step 1: Add `order_list_pdf_url: string | null` to the `ProjectDetail`
  interface in `types/index.ts`**, right after the existing `report_pdf_url` field.

- [ ] **Step 2: Add `orderListPdfUrl: string | null` to `ResultsPanelProps` in
  `ResultsPanel.tsx`, and destructure it in the component's props.**

- [ ] **Step 3: Add a `handleDownloadOrderList()` function**, an exact mirror of
  the existing `handleDownload()` (same fetch-with-bearer-token → blob →
  temporary-anchor-click pattern), using `orderListPdfUrl` and
  `a.download = 'order-list.pdf'`.

- [ ] **Step 4: Add a second button next to "Download PDF Report"**, same
  styling, conditionally rendered only when `orderListPdfUrl` is truthy:

```tsx
{orderListPdfUrl && (
  <button
    onClick={() => { void handleDownloadOrderList() }}
    className="bg-brand-yellow text-brand-black font-semibold px-5 py-2.5 rounded-lg hover:bg-yellow-400 transition text-sm shrink-0"
  >
    Download Order List
  </button>
)}
```

- [ ] **Step 5: Pass the new prop through in `results/page.tsx`**:
  `orderListPdfUrl={project.order_list_pdf_url}` alongside the existing
  `reportPdfUrl={project.report_pdf_url}`.

- [ ] **Step 6: Verify with a real Canary browser session** — log in, open a
  completed project's results page, confirm both buttons render, click
  "Download Order List", confirm a real, non-empty PDF downloads.

- [ ] **Step 7: Commit**

```bash
git add app/frontend/src/types/index.ts app/frontend/src/components/ResultsPanel.tsx app/frontend/src/app/projects/[id]/results/page.tsx
git commit -m "feat: add Download Order List button to results page"
```

---

### Task 6: Validate against real data (CLAUDE.md Rule 4)

**Files:** none (scratch scripts only, not committed — use the session's
scratchpad directory, not the repo)

**Interfaces:** Consumes `build_order_list()` + `generate_order_list_report()` (Tasks 2-3)

- [ ] **Step 1: Pick one of the 6 existing richer test PDFs** (one with real
  lumber/hardware data already validated in prior pipeline work), pull its
  real completed `raw_json` from the database, and run `build_order_list()` +
  `generate_order_list_report()` against it directly in a scratch script.
  Open the resulting PDF and read it for sensible output: line items present,
  footage numbers plausible, totals nonzero, no visibly broken formatting.

- [ ] **Step 2: Do the same against the recovered Fenton project's real
  `raw_json`** (the near-empty-structural-data case: no general-notes sheet,
  `total_sqft` may be 0) — confirm it renders without crashing, producing a
  valid but mostly-empty PDF rather than a blank/broken one.

- [ ] **Step 3: Fix anything that looks wrong or ugly found during this real-data
  pass** (expected: minor formatting issues rather than logic bugs, since all
  logic was TDD'd against the exact verified formulas in Task 1 — but real
  data in this project has repeatedly surfaced things synthetic fixtures
  don't). Add a regression test for anything that was a genuine logic bug, not
  just a cosmetic fix.

- [ ] **Step 4: If any fixes were made, commit them**

```bash
git add -A
git commit -m "fix: address issues found validating order-list report against real pipeline data"
```
