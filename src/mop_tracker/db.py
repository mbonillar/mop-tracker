"""SQLite connection handling and schema management.

The database is the filing cabinet; this module owns the keys. Every other
module asks for a connection through ``get_db`` instead of opening its own.
"""

import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from flask import Flask, g

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    note_date   TEXT NOT NULL,
    raw_text    TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS tr_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    event_date  TEXT NOT NULL,
    event_type  TEXT NOT NULL CHECK (event_type IN ('submitted', 'passed', 'failed')),
    chg         TEXT NOT NULL,
    hostname    TEXT NOT NULL DEFAULT '',
    notes       TEXT NOT NULL DEFAULT '',
    raw_note_id INTEGER REFERENCES raw_notes (id) ON DELETE SET NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_tr_events_date ON tr_events (event_date);
CREATE INDEX IF NOT EXISTS idx_tr_events_chg ON tr_events (chg);

CREATE TABLE IF NOT EXISTS corrections (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    chg             TEXT NOT NULL,
    hostname        TEXT NOT NULL DEFAULT '',
    correction_date TEXT,
    submit_date     TEXT,
    category        TEXT NOT NULL DEFAULT 'Other'
        CHECK (category IN ('Technical', 'Cosmetic', 'MMOP/Process', 'Other')),
    fault_summary   TEXT NOT NULL DEFAULT '',
    notes           TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_corrections_date ON corrections (correction_date);
"""

# The users database is a separate file on purpose: credentials live in their
# own vault, so backing up / wiping tracker data never touches accounts.
USERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'user')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def connect(database_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with sane defaults.

    Args:
        database_path: Path to the database file; parent dirs are created.

    Returns:
        A connection with row factory and foreign keys enabled.
    """
    database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(database_path: Path) -> None:
    """Create all tables if they do not already exist."""
    with connect(database_path) as conn:
        conn.executescript(SCHEMA)
    log.info("Database initialized at %s", database_path)


@contextmanager
def db_session(database_path: Path) -> Iterator[sqlite3.Connection]:
    """Standalone connection context for scripts and tests (commit/close)."""
    conn = connect(database_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_users_db(database_path: Path) -> None:
    """Create the users table if it does not already exist."""
    with connect(database_path) as conn:
        conn.executescript(USERS_SCHEMA)
    log.info("Users database initialized at %s", database_path)


def get_db() -> sqlite3.Connection:
    """Return the per-request tracker-data connection, opening one if needed."""
    from flask import current_app

    if "db" not in g:
        g.db = connect(Path(current_app.config["DATABASE_PATH"]))
    return g.db  # type: ignore[no-any-return]


def get_users_db() -> sqlite3.Connection:
    """Return the per-request users connection, opening one if needed."""
    from flask import current_app

    if "users_db" not in g:
        g.users_db = connect(Path(current_app.config["USERS_DATABASE_PATH"]))
    return g.users_db  # type: ignore[no-any-return]


def register_db(app: Flask) -> None:
    """Attach connection teardown to the Flask app lifecycle."""

    @app.teardown_appcontext
    def close_db(_exc: BaseException | None) -> None:
        for key in ("db", "users_db"):
            db = g.pop(key, None)
            if db is not None:
                db.commit()
                db.close()
