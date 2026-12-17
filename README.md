# Sleep Health Explorer (US counties)

Which US counties have more adults sleeping less than 7 hours, and how does that
relate to socioeconomic conditions? An open-data pipeline and dashboard.

## Pipeline
CDC PLACES + Census ACS + county boundaries -> Python -> CSV -> Dash dashboard.
Optional: PostgreSQL + dbt (dimensions, fact, mart, data tests), built and tested on the
14 Massachusetts counties.

## Run
1. `pip install -r requirements.txt`
2. Set `CENSUS_API_KEY`, then `python acquire.py` and `python prepare.py`
3. `python app.py` and open http://127.0.0.1:8050

## First findings (3,143 counties)
Correlation with short sleep: poverty +0.57, median income -0.48,
bachelor's degree or higher -0.49. Exploratory only.

## Limitations
- Area-level associations, not causal or individual-level.
- PLACES values are model estimates that partly use ACS inputs.
- Short sleep is not a diagnosis of insomnia.
- Sleep data is from 2022 (PLACES 2025 release); ACS is 2018-2022.
- 1 county has no sleep estimate.
- dbt layer not yet updated for all US counties; no scheduled refresh or deployment yet.

## Dashboard
![Dashboard](docs/dashboard.png)

**Live demo:** https://sleep-health-explorer.onrender.com (free tier, first load may take about a minute)
