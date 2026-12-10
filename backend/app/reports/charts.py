"""Report charts (PNG), drawn with matplotlib from retrieved data only."""

from __future__ import annotations

import io
import json
import math
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.collections import PatchCollection  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

NAVY, TEAL, INK, GREY, LIGHT = "#102033", "#0e8fa0", "#16181d", "#8b8d93", "#e4e3de"
SERIES = ["#0e8fa0", "#2b4ba5", "#c08a3e", "#5f8f6b", "#8e5a9b", "#c2541f"]
RAMP = ["#e3f1f3", "#b9dde2", "#86c3cc", "#4fa3b1", "#1f7f91", "#0c5a6b"]
DPI = 150
plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": LIGHT, "axes.labelcolor": INK, "xtick.color": GREY, "ytick.color": GREY,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#eeeeea", "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "figure.dpi": DPI,
})
FONT_DIR = font_manager.findfont("DejaVu Sans").rsplit("/", 1)[0]


def _png(fig) -> bytes:  # noqa: ANN001
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=DPI, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def _axis_fmt(unit: str):  # noqa: ANN202
    from matplotlib.ticker import FuncFormatter

    def f(v: float, _: Any) -> str:
        a = abs(v)
        if unit == "₹ crore" and a >= 1e5:
            return f"{v / 1e5:.1f}L cr"
        if a >= 1e7:
            return f"{v / 1e7:.1f} cr"
        if a >= 1e5:
            return f"{v / 1e5:.1f} L"
        if a >= 1000:
            return f"{v / 1000:.0f}k"
        return f"{v:g}"

    return FuncFormatter(f)


def line_chart(spec: dict) -> bytes:
    """Hourly, daily and monthly series are drawn on a true time axis, so gaps in the data stay visible;
    annual and survey series use their published period labels."""
    from datetime import datetime

    import matplotlib.dates as mdates

    fig, ax = plt.subplots(figsize=(6.6, 2.8))
    timed = spec.get("granularity") in ("hour", "day", "month")
    labels: list[str] = []
    for s in spec["series"][:6]:
        for p in s["points"]:
            if p.get("value") is not None and p.get("label") not in labels:
                labels.append(p.get("label", ""))
    for k, s in enumerate(spec["series"][:6]):
        pts = [p for p in s["points"] if p.get("value") is not None]
        if not pts:
            continue
        ys = [p["value"] for p in pts]
        if timed and all(p.get("t") for p in pts):
            xs = [datetime.fromisoformat(p["t"]) for p in pts]
            if len(xs) > 2:  # break the line where readings are missing (gap > 3x the usual interval)
                gaps = sorted((b - a).total_seconds() for a, b in zip(xs, xs[1:], strict=False))
                usual = gaps[len(gaps) // 2] or 1
                bx, by = [xs[0]], [ys[0]]
                for (a, b), y in zip(zip(xs, xs[1:], strict=False), ys[1:], strict=False):
                    if (b - a).total_seconds() > 3 * usual:
                        bx.append(a + (b - a) / 2)
                        by.append(float("nan"))
                    bx.append(b)
                    by.append(y)
                xs, ys = bx, by
        else:
            xs = [labels.index(p.get("label", "")) for p in pts]
        ax.plot(xs, ys, color=SERIES[k % len(SERIES)], lw=1.8, marker="o" if len(pts) <= 14 else None, ms=3, label=s["label"])
    if timed:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b" if spec.get("granularity") != "month" else "%b %Y"))
    else:
        step = max(1, math.ceil(len(labels) / 8))
        idx = list(range(len(labels)))
        ax.set_xticks(idx[::step], [lb[:20] for lb in labels][::step], rotation=0)
    ax.yaxis.set_major_formatter(_axis_fmt(spec.get("unit", "")))
    ax.set_ylabel(spec.get("unit", ""), fontsize=8)
    if len(spec["series"]) > 1:
        ax.legend(loc="upper left", ncols=min(4, len(spec["series"])), fontsize=7.5)
    return _png(fig)


def bar_chart(spec: dict) -> bytes:
    items = spec["items"][:15][::-1]
    fig, ax = plt.subplots(figsize=(6.6, 0.28 * len(items) + 0.7))
    hl = set(spec.get("highlight") or [])
    colors = [NAVY if i["id"] in hl else TEAL for i in items]
    ax.barh([i["label"][:28] for i in items], [i["value"] for i in items], color=colors, height=0.62)
    ax.xaxis.set_major_formatter(_axis_fmt(spec.get("unit", "")))
    ax.grid(axis="y", visible=False)
    ax.tick_params(axis="y", colors=INK, labelsize=7.5)
    ax.set_xlabel(spec.get("unit", ""), fontsize=8)
    return _png(fig)


def _geoms(db: Session, level: str, state_id: str | None) -> list[tuple[str, dict]]:
    rows = db.execute(text(
        """
        SELECT r.id, ST_AsGeoJSON(ST_SimplifyPreserveTopology(b.geom, :tol), 3) AS g
        FROM geographic_boundaries b JOIN regions r ON r.id = b.region_id
        WHERE r.level = :l AND (CAST(:st AS text) IS NULL OR r.state_id = :st)
        """), {"l": level, "st": state_id, "tol": 0.02 if level == "state" else 0.008}).all()
    return [(r.id, json.loads(r.g)) for r in rows if r.g]


def map_chart(db: Session, spec: dict) -> bytes | None:
    geoms = _geoms(db, spec["level"], spec.get("state_id"))
    if not geoms:
        return None
    values = {k: v for k, v in spec["values"].items() if v is not None}
    vals = sorted(values.values())
    edges = [vals[min(len(vals) - 1, int(q * (len(vals) - 1)))] for q in (0, 1 / 6, 2 / 6, 3 / 6, 4 / 6, 5 / 6, 1)] if vals else []
    k = math.cos(math.radians(22))

    def color(v: float | None) -> str:
        if v is None or not edges:
            return "#f1f1ee"
        for i in range(6):
            if v <= edges[i + 1]:
                return RAMP[i]
        return RAMP[-1]

    patches, faces, edgecols, widths = [], [], [], []
    hl = set(spec.get("highlight") or [])
    for rid, g in geoms:
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"] if g["type"] == "MultiPolygon" else []
        for poly in polys:
            ring = poly[0]
            patches.append(Polygon([(x * k, y) for x, y in ring], closed=True))
            faces.append(color(values.get(rid)))
            edgecols.append(NAVY if rid in hl else "#ffffff")
            widths.append(1.2 if rid in hl else 0.3)
    fig, ax = plt.subplots(figsize=(6.4, 5.0))
    ax.add_collection(PatchCollection(patches, facecolors=faces, edgecolors=edgecols, linewidths=widths))
    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    if edges:
        from matplotlib.patches import Patch

        fmt = _axis_fmt(spec.get("unit", ""))
        handles = [Patch(facecolor=RAMP[i], label=f"{fmt(edges[i], None)} – {fmt(edges[i + 1], None)}") for i in range(6)]
        handles.append(Patch(facecolor="#f1f1ee", edgecolor=LIGHT, label="No data"))
        ax.legend(handles=handles, loc="center left", fontsize=7, title=spec.get("unit", ""), title_fontsize=7.5, bbox_to_anchor=(1.0, 0.25))
    return _png(fig)


def scatter_chart(spec: dict) -> bytes:
    fig, ax = plt.subplots(figsize=(5.6, 3.4))
    ax.scatter([p["x"] for p in spec["points"]], [p["y"] for p in spec["points"]], s=14, color=TEAL, alpha=0.85)
    ax.set_xlabel(spec["x_label"], fontsize=8)
    ax.set_ylabel(spec["y_label"], fontsize=8)
    return _png(fig)


def render(db: Session, spec: dict) -> bytes | None:
    kind = spec.get("kind")
    try:
        if kind == "line":
            return line_chart(spec)
        if kind == "bar":
            return bar_chart(spec)
        if kind == "map":
            return map_chart(db, spec)
        if kind == "scatter":
            return scatter_chart(spec)
    except Exception:  # noqa: BLE001 - a chart that cannot be drawn is omitted, never faked
        plt.close("all")
        return None
    return None
