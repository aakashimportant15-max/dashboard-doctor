"""Generate docs/images/architecture.png with matplotlib (offline, no network).

Draws the Dashboard Doctor data-flow: loader -> cleaning -> profiler ->
{quality, stats_tests} -> chart_rules -> chart_data -> renderer +
{insights, kpi, design_rules} -> pipeline -> app/CLI.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless, offline
import matplotlib.patches as mpatches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "images" / "architecture.png"

BOXES = [
    # (x, y, w, h, label, color)
    (0.02, 0.78, 0.20, 0.14, "CSV / Excel upload\n(in-memory, no disk)", "#dbeafe"),
    (0.28, 0.78, 0.20, 0.14, "loader\n(chunked >100 MB)", "#dbeafe"),
    (0.54, 0.78, 0.20, 0.14, "cleaning\n(dtype, dates, dupes)", "#dbeafe"),
    (0.02, 0.52, 0.20, 0.14, "profiler\n(types, patterns, PII)", "#dcfce7"),
    (0.28, 0.52, 0.20, 0.14, "quality\n(score + fixes)", "#dcfce7"),
    (0.54, 0.52, 0.20, 0.14, "stats_tests\n(seeded 50k sample)", "#dcfce7"),
    (0.28, 0.26, 0.20, 0.14, "chart_rules\n(diverse top-3)", "#fef9c3"),
    (0.54, 0.26, 0.20, 0.14, "chart_data\n(displayed series)", "#fef9c3"),
    (0.02, 0.26, 0.20, 0.14, "insights / kpi\n(base reused)", "#fef9c3"),
    (0.54, 0.02, 0.20, 0.14, "renderer (Plotly)\n+ design_rules", "#fee2e2"),
    (0.28, 0.02, 0.20, 0.14, "pipeline.analyze()\n(cached)", "#e5e7eb"),
    (0.80, 0.40, 0.18, 0.16, "Streamlit app\n+ CLI\n+ offline exports", "#f3e8ff"),
]

ARROWS = [
    ((0.22, 0.85), (0.28, 0.85)),  # upload -> loader
    ((0.48, 0.85), (0.54, 0.85)),  # loader -> cleaning
    ((0.64, 0.78), (0.12, 0.66)),  # cleaning -> profiler
    ((0.12, 0.52), (0.28, 0.59)),  # profiler -> quality
    ((0.48, 0.59), (0.54, 0.59)),  # quality -> stats
    ((0.12, 0.52), (0.28, 0.33)),  # profiler -> chart_rules
    ((0.48, 0.33), (0.54, 0.33)),  # chart_rules -> chart_data
    ((0.12, 0.40), (0.28, 0.33)),  # insights -> chart_rules (feedback)
    ((0.64, 0.26), (0.64, 0.16)),  # chart_data -> renderer
    ((0.48, 0.09), (0.54, 0.09)),  # pipeline -> renderer
    ((0.74, 0.09), (0.80, 0.44)),  # renderer -> app
    ((0.11, 0.26), (0.11, 0.02)),  # ... pipeline sits under everything
]


def main() -> int:
    fig, ax = plt.subplots(figsize=(11, 6.5), dpi=150)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    for x, y, w, h, label, color in BOXES:
        ax.add_patch(
            mpatches.FancyBboxPatch(
                (x, y),
                w,
                h,
                boxstyle="round,pad=0.012",
                facecolor=color,
                edgecolor="#374151",
                linewidth=1.2,
            )
        )
        ax.text(x + w / 2, y + h / 2, label, ha="center", va="center", fontsize=9.5)
    for (x0, y0), (x1, y1) in ARROWS:
        ax.annotate(
            "",
            xy=(x1, y1),
            xytext=(x0, y0),
            arrowprops=dict(arrowstyle="->", color="#374151", lw=1.3),
        )
    ax.text(0.5, 0.97, "Dashboard Doctor architecture", ha="center", fontsize=14, weight="bold")
    ax.text(
        0.5,
        0.935,
        "100% offline at runtime; no upload, export or data/real file ever touches disk",
        ha="center",
        fontsize=9,
        color="#4b5563",
    )
    fig.tight_layout()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, bbox_inches="tight")
    size = OUT.stat().st_size
    if size <= 0:
        raise RuntimeError(f"{OUT} was written empty")
    print(f"wrote {OUT} ({size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
