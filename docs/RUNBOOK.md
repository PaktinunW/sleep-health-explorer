# Operations and lineage

For the approved-scope proposal, scoped two-pass workflows, shutdown procedure and isolated preview use [Finish V2](FINISH.md). It supersedes older live run instructions below. Never run the combined warehouse command with the existing Google user.

Run commands at the repository root in CMD. Use a private environment manager to populate variables listed in [.env.example](../.env.example). The project reads process variables and supports a hidden Census prompt. It does not automatically read .env. Never put a credential in source, a command argument, a screenshot or chat.

## Demo and refresh

```bat
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python pipeline.py validate
.venv\Scripts\python pipeline.py local
.venv\Scripts\python -m unittest -v
.venv\Scripts\python browser_check.py
.venv\Scripts\python app.py
```

Local validates the frozen CSV and ZIP before rebuilding evaluation.json. Unit tests use fixtures, DuckDB and Flask. The optional headless check needs Edge and loopback access. See artifacts/page0.png through page4.png and national.png. Restart the process after changing data. A process caches one source and one set of shapes. A load error produces an unavailable page and HTTP 503 at /health. A stale report hides national model results. Accounts and billing are unnecessary in local mode.

```bat
.venv\Scripts\python pipeline.py public
.venv\Scripts\python pipeline.py acquire --prompt
.venv\Scripts\python pipeline.py prepare
.venv\Scripts\python pipeline.py verify-run
```

Public checks live CDC metadata, pages through [SLEEP](https://data.cdc.gov/resource/swc5-untb.csv) with year, type, order and offsets, and reconciles the demo and boundary ZIP. CDC returns a national aggregate (59, US) alongside the counties. Keep that row in the downloaded CSV and exclude it from county processing.

Request and activate [a Census key](https://api.census.gov/data/key_signup.html). In your own interactive terminal run the acquire command above. Enter the key only when prompted. Input stays hidden and the prompt does not persist the key. Omit --prompt if CENSUS_API_KEY is already set in the calling process. A separate terminal cannot update the environment of an already running IDE. Share only the success or sanitized error message. Acquire retrieves the ACS estimate and MOE columns. The safe index is data/bronze/manifest.jsonl. Each run JSON names three content-addressed files. The canonical CDC file combines pages with one header. Hash validation covers that combined serialization.

Run one refresh at a time. The current pointer advances only after a valid data/silver/run-HASH.csv exists. Supply --manifest data/bronze/run-HASH.json to prepare or load for explicit replay, replacing HASH with the printed digest. Failures may leave new immutable inputs. Check coverage, periods, schema and missingness before retrying. No automated promotion into the tracked demo. Keep the reviewed data and evaluation together. For a future vintage review sources.py, acquire.py, quality.py, dbt constants/tests and labels as one release.

The verify-run command requires the analysis dependencies. It rebuilds the selected run, checks the manifest, compares the prepared data with the rounded demo and executes the ten model templates and singular tests locally in DuckDB. JSON extraction and floating-point casts are translated for DuckDB. See artifacts/raw-check.json for results. This simulation does not exercise Snowflake authentication, materializations or grants.

## Development Snowflake only

For the existing provisioned account, follow the [access and budget checkpoint](SNOWFLAKE_CHECKPOINT.md) before the first load. Skip object creation.

These steps require separate owner authorization, a non-production account, approved credit ceiling and existing privileges. No scheduled runs. Do not run legacy snowflake/load.sql on this path.

1. Before running [setup_dev.sql](../snowflake/setup_dev.sql), the administrator must check that SLEEP_HEALTH_DEV, SLEEP_DEV_WH and the three role names are unused or dedicated to this project. Stop on a collision or SQL error. IF NOT EXISTS does not verify ownership or update existing settings.
2. After approval for object creation and scoped grants, use the reviewed script in a private admin session. A new warehouse starts suspended with automatic resume disabled. The script assigns no roles to users. Do not grant admin privileges to the app.
3. Separately authorize user role assignments and a compute budget. Verify the existing SLEEP_DEV_RUN_RM monitor and disable Query Acceleration only with separate approval before compute activation. Auto-suspend and timeouts alone do not cap cumulative spending. Keep auto-resume disabled. Only a separately approved manual run may start compute. Confirm suspension after verification.

- Use SLEEP_HEALTH_DEV and SLEEP_DEV_WH. For Google OIDC use the writer-only OAuth preflight in the checkpoint. Keep live access blocked pending approval and Query Acceleration verification. Set SNOWFLAKE_ROLE to SLEEP_BUILDER. Keep the separate SLEEP_READER identity restricted to mart reads and its private key outside this project. Use the existing Google login only through the guarded pipeline. Never set SLEEP_DBT_SESSION_USER manually. Keep dbt logs and compiled artifacts private.
- Only after authorization set SLEEP_APPROVED_DEV=yes in the private development environment. Use a separate venv. The warehouse command runs load, build and export in order. Stages can also be run individually.

```bat
.venv\Scripts\python -m venv .venv-warehouse
.venv-warehouse\Scripts\python -m pip install -r requirements-snowflake.txt
.venv-warehouse\Scripts\python -m pip check
.venv-warehouse\Scripts\python pipeline.py preflight
```

Preflight validates the local configuration and raw set without contacting Snowflake. Configure SNOWFLAKE_ACCOUNT and SNOWFLAKE_USER for project SSO, SNOWFLAKE_DATABASE=SLEEP_HEALTH_DEV, SNOWFLAKE_WAREHOUSE=SLEEP_DEV_WH and SNOWFLAKE_ROLE=SLEEP_BUILDER. Set SNOWFLAKE_READER_USER to the separate service identity and SNOWFLAKE_READER_KEY_PATH to its protected key file outside the repository. No credentials belong in dbt/profiles.yml.

Stop here until authorized. Only then run the following command. The combined workflow rejects a mart from a different run and records sanitized build outcomes in artifacts/dbt-build.json before generating docs.

```bat
.venv-warehouse\Scripts\python pipeline.py warehouse
```

Build launches dbt_session.py separately for debug, build and docs generate. Avoid direct dbt CLI execution. Use the warehouse interpreter with dbt_session.py parse for offline parsing. Inspect dbt/target/run_results.json, manifest.json and catalog.json. Retain sanitized run counts. On a failed build keep the dashboard on its previously verified source and rebuild the isolated schema after correction. dbt materializations are not one atomic deployment. Confirm artifacts/mart.csv against the baseline. String keys and missing values must match exactly. Absolute tolerance is 0.0500001 points for the two ACS percentages because the demo has one decimal, 1e-8 for other numerics.

Repeat the same run twice in isolation. Compare audit identifiers, row counts and distinct keys before and after. An ACS count above 3,144 requires checking that additional geographies are Puerto Rico. Review dbt failures before allowing any remote read.

```sql
select run_id, count(*), count(distinct geoid) from raw.cdc_places group by run_id;
select run_id, count(*), count(distinct geoid) from raw.census_acs group by run_id;
select run_id, checked_at, result from audit.data_quality_results;
select count(*), count(short_sleep_pct), count(distinct state),
       corr(short_sleep_pct,poverty_pct), corr(short_sleep_pct,median_income),
       corr(short_sleep_pct,bachelors_plus_pct)
from marts.mart_county_sleep;
select count(*) from analytics.fact_observation;
```

- RAW stores run-keyed CDC and ACS payloads, checksums and boundary metadata. AUDIT stores the run manifest and coverage. The loader verifies types and replaces one run partition in a transaction.
- STAGING views parse each source, select the latest completed load and join by run and GEOID. ANALYTICS holds geography, segment and metric dimensions plus five observations per county including nulls. Grain includes geography, metric, segment, reference period, release and estimate type.
- MARTS pivots the facts and exposes county provenance, unweighted state distributions and illustrative 40% lower-limit / 15% poverty flags. The app starts the poverty slider at zero for compatibility. ML artifacts are local JSON. The custom schema macro resolves Snowflake schemas without a prefix. The legacy insomnia identifier remains a dbt project name only.
- To preview remote mode use a separate app environment with requirements.txt and snowflake-connector-python==4.8.0. Provide only the account, warehouse, database, reader user and reader key path. Set SLEEP_SOURCE=snowflake. The app fails closed on unavailable data. Local analytics are hidden for remote rows.
- PostgreSQL setup.sql, requirements-dbt.txt and verify_postgres.py remain historical tools. Offline regression checks use DuckDB on the CSV branch. Neither proves live Snowflake behavior.

## Render handoff

No release is authorized. After approval create a separate Linux preview with a compatible Python 3.10 environment, build with python -m pip install -r requirements.txt, set SLEEP_SOURCE=local, start with `gunicorn --bind 0.0.0.0:$PORT app:server` and check /health and all five tabs. Include the tracked CSV, boundary ZIP, assets, modules and evaluation JSON. Do not supply loader credentials. Verify national and MA downloads, review rules, graph rendering, narrow screens, logs and memory before considering promotion. Leave production untouched and discard a failed preview. Production release and rollback to a previously verified revision both require owner approval.
