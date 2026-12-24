"""Parser for raw daily MOP tech-review note blocks.

The raw note is a free-form daily status email. This parser works like a
mail sorter: it walks line by line, watches for section headers
(``Submitted:``, ``Passed:``, ``Failed:``) that tell it which bin it is
standing at, and drops every CHG-bearing line into that bin. Lines in other
sections (Clarification, Peer Review, ...) are recorded as skipped.
"""

import logging
import re
from datetime import date

from mop_tracker.models import ParsedEvent, ParseResult

log = logging.getLogger(__name__)

_CHG_RE = re.compile(r"\bCHG\d{6,12}\b")
_HOSTNAME_RE = re.compile(r"^[A-Z][A-Z0-9]{5,13}$")
_MARKED_RE = re.compile(
    r"CHG\d+\s*[-–]\s*([A-Z0-9]+)\s+(?:SM\s+|UL\s+)?has been marked", re.IGNORECASE
)
_NA_RE = re.compile(r"^\s*n/?a\.?\s*$", re.IGNORECASE)

# Section headers that map to an ingestable event type.
_SECTION_MAP = {
    "submitted": "submitted",
    "passed": "passed",
    "failed": "failed",
}

# Uppercase tokens that look host-ish but never are.
_NOISE_TOKENS = frozenset(
    {"CHG", "TMO", "TR", "SNOW", "MOP", "MMOP", "READY", "PLEASE", "UPDATE", "SM", "UL"}
)


def _detect_section(line: str) -> str | None:
    """Return the new section name if the line is a section header, else None."""
    stripped = line.strip()
    if not stripped.endswith(":"):
        return None
    header = stripped[:-1].strip().lower()
    for key, section in _SECTION_MAP.items():
        if header == key:
            return section
    # Any other "Something:" header (Clarification:, Peer Review:, ...) exits
    # the ingestable sections so trailing lines aren't misattributed.
    if len(header.split()) <= 6:
        return "other"
    return None


def _extract_hostname(line: str, chg: str) -> str:
    """Best-effort hostname extraction from a note line.

    Tries the explicit ``CHG... - HOST has been marked`` shape first, then
    falls back to the nearest uppercase host-looking token around the CHG.
    """
    marked = _MARKED_RE.search(line)
    if marked:
        return marked.group(1)

    tokens = re.split(r"[\s\-–]+", line)
    candidates = [
        (idx, tok.strip(".,:;"))
        for idx, tok in enumerate(tokens)
        if _is_hostname(tok.strip(".,:;"))
    ]
    if not candidates:
        return ""

    chg_idx = next((i for i, tok in enumerate(tokens) if chg in tok), None)
    if chg_idx is None:
        return candidates[0][1]
    # Prefer the candidate closest to the CHG token (before it wins ties).
    return min(candidates, key=lambda c: (abs(c[0] - chg_idx), c[0] > chg_idx))[1]


def _is_hostname(token: str) -> bool:
    """Check whether a token looks like a network device hostname."""
    if token.upper() in _NOISE_TOKENS or token.startswith("CHG"):
        return False
    return bool(_HOSTNAME_RE.match(token)) and any(ch.isdigit() for ch in token)


def parse_raw_note(note_date: date, raw_text: str) -> ParseResult:
    """Parse one raw daily note block into structured events.

    Args:
        note_date: The date the note was posted.
        raw_text: The full multi-line note text.

    Returns:
        A ParseResult with one ParsedEvent per CHG-bearing line found in the
        Submitted/Passed/Failed sections.
    """
    result = ParseResult(note_date=note_date)
    section: str | None = None

    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped or _NA_RE.match(stripped):
            continue

        new_section = _detect_section(stripped)
        if new_section is not None:
            section = new_section
            continue

        if section not in _SECTION_MAP.values():
            result.skipped_lines.append(stripped)
            continue

        chg_match = _CHG_RE.search(stripped)
        if not chg_match:
            result.skipped_lines.append(stripped)
            continue

        chg = chg_match.group(0)
        result.events.append(
            ParsedEvent(
                event_type=section,
                chg=chg,
                hostname=_extract_hostname(stripped, chg),
                notes=stripped,
            )
        )

    log.debug("Parsed %d events from note dated %s", len(result.events), note_date)
    return result
