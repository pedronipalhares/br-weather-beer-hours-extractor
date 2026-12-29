"""Orchestrator: builds the full beer calendar DataFrame."""

from datetime import date, timedelta

import pandas as pd

from beer_calendar.bridges import build_bridge_map
from beer_calendar.classifier import classify_day
from beer_calendar.config import END_DATE, START_DATE
from beer_calendar.copa_america import build_copa_america_map
from beer_calendar.holidays import build_holiday_map, get_special_periods
from beer_calendar.scorer import score_day
from beer_calendar.world_cup import build_world_cup_map


def _build_yearly_maps(year: int, next_year_bridge_map: dict | None = None) -> tuple[dict, dict, dict, dict, dict]:
    """Build holiday, bridge, WC, Copa, and special period lookup maps for a year.

    If next_year_bridge_map is provided, any bridges from the next year that
    fall in this year (e.g., Dec 31 bridge for a Jan 1 Tuesday holiday) are
    merged into this year's bridge map.
    """
    holiday_map = build_holiday_map(year)
    bridge_map = build_bridge_map(year)
    if next_year_bridge_map:
        for d, info in next_year_bridge_map.items():
            if d.year == year and d not in bridge_map:
                bridge_map[d] = info
    wc_map = build_world_cup_map(year)
    copa_map = build_copa_america_map(year)
    special_map = get_special_periods(year)
    return holiday_map, bridge_map, wc_map, copa_map, special_map


def build_calendar(
    start: date | None = None,
    end: date | None = None,
) -> pd.DataFrame:
    """Build the full beer calendar DataFrame for the given date range.

    Iterates each day, classifies it, scores it, and returns a DataFrame.
    """
    start = start or START_DATE
    end = end or END_DATE

    # Precompute maps for each year in range.
    # We also compute next year's bridge map to handle cross-year bridges
    # (e.g., Jan 1 on Tuesday creates a Dec 31 bridge in the previous year).
    year_maps: dict[int, tuple[dict, dict, dict, dict, dict]] = {}
    for year in range(start.year, end.year + 1):
        next_year_bridges = build_bridge_map(year + 1)
        year_maps[year] = _build_yearly_maps(year, next_year_bridge_map=next_year_bridges)

    rows = []
    current = start
    while current <= end:
        holiday_map, bridge_map, wc_map, copa_map, special_map = year_maps[current.year]

        info = classify_day(
            current, holiday_map, bridge_map, wc_map,
            copa_map=copa_map, special_map=special_map,
        )

        hours = score_day(
            base_type=info["base_type"],
            month=current.month,
            is_holiday=info["is_holiday"],
            is_half_day=info["is_half_day"],
            is_bridge=info["is_bridge"],
            special_period=info["special_period"],
            is_world_cup=info["is_world_cup"],
            is_brazil_match=info["is_brazil_match"],
            wc_time_multiplier=info["wc_time_multiplier"],
            wc_stage_multiplier=info["wc_stage_multiplier"],
            is_copa=info["is_copa"],
            is_copa_brazil_match=info["is_copa_brazil_match"],
            copa_time_multiplier=info["copa_time_multiplier"],
            copa_stage_multiplier=info["copa_stage_multiplier"],
        )

        rows.append({
            "date": info["date"],
            "day_of_week": info["day_of_week"],
            "base_type": info["base_type"],
            "is_holiday": info["is_holiday"],
            "is_half_day": info["is_half_day"],
            "holiday_name": info["holiday_name"],
            "is_bridge": info["is_bridge"],
            "bridge_name": info["bridge_name"],
            "special_period": info["special_period"],
            "is_world_cup": info["is_world_cup"],
            "is_brazil_match": info["is_brazil_match"],
            "world_cup_detail": info["world_cup_detail"],
            "wc_match_count": info["wc_match_count"],
            "is_copa": info["is_copa"],
            "is_copa_brazil_match": info["is_copa_brazil_match"],
            "copa_detail": info["copa_detail"],
            "copa_match_count": info["copa_match_count"],
            "consumption_hours": hours,
        })

        current += timedelta(days=1)

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"])
    return df
