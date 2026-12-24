"""Unit tests for the raw-note parser."""

from datetime import date

import pytest

from mop_tracker.services.parser import parse_raw_note

SAMPLE_NOTE = """Submitted:
VRSPHI12 CHG020957517 03/12/26 Ready for TMO TR. Please update Incubator and SNOW.
ARBPOL0108 - CHG021399700 - 3/15 Ready for TMO TR. Please update Incubator and SNOW.
CHG014896355 - HSAELG11 service migration - 03/30 Ready for TMO TR.
Passed:
Tech review for CHG021423247 - L14TTN02 has been marked as Passed.
Tech review for CHG014896628 - HSAELG12 SM has been marked as Passed.
Failed:
Tech review for CHG021399700 - ARBPOL0108 has been marked as Failed. Site overview tab issue.
Clarification:
CHG020957424 - VRSPHI04 - MOP Clarification "Key 6 Question"
Peer Review:
MMOP Peer Review Request for L14TTN11
"""

NOTE_DATE = date(2026, 3, 12)


def test_parse_counts_by_section() -> None:
    result = parse_raw_note(NOTE_DATE, SAMPLE_NOTE)
    assert result.counts == {"submitted": 3, "passed": 2, "failed": 1}


def test_parse_skips_clarification_and_peer_review_sections() -> None:
    result = parse_raw_note(NOTE_DATE, SAMPLE_NOTE)
    chgs = {e.chg for e in result.events}
    assert "CHG020957424" not in chgs  # clarification line must not become an event


def test_parse_extracts_hostname_before_chg() -> None:
    result = parse_raw_note(NOTE_DATE, SAMPLE_NOTE)
    submitted = {e.chg: e.hostname for e in result.events if e.event_type == "submitted"}
    assert submitted["CHG020957517"] == "VRSPHI12"
    assert submitted["CHG021399700"] == "ARBPOL0108"


def test_parse_extracts_hostname_after_chg() -> None:
    result = parse_raw_note(NOTE_DATE, SAMPLE_NOTE)
    submitted = {e.chg: e.hostname for e in result.events if e.event_type == "submitted"}
    assert submitted["CHG014896355"] == "HSAELG11"


def test_parse_extracts_hostname_from_marked_lines() -> None:
    result = parse_raw_note(NOTE_DATE, SAMPLE_NOTE)
    passed = {e.chg: e.hostname for e in result.events if e.event_type == "passed"}
    assert passed["CHG021423247"] == "L14TTN02"
    assert passed["CHG014896628"] == "HSAELG12"


@pytest.mark.parametrize("blank", ["", "   \n  ", "Submitted:\nn/a\nPassed:\nN/A\nFailed:\nn/a"])
def test_parse_empty_or_na_note_yields_no_events(blank: str) -> None:
    result = parse_raw_note(NOTE_DATE, blank)
    assert result.events == []
