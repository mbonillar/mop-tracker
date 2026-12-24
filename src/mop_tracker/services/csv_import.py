"""CSV batch import: validation and ingestion of tech-review events.

The importer is a strict customs checkpoint: every row is inspected before
*anything* crosses the border. If even one row fails, the whole shipment is
turned back with an itemized list of problems — so the database never ends
up half-loaded from a bad file.

Expected CSV format (header row required, column order does not matter):

    event_date,event_type,chg,hostname,notes
    2026-03-12,passed,CHG021423247,L14TTN02,Tech review passed

* event_date — ISO ``YYYY-MM-DD`` or US ``MM/DD/YYYY`` / ``MM/DD/YY``
* event_type — one of ``submitted``, ``passed``, ``failed``
* chg        — ``CHG`` followed by digits (e.g. CHG021423247)
* hostname   — optional device name
* notes      — optional free text
"""

import csv
import io
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime

from mop_tracker.models import EVENT_TYPES

log = logging.getLogger(__name__)

REQUIRED_COLUMNS = ("event_date", "event_type", "chg")
OPTIONAL_COLUMNS = ("hostname", "notes")
MAX_ROWS = 5000
MAX_ERRORS_REPORTED = 20

_DATE_FORMATS = ("%m/%d/%Y", "%m/%d/%y")


class CsvFormatError(ValueError):
    """Raised when the file itself is unreadable as CSV."""


@dataclass(frozen=True)
class CsvRow:
    """One validated event row ready for insertion."""

    event_date: date
    event_type: str
    chg: str
    hostname: str
    notes: str


@dataclass
class CsvImportResult:
    """Outcome of validating (and possibly importing) a CSV file."""

    rows: list[CsvRow] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    imported: int = 0

    @property
    def is_valid(self) -> bool:
        return not self.errors


def _parse_date(value: str) -> date:
    """Parse ISO or US-style dates; raises ValueError otherwise."""
    text = value.strip()
    try:
        return date.fromisoformat(text)
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognized date {text!r} (use YYYY-MM-DD or MM/DD/YYYY)")


def _validate_row(line_no: int, row: dict[str, str], result: CsvImportResult) -> None:
    """Validate one CSV row, appending either a CsvRow or error messages."""
    problems: list[str] = []

    raw_date = (row.get("event_date") or "").strip()
    event_date: date | None = None
    if not raw_date:
        problems.append("event_date is empty")
    else:
        try:
            event_date = _parse_date(raw_date)
        except ValueError as exc:
            problems.append(str(exc))

    event_type = (row.get("event_type") or "").strip().lower()
    if event_type not in EVENT_TYPES:
        problems.append(
            f"event_type {event_type!r} must be one of: {', '.join(EVENT_TYPES)}"
        )

    chg = (row.get("chg") or "").strip().upper()
    if not (chg.startswith("CHG") and chg[3:].isdigit() and len(chg) >= 9):
        problems.append(f"chg {chg!r} must be 'CHG' followed by digits (e.g. CHG021423247)")

    if problems:
        result.errors.extend(f"Row {line_no}: {p}" for p in problems)
        return

    assert event_date is not None
    result.rows.append(
        CsvRow(
            event_date=event_date,
            event_type=event_type,
            chg=chg,
            hostname=(row.get("hostname") or "").strip().upper(),
            notes=(row.get("notes") or "").strip(),
        )
    )


def validate_csv(file_bytes: bytes) -> CsvImportResult:
    """Validate an uploaded CSV file without touching the database.

    Args:
        file_bytes: Raw uploaded file content.

    Returns:
        A CsvImportResult: ``rows`` holds every valid event, ``errors``
        holds row-numbered problems. Import only when ``is_valid``.

    Raises:
        CsvFormatError: If the file is not decodable/parsable CSV or the
            header is missing required columns.
    """
    try:
        text = file_bytes.decode("utf-8-sig")  # utf-8-sig eats Excel's BOM
    except UnicodeDecodeError as exc:
        raise CsvFormatError("File is not UTF-8 text — export/save it as CSV (UTF-8).") from exc

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise CsvFormatError("File is empty — no header row found.")

    header = [name.strip().lower() for name in reader.fieldnames]
    reader.fieldnames = header
    missing = [col for col in REQUIRED_COLUMNS if col not in header]
    if missing:
        raise CsvFormatError(
            f"Missing required column(s): {', '.join(missing)}. "
            f"Expected header: {', '.join(REQUIRED_COLUMNS + OPTIONAL_COLUMNS)}"
        )

    result = CsvImportResult()
    for line_no, row in enumerate(reader, start=2):
        if line_no - 1 > MAX_ROWS:
            raise CsvFormatError(f"File exceeds the {MAX_ROWS}-row limit.")
        if not any((value or "").strip() for value in row.values()):
            continue  # silently skip fully blank lines
        _validate_row(line_no, row, result)

    if not result.rows and not result.errors:
        result.errors.append("No data rows found below the header.")
    return result


def import_csv(conn: sqlite3.Connection, file_bytes: bytes) -> CsvImportResult:
    """Validate and, only if fully clean, insert all rows (all-or-nothing)."""
    result = validate_csv(file_bytes)
    if not result.is_valid:
        log.warning("CSV rejected: %d error(s)", len(result.errors))
        return result

    conn.executemany(
        """
        INSERT INTO tr_events (event_date, event_type, chg, hostname, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (r.event_date.isoformat(), r.event_type, r.chg, r.hostname, r.notes)
            for r in result.rows
        ],
    )
    result.imported = len(result.rows)
    log.info("CSV import: %d events inserted", result.imported)
    return result


SAMPLE_CSV = """event_date,event_type,chg,hostname,notes
2026-03-11,submitted,CHG020957517,VRSPHI12,Ready for TMO TR
2026-03-12,passed,CHG020957517,VRSPHI12,Tech review passed
2026-03-12,failed,CHG021399700,ARBPOL0108,Site overview tab not filled out
"""
