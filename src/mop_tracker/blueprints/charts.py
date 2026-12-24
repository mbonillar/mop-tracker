"""Chart blueprint: PNG rendering plus a full-page presentation view."""

from flask import Blueprint, Response, abort, render_template, request

from mop_tracker.db import get_db
from mop_tracker.services import metrics_service
from mop_tracker.services.chart_service import CHART_TITLES, CHARTS

bp = Blueprint("charts", __name__, url_prefix="/charts")


def _validated_period() -> str:
    period = request.args.get("period", "week")
    return period if period in metrics_service.PERIODS else "week"


@bp.get("/<name>.png")
def chart_png(name: str) -> Response:
    """Render the named chart as a PNG for the requested period and size."""
    renderer = CHARTS.get(name)
    if renderer is None:
        abort(404)
    size = "large" if request.args.get("size") == "large" else "normal"
    png = renderer(get_db(), _validated_period(), size)
    return Response(png, mimetype="image/png", headers={"Cache-Control": "no-store"})


@bp.get("/<name>")
def chart_page(name: str) -> str:
    """Full-page expanded chart view, sized for presentation screenshots."""
    if name not in CHARTS:
        abort(404)
    return render_template(
        "chart_page.html",
        name=name,
        title=CHART_TITLES[name],
        period=_validated_period(),
        periods=metrics_service.PERIODS,
    )
