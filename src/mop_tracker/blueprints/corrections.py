"""Corrections blueprint: entry form and filtered table."""

import logging
from datetime import date

from flask import Blueprint, render_template, request

from mop_tracker.db import get_db
from mop_tracker.models import CATEGORIES
from mop_tracker.services import correction_service
from mop_tracker.utils.forms import parse_date

log = logging.getLogger(__name__)

bp = Blueprint("corrections", __name__, url_prefix="/corrections")


def _corrections_table() -> str:
    db = get_db()
    return render_template(
        "partials/corrections_table.html",
        corrections=correction_service.list_corrections(
            db,
            category=request.values.get("category") or None,
            search=request.values.get("search", ""),
        ),
    )


@bp.get("/")
def index() -> str:
    """Corrections page: entry form and table."""
    return render_template(
        "corrections.html", categories=CATEGORIES, today=date.today().isoformat()
    )


@bp.get("/table")
def table() -> str:
    """HTMX partial: filtered corrections table."""
    return _corrections_table()


@bp.post("/add")
def add_correction() -> str:
    """Add a correction, then return the refreshed table."""
    db = get_db()
    try:
        correction_service.add_correction(
            db,
            chg=request.form.get("chg", ""),
            hostname=request.form.get("hostname", ""),
            correction_date=parse_date(request.form.get("correction_date")),
            submit_date=parse_date(request.form.get("submit_date")),
            category=request.form.get("category", "Other"),
            fault_summary=request.form.get("fault_summary", ""),
            notes=request.form.get("notes", ""),
        )
    except ValueError as exc:
        log.exception("Failed to add correction")
        return render_template("partials/flash.html", error=str(exc))
    return _corrections_table()


@bp.delete("/<int:correction_id>")
def delete_correction(correction_id: int) -> str:
    """Delete a correction, then return the refreshed table."""
    correction_service.delete_correction(get_db(), correction_id)
    return _corrections_table()
