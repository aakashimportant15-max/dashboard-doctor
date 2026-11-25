"""ChartConfig dataclass with validation and JSON round-trips."""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ChartConfig:
    """Serializable description of one chart; the Week-2 renderer will consume this."""

    chart: str
    x: str | None = None
    y: str | None = None
    agg: str | None = None
    sort: str | None = None
    palette: str = "okabe_ito"
    title: str | None = None
    x_label: str | None = None
    y_label: str | None = None
    top_n: int | None = None
    filters: dict[str, Any] = field(default_factory=dict)
    y_axis_zero: bool = True
    trendline: bool = False
    buckets: int | None = None
    text_color: str | None = None

    CHART_TYPES = (
        "line",
        "bar",
        "horizontal_bar",
        "pie",
        "donut",
        "scatter",
        "density",
        "histogram",
        "box",
        "heatmap",
        "stacked_bar",
    )

    def validate(self) -> list[str]:
        """Return a list of validation problems (empty = valid)."""
        problems: list[str] = []
        if self.chart not in self.CHART_TYPES:
            problems.append(f"unknown chart type '{self.chart}'")
        if self.chart in ("pie", "donut") and self.x is None:
            problems.append("pie chart needs a categorical x")
        if (
            self.chart in ("bar", "horizontal_bar", "line", "scatter", "box", "heatmap")
            and self.x is None
        ):
            problems.append(f"'{self.chart}' needs an x column")
        if self.chart in ("line", "scatter", "box") and self.y is None:
            problems.append(f"'{self.chart}' needs a y column")
        if self.top_n is not None and self.top_n < 1:
            problems.append("top_n must be >= 1")
        if self.sort not in (None, "asc", "desc"):
            problems.append(f"unknown sort '{self.sort}'")
        for col, value in (self.filters or {}).items():
            if not isinstance(col, str) or not col.strip():
                problems.append("filter keys must be non-empty column names")
            if isinstance(value, dict):
                problems.append(f"filter for '{col}' must be a scalar value or a list")
        if self.trendline and self.chart not in ("scatter", "density"):
            problems.append("trendline is only valid for scatter charts")
        if self.buckets is not None and self.buckets < 2:
            problems.append("buckets must be >= 2")
        if self.text_color is not None and not self.text_color.startswith("#"):
            problems.append("text_color must be a hex color like '#RRGGBB'")
        return problems

    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChartConfig:
        known = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})

    @classmethod
    def from_json(cls, text: str) -> ChartConfig:
        return cls.from_dict(json.loads(text))

    def copy(self) -> ChartConfig:
        return ChartConfig(**dataclasses.asdict(self))


def chart_config_to_dict(cfg: ChartConfig) -> dict[str, Any]:
    return cfg.to_dict()


def config_from_recommendation(cand: dict[str, Any], rank: int) -> dict[str, Any]:
    """Convert a chart_rules candidate into the public recommendation dict."""
    config = cand["config"]
    return {
        "rank": rank,
        "chart": cand["chart"],
        "x": cand["x"],
        "y": cand["y"],
        "agg": cand["agg"],
        "role": cand["role"],
        "score": cand["score"],
        "reason": cand["reason"],
        "rejected_alternatives": cand.get("rejected_alternatives", []),
        "stats": cand.get("stats", {}),
        "config": config.to_dict(),
        "significant_but_weak": bool(cand.get("significant_but_weak", False)),
    }
