"""Data models shared across the service layer.

These dataclasses are the standardized shipping containers of the app:
whatever messy cargo the parser or database produces gets packed into one
of these before it crosses a module boundary.
"""

from dataclasses import dataclass, field
from datetime import date

EVENT_TYPES = ("submitted", "passed", "failed")
CATEGORIES = ("Technical", "Cosmetic", "MMOP/Process", "Other")


@dataclass(frozen=True)
class ParsedEvent:
    """A single Submitted/Passed/Failed line extracted from a raw note."""

    event_type: str
    chg: str
    hostname: str
    notes: str


@dataclass
class ParseResult:
    """Outcome of parsing one raw daily note block."""

    note_date: date
    events: list[ParsedEvent] = field(default_factory=list)
    skipped_lines: list[str] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        """Number of parsed events per event type."""
        return {
            etype: sum(1 for e in self.events if e.event_type == etype)
            for etype in EVENT_TYPES
        }


@dataclass(frozen=True)
class PeriodMetrics:
    """Aggregated tech-review metrics for one week/month/year bucket."""

    period: str
    submitted: int
    passed: int
    failed: int

    @property
    def reviewed(self) -> int:
        return self.passed + self.failed

    @property
    def pass_rate(self) -> float | None:
        if self.reviewed == 0:
            return None
        return self.passed / self.reviewed


@dataclass(frozen=True)
class PeriodFpy:
    """First-pass-yield metrics for one period bucket."""

    period: str
    first_reviews: int
    first_pass: int

    @property
    def fpy(self) -> float | None:
        if self.first_reviews == 0:
            return None
        return self.first_pass / self.first_reviews
