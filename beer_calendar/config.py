"""All constants and scoring weights for the beer calendar."""

from datetime import date

# Date range
START_DATE = date(2000, 1, 1)
END_DATE = date(2026, 12, 31)

# Base hours by day type
BASE_HOURS = {
    "workday": 2.0,   # Mon-Thu post-work window
    "friday": 5.0,     # Happy hour culture
    "saturday": 8.0,   # Full leisure day
    "sunday": 5.0,     # Leisure but Monday wind-down
}

# Override hours (replace base if higher)
HOLIDAY_HOURS = 8.0    # Full leisure day regardless of weekday
BRIDGE_HOURS = 6.0     # Day off but less festive
HALF_DAY_BONUS = 2.0   # Added to base for half-days (Ash Wed, Dec 24, Dec 31)

# Special period overrides
NYE_HOURS = 10.0  # Dec 31: massive consumption occasion regardless of weekday

# Carnival extended period bonuses (added to base/override)
CARNIVAL_SATURDAY_BONUS = 3.0   # Saturday before Carnival
CARNIVAL_SUNDAY_BONUS = 3.0     # Sunday before Carnival
CARNIVAL_FRIDAY_BONUS = 2.0     # Friday before Carnival

# World Cup bonuses (before time multiplier)
WC_BRAZIL_MATCH_BONUS = 3.0
WC_OTHER_MATCH_BONUS = 0.5

# Copa América bonuses
COPA_BRAZIL_MATCH_BONUS = 2.5   # Slightly less than WC but still major
COPA_OTHER_MATCH_BONUS = 0.5    # Less cultural mobilization than WC

# Synergy multipliers — applied to football bonus when it overlaps with another occasion
SYNERGY_HOLIDAY_FOOTBALL = 1.3    # Football match on a holiday
SYNERGY_BRIDGE_FOOTBALL = 1.15    # Football match on a bridge day
SYNERGY_WEEKEND_FOOTBALL = 1.1    # Football match on Sat/Sun

# Per-month seasonal coefficient (applied to final score before cap)
SEASONAL_MULTIPLIER = {
    1: 1.15,   # January — peak summer, vacation
    2: 1.15,   # February — Carnival month, summer
    3: 1.10,   # March — end of summer
    4: 1.00,   # April — baseline
    5: 0.95,   # May — cooling
    6: 0.90,   # June — winter, Festa Junina partly offsets
    7: 0.90,   # July — winter, school break partly offsets
    8: 0.90,   # August — winter
    9: 0.95,   # September — spring warming
    10: 1.00,  # October — baseline
    11: 1.05,  # November — warming up
    12: 1.15,  # December — summer, holidays, NYE
}

# Stage multiplier — scales base bonus for knockout rounds (Brazil matches only)
STAGE_MULTIPLIER = {
    "Group": 1.0,
    "Round of 32": 1.0,
    "Round of 16": 1.1,
    "Quarter-final": 1.25,
    "Semi-final": 1.5,
    "Final": 2.0,
    "Third place": 1.0,
}

# Hard cap on consumption hours (noon to 2am)
MAX_HOURS = 14.0

# Output paths
OUTPUT_DIR = "output"
DAILY_CSV = "beer_calendar_daily.csv"
DAILY_JSON = "beer_calendar_daily.json"
MONTHLY_CSV = "beer_calendar_monthly.csv"
QUARTERLY_CSV = "beer_calendar_quarterly.csv"
YEARLY_CSV = "beer_calendar_yearly.csv"
