"""Reviews blueprint: raw-note paste ingestion and manual event entry."""

import logging
from datetime import date

from flask import Blueprint, Response, render_template, request

from mop_tracker.db import get_db
from mop_tracker.services import review_service
from mop_tracker.services.csv_import import (
    MAX_ERRORS_REPORTED,
    SAMPLE_CSV,
    CsvFormatError,
    import_csv,
)
from mop_tracker.utils.forms import parse_date

log = logging.getLogger(__name__)

bp = Blueprint("reviews", __name__, url_prefix="/reviews")


def _events_table() -> str:
    db = get_db()
    return render_template(
        "partials/events_table.html",
        events=review_service.list_events(
            db,
            event_type=request.values.get("type") or None,
            search=request.values.get("search", ""),
        ),
    )


@bp.get("/")
def index() -> str:
    """Reviews page: paste form, manual entry form, and events table."""
    return render_template("reviews.html", today=date.today().isoformat())


@bp.get("/table")
def table() -> str:
    """HTMX partial: filtered events table."""
    return _events_table()


@bp.post("/paste")
def paste_note() -> str:
    """Ingest a pasted raw daily note and report what was parsed."""
    db = get_db()
    try:
        note_date = parse_date(request.form.get("note_date"), default=date.today())
        raw_text = request.form.get("raw_text", "").strip()
        if not raw_text:
            return render_template("partials/flash.html", error="Paste a note first.")
        assert note_date is not None
        result = review_service.ingest_raw_note(db, note_date, raw_text)
    except ValueError as exc:
        log.exception("Failed to ingest pasted note")
        return render_template("partials/flash.html", error=str(exc))
    return render_template("partials/paste_result.html", result=result)


@bp.post("/add")
def add_event() -> str:
    """Add one manually entered event, then return the refreshed table."""
    db = get_db()
    try:
        event_date = parse_date(request.form.get("event_date"), default=date.today())
        assert event_date is not None
        review_service.add_event(
            db,
            event_date=event_date,
            event_type=request.form.get("event_type", ""),
            chg=request.form.get("chg", ""),
            hostname=request.form.get("hostname", ""),
            notes=request.form.get("notes", ""),
        )
    except ValueError as exc:
        log.exception("Failed to add event")
        return render_template("partials/flash.html", error=str(exc))
    return _events_table()


@bp.post("/csv")
def upload_csv() -> str:
    """Validate an uploaded CSV and import it only if every row is clean."""
    file = request.files.get("csv_file")
    if file is None or not file.filename:
        return render_template("partials/flash.html", error="Choose a CSV file first.")

    try:
        result = import_csv(get_db(), file.read())
    except CsvFormatError as exc:
        log.exception("CSV file rejected")
        return render_template("partials/flash.html", error=str(exc))

    return render_template(
        "partials/csv_result.html",
        result=result,
        shown_errors=result.errors[:MAX_ERRORS_REPORTED],
        hidden_errors=max(0, len(result.errors) - MAX_ERRORS_REPORTED),
    )


@bp.get("/csv-template")
def csv_template() -> Response:
    """Download a sample CSV in the expected format."""
    return Response(
        SAMPLE_CSV,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mop_events_template.csv"},
    )


@bp.delete("/<int:event_id>")
def delete_event(event_id: int) -> str:
    """Delete an event, then return the refreshed table."""
    review_service.delete_event(get_db(), event_id)
    return _events_table()
