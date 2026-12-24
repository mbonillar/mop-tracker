"""Persistence operations for MOP correction records."""

import logging
import sqlite3
from datetime import date

from mop_tracker.models import CATEGORIES

log = logging.getLogger(__name__)


def add_correction(
    conn: sqlite3.Connection,
    chg: str,
    hostname: str = "",
    correction_date: date | None = None,
    submit_date: date | None = None,
    category: str = "Other",
    fault_summary: str = "",
    notes: str = "",
) -> int:
    """Insert a correction record and return its id."""
    if category not in CATEGORIES:
        category = "Other"
    cur = conn.execute(
        """
        INSERT INTO corrections
            (chg, hostname, correction_date, submit_date, category, fault_summary, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            chg.strip().upper(),
            hostname.strip().upper(),
            correction_date.isoformat() if correction_date else None,
            submit_date.isoformat() if submit_date else None,
            category,
            fault_summary.strip(),
            notes.strip(),
        ),
    )
    return int(cur.lastrowid or 0)


def list_corrections(
    conn: sqlite3.Connection,
    category: str | None = None,
    search: str = "",
    limit: int = 200,
) -> list[sqlite3.Row]:
    """Return recent corrections, optionally filtered by category and search."""
    clauses: list[str] = []
    params: list[object] = []
    if category in CATEGORIES:
        clauses.append("category = ?")
        params.append(category)
    if search:
        clauses.append("(chg LIKE ? OR hostname LIKE ?)")
        like = f"%{search.strip().upper()}%"
        params.extend([like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    return conn.execute(
        f"""
        SELECT id, chg, hostname, correction_date, submit_date, category, fault_summary, notes
        FROM corrections {where}
        ORDER BY correction_date DESC, id DESC
        LIMIT ?
        """,
        params,
    ).fetchall()


def delete_correction(conn: sqlite3.Connection, correction_id: int) -> None:
    """Delete one correction by id."""
    conn.execute("DELETE FROM corrections WHERE id = ?", (correction_id,))
