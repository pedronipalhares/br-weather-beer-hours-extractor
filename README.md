# Brazil · Weather beer hours

Compare temperature and rainfall during likely beer consumption hours. Day-of-week and event weights are assumptions that can be inspected locally.

**Climate and water** · Python 3.11 · [Portfolio index](https://github.com/pedronipalhares/br-slaughter-ibge-extractor/tree/portfolio)

> **Download verified** · The live run produced 2 local file(s) and passed the runner’s output checks. This confirms retrieval at test time. It does not establish that every historical period is complete.

## Data and method

**Source** — `power.larc.nasa.gov`

1. [br_weather_beer_hours](extractors/br_weather_beer_hours.py) → `BR_WEATHER_BEER_HOURS_DAILY.csv`, `BR_WEATHER_BEER_HOURS_STATE_DAILY.csv`.

**Implementation guide** — [`_load_profiles()`](extractors/br_weather_beer_hours.py#L119) · [`_build_beer_calendar()`](extractors/br_weather_beer_hours.py#L169) · [`_build_match_maps()`](extractors/br_weather_beer_hours.py#L173) · [`_build_match_bump_vector()`](extractors/br_weather_beer_hours.py#L214) · [`_build_daily_weights()`](extractors/br_weather_beer_hours.py#L235) · [`extract()`](extractors/br_weather_beer_hours.py#L552) · [`run()`](extractors/br_weather_beer_hours.py#L620)

Included reference files are [beer_hours_config.json](config/beer_hours_config.json), [copa_america_matches.json](data/copa_america_matches.json), [world_cup_matches.json](data/world_cup_matches.json). Review these mappings and assumptions when updating the methodology.

## Installation

Use an isolated environment. The commands below use macOS or Linux.

```sh
git clone https://github.com/pedronipalhares/br-weather-beer-hours-extractor.git
cd br-weather-beer-hours-extractor
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Access and configuration

The code does not require an API key. Access remains subject to the source provider’s terms and availability.

The local calendar module includes holiday and tournament schedules. Review the match files before modeling a new tournament.

## Run and verify

```sh
python -m unittest -v
python run.py --check
python run.py
```

The tests load the source modules with outbound connections disabled and check local file writes, empty results, path containment and log redaction. The second command prints the [execution plan](source.json) without downloading data. The final command runs the pipeline.

## Outputs

Look under `datasets/`. The runner checks for populated files and reports how many were written during this run. A prior file can remain available when the source has no update. Check observation dates before using it.

| File or pattern | Fields and units |
| --- | --- |
| `BR_WEATHER_BEER_HOURS_DAILY.csv` | `Date`, `Temperature_C`, `Precipitation_mm` |
| `BR_WEATHER_BEER_HOURS_STATE_DAILY.csv` | `Date`, `SG_UF`, `State`, `Population`, `BeerPerCapita`, `BeerWeight`, `Temperature_C`, `Precipitation_mm` |

## Inspect a result

Run this from the repository root after a successful refresh.

```python
from pathlib import Path

import pandas as pd

files = sorted(Path("datasets").glob("BR_WEATHER_BEER_HOURS_DAILY.csv"))
if not files:
    raise FileNotFoundError("Check the download summary and available products.")
frame = pd.read_csv(files[0], low_memory=False)
print(files[0].name, frame.shape)
print(frame.columns.tolist())
print(frame.tail(5).to_string(index=False))
```

## Troubleshooting and reproducibility

- **Access error** — Check the provider’s availability and your access rights. For HTTP 429, wait before retrying. Keep certificate verification enabled.
- **Empty or changed output** — Compare the source release with the expected fields above. Review the parser before filling gaps or treating missing values as zero.
- **Revision history** — Archive dated copies outside Git and record the retrieval date and source release. Re-running the same query can revise prior periods.

The repository tracks code and declared reference files. Credentials, local inputs, downloaded data, logs and virtual environments stay out of Git. Review the original provider’s terms before sharing derived data.
