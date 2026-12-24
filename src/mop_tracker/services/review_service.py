"""Persistence operations for raw notes and tech-review events."""

import logging
import sqlite3
from datetime import date

from mop_tracker.models import EVENT_TYPES, ParseResult
from mop_tracker.services.parser import parse_raw_note

log = logging.getLogger(__name__)


class InvalidEventError(ValueError):
    """Raised when an event fails validation before insert."""


def ingest_raw_note(conn: sqlite3.Connection, note_date: date, raw_text: str) -> ParseResult:
    """Parse a raw daily note and persist the note plus extracted events.

    Args:
        conn: Open database connection.
        note_date: Date the note applies to.
        raw_text: Full pasted note block.

    Returns:
        The ParseResult so the caller can show what was extracted.
    """
    result = parse_raw_note(note_date, raw_text)
    cur = conn.execute(
        "INSERT INTO raw_notes (note_date, raw_text) VALUES (?, ?)",
        (note_date.isoformat(), raw_text),
    )
    raw_note_id = cur.lastrowid
    conn.executemany(
        """
        INSERT INTO tr_events (event_date, event_type, chg, hostname, notes, raw_note_id)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (note_date.isoformat(), e.event_type, e.chg, e.hostname, e.notes, raw_note_id)
            for e in result.events
        ],
    )
    log.info("Ingested note %s: %s", note_date, result.counts)
    return result


def add_event(
    conn: sqlite3.Connection,
    event_date: date,
    event_type: str,
    chg: str,
    hostname: str = "",
    notes: str = "",
) -> int:
    """Insert a single manually entered event and return its id.

    Raises:
        InvalidEventError: If the event type or CHG number is invalid.
    """
    if event_type not in EVENT_TYPES:
        raise InvalidEventError(f"Unknown event type: {event_type!r}")
    chg = chg.strip().upper()
    if not chg.startswith("CHG") or not chg[3:].isdigit():
        raise InvalidEventError(f"CHG number looks invalid: {chg!r}")

    cur = conn.execute(
        """
        INSERT INTO tr_events (event_date, event_type, chg, hostname, notes)
        VALUES (?, ?, ?, ?, ?)
        """,
        (event_date.isoformat(), event_type, chg, hostname.strip().upper(), notes.strip()),
    )
    return int(cur.lastrowid or 0)


def list_events(
    conn: sqlite3.Connection,
    event_type: str | None = None,
    search: str = "",
    limit: int = 200,
) -> list[sqlite3.Row]:
    """Return recent events, optionally filtered by type and CHG/host search."""
    clauses: list[str] = []
    params: list[object] = []
    if event_type in EVENT_TYPES:
        clauses.append("event_type = ?")
        params.append(event_type)
    if search:
        clauses.append("(chg LIKE ? OR hostname LIKE ?)")
        like = f"%{search.strip().upper()}%"
        params.extend([like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    return conn.execute(
        f"""
        SELECT id, event_date, event_type, chg, hostname, notes
        FROM tr_events {where}
        ORDER BY event_date DESC, id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()


def delete_event(conn: sqlite3.Connection, event_id: int) -> None:
    """Delete one event by id."""
    conn.execute("DELETE FROM tr_events WHERE id = ?", (event_id,))
