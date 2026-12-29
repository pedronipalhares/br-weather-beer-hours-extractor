"""
Beer-Hour Weighted Weather Extractor for Brazilian State Capitals.

Fetches HOURLY temperature and precipitation from NASA POWER, applies
day-type-specific hourly profiles driven by beer_calendar, and collapses
back to daily weighted averages.

A Tuesday's weather is evaluated at 17:00-19:00; a Saturday's from noon
to 10pm; a World Cup match day gets a bump centered on kickoff time.
"""

import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests as rq

# Ensure we can import helper utils regardless of execution context
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from import_utils import save_dataset

# Offline compatibility.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from offline_io import track_run, record_series  # noqa: E402
OFFLINE_ENABLED = True

# beer_calendar integration (same pattern as other cross-project imports)

from beer_calendar.calendar_builder import build_calendar
from beer_calendar.world_cup import build_world_cup_map
from beer_calendar.copa_america import build_copa_america_map

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Path to the JSON config (in project config/ directory)
CONFIG_PATH = Path(__file__).parent.parent / "config" / "beer_hours_config.json"


class BrazilWeatherBeerHoursExtractor:
    """
    Extract hourly temperature and precipitation for Brazilian state capitals
    from NASA POWER, weight each hour by beer-relevant profiles (driven by
    beer_calendar day classification and football match kickoff times), and
    produce daily state-level and national beer-consumption-weighted series.
    """

    def __init__(self) -> None:
        self.base_url = "https://power.larc.nasa.gov/api/temporal/hourly/point"

        # Reuse legacy static dicts from br_weather_pop_weighted.py
        self.uf_capitals: Dict[str, Dict] = {
            "AC": {"lat": -9.97499, "lon": -67.8243, "State": "Acre"},
            "AL": {"lat": -9.64985, "lon": -35.70895, "State": "Alagoas"},
            "AM": {"lat": -3.119, "lon": -60.0217, "State": "Amazonas"},
            "AP": {"lat": 0.0355, "lon": -51.0705, "State": "Amapa"},
            "BA": {"lat": -12.97111, "lon": -38.51083, "State": "Bahia"},
            "CE": {"lat": -3.71722, "lon": -38.54306, "State": "Ceara"},
            "DF": {"lat": -15.79389, "lon": -47.88278, "State": "Distrito Federal"},
            "ES": {"lat": -20.3155, "lon": -40.3128, "State": "Espirito Santo"},
            "GO": {"lat": -16.68639, "lon": -49.26472, "State": "Goias"},
            "MA": {"lat": -2.52972, "lon": -44.30278, "State": "Maranhao"},
            "MG": {"lat": -19.91667, "lon": -43.93449, "State": "Minas Gerais"},
            "MS": {"lat": -20.44278, "lon": -54.64639, "State": "Mato Grosso do Sul"},
            "MT": {"lat": -15.60141, "lon": -56.09789, "State": "Mato Grosso"},
            "PA": {"lat": -1.45583, "lon": -48.50389, "State": "Para"},
            "PB": {"lat": -7.115, "lon": -34.86306, "State": "Paraiba"},
            "PE": {"lat": -8.05389, "lon": -34.88111, "State": "Pernambuco"},
            "PI": {"lat": -5.08917, "lon": -42.80194, "State": "Piaui"},
            "PR": {"lat": -25.42778, "lon": -49.27306, "State": "Parana"},
            "RJ": {"lat": -22.90694, "lon": -43.17278, "State": "Rio de Janeiro"},
            "RN": {"lat": -5.795, "lon": -35.20944, "State": "Rio Grande do Norte"},
            "RO": {"lat": -8.76194, "lon": -63.90389, "State": "Rondonia"},
            "RR": {"lat": 2.81972, "lon": -60.67333, "State": "Roraima"},
            "RS": {"lat": -30.03306, "lon": -51.23, "State": "Rio Grande do Sul"},
            "SC": {"lat": -27.59538, "lon": -48.54805, "State": "Santa Catarina"},
            "SE": {"lat": -10.91111, "lon": -37.07167, "State": "Sergipe"},
            "SP": {"lat": -23.55052, "lon": -46.63331, "State": "Sao Paulo"},
            "TO": {"lat": -10.184, "lon": -48.3336, "State": "Tocantins"},
        }

        self.uf_population: Dict[str, int] = {
            "SP": 44411238, "MG": 20539989, "RJ": 16055174, "BA": 14141626,
            "PR": 11444380, "RS": 10882965, "PE": 9058931, "CE": 8794957,
            "PA": 8121025, "SC": 7610361, "GO": 7056495, "MA": 6775805,
            "PB": 3974687, "AM": 3941613, "ES": 3833712, "MT": 3658649,
            "RN": 3302729, "PI": 3271199, "AL": 3127683, "DF": 2817381,
            "MS": 2757013, "SE": 2210004, "RO": 1581196, "TO": 1511460,
            "AC": 830018, "AP": 733759, "RR": 636707,
        }

        self.uf_beer_per_capita: Dict[str, float] = {
            "SC": 11.79, "RS": 10.12, "PR": 9.74, "GO": 8.65, "MS": 8.41,
            "DF": 7.78, "SP": 7.55, "MG": 7.11, "MT": 6.50, "RJ": 6.12,
            "ES": 5.94, "RO": 5.86, "BA": 4.89, "TO": 4.77, "RN": 4.59,
            "PE": 4.54, "SE": 4.54, "AP": 3.39, "PA": 2.86, "CE": 2.71,
            "RR": 2.49, "AL": 2.47, "AM": 1.33, "PI": 1.33, "PB": 1.31,
            "MA": 1.07, "AC": 0.67,
        }

        self.state_filename = "BR_WEATHER_BEER_HOURS_STATE_DAILY.csv"
        self.national_filename = "BR_WEATHER_BEER_HOURS_DAILY.csv"

        # Load hourly profiles and match bump config
        self.profiles, self.match_bump = self._load_profiles()

    # ------------------------------------------------------------------
    # Profile loading and interpolation
    # ------------------------------------------------------------------

    def _load_profiles(self) -> Tuple[Dict[str, List[float]], dict]:
        """Load config JSON, resolve aliases, interpolate each profile to 24 hourly weights."""
        with open(CONFIG_PATH) as f:
            cfg = json.load(f)

        raw_profiles = cfg["profiles"]
        resolved: Dict[str, List[float]] = {}

        # First pass: interpolate non-alias profiles
        for name, anchors in raw_profiles.items():
            if isinstance(anchors, list):
                resolved[name] = self._interpolate_anchors(anchors)

        # Second pass: resolve aliases
        for name, target in raw_profiles.items():
            if isinstance(target, str):
                if target not in resolved:
                    raise ValueError(f"Profile alias '{name}' points to unknown profile '{target}'")
                resolved[name] = resolved[target]

        return resolved, cfg["match_bump"]

    @staticmethod
    def _interpolate_anchors(anchors: List[List[float]]) -> List[float]:
        """Piecewise-linear interpolation from anchor points to 24 hourly weights [0..23].

        Each anchor is [hour, weight]. Interpolates for integer hours 0-23.
        """
        weights = []
        for h in range(24):
            # Find the surrounding anchors
            for i in range(len(anchors) - 1):
                h1, w1 = anchors[i]
                h2, w2 = anchors[i + 1]
                if h1 <= h <= h2:
                    if h2 == h1:
                        weights.append(w1)
                    else:
                        ratio = (h - h1) / (h2 - h1)
                        weights.append(w1 + ratio * (w2 - w1))
                    break
            else:
                # h is beyond all anchors (shouldn't happen with 0-24 coverage)
                weights.append(0.0)
        return weights

    # ------------------------------------------------------------------
    # Beer calendar integration
    # ------------------------------------------------------------------

    def _build_beer_calendar(self, start_date: date, end_date: date) -> pd.DataFrame:
        """Call beer_calendar.build_calendar() to get daily classification."""
        return build_calendar(start=start_date, end=end_date)

    def _build_match_maps(self, start_date: date, end_date: date) -> Dict[date, List[dict]]:
        """Build combined WC + Copa match maps with kickoff_brt for the date range.

        Returns {date: [match_dicts_with_kickoff_brt]}
        """
        combined: Dict[date, List[dict]] = {}
        for year in range(start_date.year, end_date.year + 1):
            for match_map in [build_world_cup_map(year), build_copa_america_map(year)]:
                for d, matches in match_map.items():
                    if start_date <= d <= end_date:
                        if d not in combined:
                            combined[d] = []
                        combined[d].extend(matches)
        return combined

    @staticmethod
    def _resolve_day_type(row: pd.Series) -> str:
        """Resolve the effective day type for hourly profile selection.

        Priority chain: carnival > nye > holiday > half_day > bridge > base_type
        """
        sp = row.get("special_period", "")

        # Carnival: special_period starts with "carnival" OR it's a carnival holiday
        if isinstance(sp, str) and sp.startswith("carnival"):
            return "carnival"
        if row.get("is_holiday", False):
            name = str(row.get("holiday_name", "")).lower()
            if "carnaval" in name:
                return "carnival"
        # Ash Wednesday (half_day right after carnival) — treat as half_day, not carnival
        if isinstance(sp, str) and sp == "nye":
            return "nye"
        if row.get("is_holiday", False):
            return "holiday"
        if row.get("is_half_day", False):
            return "half_day"
        if row.get("is_bridge", False):
            return "bridge"
        return row["base_type"]

    def _build_match_bump_vector(self, kickoff_brt: str) -> List[float]:
        """Build a 24-element bump vector centered on kickoff hour."""
        hour, minute = map(int, kickoff_brt.split(":"))
        kickoff_h = hour + minute / 60.0

        bump = [0.0] * 24
        offsets = self.match_bump["offsets_hours"]
        bump_weights = self.match_bump["weights"]

        for offset, w in zip(offsets, bump_weights):
            target_h = kickoff_h + offset
            # Map to integer hour(s) — distribute to the two nearest hours
            h_low = int(target_h)
            h_high = h_low + 1
            frac = target_h - h_low
            if 0 <= h_low < 24:
                bump[h_low] += w * (1 - frac)
            if 0 <= h_high < 24:
                bump[h_high] += w * frac
        return bump

    def _build_daily_weights(
        self,
        calendar_df: pd.DataFrame,
        match_maps: Dict[date, List[dict]],
    ) -> Dict[date, List[float]]:
        """For each date: select profile by day type, overlay match bump if WC/Copa.

        Returns {date: 24-element weight vector}.
        """
        daily_weights: Dict[date, List[float]] = {}

        for _, row in calendar_df.iterrows():
            d = row["date"].date() if isinstance(row["date"], pd.Timestamp) else row["date"]
            day_type = self._resolve_day_type(row)

            # Base profile
            profile = self.profiles.get(day_type, self.profiles["workday"])
            weights = list(profile)  # copy

            # Match bump overlay
            matches = match_maps.get(d, [])
            if matches:
                combined_bump = [0.0] * 24
                for match in matches:
                    kickoff = match.get("kickoff_brt")
                    if kickoff:
                        bump = self._build_match_bump_vector(kickoff)
                        combined_bump = [max(a, b) for a, b in zip(combined_bump, bump)]
                # Add bump to profile, cap at 1.0
                weights = [min(1.0, w + b) for w, b in zip(weights, combined_bump)]

            daily_weights[d] = weights

        return daily_weights

    # ------------------------------------------------------------------
    # NASA POWER hourly data fetch
    # ------------------------------------------------------------------

    def _fetch_capital_hourly(
        self, lat: float, lon: float, start: str, end: str
    ) -> pd.DataFrame:
        """Fetch hourly T2M and PRECTOTCORR from NASA POWER.

        Args:
            lat, lon: Capital coordinates.
            start, end: Date strings YYYYMMDD.

        Returns:
            DataFrame with columns [Date, Hour, T2M, PRECTOTCORR].
        """
        params = {
            "parameters": "T2M,PRECTOTCORR",
            "community": "AG",
            "longitude": lon,
            "latitude": lat,
            "start": start,
            "end": end,
            "format": "JSON",
        }
        for attempt in range(3):
            try:
                t0 = time.monotonic()
                resp = rq.get(self.base_url, params=params, timeout=45)
                elapsed = time.monotonic() - t0
                if resp.status_code != 200:
                    raise ValueError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                data = resp.json()
                param = data.get("properties", {}).get("parameter", {})
                if not param:
                    raise ValueError("Missing 'parameter' in response")

                t2m = param.get("T2M", {})
                precip = param.get("PRECTOTCORR", {})

                rows = []
                for key, temp_val in t2m.items():
                    # Hourly keys: YYYYMMDDHH (10 digits)
                    dt_str = key[:8]
                    hour = int(key[8:10])
                    precip_val = precip.get(key)
                    rows.append({
                        "Date": pd.to_datetime(dt_str),
                        "Hour": hour,
                        "T2M": pd.to_numeric(temp_val, errors="coerce"),
                        "PRECTOTCORR": pd.to_numeric(precip_val, errors="coerce") if precip_val is not None else pd.NA,
                    })

                df = pd.DataFrame(rows)
                # Exclude negative fill values (NASA POWER uses -999 etc.)
                for col in ["T2M", "PRECTOTCORR"]:
                    if col in df.columns:
                        df.loc[df[col] < -900, col] = pd.NA
                df = df.sort_values(["Date", "Hour"]).reset_index(drop=True)
                logger.debug(f"  NASA POWER ({lat:.2f},{lon:.2f}) {start}-{end}: {len(df)} rows in {elapsed:.1f}s")
                return df

            except Exception as e:
                wait = 2 ** attempt
                logger.warning(
                    f"Attempt {attempt+1}/3 failed fetching NASA POWER hourly "
                    f"({lat:.2f},{lon:.2f}) {start}-{end}: {e}. Retrying in {wait}s..."
                )
                time.sleep(wait)

        raise RuntimeError(f"Failed to fetch NASA POWER hourly data after 3 attempts ({lat:.2f},{lon:.2f}) {start}-{end}")

    # ------------------------------------------------------------------
    # Aggregation
    # ------------------------------------------------------------------

    def _aggregate_to_daily(
        self,
        df_hourly: pd.DataFrame,
        daily_weights: Dict[date, List[float]],
    ) -> pd.DataFrame:
        """Vectorized: apply per-day weight vectors to hourly data and compute weighted daily averages."""
        df = df_hourly.copy()
        df["_date"] = df["Date"].dt.date if hasattr(df["Date"].dt, "date") else df["Date"].apply(lambda x: x.date())

        # Build weight column via vectorized lookup instead of row-by-row apply
        weight_records = []
        for d, w24 in daily_weights.items():
            for h, w in enumerate(w24):
                if w > 0:
                    weight_records.append((d, h, w))

        if weight_records:
            wdf = pd.DataFrame(weight_records, columns=["_date", "Hour", "_w"])
            df = df.merge(wdf, on=["_date", "Hour"], how="inner")
        else:
            df["_w"] = 0.0

        # Weighted temperature
        t_mask = df["T2M"].notna()
        df["_tw"] = np.where(t_mask, df["T2M"] * df["_w"], np.nan)
        df["_tw_w"] = np.where(t_mask, df["_w"], np.nan)

        # Weighted precipitation
        p_mask = df["PRECTOTCORR"].notna()
        df["_pw"] = np.where(p_mask, df["PRECTOTCORR"] * df["_w"], np.nan)
        df["_pw_w"] = np.where(p_mask, df["_w"], np.nan)

        agg = df.groupby("Date").agg(
            tw_sum=("_tw", "sum"),
            tw_w_sum=("_tw_w", "sum"),
            pw_sum=("_pw", "sum"),
            pw_w_sum=("_pw_w", "sum"),
        )

        agg["Temperature_C"] = (agg["tw_sum"] / agg["tw_w_sum"]).round(2)
        agg["Precipitation_mm"] = (agg["pw_sum"] / agg["pw_w_sum"]).round(4)

        # Replace inf/nan with pd.NA
        agg = agg.replace([np.inf, -np.inf], np.nan)
        agg["Temperature_C"] = agg["Temperature_C"].where(agg["Temperature_C"].notna(), other=pd.NA)
        agg["Precipitation_mm"] = agg["Precipitation_mm"].where(agg["Precipitation_mm"].notna(), other=pd.NA)

        return agg[["Temperature_C", "Precipitation_mm"]].reset_index()

    # ------------------------------------------------------------------
    # State collection (chunked by year)
    # ------------------------------------------------------------------

    def _fetch_and_aggregate_chunk(
        self,
        uf: str,
        lat: float,
        lon: float,
        chunk_start: date,
        chunk_end: date,
        daily_weights: Dict[date, List[float]],
    ) -> Optional[pd.DataFrame]:
        """Fetch a single state-year chunk and aggregate to daily. Thread-safe."""
        start_str = chunk_start.strftime("%Y%m%d")
        end_str = chunk_end.strftime("%Y%m%d")
        year = chunk_start.year
        logger.info(f"  {uf} {year}: {start_str} to {end_str}")
        try:
            df_hourly = self._fetch_capital_hourly(lat, lon, start_str, end_str)
            df_daily = self._aggregate_to_daily(df_hourly, daily_weights)
            df_daily["SG_UF"] = uf
            return df_daily
        except Exception as e:
            logger.error(f"  {uf} {year}: FAILED — {e}")
            return None

    def _collect_all_states(
        self,
        start_date: date,
        end_date: date,
        daily_weights: Dict[date, List[float]],
    ) -> pd.DataFrame:
        """Fetch all states in parallel, chunked by year.

        Uses 10 concurrent workers for incremental runs (few tasks),
        and 8 for larger runs to stay within NASA POWER rate limits.
        """

        # Build list of (uf, lat, lon, chunk_start, chunk_end) tasks
        tasks = []
        for uf, meta in self.uf_capitals.items():
            for year in range(start_date.year, end_date.year + 1):
                chunk_start = max(start_date, date(year, 1, 1))
                chunk_end = min(end_date, date(year, 12, 31))
                if chunk_start > chunk_end:
                    continue
                tasks.append((uf, meta["lat"], meta["lon"], chunk_start, chunk_end))

        n_workers = 10 if len(tasks) <= 30 else 8
        logger.info(f"Queued {len(tasks)} API tasks across {len(self.uf_capitals)} states ({n_workers} workers)")

        chunk_results: List[pd.DataFrame] = []
        completed_count = 0
        failed_count = 0
        t_start = time.monotonic()

        with ThreadPoolExecutor(max_workers=n_workers) as executor:
            future_map = {}
            for uf, lat, lon, cs, ce in tasks:
                fut = executor.submit(
                    self._fetch_and_aggregate_chunk,
                    uf, lat, lon, cs, ce, daily_weights,
                )
                future_map[fut] = uf

            for fut in as_completed(future_map):
                result = fut.result()
                if result is not None:
                    chunk_results.append(result)
                    completed_count += 1
                else:
                    failed_count += 1
                # Log progress every 5 tasks
                done = completed_count + failed_count
                if done % 5 == 0 or done == len(tasks):
                    elapsed = time.monotonic() - t_start
                    logger.info(
                        f"  Progress: {done}/{len(tasks)} tasks done "
                        f"({completed_count} ok, {failed_count} failed) in {elapsed:.0f}s"
                    )

        all_chunks = pd.concat(chunk_results, ignore_index=True)

        # Add state metadata
        meta_map = {uf: meta for uf, meta in self.uf_capitals.items()}
        all_chunks["State"] = all_chunks["SG_UF"].map(lambda u: meta_map[u]["State"])
        all_chunks["Population"] = all_chunks["SG_UF"].map(self.uf_population)
        all_chunks["BeerPerCapita"] = all_chunks["SG_UF"].map(self.uf_beer_per_capita)
        all_chunks["BeerWeight"] = all_chunks["Population"] * all_chunks["BeerPerCapita"]

        cols = [
            "Date", "SG_UF", "State", "Population", "BeerPerCapita",
            "BeerWeight", "Temperature_C", "Precipitation_mm",
        ]
        return all_chunks[cols].sort_values(["Date", "SG_UF"]).reset_index(drop=True)

    # ------------------------------------------------------------------
    # National weighted series
    # ------------------------------------------------------------------

    @staticmethod
    def _weighted_average(series: pd.Series, weights: pd.Series) -> float:
        """Compute weighted average, ignoring NaN in both series and weights."""
        mask = series.notna() & weights.notna()
        if not mask.any():
            return float("nan")
        s = series[mask]
        w = weights[mask]
        denom = w.sum()
        if denom == 0:
            return float("nan")
        return float((s * w).sum() / denom)

    def _build_national_weighted(self, df_states: pd.DataFrame) -> pd.DataFrame:
        """Weighted average across states by BeerWeight (population × beer per capita)."""
        grouped = df_states.groupby("Date").apply(
            lambda g: pd.Series({
                "Temperature_C": self._weighted_average(g["Temperature_C"], g["BeerWeight"]),
                "Precipitation_mm": self._weighted_average(g["Precipitation_mm"], g["BeerWeight"]),
            })
        ).reset_index()
        return grouped[["Date", "Temperature_C", "Precipitation_mm"]]

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------

    def _save_outputs(self, df_states: pd.DataFrame, df_nat: pd.DataFrame) -> None:
        save_dataset(df_states, self.state_filename, index=False, encoding="utf-8-sig")
        logger.info(f"Saved state-level daily series to {self.state_filename}")
        save_dataset(df_nat, self.national_filename, index=False, encoding="utf-8-sig")
        logger.info(f"Saved national beer-hour-weighted daily series to {self.national_filename}")

    # ------------------------------------------------------------------
    # Incremental loading
    # ------------------------------------------------------------------

    def _load_existing_state_data(self) -> Optional[pd.DataFrame]:
        """Load existing state-level CSV if available for incremental updates."""
        from runtime_config import datasets_dir as configured_datasets_dir
        datasets_dir = configured_datasets_dir()
        path = datasets_dir / self.state_filename
        if not path.exists():
            return None
        try:
            df = pd.read_csv(path, parse_dates=["Date"])
            logger.info(f"Loaded existing data: {len(df)} rows, dates {df['Date'].min()} to {df['Date'].max()}")
            return df
        except Exception as e:
            logger.warning(f"Could not load existing data: {e}")
            return None

    # ------------------------------------------------------------------
    # Orchestrator
    # ------------------------------------------------------------------

    def extract(self, full_refresh: bool = False) -> Tuple[pd.DataFrame, pd.DataFrame]:
        """Main entry point: build calendar → build daily weights → collect states → national → save.

        Uses incremental updates by default — only fetches data since the last
        available date in the existing CSV.  Pass full_refresh=True to rebuild
        the entire history from 2010.
        """
        end_dt = datetime.utcnow().date() - timedelta(days=1)

        # Incremental: determine start date from existing data
        existing_states = None
        if not full_refresh:
            existing_states = self._load_existing_state_data()

        if existing_states is not None:
            last_date = existing_states["Date"].max().date()
            # Small overlap to handle late-arriving NASA data
            start_dt = last_date - timedelta(days=7)
            logger.info(f"Incremental mode: fetching from {start_dt} to {end_dt}")
        else:
            start_dt = date(2010, 1, 1)
            logger.info(f"Full refresh: fetching from {start_dt} to {end_dt}")

        t_total = time.monotonic()

        logger.info(f"Building beer calendar from {start_dt} to {end_dt}")
        t0 = time.monotonic()
        calendar_df = self._build_beer_calendar(start_dt, end_dt)
        logger.info(f"  Calendar built in {time.monotonic() - t0:.1f}s")

        logger.info("Building WC/Copa match maps for kickoff times")
        match_maps = self._build_match_maps(start_dt, end_dt)

        logger.info("Building daily hourly weight vectors")
        daily_weights = self._build_daily_weights(calendar_df, match_maps)
        logger.info(f"  {len(daily_weights)} days with weight vectors")

        logger.info("Collecting hourly NASA POWER data for all states (chunked by year)")
        t0 = time.monotonic()
        df_new = self._collect_all_states(start_dt, end_dt, daily_weights)
        logger.info(f"  NASA POWER collection done in {time.monotonic() - t0:.1f}s")

        # Merge with existing data (incremental)
        if existing_states is not None:
            # Remove overlap period from old data, keep new data for those dates
            cutoff = pd.Timestamp(start_dt)
            df_old = existing_states[existing_states["Date"] < cutoff]
            df_states = pd.concat([df_old, df_new], ignore_index=True)
            df_states = df_states.drop_duplicates(subset=["Date", "SG_UF"], keep="last")
            df_states = df_states.sort_values(["Date", "SG_UF"]).reset_index(drop=True)
            logger.info(f"Merged: {len(df_old)} old + {len(df_new)} new = {len(df_states)} total rows")
        else:
            df_states = df_new

        logger.info("Building national beer-consumption-weighted series")
        t0 = time.monotonic()
        df_nat = self._build_national_weighted(df_states)
        logger.info(f"  National aggregation done in {time.monotonic() - t0:.1f}s")

        self._save_outputs(df_states, df_nat)

        logger.info(
            f"Extraction completed in {time.monotonic() - t_total:.1f}s. "
            f"Dates: {df_states['Date'].min()} to {df_states['Date'].max()}"
        )
        return df_states, df_nat


def run():
    """Entry point with Offline compatibility."""
    with track_run("br_weather_beer_hours") as stats:
        extractor = BrazilWeatherBeerHoursExtractor()
        df_states, df_nat = extractor.extract()

        # National beer-hour-weighted daily: (Temperature_C, Precipitation_mm)
        nat_long = (
            df_nat.melt(
                id_vars=["Date"],
                value_vars=["Temperature_C", "Precipitation_mm"],
                var_name="metric",
                value_name="value",
            )
            .dropna(subset=["value"])
            .assign(
                date=lambda d: pd.to_datetime(d["Date"]).dt.date,
                dims=lambda d: d["metric"].map(lambda m: {"metric": m}),
            )
            [["date", "value", "dims"]]
        )
        nat_res = record_series(nat_long, series_id="BR_WEATHER_BEER_HOURS_DAILY",
                                run_id=stats["run_id"])
        stats["rows_written"] += nat_res.rows_written
        stats["rows_added"]   += nat_res.rows_added
        stats["rows_revised"] += nat_res.rows_revised

        # State-level: dims carry (state, metric).
        state_long = (
            df_states.melt(
                id_vars=["Date", "SG_UF"],
                value_vars=["Temperature_C", "Precipitation_mm"],
                var_name="metric",
                value_name="value",
            )
            .dropna(subset=["value"])
        )
        state_long["date"] = pd.to_datetime(state_long["Date"]).dt.date
        state_long["dims"] = state_long.apply(
            lambda r: {"state": r["SG_UF"], "metric": r["metric"]}, axis=1
        )
        state_long = state_long[["date", "value", "dims"]]
        st_res = record_series(state_long, series_id="BR_WEATHER_BEER_HOURS_STATE_DAILY",
                               run_id=stats["run_id"])
        stats["rows_written"] += st_res.rows_written
        stats["rows_added"]   += st_res.rows_added
        stats["rows_revised"] += st_res.rows_revised

        # Pre-aggregations — structural twin of br_weather_pop_weighted's
        # MONTHLY/CLIMATOLOGY/ANOMALY. Both daily series share shape and call
        # sites (toggled via session state in the Beverages climate page), so
        # they need to keep the same companion-series surface.
        from extractors.br_weather_pop_weighted import (
            STRONG_EL_NINO_YEARS,
            _build_state_monthly,
            _build_state_climatology,
            _build_state_anomaly,
            _melt_state_monthly_for_offline,
            _melt_state_climatology_for_offline,
            _melt_state_anomaly_for_offline,
        )
        monthly = _build_state_monthly(df_states)
        clim = _build_state_climatology(monthly, event_years=STRONG_EL_NINO_YEARS)
        anom = _build_state_anomaly(monthly, clim)

        for series_id, frame in [
            ("BR_WEATHER_BEER_HOURS_STATE_MONTHLY",
             _melt_state_monthly_for_offline(monthly)),
            ("BR_WEATHER_BEER_HOURS_STATE_CLIMATOLOGY",
             _melt_state_climatology_for_offline(clim)),
            ("BR_WEATHER_BEER_HOURS_STATE_ANOMALY",
             _melt_state_anomaly_for_offline(anom)),
        ]:
            res = record_series(frame, series_id=series_id, run_id=stats["run_id"])
            stats["rows_written"] += res.rows_written
            stats["rows_added"]   += res.rows_added
            stats["rows_revised"] += res.rows_revised
            logger.info(
                f"Offline: {series_id} {res.rows_written}rw "
                f"({res.rows_added} new, {res.rows_revised} revised)"
            )

        logger.info(
            f"Offline: national {nat_res.rows_written}rw / state {st_res.rows_written}rw"
        )
        return df_states, df_nat


def main():
    run()


if __name__ == "__main__":
    main()
