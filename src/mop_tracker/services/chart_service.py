"""Matplotlib chart rendering (server-side PNGs).

Each function takes pre-aggregated metrics and returns PNG bytes, so the
Flask layer can serve them straight to an ``<img>`` tag. The Agg backend is
forced because there is no display inside a container — think of it as a
photo printer rather than a monitor.
"""

import io
import logging
import sqlite3

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from mop_tracker.services import metrics_service

log = logging.getLogger(__name__)

# Render presets: figsize, DPI, and tick-label font size. "large" is sized
# for full-page presentation screenshots, like printing a poster instead of
# a photo from the same negative.
_SIZES: dict[str, tuple[tuple[float, float], int, int]] = {
    "normal": ((8, 4), 120, 8),
    "large": ((14, 7.5), 160, 11),
}

_COLORS = {
    "passed": "#2e8b57",
    "failed": "#c0392b",
    "line": "#1f6fb2",
    "Technical": "#c0392b",
    "Cosmetic": "#e67e22",
    "MMOP/Process": "#1f6fb2",
    "Other": "#7f8c8d",
}


def _preset(size: str) -> tuple[tuple[float, float], int, int]:
    return _SIZES.get(size, _SIZES["normal"])


def _render(fig: Figure, size: str) -> bytes:
    """Serialize a figure to PNG bytes and release its memory."""
    _, dpi, _ = _preset(size)
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png", dpi=dpi)
    plt.close(fig)
    return buf.getvalue()


def _new_axes(title: str, period: str, size: str) -> tuple[Figure, plt.Axes]:
    figsize, _, font = _preset(size)
    fig, ax = plt.subplots(figsize=figsize)
    ax.set_title(f"{title} (by {period})", fontsize=font + 4)
    ax.grid(axis="y", alpha=0.3)
    return fig, ax


def _style_x_labels(ax: plt.Axes, labels: list[str], size: str) -> None:
    _, _, font = _preset(size)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=font)


def _empty_chart(message: str, size: str) -> bytes:
    figsize, _, _ = _preset(size)
    fig, ax = plt.subplots(figsize=figsize)
    ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=12, color="#7f8c8d")
    ax.axis("off")
    return _render(fig, size)


def pass_rate_chart(conn: sqlite3.Connection, period: str, size: str = "normal") -> bytes:
    """Line chart of pass rate per period bucket."""
    metrics = [m for m in metrics_service.compute_metrics(conn, period) if m.reviewed]
    if not metrics:
        return _empty_chart("No reviewed MOPs yet", size)

    labels = [m.period for m in metrics]
    rates = [100 * (m.pass_rate or 0) for m in metrics]
    fig, ax = _new_axes("Tech Review Pass Rate", period, size)
    ax.plot(range(len(labels)), rates, marker="o", color=_COLORS["line"])
    ax.set_ylabel("Pass rate (%)")
    ax.set_ylim(0, 105)
    _style_x_labels(ax, labels, size)
    return _render(fig, size)


def pass_fail_chart(conn: sqlite3.Connection, period: str, size: str = "normal") -> bytes:
    """Grouped bar chart of passed vs failed reviews per period bucket."""
    metrics = metrics_service.compute_metrics(conn, period)
    if not metrics:
        return _empty_chart("No data yet", size)

    labels = [m.period for m in metrics]
    xs = range(len(labels))
    width = 0.4
    fig, ax = _new_axes("Passed vs Failed Reviews", period, size)
    ax.bar([x - width / 2 for x in xs], [m.passed for m in metrics], width,
           label="Passed", color=_COLORS["passed"])
    ax.bar([x + width / 2 for x in xs], [m.failed for m in metrics], width,
           label="Failed", color=_COLORS["failed"])
    ax.set_ylabel("Reviews")
    ax.legend()
    _style_x_labels(ax, labels, size)
    return _render(fig, size)


def fpy_chart(conn: sqlite3.Connection, period: str, size: str = "normal") -> bytes:
    """Line chart of first-pass yield per period bucket."""
    fpy = [f for f in metrics_service.compute_fpy(conn, period) if f.first_reviews]
    if not fpy:
        return _empty_chart("No first reviews yet", size)

    labels = [f.period for f in fpy]
    values = [100 * (f.fpy or 0) for f in fpy]
    fig, ax = _new_axes("First Pass Yield", period, size)
    ax.plot(range(len(labels)), values, marker="s", color=_COLORS["passed"])
    ax.set_ylabel("FPY (%)")
    ax.set_ylim(0, 105)
    _style_x_labels(ax, labels, size)
    return _render(fig, size)


def category_chart(conn: sqlite3.Connection, period: str, size: str = "normal") -> bytes:
    """Stacked bar chart of corrections by category per period bucket."""
    labels, series = metrics_service.corrections_by_category(conn, period)
    if not labels:
        return _empty_chart("No corrections recorded yet", size)

    fig, ax = _new_axes("Corrections by Category", period, size)
    bottoms = [0] * len(labels)
    for category, counts in series.items():
        ax.bar(range(len(labels)), counts, bottom=bottoms, label=category,
               color=_COLORS.get(category, "#7f8c8d"))
        bottoms = [b + c for b, c in zip(bottoms, counts, strict=True)]
    ax.set_ylabel("Corrections")
    ax.legend(fontsize=_preset(size)[2])
    _style_x_labels(ax, labels, size)
    return _render(fig, size)


CHARTS = {
    "pass-rate": pass_rate_chart,
    "pass-fail": pass_fail_chart,
    "fpy": fpy_chart,
    "categories": category_chart,
}

CHART_TITLES = {
    "pass-rate": "Tech Review Pass Rate",
    "pass-fail": "Passed vs Failed Reviews",
    "fpy": "First Pass Yield",
    "categories": "Corrections by Category",
}
