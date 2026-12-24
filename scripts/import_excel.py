"""One-time importer: seed the SQLite database from the MOP tracker workbook.

Reads two sheets:
  * 'Josh Raw Upload' — date + raw daily note text, run through the same
    parser the web app uses for pasted notes.
  * 'Detail' — correction records (CHG, hostname, dates, category, notes).

Usage:
    python scripts/import_excel.py path/to/MOPTracker.xlsx [--db data/mop_tracker.db]
"""

import argparse
import logging
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import openpyxl  # noqa: E402

from mop_tracker.db import db_session, init_db  # noqa: E402
from mop_tracker.models import CATEGORIES  # noqa: E402
from mop_tracker.services.correction_service import add_correction  # noqa: E402
from mop_tracker.services.review_service import ingest_raw_note  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("import_excel")


def _as_date(value: object) -> date | None:
    """Coerce a cell value to a date if possible."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _normalize_category(raw: object, fault_summary: str) -> str:
    """Map a cell value (or fault summary prefix) onto a known category."""
    text = str(raw or "").strip()
    for category in CATEGORIES:
        if text.lower().startswith(category.lower()):
            return category
    lowered = fault_summary.lower()
    for category in CATEGORIES:
        if lowered.startswith(category.lower()):
            return category
    return "Other"


def import_raw_notes(workbook: openpyxl.Workbook, db_path: Path) -> int:
    """Import the 'Josh Raw Upload' sheet; returns events ingested."""
    sheet = workbook["Josh Raw Upload"]
    total = 0
    with db_session(db_path) as conn:
        for row in sheet.iter_rows(min_row=2, max_col=2, values_only=True):
            note_date = _as_date(row[0])
            raw_text = str(row[1] or "").strip()
            if note_date is None or not raw_text:
                continue
            result = ingest_raw_note(conn, note_date, raw_text)
            total += len(result.events)
    return total


def import_corrections(workbook: openpyxl.Workbook, db_path: Path) -> int:
    """Import the 'Detail' sheet; returns corrections inserted."""
    sheet = workbook["Detail"]
    total = 0
    with db_session(db_path) as conn:
        for row in sheet.iter_rows(min_row=2, max_col=7, values_only=True):
            chg = str(row[0] or "").strip()
            if not chg.upper().startswith("CHG"):
                continue
            fault_summary = str(row[4] or "").strip()
            add_correction(
                conn,
                chg=chg,
                hostname=str(row[1] or "").strip(),
                correction_date=_as_date(row[3]),
                submit_date=_as_date(row[5]),
                category=_normalize_category(row[6], fault_summary),
                fault_summary=fault_summary,
                notes=str(row[2] or "").strip(),
            )
            total += 1
    return total


def main() -> None:
    """Parse args, then import notes and corrections into the database."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path, help="Path to the .xlsx tracker file")
    parser.add_argument("--db", type=Path, default=Path("data/mop_tracker.db"))
    args = parser.parse_args()

    init_db(args.db)
    workbook = openpyxl.load_workbook(args.workbook, data_only=True)

    events = import_raw_notes(workbook, args.db)
    corrections = import_corrections(workbook, args.db)
    log.info("Imported %d tech-review events and %d corrections into %s",
             events, corrections, args.db)


if __name__ == "__main__":
    main()
