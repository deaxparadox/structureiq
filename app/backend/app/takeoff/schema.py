"""Facts the takeoff agent records. These are *observations about the
building*, not order lines: the rules engine (rules.py) turns them into a
Ganahl-style order deterministically, so estimator conventions live in code
we can test, not in a prompt."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Kind = Literal[
    # individual members (one fact per labelled member / group of identical members)
    "beam", "header", "post", "ridge", "hip_valley", "ledger", "blocking", "rim", "fascia",
    # repetitive framing (one fact per bay/area with spacing + extent)
    "floor_joist", "ceiling_joist", "rafter", "i_joist",
    # walls (one fact per level x stud size x height)
    "wall",
    # sheathing / panels (one fact per level x use)
    "sheathing",
    # hardware & proprietary panels
    "holdown", "strap", "hanger", "clip", "post_base", "post_cap", "anchor", "shear_panel",
    "other",
]

Method = Literal["read", "measured", "counted", "derived", "assumed"]


class Fact(BaseModel):
    id: Optional[int] = Field(None, description="Assigned by record(); use with delete_facts to correct mistakes")
    kind: Kind
    level: str = Field(description="Order section this belongs to, e.g. '1ST FLOOR', '2ND FLOOR', 'ROOF', 'GARAGE', 'GARAGE ROOF', 'FOUNDATION'. Floor framing that SUPPORTS level N+1 belongs to level N's section (that's how lumber yards section orders).")
    mark: Optional[str] = Field(None, description="Plan label/mark, e.g. 'B3', 'HDR', 'FB-1', 'HDU8'")
    size: Optional[str] = Field(None, description="Nominal size for sawn lumber '6x10', '2x12'; actual for engineered '5 1/4x11 7/8'; TJI depth+series '11 7/8 TJI 230'")
    material: Optional[str] = Field(None, description="'DF #1', 'DF #2', 'PSL 2.2E', 'LVL 2.0E', 'GLB 24F-V4', 'PT DF #2', 'CDX 15/32 STR I', ...")
    qty: float = Field(1, description="Pieces (members/hardware), or 0 when the fact is an area/LF quantity")
    length_ft: Optional[float] = Field(None, description="Clear span / piece length as measured on the plan, BEFORE bearing allowance or stock rounding")
    spacing_in: Optional[float] = Field(None, description="o.c. spacing for joists/rafters/studs")
    extent_ft: Optional[float] = Field(None, description="For joists/rafters: width of the bay measured PERPENDICULAR to the members (qty = extent/spacing+1)")
    varying_length: Optional[bool] = Field(None, description="Joists/rafters whose length tapers across the bay (hip/valley jacks, triangular areas). Then length_ft = the LONGEST member; code cuts jacks in pairs from full-length stock")
    ply: Optional[int] = Field(None, description="Members per location, e.g. 2 for '(2) 2x10' or 'DBL'")
    lf: Optional[float] = Field(None, description="Linear feet: wall length, sill length, strap coil, etc.")
    height_ft: Optional[float] = Field(None, description="Wall plate height (walls), or post height")
    area_sqft: Optional[float] = Field(None, description="Plan area for sheathing / floor / roof")
    pitch: Optional[str] = Field(None, description="Roof pitch like '4:12' for rafters/roof sheathing")
    model: Optional[str] = Field(None, description="Hardware model exactly as specified, e.g. 'HDU8-SDS2.5', 'MST48', 'HFX2410'")
    exterior: Optional[bool] = Field(None, description="Walls: exterior wall?")
    page: int
    x: Optional[float] = None
    y: Optional[float] = None
    method: Method
    evidence: str = Field(description="Quoted plan text and/or how it was measured/counted")
    confidence: float = Field(ge=0, le=1)


class ProjectSettings(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    levels: list[str] = Field(default_factory=list, description="Order sections in build order")
    plate_height_ft: dict[str, float] = Field(default_factory=dict, description="level -> top-of-plate height of that level's walls")
    stud_spacing_in: Optional[float] = 16
    lumber_grades: dict[str, str] = Field(default_factory=dict, description="e.g. {'studs':'DF #2','posts':'DF #1','beams':'DF #1','joists':'DF #2'} from general notes")
    sill_treatment: Optional[str] = None
    roof_pitch: Optional[str] = None
    interior_walls_drawn: dict[str, bool] = Field(default_factory=dict, description="level -> are that level's interior partitions actually drawn on some sheet in this set (structural sheets often omit them)? false => code adds an interior-wall allowance")
    scope: Optional[str] = Field(None, description="'new' (new building/full rebuild) or 'remodel' (addition/partial: only new framing is ordered)")
    notes: list[str] = Field(default_factory=list, description="Assumptions, conflicts, missing info the estimator must know")
