from typing import Literal
from pydantic import BaseModel, Field

from app.models.schemas import ModelJoin

Aggregate = Literal[
    "none", "sum", "mean", "count", "nunique", "min", "max", "median", "std", "var",
    "percentile", "percent_total", "running_total", "cumulative_average",
]


class StudioSource(BaseModel):
    dataset_id: str = Field(pattern=r"^[0-9a-f]{12}$")
    joins: list[ModelJoin] = Field(default_factory=list, max_length=8)
    allow_expansion: bool = False


class StudioFilter(BaseModel):
    column: str = Field(min_length=1, max_length=256)
    op: Literal["eq", "exact", "ne", "gt", "ge", "lt", "le", "between", "in", "contains", "not_contains", "missing", "present"]
    value: str = Field(default="", max_length=300)
    end: str = Field(default="", max_length=300)
    values: list[str] = Field(default_factory=list, max_length=100)
    logic: Literal["and", "or"] = "and"


class StudioSelection(BaseModel):
    mode: Literal["all", "checked", "range", "top", "bottom", "sample"] = "all"
    checked: list[int] = Field(default_factory=list, max_length=10_000)
    excluded: list[int] = Field(default_factory=list, max_length=10_000)
    first: int = Field(default=1, ge=1)
    last: int = Field(default=100, ge=1)
    n: int = Field(default=100, ge=1, le=100_000)
    order_by: str = Field(default="", max_length=256)
    seed: int = Field(default=42, ge=0, le=2**32 - 1)
    missing: Literal["keep", "drop", "zero"] = "keep"
    deduplicate: bool = False


class StudioMeasure(BaseModel):
    column: str = Field(min_length=1, max_length=256)
    aggregate: Aggregate = "none"
    percentile: float = Field(default=90, ge=0, le=100)


class StudioFields(BaseModel):
    x: str = ""
    y: list[StudioMeasure] = Field(default_factory=list, max_length=8)
    secondary: list[StudioMeasure] = Field(default_factory=list, max_length=4)
    legend: str = ""
    color: str = ""
    size: str = ""
    group: str = ""
    values: str = ""
    tooltip: list[str] = Field(default_factory=list, max_length=8)
    facet_row: str = ""
    facet_col: str = ""
    z: str = ""
    open: str = ""
    high: str = ""
    low: str = ""
    close: str = ""
    latitude: str = ""
    longitude: str = ""
    location: str = ""
    target: str = ""
    frame: str = ""

    def columns(self) -> list[str]:
        fields = self.model_dump(exclude={"y", "secondary", "tooltip"})
        return list(dict.fromkeys([
            *(column for column in fields.values() if column),
            *(item.column for item in self.y + self.secondary),
            *self.tooltip,
        ]))


class StudioQuery(BaseModel):
    source: StudioSource
    fields: StudioFields = Field(default_factory=StudioFields)
    filters: list[StudioFilter] = Field(default_factory=list, max_length=24)
    dashboard_filters: list[StudioFilter] = Field(default_factory=list, max_length=12)
    cross_filters: list[StudioFilter] = Field(default_factory=list, max_length=4)
    search: str = Field(default="", max_length=150)
    selection: StudioSelection = Field(default_factory=StudioSelection)
    top_groups: int | None = Field(default=None, ge=1, le=1000)


class StudioChartQuery(StudioQuery):
    chart: str = Field(min_length=1, max_length=60)
    orientation: Literal["auto", "horizontal", "vertical"] = "auto"
    period: int = Field(default=7, ge=2, le=365)
    horizon: int = Field(default=7, ge=1, le=90)
    positive: str = Field(default="", max_length=256)
    benchmark: float | None = Field(default=None, allow_inf_nan=False)


class StudioTile(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    title: str = Field(default="", max_length=140)
    query: StudioChartQuery
    style: dict = Field(default_factory=dict)
    width: int = Field(default=6, ge=3, le=12)
    height: int = Field(default=380, ge=260, le=900)


class StudioDashboard(BaseModel):
    id: str = Field(min_length=8, max_length=64, pattern=r"^[a-zA-Z0-9-]+$")
    name: str = Field(min_length=1, max_length=100)
    charts: list[StudioTile] = Field(default_factory=list, max_length=64)
    filters: list[StudioFilter] = Field(default_factory=list, max_length=12)
