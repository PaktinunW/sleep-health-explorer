# Sleep Health Explorer (Massachusetts)

Which counties have more adults sleeping less than 7 hours, and how does that
relate to socioeconomic conditions? An open-data pipeline and dashboard.

## Pipeline
CDC PLACES + Census ACS + county boundaries -> Python -> CSV -> PostgreSQL -> dbt
(dimensions, fact, mart, 15 data tests). The Dash app reads the CSV.

## Run
1. `pip install -r requirements.txt`
2. Set `CENSUS_API_KEY`, then `python acquire.py` and `python prepare.py`
3. `python app.py` and open http://127.0.0.1:8050

Optional database layer (Python 3.12): create database `insomnia`, run `setup.sql`,
import `data/silver/county_sleep.csv` into `mart.county_sleep`, install
`requirements-dbt.txt`, set `DBT_PASSWORD`, then in `dbt/` run `dbt build --profiles-dir .`

## First findings (14 counties)
Correlation with short sleep: bachelor's degree or higher -0.80, median income -0.69,
poverty +0.58.

## Limitations
- Area-level associations, not causal or individual-level.
- PLACES values are model estimates that partly use ACS inputs.
- Short sleep is not a diagnosis of insomnia.
- Sleep data is from 2022 (PLACES 2025 release); ACS is 2018-2022.
- Not yet built: load-history tables, scheduled refresh, deployment.

## Dashboard
![Dashboard](docs/dashboard.png)
