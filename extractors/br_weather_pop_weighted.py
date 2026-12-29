import os
import sys
import time
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import requests as rq
import pandas as pd

# Strong El Niño event years (NOAA ONI peak >= 1.5C, contiguous run with
# shoulder >= 0.5C). Excluded from the climatology baseline so anomaly
# arithmetic on the pre-aggregated series matches the El Niño Brazil tab's
# per-(state, calendar-month) baseline computed from non-event years only.
# Keep in sync with `_identify_events` in the El Niño shared module.
STRONG_EL_NINO_YEARS: List[int] = [
    1957, 1958, 1965, 1966, 1972, 1973, 1982, 1983,
    1986, 1987, 1988, 1991, 1992, 1997, 1998,
    2009, 2010, 2014, 2015, 2016, 2023, 2024,
]

# Ensure we can import helper utils regardless of execution context
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from import_utils import ensure_datasets_dir, save_dataset

# Offline compatibility.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from offline_io import track_run, record_series  # noqa: E402
OFFLINE_ENABLED = True


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class BrazilWeatherPopWeightedExtractor:
    """
    Extract daily temperature and precipitation for Brazilian state capitals from NASA POWER
    and build beer-consumption-weighted daily series at national level (weighted by total beer
    consumption = population × beer per capita), plus state-level daily series.

    Parameters fetched:
    - T2M: 2-meter air temperature (degC)
    - PRECTOTCORR: Precipitation corrected (mm/day)
    """

    def __init__(self) -> None:
        # NASA POWER daily point endpoint
        self.base_url = "https://power.larc.nasa.gov/api/temporal/daily/point"

        # Capitals coordinates (lat, lon) per UF (state code)
        # Source: Brazilian state capitals approximate coordinates
        self.uf_capitals: Dict[str, Dict[str, float]] = {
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

        # 2022 Census population by state (approximate, persons)
        # If more precise/updated values are needed, replace with SIDRA fetch.
        self.uf_population: Dict[str, int] = {
            "SP": 44411238,
            "MG": 20539989,
            "RJ": 16055174,
            "BA": 14141626,
            "PR": 11444380,
            "RS": 10882965,
            "PE": 9058931,
            "CE": 8794957,
            "PA": 8121025,
            "SC": 7610361,
            "GO": 7056495,
            "MA": 6775805,
            "PB": 3974687,
            "AM": 3941613,
            "ES": 3833712,
            "MT": 3658649,
            "RN": 3302729,
            "PI": 3271199,
            "AL": 3127683,
            "DF": 2817381,
            "MS": 2757013,
            "SE": 2210004,
            "RO": 1581196,
            "TO": 1511460,
            "AC": 830018,
            "AP": 733759,
            "RR": 636707,
        }

        # Beer consumption per capita by state (kg/person/year, household consumption)
        self.uf_beer_per_capita: Dict[str, float] = {
            "SC": 11.79,
            "RS": 10.12,
            "PR": 9.74,
            "GO": 8.65,
            "MS": 8.41,
            "DF": 7.78,
            "SP": 7.55,
            "MG": 7.11,
            "MT": 6.50,
            "RJ": 6.12,
            "ES": 5.94,
            "RO": 5.86,
            "BA": 4.89,
            "TO": 4.77,
            "RN": 4.59,
            "PE": 4.54,
            "SE": 4.54,
            "AP": 3.39,
            "PA": 2.86,
            "CE": 2.71,
            "RR": 2.49,
            "AL": 2.47,
            "AM": 1.33,
            "PI": 1.33,
            "PB": 1.31,
            "MA": 1.07,
            "AC": 0.67,
        }

        # Output filenames
        self.state_filename = "BR_WEATHER_POP_WEIGHTED_STATE_DAILY.csv"
        self.national_filename = "BR_WEATHER_POP_WEIGHTED_DAILY.csv"

    @staticmethod
    def _fmt_date(dt: datetime) -> str:
        return dt.strftime("%Y%m%d")

    def _fetch_capital_daily(self, lat: float, lon: float, start: str, end: str) -> pd.DataFrame:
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
                resp = rq.get(self.base_url, params=params, timeout=60)
                if resp.status_code != 200:
                    raise ValueError(f"HTTP {resp.status_code}: {resp.text[:200]}")
                data = resp.json()
                param = data.get("properties", {}).get("parameter", {})
                if not param:
                    raise ValueError("Missing 'parameter' in response")

                t2m = param.get("T2M", {})
                precip = param.get("PRECTOTCORR", {})

                # Build DataFrame
                df_t = pd.DataFrame(
                    {
                        "Date": pd.to_datetime(pd.Series(list(t2m.keys()))),
                        "Temperature_C": pd.to_numeric(pd.Series(list(t2m.values())), errors="coerce"),
                    }
                )
                df_p = pd.DataFrame(
                    {
                        "Date": pd.to_datetime(pd.Series(list(precip.keys()))),
                        "Precipitation_mm": pd.to_numeric(pd.Series(list(precip.values())), errors="coerce"),
                    }
                )
                df = pd.merge(df_t, df_p, on="Date", how="outer")
                # Exclude negative values (set to NA so they don't affect averages)
                for col in ["Temperature_C", "Precipitation_mm"]:
                    if col in df.columns:
                        df.loc[df[col] < 0, col] = pd.NA
                df = df.sort_values("Date").reset_index(drop=True)
                return df
            except Exception as e:
                wait = 2 ** attempt
                logger.warning(f"Attempt {attempt+1}/3 failed fetching NASA POWER data: {e}. Retrying in {wait}s...")
                time.sleep(wait)
        raise RuntimeError("Failed to fetch NASA POWER data after 3 attempts")

    def _collect_all_states(self, start: str, end: str) -> pd.DataFrame:
        records: List[pd.DataFrame] = []
        for uf, meta in self.uf_capitals.items():
            lat = meta["lat"]
            lon = meta["lon"]
            state_name = meta["State"]
            logger.info(f"Fetching daily weather for {state_name} ({uf}) at lat={lat}, lon={lon}")
            df = self._fetch_capital_daily(lat, lon, start, end)
            df["SG_UF"] = uf
            df["State"] = state_name
            df["Population"] = self.uf_population.get(uf, pd.NA)
            df["BeerPerCapita"] = self.uf_beer_per_capita.get(uf, pd.NA)
            df["BeerWeight"] = df["Population"] * df["BeerPerCapita"]
            records.append(df)

        all_states = pd.concat(records, ignore_index=True)
        # Ensure columns are ordered
        cols = ["Date", "SG_UF", "State", "Population", "BeerPerCapita", "BeerWeight", "Temperature_C", "Precipitation_mm"]
        all_states = all_states[cols]
        return all_states

    @staticmethod
    def _weighted_average(series: pd.Series, weights: pd.Series) -> float:
        # Drop NaNs in both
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
        # Group by Date and compute weighted average by total beer consumption (population × beer per capita)
        grouped = df_states.groupby("Date").apply(
            lambda g: pd.Series(
                {
                    "Temperature_C": self._weighted_average(g["Temperature_C"], g["BeerWeight"]),
                    "Precipitation_mm": self._weighted_average(g["Precipitation_mm"], g["BeerWeight"]),
                }
            )
        ).reset_index()
        grouped = grouped[["Date", "Temperature_C", "Precipitation_mm"]]
        return grouped

    def _save_outputs(self, df_states: pd.DataFrame, df_nat: pd.DataFrame) -> None:
        # Save with UTF-8 BOM for Excel compatibility, consistent with other extractors
        save_dataset(df_states, self.state_filename, index=False, encoding='utf-8-sig')
        logger.info(f"Saved state-level daily series to {self.state_filename}")
        save_dataset(df_nat, self.national_filename, index=False, encoding='utf-8-sig')
        logger.info(f"Saved national beer-consumption-weighted daily series to {self.national_filename}")

    def extract(self) -> Tuple[pd.DataFrame, pd.DataFrame]:
        # Define date range: from 2010-01-01 to yesterday to avoid partial current-day data
        start_dt = datetime(2010, 1, 1)
        end_dt = datetime.utcnow().date() - timedelta(days=1)
        start = self._fmt_date(start_dt)
        end = end_dt.strftime("%Y%m%d")

        logger.info(f"Collecting NASA POWER daily data from {start} to {end}")
        df_states = self._collect_all_states(start, end)

        # Build national weighted series
        df_nat = self._build_national_weighted(df_states)

        # Save
        self._save_outputs(df_states, df_nat)

        logger.info(
            f"Extraction completed. Dates: {df_states['Date'].min().date()} to {df_states['Date'].max().date()}"
        )
        return df_states, df_nat


# ---------------------------------------------------------------------------
# Pre-aggregations (state monthly, climatology, anomaly)
# ---------------------------------------------------------------------------
# The El Niño Brazil page and Brazil beverages climate page both consume the
# daily state series. Below we materialize the same aggregations the pages
# compute in-memory so they can read a much smaller local dataset. The
# climatology baseline excludes strong-El-Niño event years
# (STRONG_EL_NINO_YEARS), matching the El Niño tab's anomaly definition
# exactly.

def _build_state_monthly(df_states: pd.DataFrame) -> pd.DataFrame:
    """Collapse daily state data to (SG_UF, Year, Month) aggregates.

    Columns: Date (first-of-month), SG_UF, Year, Month, Temperature_C (mean),
    Precipitation_mm_sum (sum), Precipitation_mm_mean (mean), Days (count).
    Both sum and mean precipitation are stored: the El Niño tab uses the
    monthly *total*, while the beverages climate tab averages daily precip.
    """
    d = df_states.copy()
    d["Date"] = pd.to_datetime(d["Date"])
    d["Year"] = d["Date"].dt.year
    d["Month"] = d["Date"].dt.month
    g = (
        d.groupby(["SG_UF", "Year", "Month"], as_index=False)
        .agg(
            Temperature_C=("Temperature_C", "mean"),
            Precipitation_mm_sum=("Precipitation_mm", "sum"),
            Precipitation_mm_mean=("Precipitation_mm", "mean"),
            Days=("Date", "count"),
        )
    )
    g["Date"] = pd.to_datetime({"year": g["Year"], "month": g["Month"], "day": 1})
    return g[["Date", "SG_UF", "Year", "Month",
              "Temperature_C", "Precipitation_mm_sum",
              "Precipitation_mm_mean", "Days"]]


def _build_state_climatology(monthly: pd.DataFrame,
                             event_years: List[int]) -> pd.DataFrame:
    """Per-(state, calendar-month) climatology from non-event years.

    Returns one row per (SG_UF, Month) with mean Temperature_C and mean of
    monthly *total* precipitation (Precipitation_mm_sum). The anomaly metric
    on the page is `monthly_total - mean_of_monthly_totals`, which is what
    `_climatology` in `_shared.py` computes.
    """
    base = monthly[~monthly["Year"].isin(event_years)]
    clim = (
        base.groupby(["SG_UF", "Month"], as_index=False)
        .agg(
            Temp_Clim=("Temperature_C", "mean"),
            Prec_Clim=("Precipitation_mm_sum", "mean"),
        )
    )
    return clim


def _build_state_anomaly(monthly: pd.DataFrame,
                         clim: pd.DataFrame) -> pd.DataFrame:
    """Anomaly per (SG_UF, Year, Month) using the climatology table."""
    m = monthly.merge(clim, on=["SG_UF", "Month"], how="left")
    m["Temp_Anomaly_C"] = m["Temperature_C"] - m["Temp_Clim"]
    m["Prec_Anomaly_mm"] = m["Precipitation_mm_sum"] - m["Prec_Clim"]
    m["Prec_Anomaly_pct"] = np.where(
        m["Prec_Clim"] > 0,
        (m["Precipitation_mm_sum"] - m["Prec_Clim"]) / m["Prec_Clim"] * 100,
        np.nan,
    )
    return m[["Date", "SG_UF", "Year", "Month",
              "Temp_Anomaly_C", "Prec_Anomaly_mm", "Prec_Anomaly_pct"]]


def _melt_state_monthly_for_offline(monthly: pd.DataFrame) -> pd.DataFrame:
    """Build the legacy long-format compatibility frame."""
    metrics = ["Temperature_C", "Precipitation_mm_sum",
               "Precipitation_mm_mean", "Days"]
    long = monthly.melt(
        id_vars=["Date", "SG_UF"], value_vars=metrics,
        var_name="metric", value_name="value",
    ).dropna(subset=["value"])
    long["date"] = pd.to_datetime(long["Date"]).dt.date
    long["dims"] = long.apply(
        lambda r: {"state": r["SG_UF"], "metric": r["metric"]}, axis=1
    )
    return long[["date", "value", "dims"]]


def _melt_state_climatology_for_offline(clim: pd.DataFrame) -> pd.DataFrame:
    """Long format. Date sentinel = 1900-{Month}-01 so each row has a unique
    (date, dims) key — month-of-year is encoded in the date.
    """
    metrics = ["Temp_Clim", "Prec_Clim"]
    long = clim.melt(
        id_vars=["SG_UF", "Month"], value_vars=metrics,
        var_name="metric", value_name="value",
    ).dropna(subset=["value"])
    long["date"] = long["Month"].apply(lambda mo: datetime(1900, int(mo), 1).date())
    long["dims"] = long.apply(
        lambda r: {"state": r["SG_UF"], "metric": r["metric"]}, axis=1
    )
    return long[["date", "value", "dims"]]


def _melt_state_anomaly_for_offline(anom: pd.DataFrame) -> pd.DataFrame:
    metrics = ["Temp_Anomaly_C", "Prec_Anomaly_mm", "Prec_Anomaly_pct"]
    long = anom.melt(
        id_vars=["Date", "SG_UF"], value_vars=metrics,
        var_name="metric", value_name="value",
    ).dropna(subset=["value"])
    long["date"] = pd.to_datetime(long["Date"]).dt.date
    long["dims"] = long.apply(
        lambda r: {"state": r["SG_UF"], "metric": r["metric"]}, axis=1
    )
    return long[["date", "value", "dims"]]


def run():
    """Entry point for the extractor with Offline compatibility."""
    with track_run("br_weather_pop_weighted") as stats:
        extractor = BrazilWeatherPopWeightedExtractor()
        df_states, df_nat = extractor.extract()

        # National series: melt Temperature_C + Precipitation_mm into dims.metric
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
        nat_res = record_series(nat_long, series_id="BR_WEATHER_POP_WEIGHTED_DAILY",
                                run_id=stats["run_id"])
        stats["rows_written"] += nat_res.rows_written
        stats["rows_added"]   += nat_res.rows_added
        stats["rows_revised"] += nat_res.rows_revised

        # State series: melt metrics, dims carry state code.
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
        st_res = record_series(state_long, series_id="BR_WEATHER_POP_WEIGHTED_STATE_DAILY",
                               run_id=stats["run_id"])
        stats["rows_written"] += st_res.rows_written
        stats["rows_added"]   += st_res.rows_added
        stats["rows_revised"] += st_res.rows_revised

        # Pre-aggregations consumed by the El Niño Brazil and Beverages
        # climate pages. Same compatibility conversion path; new series_ids.
        monthly = _build_state_monthly(df_states)
        clim = _build_state_climatology(monthly, event_years=STRONG_EL_NINO_YEARS)
        anom = _build_state_anomaly(monthly, clim)

        for series_id, frame in [
            ("BR_WEATHER_POP_WEIGHTED_STATE_MONTHLY",
             _melt_state_monthly_for_offline(monthly)),
            ("BR_WEATHER_POP_WEIGHTED_STATE_CLIMATOLOGY",
             _melt_state_climatology_for_offline(clim)),
            ("BR_WEATHER_POP_WEIGHTED_STATE_ANOMALY",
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

