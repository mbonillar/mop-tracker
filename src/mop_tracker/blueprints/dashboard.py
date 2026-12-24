"""Dashboard blueprint: headline cards, metrics table, and chart panel."""

from flask import Blueprint, render_template, request

from mop_tracker.db import get_db
from mop_tracker.services import metrics_service

bp = Blueprint("dashboard", __name__)


def _selected_period() -> str:
    period = request.args.get("period", "week")
    return period if period in metrics_service.PERIODS else "week"


@bp.get("/")
def index() -> str:
    """Full dashboard page."""
    db = get_db()
    period = _selected_period()
    return render_template(
        "dashboard.html",
        totals=metrics_service.summary_totals(db),
        metrics=metrics_service.compute_metrics(db, period),
        fpy=metrics_service.compute_fpy(db, period),
        period=period,
    )


@bp.get("/metrics")
def metrics_panel() -> str:
    """HTMX partial: metrics table + charts for the chosen period."""
    db = get_db()
    period = _selected_period()
    return render_template(
        "partials/metrics_panel.html",
        metrics=metrics_service.compute_metrics(db, period),
        fpy=metrics_service.compute_fpy(db, period),
        period=period,
    )
