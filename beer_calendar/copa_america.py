"""Copa América match data loader and classification."""

import json
from datetime import date
from pathlib import Path

from beer_calendar.config import COPA_BRAZIL_MATCH_BONUS, COPA_OTHER_MATCH_BONUS, STAGE_MULTIPLIER
from beer_calendar.time_utils import time_multiplier

DATA_FILE = Path(__file__).parent.parent / "data" / "copa_america_matches.json"


def load_copa_america_data() -> dict:
    """Load all Copa América tournament data from JSON."""
    with open(DATA_FILE) as f:
        return json.load(f)


def build_copa_america_map(year: int) -> dict[date, list[dict]]:
    """Build a date-keyed map of Copa América matches for a given year.

    For host years (2019, 2021 in Brazil), all matches get Brazil-level bonus.

    Returns {date: [list of match dicts]} where each match dict contains:
        is_brazil_match: bool
        kickoff_brt: str
        time_multiplier: float
        detail: str
        bonus: float (pre-computed base bonus * time multiplier)
    """
    data = load_copa_america_data()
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
                "detail": f"Copa América: Brazil vs {match['opponent']} ({match['stage']})",
                "bonus": COPA_BRAZIL_MATCH_BONUS * stage_mult * tm,
            }
            if d not in result:
                result[d] = []
            result[d].append(entry)

        # Other match dates
        for match in tournament["other_match_dates"]:
            d = date.fromisoformat(match["date"])
            tm = time_multiplier(match["kickoff_brt"])
            entry = {
                "is_brazil_match": is_host,
                "kickoff_brt": match["kickoff_brt"],
                "time_multiplier": tm,
                "stage_multiplier": 1.0,  # No stage data for non-Brazil matches
                "detail": "Copa América match day" + (" (host)" if is_host else ""),
                "bonus": (COPA_BRAZIL_MATCH_BONUS if is_host else COPA_OTHER_MATCH_BONUS) * tm,
            }
            if d not in result:
                result[d] = []
            result[d].append(entry)

    return result
