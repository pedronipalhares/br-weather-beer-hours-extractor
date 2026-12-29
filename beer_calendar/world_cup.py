"""World Cup match data loader and classification."""

import json
from datetime import date
from pathlib import Path

from beer_calendar.config import STAGE_MULTIPLIER, WC_BRAZIL_MATCH_BONUS, WC_OTHER_MATCH_BONUS
from beer_calendar.time_utils import time_multiplier

DATA_FILE = Path(__file__).parent.parent / "data" / "world_cup_matches.json"


def load_world_cup_data() -> dict:
    """Load all World Cup tournament data from JSON."""
    with open(DATA_FILE) as f:
        return json.load(f)


def build_world_cup_map(year: int) -> dict[date, list[dict]]:
    """Build a date-keyed map of World Cup matches for a given year.

    For 2014 (host country), all matches are treated as Brazil matches.

    Returns {date: [list of match dicts]} where each match dict contains:
        is_brazil_match: bool
        kickoff_brt: str
        time_multiplier: float
        detail: str
        bonus: float (pre-computed base bonus * time multiplier)
    """
    data = load_world_cup_data()
    result: dict[date, list[dict]] = {}

    for tournament in data["tournaments"]:
        if tournament["year"] != year:
            continue

        is_host = tournament.get("host_country_boost", False)

        # Brazil matches
        for match in tournament["brazil_matches"]:
            d = date.fromisoformat(match["date"])
            tm = time_multiplier(match["kickoff_brt"])
            stage_mult = STAGE_MULTIPLIER.get(match["stage"], 1.0)
            entry = {
                "is_brazil_match": True,
                "kickoff_brt": match["kickoff_brt"],
                "time_multiplier": tm,
                "stage_multiplier": stage_mult,
                "detail": f"Brazil vs {match['opponent']} ({match['stage']})",
                "bonus": WC_BRAZIL_MATCH_BONUS * stage_mult * tm,
            }
            if d not in result:
                result[d] = []
            result[d].append(entry)

        # Other match dates
        for match in tournament["other_match_dates"]:
            d = date.fromisoformat(match["date"])
            tm = time_multiplier(match["kickoff_brt"])
            entry = {
                "is_brazil_match": is_host,  # 2014: all matches = Brazil-level
                "kickoff_brt": match["kickoff_brt"],
                "time_multiplier": tm,
                "stage_multiplier": 1.0,  # No stage data for non-Brazil matches
                "detail": "World Cup match day" + (" (host)" if is_host else ""),
                "bonus": (WC_BRAZIL_MATCH_BONUS if is_host else WC_OTHER_MATCH_BONUS) * tm,
            }
            if d not in result:
                result[d] = []
            result[d].append(entry)

    return result
