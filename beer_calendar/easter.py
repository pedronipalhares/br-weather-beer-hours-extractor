"""Easter computation and movable holiday date derivation."""

from datetime import date, timedelta

from dateutil.easter import easter


def easter_sunday(year: int) -> date:
    """Return Easter Sunday for the given year."""
    return easter(year)


def carnival_monday(year: int) -> date:
    """Carnival Monday: 48 days before Easter."""
    return easter_sunday(year) - timedelta(days=48)


def carnival_tuesday(year: int) -> date:
    """Carnival Tuesday (Shrove Tuesday): 47 days before Easter."""
    return easter_sunday(year) - timedelta(days=47)


def ash_wednesday(year: int) -> date:
    """Ash Wednesday: 46 days before Easter."""
    return easter_sunday(year) - timedelta(days=46)


def good_friday(year: int) -> date:
    """Good Friday: 2 days before Easter."""
    return easter_sunday(year) - timedelta(days=2)


def corpus_christi(year: int) -> date:
    """Corpus Christi: 60 days after Easter."""
    return easter_sunday(year) + timedelta(days=60)
