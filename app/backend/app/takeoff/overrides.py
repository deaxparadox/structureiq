"""Estimator corrections to the AI's assumptions -> corrected order, instantly.

Structural sheets often don't show wall heights, stud sizes of partitions or the roof
pitch (they live on the architectural set), so the agent has to assume them — and on
508 Via those assumptions were the biggest source of error (2nd floor 9' vs real 8',
garage 2x4 9' vs real 2x6 10'). The recorded facts are kept as-is in raw_json; this
module re-applies the user's corrections to them and re-runs the deterministic rules.
No AI call, no API cost, same rules as the original run.
"""
from __future__ import annotations

import dataclasses
import re

from pydantic import BaseModel, Field, field_validator

from .rules import GROUND_RX, build_order, norm_size, parse_size
from .schema import Fact, ProjectSettings

STUDS = ("2x4", "2x6", "2x8")
_PITCH = re.compile(r"^\s*(\d{1,2}(?:\.\d+)?)\s*[:/]\s*12\s*$")
_CRIPPLE_FT = 5.0  # walls shorter than this are cripple/pony walls, not a level's main walls


class Overrides(BaseModel):
    plate_height_ft: dict[str, float] = Field(default_factory=dict, description="level -> wall plate height (ft)")
    exterior_stud: dict[str, str] = Field(default_factory=dict, description="level -> exterior wall stud size")
    interior_stud: dict[str, str] = Field(default_factory=dict, description="level -> interior wall stud size")
    roof_pitch: str | None = Field(None, description="'6:12' — applied to every roof")
    typical_hardware: bool = Field(True, description="include the 'HARDWARE - TYP. (VERIFY)' section")

    @field_validator("plate_height_ft")
    @classmethod
    def _heights(cls, v):
        out = {}
        for lv, h in v.items():
            if not 7 <= float(h) <= 20:
                raise ValueError(f"plate height for {lv} must be between 7 and 20 ft")
            out[lv.upper()] = float(h)
        return out

    @field_validator("exterior_stud", "interior_stud")
    @classmethod
    def _studs(cls, v):
        out = {}
        for lv, s in v.items():
            s = (s or "").lower().replace(" ", "")
            if s not in STUDS:
                raise ValueError(f"stud size for {lv} must be one of {', '.join(STUDS)}")
            out[lv.upper()] = s
        return out

    @field_validator("roof_pitch")
    @classmethod
    def _pitch(cls, v):
        if v in (None, ""):
            return None
        m = _PITCH.match(v)
        if not m or not 0 < float(m.group(1)) <= 24:
            raise ValueError("roof pitch must look like '6:12'")
        return f"{float(m.group(1)):g}:12"


def _stud(size: str | None) -> str:
    p = parse_size(size or "2x6")
    return f"{int(min(p))}x{int(max(p))}" if p else "2x6"


def _main_walls(facts: list[Fact]) -> list[Fact]:
    return [f for f in facts if f.kind == "wall" and f.lf and (f.height_ft or 8) >= _CRIPPLE_FT and "ROOF" not in f.level.upper()]


def _dominant(walls: list[Fact]) -> str | None:
    lf: dict[str, float] = {}
    for f in walls:
        lf[_stud(f.size)] = lf.get(_stud(f.size), 0) + f.lf
    return max(lf, key=lf.get) if lf else None


def assumptions(facts: list[Fact], settings: ProjectSettings, ov: Overrides | None = None) -> dict:
    """What the order assumes per level — the values the 'Adjust assumptions' panel shows."""
    ov = ov or Overrides()
    walls = _main_walls(facts)
    order = [lv.upper() for lv in settings.levels]
    levels = sorted(dict.fromkeys(f.level.upper() for f in walls), key=lambda lv: order.index(lv) if lv in order else len(order))
    out = []
    for lv in levels:
        mine = [f for f in walls if f.level.upper() == lv]
        ai_h = settings.plate_height_ft.get(lv) or max((f.height_ft or 0) for f in mine) or None
        ai_ext = _dominant([f for f in mine if f.exterior])
        ai_int = _dominant([f for f in mine if not f.exterior]) or "2x4"
        out.append({
            "level": lv,
            "plate_height_ft": ov.plate_height_ft.get(lv, ai_h),
            "exterior_stud": ov.exterior_stud.get(lv, ai_ext),
            "interior_stud": ov.interior_stud.get(lv, ai_int),
            "ai": {"plate_height_ft": ai_h, "exterior_stud": ai_ext, "interior_stud": ai_int},
        })
    return {"levels": out, "roof_pitch": ov.roof_pitch or settings.roof_pitch, "ai_roof_pitch": settings.roof_pitch,
            "typical_hardware": ov.typical_hardware}


def assumptions_for(raw: dict) -> dict:
    """assumptions() straight from a saved takeoff_v2 raw_json (original AI values + saved corrections)."""
    facts = [Fact.model_validate(f) for f in raw.get("facts") or []]
    base = ProjectSettings.model_validate(raw.get("settings_original") or raw.get("settings") or {})
    return assumptions(facts, base, Overrides.model_validate(raw.get("overrides") or {}))


def apply_overrides(facts: list[Fact], settings: ProjectSettings, ov: Overrides) -> tuple[list[Fact], ProjectSettings, dict, list[str]]:
    """-> (facts, settings, interior_stud, human-readable notes). Inputs are not mutated."""
    facts = [f.model_copy() for f in facts]
    settings = settings.model_copy(deep=True)
    notes: list[str] = []
    before = assumptions(facts, settings)
    ai = {a["level"]: a["ai"] for a in before["levels"]}

    for lv, h in ov.plate_height_ft.items():
        if ai.get(lv, {}).get("plate_height_ft") == h:
            continue
        settings.plate_height_ft[lv] = h
        for f in facts:
            if f.kind == "wall" and f.level.upper() == lv and (f.height_ft or 8) >= _CRIPPLE_FT:
                f.height_ft = h
        was = ai.get(lv, {}).get("plate_height_ft")
        notes.append(f"{lv}: wall plate height set to {h:g}' (AI assumed {f'{was:g}' if was else '?'}')")

    for lv, stud in ov.exterior_stud.items():
        moved: dict[str, float] = {}
        for f in facts:
            if f.kind == "wall" and f.exterior and f.level.upper() == lv and (f.height_ft or 8) >= _CRIPPLE_FT and _stud(f.size) != stud:
                moved[_stud(f.size)] = moved.get(_stud(f.size), 0) + (f.lf or 0)
                f.size = stud
        if not moved:
            continue
        notes.append(f"{lv}: exterior walls set to {stud} studs (AI had {', '.join(moved)})")
        if re.search(GROUND_RX, lv):
            # a ground-level wall sits on a PT sill of its own width: move that sill LF to the new size
            for old, lf in moved.items():
                for f in facts:
                    if lf <= 0:
                        break
                    if f.kind == "other" and (f.mark or "").upper().startswith("SILL") and f.lf and _stud(f.size) == old:
                        take = min(lf, f.lf)
                        f.lf -= take
                        lf -= take
                        facts.append(f.model_copy(update={"size": stud, "lf": take, "method": "derived",
                                                          "evidence": f"PT sill under {lv} exterior walls, re-sized to {stud} by the estimator"}))

    interior: dict[str, str] = {}
    for lv, stud in ov.interior_stud.items():
        interior[lv] = stud
        changed = False
        for f in facts:
            if f.kind == "wall" and not f.exterior and f.level.upper() == lv and (f.height_ft or 8) >= _CRIPPLE_FT and _stud(f.size) != stud:
                f.size = stud
                changed = True
        if changed or ai.get(lv, {}).get("interior_stud") != stud:
            notes.append(f"{lv}: interior walls set to {stud} studs")

    if ov.roof_pitch and ov.roof_pitch != (settings.roof_pitch or ""):
        notes.append(f"Roof pitch set to {ov.roof_pitch} (AI assumed {settings.roof_pitch or 'none'})")
        settings.roof_pitch = ov.roof_pitch
        for f in facts:
            if f.pitch or f.kind in ("rafter", "hip_valley"):
                f.pitch = ov.roof_pitch

    if not ov.typical_hardware:
        notes.append("Typical (assumed) hardware excluded from the order")
    return facts, settings, interior, notes


def recompute(raw: dict, overrides: dict | Overrides | None = None) -> dict:
    """Rebuild a takeoff_v2 result's order from its recorded facts + the estimator's corrections."""
    ov = overrides if isinstance(overrides, Overrides) else Overrides.model_validate(overrides or {})
    facts = [Fact.model_validate(f) for f in raw.get("facts") or []]
    base = ProjectSettings.model_validate(raw.get("settings_original") or raw.get("settings") or {})
    f2, s2, interior, notes = apply_overrides(facts, base, ov)
    warnings: list[str] = []
    lines = build_order(f2, s2, warnings, interior_stud=interior)
    if not ov.typical_hardware:
        lines = [ln for ln in lines if ln.section != "HARDWARE - TYP. (VERIFY)"]
    out = dict(raw)
    out.update({
        "settings_original": base.model_dump(),
        "settings": s2.model_dump(),
        "overrides": ov.model_dump(),
        "override_notes": notes,
        "assumptions": assumptions(facts, base, ov),
        "order": [dataclasses.asdict(ln) for ln in lines],
        "warnings": warnings,
    })
    return out
