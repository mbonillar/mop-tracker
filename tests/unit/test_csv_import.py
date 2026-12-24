"""Unit tests for CSV batch import validation and ingestion."""

import sqlite3

import pytest

from mop_tracker.services.csv_import import CsvFormatError, import_csv, validate_csv

VALID_CSV = b"""event_date,event_type,chg,hostname,notes
2026-03-11,submitted,CHG020957517,VRSPHI12,Ready for TMO TR
03/12/2026,passed,CHG020957517,VRSPHI12,Tech review passed
2026-03-12,FAILED,chg021399700,,Site overview tab
"""


def test_valid_csv_parses_all_rows() -> None:
    result = validate_csv(VALID_CSV)
    assert result.is_valid
    assert len(result.rows) == 3


def test_event_type_and_chg_are_normalized() -> None:
    rows = validate_csv(VALID_CSV).rows
    assert rows[2].event_type == "failed"
    assert rows[2].chg == "CHG021399700"


def test_us_date_format_accepted() -> None:
    rows = validate_csv(VALID_CSV).rows
    assert rows[1].event_date.isoformat() == "2026-03-12"


def test_bom_from_excel_is_handled() -> None:
    result = validate_csv(b"\xef\xbb\xbf" + VALID_CSV)
    assert result.is_valid


def test_missing_required_column_raises() -> None:
    with pytest.raises(CsvFormatError, match="event_type"):
        validate_csv(b"event_date,chg\n2026-03-11,CHG000000001\n")


def test_empty_file_raises() -> None:
    with pytest.raises(CsvFormatError):
        validate_csv(b"")


def test_bad_rows_reported_with_row_numbers() -> None:
    csv_bytes = b"""event_date,event_type,chg
2026-03-11,submitted,CHG020957517
not-a-date,reviewed,NOTACHG
"""
    result = validate_csv(csv_bytes)
    assert not result.is_valid
    assert len(result.errors) == 3  # bad date, bad type, bad chg — all on row 3
    assert all(err.startswith("Row 3:") for err in result.errors)


def test_blank_lines_are_skipped() -> None:
    csv_bytes = b"event_date,event_type,chg\n\n2026-03-11,passed,CHG000000001\n,,\n"
    result = validate_csv(csv_bytes)
    assert result.is_valid
    assert len(result.rows) == 1


def test_import_is_all_or_nothing(conn: sqlite3.Connection) -> None:
    bad_csv = b"""event_date,event_type,chg
2026-03-11,passed,CHG000000001
2026-03-11,passed,BADCHG
"""
    result = import_csv(conn, bad_csv)
    assert result.imported == 0
    count = conn.execute("SELECT COUNT(*) FROM tr_events").fetchone()[0]
    assert count == 0  # the valid row must NOT sneak in


def test_import_inserts_valid_rows(conn: sqlite3.Connection) -> None:
    result = import_csv(conn, VALID_CSV)
    assert result.imported == 3
    count = conn.execute("SELECT COUNT(*) FROM tr_events").fetchone()[0]
    assert count == 3
