"""Day classification engine: tags each date with all relevant attributes."""

from datetime import date

from beer_calendar.scorer import get_base_type


def _best_match(matches: list[dict]) -> dict:
    """Pick the match with the highest bonus from a list of matches."""
    return max(matches, key=lambda m: m["bonus"])


def classify_day(
    d: date,
    holiday_map: dict[date, dict],
    bridge_map: dict[date, dict],
    wc_map: dict[date, list[dict]],
    copa_map: dict[date, list[dict]] | None = None,
    special_map: dict[date, str] | None = None,
) -> dict:
    """Classify a single date using prebuilt lookup maps.

    Returns a dict with all attributes needed for scoring and output.
    """
    copa_map = copa_map or {}
    special_map = special_map or {}

    weekday = d.weekday()
    base_type = get_base_type(weekday)

    # Holidays
    holiday_info = holiday_map.get(d)
    is_holiday = holiday_info is not None and holiday_info["type"] == "holiday"
    is_half_day = holiday_info is not None and holiday_info["type"] == "half_day"
    holiday_name = holiday_info["name"] if holiday_info else ""

    # Bridge days
    bridge_info = bridge_map.get(d)
    is_bridge = bridge_info is not None
    bridge_name = bridge_info["name"] if bridge_info else ""

    # Special periods
    special_period = special_map.get(d, "")

    # World Cup — pick best match from list
    wc_matches = wc_map.get(d)
    is_world_cup = wc_matches is not None
    if wc_matches:
        best_wc = _best_match(wc_matches)
        is_brazil_match = best_wc["is_brazil_match"]
        world_cup_detail = best_wc["detail"]
        wc_time_multiplier = best_wc["time_multiplier"]
        wc_stage_multiplier = best_wc["stage_multiplier"]
        wc_match_count = len(wc_matches)
    else:
        is_brazil_match = False
        world_cup_detail = ""
        wc_time_multiplier = 1.0
        wc_stage_multiplier = 1.0
        wc_match_count = 0

    # Copa América — pick best match from list
    copa_matches = copa_map.get(d)
    is_copa = copa_matches is not None
    if copa_matches:
        best_copa = _best_match(copa_matches)
        is_copa_brazil_match = best_copa["is_brazil_match"]
        copa_detail = best_copa["detail"]
        copa_time_multiplier = best_copa["time_multiplier"]
        copa_stage_multiplier = best_copa["stage_multiplier"]
        copa_match_count = len(copa_matches)
    else:
        is_copa_brazil_match = False
        copa_detail = ""
        copa_time_multiplier = 1.0
        copa_stage_multiplier = 1.0
        copa_match_count = 0

    return {
        "date": d,
        "day_of_week": d.strftime("%A"),
        "base_type": base_type,
        "is_holiday": is_holiday,
        "is_half_day": is_half_day,
        "holiday_name": holiday_name,
        "is_bridge": is_bridge,
        "bridge_name": bridge_name,
        "special_period": special_period,
        "is_world_cup": is_world_cup,
        "is_brazil_match": is_brazil_match,
        "world_cup_detail": world_cup_detail,
        "wc_time_multiplier": wc_time_multiplier,
        "wc_stage_multiplier": wc_stage_multiplier,
        "wc_match_count": wc_match_count,
        "is_copa": is_copa,
        "is_copa_brazil_match": is_copa_brazil_match,
        "copa_detail": copa_detail,
        "copa_time_multiplier": copa_time_multiplier,
        "copa_stage_multiplier": copa_stage_multiplier,
        "copa_match_count": copa_match_count,
    }
