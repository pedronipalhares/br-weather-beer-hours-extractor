"""Scoring engine: computes beer consumption hours for a classified day."""

from beer_calendar.config import (
    BASE_HOURS,
    BRIDGE_HOURS,
    CARNIVAL_FRIDAY_BONUS,
    CARNIVAL_SATURDAY_BONUS,
    CARNIVAL_SUNDAY_BONUS,
    COPA_BRAZIL_MATCH_BONUS,
    COPA_OTHER_MATCH_BONUS,
    HALF_DAY_BONUS,
    HOLIDAY_HOURS,
    MAX_HOURS,
    NYE_HOURS,
    SEASONAL_MULTIPLIER,
    SYNERGY_BRIDGE_FOOTBALL,
    SYNERGY_HOLIDAY_FOOTBALL,
    SYNERGY_WEEKEND_FOOTBALL,
    WC_BRAZIL_MATCH_BONUS,
    WC_OTHER_MATCH_BONUS,
)


def get_base_type(weekday: int) -> str:
    """Map weekday (0=Mon) to base type string."""
    if weekday <= 3:
        return "workday"
    elif weekday == 4:
        return "friday"
    elif weekday == 5:
        return "saturday"
    else:
        return "sunday"


def score_day(
    base_type: str,
    month: int = 1,
    is_holiday: bool = False,
    is_half_day: bool = False,
    is_bridge: bool = False,
    special_period: str = "",
    is_world_cup: bool = False,
    is_brazil_match: bool = False,
    wc_time_multiplier: float = 1.0,
    wc_stage_multiplier: float = 1.0,
    is_copa: bool = False,
    is_copa_brazil_match: bool = False,
    copa_time_multiplier: float = 1.0,
    copa_stage_multiplier: float = 1.0,
) -> float:
    """Compute the beer consumption hours for a single day.

    Logic:
    1. Start with base hours for the day type
    2. Override with holiday/bridge hours if higher
    3. Add half-day bonus if applicable (after override comparison)
    4. Apply special period overrides (NYE, extended Carnival)
    5. Compute football bonus (WC + Copa) with synergy multipliers
    6. Apply seasonal coefficient
    7. Cap at MAX_HOURS

    Returns the consumption hours as a float.
    """
    base = BASE_HOURS[base_type]

    # Override: replace base if the override is higher
    effective = base
    if is_holiday:
        effective = max(effective, HOLIDAY_HOURS)
    if is_bridge:
        effective = max(effective, BRIDGE_HOURS)

    # Half-day bonus: add to effective (after override comparison)
    if is_half_day and not is_holiday:
        effective += HALF_DAY_BONUS

    # Special period overrides/bonuses
    if special_period == "nye":
        effective = max(effective, NYE_HOURS)
    elif special_period == "carnival_friday":
        effective += CARNIVAL_FRIDAY_BONUS
    elif special_period == "carnival_saturday":
        effective += CARNIVAL_SATURDAY_BONUS
    elif special_period == "carnival_sunday":
        effective += CARNIVAL_SUNDAY_BONUS

    # World Cup additive bonus (stage multiplier scales knockout rounds)
    wc_bonus = 0.0
    if is_world_cup:
        if is_brazil_match:
            wc_bonus = WC_BRAZIL_MATCH_BONUS * wc_stage_multiplier * wc_time_multiplier
        else:
            wc_bonus = WC_OTHER_MATCH_BONUS * wc_time_multiplier

    # Copa América additive bonus (stage multiplier scales knockout rounds)
    copa_bonus = 0.0
    if is_copa:
        if is_copa_brazil_match:
            copa_bonus = COPA_BRAZIL_MATCH_BONUS * copa_stage_multiplier * copa_time_multiplier
        else:
            copa_bonus = COPA_OTHER_MATCH_BONUS * copa_time_multiplier

    # If both WC and Copa on same day (unlikely), take the higher bonus
    if wc_bonus > 0 and copa_bonus > 0:
        football_bonus = max(wc_bonus, copa_bonus)
    else:
        football_bonus = wc_bonus + copa_bonus

    # Synergy: apply multiplier to football bonus when it overlaps with other occasions
    if football_bonus > 0:
        if is_holiday or special_period == "nye":
            football_bonus *= SYNERGY_HOLIDAY_FOOTBALL
        elif is_bridge:
            football_bonus *= SYNERGY_BRIDGE_FOOTBALL
        elif base_type in ("saturday", "sunday"):
            football_bonus *= SYNERGY_WEEKEND_FOOTBALL

    # Seasonal coefficient
    total = (effective + football_bonus) * SEASONAL_MULTIPLIER[month]
    return min(round(total, 2), MAX_HOURS)
