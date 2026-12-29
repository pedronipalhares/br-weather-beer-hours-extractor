"""Brazilian national holidays: fixed, movable, and half-days."""

from datetime import date, timedelta

from beer_calendar.easter import (
    ash_wednesday,
    carnival_monday,
    carnival_tuesday,
    corpus_christi,
    good_friday,
)

# Fixed national holidays (month, day, name)
FIXED_HOLIDAYS = [
    (1, 1, "Confraternização Universal"),
    (4, 21, "Tiradentes"),
    (5, 1, "Dia do Trabalho"),
    (9, 7, "Independência do Brasil"),
    (10, 12, "Nossa Senhora Aparecida"),
    (11, 2, "Finados"),
    (11, 15, "Proclamação da República"),
    (12, 25, "Natal"),
]

# Half-days: (month, day, name) for fixed ones; Ash Wednesday is movable
FIXED_HALF_DAYS = [
    (12, 24, "Véspera de Natal"),
    (12, 31, "Véspera de Ano Novo"),
]


def get_holidays(year: int) -> list[dict]:
    """Return all national holidays for a year.

    Each entry: {"date": date, "name": str, "type": "holiday"|"half_day"}
    """
    entries = []

    # Fixed holidays
    for month, day, name in FIXED_HOLIDAYS:
        entries.append({
            "date": date(year, month, day),
            "name": name,
            "type": "holiday",
        })

    # Movable holidays
    entries.append({
        "date": carnival_monday(year),
        "name": "Carnaval (segunda)",
        "type": "holiday",
    })
    entries.append({
        "date": carnival_tuesday(year),
        "name": "Carnaval (terça)",
        "type": "holiday",
    })
    entries.append({
        "date": good_friday(year),
        "name": "Sexta-feira Santa",
        "type": "holiday",
    })
    entries.append({
        "date": corpus_christi(year),
        "name": "Corpus Christi",
        "type": "holiday",
    })

    # Half-days
    for month, day, name in FIXED_HALF_DAYS:
        entries.append({
            "date": date(year, month, day),
            "name": name,
            "type": "half_day",
        })
    entries.append({
        "date": ash_wednesday(year),
        "name": "Quarta-feira de Cinzas",
        "type": "half_day",
    })

    return entries


def build_holiday_map(year: int) -> dict[date, dict]:
    """Build a date-keyed map of holidays and half-days for fast lookup.

    Returns {date: {"name": str, "type": "holiday"|"half_day"}}
    """
    result = {}
    for entry in get_holidays(year):
        d = entry["date"]
        if d not in result:
            result[d] = {"name": entry["name"], "type": entry["type"]}
        elif entry["type"] == "holiday" and result[d]["type"] == "holiday":
            # Two holidays on the same date: concatenate names
            result[d] = {"name": f"{result[d]['name']} / {entry['name']}", "type": "holiday"}
        elif entry["type"] == "holiday":
            # Holiday takes precedence over half-day
            result[d] = {"name": entry["name"], "type": entry["type"]}
    return result


def get_special_periods(year: int) -> dict[date, str]:
    """Return special period dates: NYE and extended Carnival.

    Returns {date: period_type} where period_type is one of:
    "nye", "carnival_friday", "carnival_saturday", "carnival_sunday"
    """
    periods = {}
    periods[date(year, 12, 31)] = "nye"
    # Extended carnival: Friday-Sunday before Carnival Monday
    cm = carnival_monday(year)
    periods[cm - timedelta(days=3)] = "carnival_friday"
    periods[cm - timedelta(days=2)] = "carnival_saturday"
    periods[cm - timedelta(days=1)] = "carnival_sunday"
    return periods
