"""Unit tests for period grouping and metric aggregation."""

import sqlite3
from datetime import date

import pytest

from mop_tracker.services import metrics_service, review_service


@pytest.mark.parametrize(
    ("day", "period", "expected"),
    [
        (date(2026, 3, 12), "week", "2026-03-09"),  # Thursday -> Monday of that week
        (date(2026, 3, 9), "week", "2026-03-09"),   # Monday maps to itself
        (date(2026, 3, 12), "month", "2026-03"),
        (date(2026, 3, 12), "year", "2026"),
    ],
)
def test_period_key(day: date, period: str, expected: str) -> None:
    assert metrics_service.period_key(day, period) == expected


def test_period_key_unknown_period_raises() -> None:
    with pytest.raises(ValueError):
        metrics_service.period_key(date(2026, 1, 1), "quarter")


def _seed_events(conn: sqlite3.Connection) -> None:
    review_service.add_event(conn, date(2026, 3, 11), "submitted", "CHG000000001", "HOSTAA01")
    review_service.add_event(conn, date(2026, 3, 11), "passed", "CHG000000001", "HOSTAA01")
    review_service.add_event(conn, date(2026, 3, 12), "failed", "CHG000000002", "HOSTBB01")
    review_service.add_event(conn, date(2026, 3, 13), "passed", "CHG000000002", "HOSTBB01")
    review_service.add_event(conn, date(2026, 4, 1), "passed", "CHG000000003", "HOSTCC01")


def test_compute_metrics_by_month(conn: sqlite3.Connection) -> None:
    _seed_events(conn)
    metrics = {m.period: m for m in metrics_service.compute_metrics(conn, "month")}
    march = metrics["2026-03"]
    assert (march.submitted, march.passed, march.failed) == (1, 2, 1)
    assert march.pass_rate == pytest.approx(2 / 3)
    assert metrics["2026-04"].passed == 1


def test_fpy_counts_only_first_review_per_chg(conn: sqlite3.Connection) -> None:
    _seed_events(conn)
    fpy = {f.period: f for f in metrics_service.compute_fpy(conn, "month")}
    march = fpy["2026-03"]
    # CHG...001 first review = pass, CHG...002 first review = fail (the later
    # pass is a re-review and must not count toward FPY).
    assert march.first_reviews == 2
    assert march.first_pass == 1
    assert march.fpy == pytest.approx(0.5)


def test_pass_rate_none_when_nothing_reviewed(conn: sqlite3.Connection) -> None:
    review_service.add_event(conn, date(2026, 5, 1), "submitted", "CHG000000009")
    metrics = metrics_service.compute_metrics(conn, "year")
    assert metrics[0].pass_rate is None
