"""Small form-parsing helpers used by the blueprints."""

from datetime import date


def parse_date(value: str | None, default: date | None = None) -> date | None:
    """Parse an ISO ``YYYY-MM-DD`` form value, returning a default when blank.

    Args:
        value: Raw form field value.
        default: Returned when the field is empty or missing.

    Returns:
        The parsed date, or the default.

    Raises:
        ValueError: If a non-empty value is not a valid ISO date.
    """
    if not value or not value.strip():
        return default
    return date.fromisoformat(value.strip())
