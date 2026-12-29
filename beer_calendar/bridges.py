"""Bridge day detection logic for Brazilian holidays."""

from datetime import date, timedelta

from beer_calendar.holidays import build_holiday_map


def get_bridges(year: int) -> list[dict]:
    """Detect bridge days for the given year.

    Rules:
    - Holiday on Tuesday → Monday is a bridge
    - Holiday on Thursday → Friday is a bridge
    - Skip if the adjacent day is already a holiday

    Returns list of {"date": date, "name": str, "linked_holiday": str}
    """
    holiday_map = build_holiday_map(year)
    holiday_dates = {d for d, info in holiday_map.items() if info["type"] == "holiday"}

    bridges = []
    for holiday_date, info in holiday_map.items():
        if info["type"] != "holiday":
            continue

        weekday = holiday_date.weekday()  # 0=Mon, 6=Sun

        if weekday == 1:  # Tuesday → Monday bridge
            bridge_date = holiday_date - timedelta(days=1)
            if bridge_date not in holiday_dates:
                bridges.append({
                    "date": bridge_date,
                    "name": f"Ponte: {info['name']}",
                    "linked_holiday": info["name"],
                })

        elif weekday == 3:  # Thursday → Friday bridge
            bridge_date = holiday_date + timedelta(days=1)
            if bridge_date not in holiday_dates:
                bridges.append({
                    "date": bridge_date,
                    "name": f"Ponte: {info['name']}",
                    "linked_holiday": info["name"],
                })

    return bridges


def build_bridge_map(year: int) -> dict[date, dict]:
    """Build a date-keyed map of bridge days for fast lookup.

    Returns {date: {"name": str, "linked_holiday": str}}
    """
    return {b["date"]: {"name": b["name"], "linked_holiday": b["linked_holiday"]}
            for b in get_bridges(year)}
