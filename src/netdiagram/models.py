from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator


DeviceType = Literal[
    "router",
    "switch",
    "ap",
    "camera",
    "server",
    "terminal",
    "satellite",
    "fiber_link",
]

LinkType = Literal["utp", "fiber", "coax", "wifi"]
LayoutDirection = Literal["auto", "horizontal", "vertical"]
VerticalOrder = Literal["top_down", "bottom_up"]
SpatialPosition = Literal[
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
    "center",
    "near_stack",
    "top",
    "bottom",
    "left",
    "right",
]

_POSITION_ALIASES = {
    "top_left": "top_left",
    "top-left": "top_left",
    "upper_left": "top_left",
    "esquina_superior_izquierda": "top_left",
    "top_right": "top_right",
    "top-right": "top_right",
    "upper_right": "top_right",
    "esquina_superior_derecha": "top_right",
    "bottom_left": "bottom_left",
    "bottom-left": "bottom_left",
    "lower_left": "bottom_left",
    "esquina_inferior_izquierda": "bottom_left",
    "bottom_right": "bottom_right",
    "bottom-right": "bottom_right",
    "lower_right": "bottom_right",
    "esquina_inferior_derecha": "bottom_right",
    "center": "center",
    "centre": "center",
    "centro": "center",
    "near_stack": "near_stack",
    "near-stack": "near_stack",
    "at_stack": "near_stack",
    "stack": "near_stack",
    "top": "top",
    "arriba": "top",
    "bottom": "bottom",
    "abajo": "bottom",
    "left": "left",
    "izquierda": "left",
    "right": "right",
    "derecha": "right",
}


class SiteSpec(BaseModel):
    name: str = Field(default="Sitio de Red", min_length=1)
    width_m: Optional[float] = Field(default=30.0, gt=0)
    length_m: Optional[float] = Field(default=20.0, gt=0)
    area_sqm: Optional[float] = Field(default=None, gt=0)
    scale_px_per_m: float = Field(default=12.0, gt=0)
    layout_direction: LayoutDirection = Field(default="auto")
    vertical_order: VerticalOrder = Field(default="top_down")

    @model_validator(mode="after")
    def _compute_area(self) -> "SiteSpec":
        if self.area_sqm is None and self.width_m and self.length_m:
            self.area_sqm = round(float(self.width_m) * float(self.length_m), 1)
        return self


class ZoneSpec(BaseModel):
    name: str = Field(..., min_length=1)
    floor_level: int = Field(default=1)
    layout_hint: Optional[str] = Field(default=None)

    @model_validator(mode="after")
    def _force_single_floor(self) -> "ZoneSpec":
        self.floor_level = 1
        return self


class DeviceSpec(BaseModel):
    id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    type: DeviceType = Field(default="terminal")
    zone: str = Field(default="General", min_length=1)
    floor_level: int = Field(default=1)
    stack_group: Optional[str] = Field(default=None)
    position: Optional[SpatialPosition] = Field(default=None)

    @model_validator(mode="before")
    @classmethod
    def _normalize_position_before(cls, data: object) -> object:
        if isinstance(data, dict) and "position" in data:
            raw_pos = data.get("position")
            if isinstance(raw_pos, str):
                key = raw_pos.strip().lower().replace(" ", "_")
                data = {**data, "position": _POSITION_ALIASES.get(key)}
            elif raw_pos is not None:
                data = {**data, "position": None}
        return data

    @model_validator(mode="after")
    def _force_single_floor(self) -> "DeviceSpec":
        self.floor_level = 1
        return self


class LinkSpec(BaseModel):
    source: str = Field(..., min_length=1)
    target: str = Field(..., min_length=1)
    link_type: LinkType = Field(default="utp")
    length_m: Optional[float] = Field(default=None, gt=0)
    estimated_length: bool = Field(default=True)

    @model_validator(mode="after")
    def _sync_estimate_flag(self) -> "LinkSpec":
        if self.length_m is not None and self.length_m > 0:
            self.estimated_length = False
        return self


class NetworkDiagram(BaseModel):
    site: SiteSpec = Field(default_factory=SiteSpec)
    zones: List[ZoneSpec] = Field(default_factory=list)
    devices: List[DeviceSpec] = Field(default_factory=list)
    links: List[LinkSpec] = Field(default_factory=list)
    layout_direction: LayoutDirection = Field(default="auto")
    vertical_order: VerticalOrder = Field(default="top_down")

    @model_validator(mode="after")
    def _align_direction(self) -> "NetworkDiagram":
        if self.layout_direction == "auto" and self.site.layout_direction != "auto":
            self.layout_direction = self.site.layout_direction
        elif self.site.layout_direction == "auto" and self.layout_direction != "auto":
            self.site.layout_direction = self.layout_direction

        if self.vertical_order != "top_down":
            self.site.vertical_order = self.vertical_order
        elif self.vertical_order != "top_down":
            self.vertical_order = self.site.vertical_order
        return self