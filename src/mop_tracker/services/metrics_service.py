"""Aggregation of events into week/month/year metric buckets.

Grouping works like sorting receipts into envelopes: each event date is
stamped with a period key (the Monday of its week, its month, or its year)
and the envelopes are then totaled.
"""

import logging
import sqlite3
from collections import defaultdict
from datetime import date, timedelta

from mop_tracker.models import PeriodFpy, PeriodMetrics

log = logging.getLogger(__name__)

PERIODS = ("week", "month", "year")


def period_key(day: date, period: str) -> str:
    """Return the bucket label for a date under the given period grouping.

    Args:
        day: The event date.
        period: One of 'week', 'month', 'year'.

    Returns:
        'YYYY-MM-DD' of the Monday for weeks, 'YYYY-MM' for months,
        'YYYY' for years.
    """
    match period:
        case "week":
            return (day - timedelta(days=day.weekday())).isoformat()
        case "month":
            return f"{day.year:04d}-{day.month:02d}"
        case "year":
            return f"{day.year:04d}"
        case _:
            raise ValueError(f"Unknown period: {period!r}")


def compute_metrics(conn: sqlite3.Connection, period: str) -> list[PeriodMetrics]:
    """Aggregate submitted/passed/failed counts per period bucket."""
    rows = conn.execute(
        "SELECT event_date, event_type FROM tr_events ORDER BY event_date"
    ).fetchall()

    buckets: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        key = period_key(date.fromisoformat(row["event_date"]), period)
        buckets[key][row["event_type"]] += 1

    return [
        PeriodMetrics(
            period=key,
            submitted=counts["submitted"],
            passed=counts["passed"],
            failed=counts["failed"],
        )
        for key, counts in sorted(buckets.items())
    ]


def compute_fpy(conn: sqlite3.Connection, period: str) -> list[PeriodFpy]:
    """Aggregate first-review counts and first-pass yield per period bucket.

    A CHG's *first review* is its earliest passed/failed event (date, then
    insertion order). FPY for a bucket = first reviews that passed / all
    first reviews landing in that bucket.
    """
    rows = conn.execute(
        """
        SELECT event_date, event_type, chg FROM tr_events
        WHERE event_type IN ('passed', 'failed')
        ORDER BY event_date, id
        """
    ).fetchall()

    seen: set[str] = set()
    buckets: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for row in rows:
        if row["chg"] in seen:
            continue
        seen.add(row["chg"])
        key = period_key(date.fromisoformat(row["event_date"]), period)
        buckets[key]["first_reviews"] += 1
        if row["event_type"] == "passed":
            buckets[key]["first_pass"] += 1

    return [
        PeriodFpy(
            period=key,
            first_reviews=counts["first_reviews"],
            first_pass=counts["first_pass"],
        )
        for key, counts in sorted(buckets.items())
    ]


def corrections_by_category(
    conn: sqlite3.Connection, period: str
) -> tuple[list[str], dict[str, list[int]]]:
    """Count corrections per category per period bucket.

    Returns:
        A tuple of (sorted period labels, mapping of category -> counts
        aligned with the labels).
    """
    rows = conn.execute(
        "SELECT correction_date, category FROM corrections WHERE correction_date IS NOT NULL"
    ).fetchall()

    buckets: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    categories: set[str] = set()
    for row in rows:
        key = period_key(date.fromisoformat(row["correction_date"]), period)
        buckets[key][row["category"]] += 1
        categories.add(row["category"])

    labels = sorted(buckets)
    series = {
        cat: [buckets[label].get(cat, 0) for label in labels] for cat in sorted(categories)
    }
    return labels, series


def summary_totals(conn: sqlite3.Connection) -> dict[str, int | float | None]:
    """Overall headline numbers for the dashboard cards."""
    row = conn.execute(
        """
        SELECT
            SUM(event_type = 'submitted') AS submitted,
            SUM(event_type = 'passed') AS passed,
            SUM(event_type = 'failed') AS failed
        FROM tr_events
        """
    ).fetchone()
    submitted = row["submitted"] or 0
    passed = row["passed"] or 0
    failed = row["failed"] or 0
    reviewed = passed + failed
    corrections = conn.execute("SELECT COUNT(*) AS n FROM corrections").fetchone()["n"]
    return {
        "submitted": submitted,
        "passed": passed,
        "failed": failed,
        "reviewed": reviewed,
        "pass_rate": (passed / reviewed) if reviewed else None,
        "corrections": corrections,
    }
