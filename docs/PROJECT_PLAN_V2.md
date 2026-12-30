# Sleep Health Explorer — Project Plan (Version 2.0)

**Project:** Sleep Health & Health Equity Analytics Platform\
**Repository:** https://github.com/PaktinunW/sleep-health-explorer\
**Existing deployment:** https://sleep-health-explorer.onrender.com/\
**Development branch:** `v2-snowflake-analytics`\
**Audience:** Healthcare AI & Analytics and Business Analytics portfolio reviewers; a hypothetical community-health planning team.\
**Development environment:** Windows, VS Code, Git, Python 3.10 virtual environment (`.venv`), existing Dash application.\
**Scope:** Upgrade the existing project, not a rewrite. Use public, aggregate county data only. No patient-level records, clinical diagnoses, treatment recommendations, or real funding decisions.

## 1. Objectives and definition of success

Build a reproducible end-to-end healthcare analytics portfolio demonstrating Python ingestion, Snowflake SQL, dbt analytics engineering, data governance, statistical analysis, appropriate machine learning, interactive visualization and practical business decision support. Explain findings and limitations plainly, with a Massachusetts view and a nationwide comparison. Keep the existing main branch and live deployment intact until the owner explicitly approves a release.

Business questions:
1. Which counties have comparatively high estimated short-sleep prevalence?
2. How is estimated short sleep associated with income, poverty and education across counties?
3. How do Massachusetts counties compare with the national county distribution?
4. Which places merit further investigation for community outreach, considering prevalence, social barriers and estimate uncertainty?
5. Can aggregate predictors estimate held-out county prevalence better than a simple baseline?
6. How could a hypothetical organization compare outreach event costs and reach under a limited budget?

Never claim to represent Dana-Farber's actual data, budget, patient population, priorities, or internal practices. The project is a demonstration relevant to the institution's types of analytical work, not an affiliated or clinically validated product.

## 2. Baseline inventory and evidence (conversation review)

The statuses below reflect the GitHub review and user screenshots, not new test runs. At task start Codex MUST inspect the actual local repository and reconcile discrepancies before editing.

| Item | Status at handoff | Evidence / notes |
|---|---|---|
| Repository source | Reviewed | main contained acquire.py, prepare.py, app.py, setup.sql, requirements.txt, requirements-dbt.txt, dbt/, docs/, data/. |
| GitHub clone | Observed complete | User cloned into Downloads/sleep-health-explorer; earlier ZIP folder sleep-health retained separately. |
| Development branch | Observed complete | User screenshot showed v2-snowflake-analytics selected and clean main before branch creation. |
| Python 3.10 .venv | Observed complete | CMD activation confirmed and pip path under .venv (Python 3.10). PowerShell policy blocked Activate.ps1; CMD works. |
| App dependencies and local app | App observed running | User displayed http://127.0.0.1:8050/ with MA map and poverty r=0.58, n=14. Individual install commands/pip check were not independently verified. |
| Live app | Observed working | Review opened Render and verified MA map, nationwide map and education comparison filter. CSV export was not exercised. No uptime/performance guarantee. |
| .gitignore | Needs verification | .venv/ was initially unignored; user instructed to append it. No later screenshot proves change. Existing data/ ignore rule does not untrack committed artifacts. |
| Processed CSV | Observed present | data/silver/county_sleep.csv; reviewed remote CSV had 3,144 unique GEOIDs, 3,143 non-null sleep estimates. Verify local content independently. |
| Raw snapshots | Last observed incomplete | Both local folders contained only county-boundary ZIP in bronze. CDC CSV, ACS JSON and manifest not observed. |
| Census API key | Last observed not set | User was instructed to request/reuse a key and privately run acquisition. No successful acquisition shown. |
| Python acquisition and preparation | Code exists | Existing hash snapshots, manifest, API requests, GEOID join and CSV export; end-to-end re-run not yet shown. |
| dbt and PostgreSQL | Code exists; historical claims only | README says dimensions/fact/mart and testing built on 14 MA counties. No dbt execution or test results independently verified in this session. |
| Snowflake, national dbt build, CI, new dashboard, ML | Not verified/remaining | No implementation or successful execution established in the reviewed baseline. |

### Existing code review findings

- `acquire.py`: requests CDC PLACES and Census ACS, downloads Census boundary ZIP, uses SHA-256 immutable snapshots and manifest, avoids printing Census API key.
- `prepare.py`: selects AgeAdjPrv, joins with 5-digit GEOID, computes poverty and education percentages, outputs a county-level CSV. Improve parsing, explicit schema, error handling, validation and reproducibility.
- `app.py`: Dash/Plotly maps, state and socioeconomic filters, scatter plot/Pearson r, small-group confidence intervals, top-25 table, CSV export, sources and methods. It currently reads the local CSV and boundary ZIP, not the dbt mart.
- `setup.sql` and dbt: existing PostgreSQL source table omits state; `profiles.yml` is PostgreSQL; `all_14_counties.sql` conflicts with US scope; PostgreSQL-specific SQL needs migration; the mart omits useful uncertainty, population and period fields. Existing dimensional concepts should be preserved.
- Existing app picks boundary ZIP by lexical filename order; use an explicitly identified, validated matching vintage/snapshot instead.
- Acquisition currently uses a fixed API row limit; add deterministic paging/coverage validation and explicit release/measure/type/year filters. Verify the manifest is correct even when a matching snapshot file already exists; do not silently omit its metadata.
- The README's 3,143 figure refers to non-null sleep data, not total county rows; distinguish the denominators.
- Repository description mentions Massachusetts while the code/data now cover US counties; update project metadata/documentation where authorized.

### Previously observed snapshot statistics (not new acceptance results)

Reviewed remote CSV: 3,144 counties/county equivalents across 50 states and DC; 3,144 ACS matches; 3,143 non-null short sleep and median income values; missing values occurred in Loving County, TX (GEOID 48301). No CI-order violation observed among non-null sleep rows. The unweighted county mean was approximately 37.31% nationally and 34.78% for MA. These are means of county estimates, NOT resident-level national or state prevalence.

| Predictor | US Pearson r (n=3,143) | MA Pearson r (n=14) |
|---|---:|---:|
| Poverty | +0.57 | +0.58 |
| Median household income | -0.48 | -0.69 |
| Bachelor's degree or higher | -0.49 | -0.80 |

Example MA point estimates from reviewed CSV: Hampden 39.5% (95% CI 35.1–43.9), Berkshire 38.2%, Essex 36.7%, Suffolk 34.7%, Norfolk 33.7%, Middlesex 31.3% (28.0–34.5). Hampden–Middlesex point-estimate difference: 8.2 percentage points; this does not establish statistically significant differences. Recompute all values from the active version. Never hard-code these values as analytics output.

## 3. Sources and data contract

| Source | Baseline version and purpose | Reference |
|---|---|---|
| CDC PLACES County Data | 2025 release, SLEEP measure, 2022 underlying data; age-adjusted modeled adult prevalence | https://data.cdc.gov/500-Cities-Places/PLACES-Local-Data-for-Better-Health-County-Data-20/swc5-untb/about_data |
| CDC Socrata CSV endpoint | Filter SLEEP, verify source metadata, deterministic pagination | https://data.cdc.gov/resource/swc5-untb.csv |
| Census ACS 5-year | 2018–2022 estimates and margins of error; 2022 endpoint | https://api.census.gov/data/2022/acs/acs5 |
| Census boundaries | 2022 county cartographic boundary ZIP, 20m; match geography vintage | https://www2.census.gov/geo/tiger/GENZ2022/shp/cb_2022_us_county_20m.zip |
| CDC measure definitions | Short sleep definition and modeled prevalence | https://www.cdc.gov/places/measure-definitions/Health-risk-behaviors.html |
| CDC methodology and limitations | Model-based small-area estimates/ACS inputs | https://www.cdc.gov/places/methodology/index.html and https://www.cdc.gov/places/faqs/using-data/index.html |
| Census API key | Free official key request; handle as secret | https://api.census.gov/data/key_signup.html |

Use the frozen baseline release initially, rather than silently upgrading to a different period. Track `source_release`, `reference_period`, `boundary_vintage`, extraction UTC time and hash. Source metadata is authoritative; report discrepancies. Support versioned configuration for future releases. Do not present modeled local estimates as direct survey counts or use them to measure local intervention effects over time. No local trend forecasting in the single-year baseline.

### Required columns and semantics

| Canonical field | Definition / handling |
|---|---|
| geoid | STRING, five-digit state/county FIPS or county-equivalent code, preserve leading zeros |
| county, state, state_fips | County label, postal abbreviation, two-digit FIPS; use name from validated dimension |
| sleep_year, source_release, boundary_vintage | 2022 underlying reference year, 2025 release and 2022 boundary vintage for baseline |
| short_sleep_pct | CDC SLEEP / AgeAdjPrv: model-estimated percent of adults 18+ sleeping less than 7 hours on average per 24 hours, age-adjusted |
| ci_low, ci_high | CDC lower and upper 95% confidence limits, percent |
| population | ACS B01003_001E total population (all ages), not denominator for age-adjusted adult prevalence |
| median_income, median_income_moe | B19013_001E/M, USD in ACS reference-year dollars |
| poverty_pct | 100 × B17001_002E / B17001_001E (poverty-defined population) |
| bachelors_plus_pct | 100 × sum(B15003_022E through _025E) / B15003_001E (age 25+) |
| acs_matched | Join indicator; matching does not imply no missing ACS values |
| acs_period, run_id, source_hash | Provenance; keep identifiers and estimates separate |
| ACS source MOEs | Preserve raw E/M values; label ACS MOEs appropriately; derive percentage MOEs only with documented Census methodology |

Potential additional features: unemployment and uninsured rates after verifying exact ACS codes, population denominators, year, missingness, and whether compatible with the model. These are extensions, not confirmed existing data. Optionally acquire adult population and crude sleep prevalence for a *clearly labeled* estimated adult burden, never multiply the baseline age-adjusted rate by total population. Do not calculate a national/state resident prevalence from simple county averaging. Use official comparable benchmarks if verified; otherwise label county mean/median and distribution explicitly.

## 4. Architecture and implementation choices

```mermaid
flowchart TD
    A[CDC PLACES API] --> C[Python ingestion]
    B[Census ACS API] --> C
    G[Census boundary ZIP] --> C
    C --> D[Immutable raw snapshots + manifests]
    D --> E[Snowflake RAW / Bronze]
    E --> F[dbt STAGING / Silver]
    F --> H[dbt ANALYTICS / Gold: dimensions & facts]
    H --> M[dbt MARTS: county, state, outreach]
    M --> S[SQL + Python statistics]
    M --> L[Python ML and evaluation]
    S --> P[Dash + Plotly]
    L --> P
    M --> P
    P --> R[Render demo]
    C --> Q[Audit: run logs & data-quality results]
    F --> Q
```

- Preserve existing Dash/Plotly and local CSV execution path as a clearly labeled snapshot fallback. Prefer Snowflake marts for live warehouse-enabled mode; data source indicator, release and freshness must be visible. A fallback is not evidence of Snowflake integration.
- Python: requests, standard library, pandas, numpy, scipy/statsmodels as needed, scikit-learn, snowflake-connector-python, pytest; use version-compatible dependencies (Python 3.10 initially). Keep gunicorn for Render/Linux; do not invoke gunicorn as Windows local server. Check package metadata and resolver output before pinning; do not invent supported versions.
- dbt: dbt-core plus dbt-snowflake (replace PostgreSQL adapter in intended target); retain historical PostgreSQL configuration only if useful and clearly deprecated. Use dbt's source/ref and data tests; document adapter/version compatibility.
- SQL: explicit data types, keys and grain; Snowflake-compatible syntax, portable conditional aggregation, no SELECT * in curated marts.
- Optional enhancements depend on validated inputs and time; avoid unrelated frameworks, cloud resources or AI chatbots. Build a usable vertical slice before enhancements.

### Target file layout (adapt existing paths rather than creating duplicates)

```text
sleep-health-explorer/
  AGENTS.md
  PROJECT_PLAN.md
  README.md
  .gitignore
  .env.example                     # placeholders only
  requirements.txt                 # runtime
  requirements-dbt.txt             # warehouse transformation
  requirements-dev.txt             # tests / analytics as appropriate
  acquire.py                       # existing ingestion entrypoint
  prepare.py                       # local compatibility / snapshot preparation
  app.py                           # Dash application
  config/                          # versioned source/metric configuration
  pipeline/                        # ingestion, validation, load, export, orchestration
  sql/                             # Snowflake setup / reconciliation queries
  dbt/
    dbt_project.yml
    models/staging/
    models/intermediate/
    models/                         # existing dims, fact, marts; reorganize carefully
    tests/
    profiles.example.yml            # non-secret template, actual profile private
  analytics/                        # reproducible statistical analysis
  ml/                               # training, evaluation, inference, model metadata
  tests/                            # unit, integration, app smoke tests
  docs/                             # architecture, dictionary, methods, results, demo
  data/bronze/                      # local private raw snapshots (not secret, ignored)
  data/silver/                      # validated snapshot used for demo
  artifacts/                        # generated outputs; ignore large/private artifacts
  .github/workflows/                # CI; scheduled refresh optional with approval
```

## 5. Work packages in execution order

### WP0 — Baseline and safety

- Inspect current repo root, git status/diff, branch, actual local instructions, Python executable and installed dependencies. Do not overwrite user changes. If current branch is main, switch to/create development branch only after checking worktree; do not reset, clean, force-push or delete anything.
- On Windows use CMD `.venv\Scripts\activate.bat` or call `.venv\Scripts\python.exe` directly. Do not weaken PowerShell security policy. Append .venv/ to .gitignore if missing. Add appropriate ignores for secrets, generated artifacts and private profiles; retain existing tracked snapshot files and boundaries needed by Render.
- Run baseline pip check, tests if present, and Dash smoke test; capture actual output and status. Verify quick nationwide and MA counts with the local CSV. Record baseline in docs/IMPLEMENTATION_STATUS.md.
- Keep previous app working while developing; isolate current raw acquisition and preserve the tracked baseline CSV until validated replacements are ready.

### WP1 — Data acquisition and reproducible pipeline

- Reuse acquire.py and prepare.py; refactor into testable functions with a main guard and CLI. Use configurable release/year, explicit date and identifier semantics.
- Census key must come from a private environment variable or a secure interactive prompt. Never print/save it or include it in manifest URLs. If missing, request that the user supply it securely; do not guess, scrape or bypass API access requirements. Existing script requires `CENSUS_API_KEY`. Retrieve only public aggregate datasets.
- Add bounded retries/backoff for transient network errors (429, 5xx, timeouts), request timeouts, safe redaction, content/schema checks, pagination and meaningful errors; do not retry forever or retry auth failures blindly.
- Implement immutable snapshots (content hash), manifest and run metadata; validate content and file existence/hash, select a reproducible snapshot set explicitly. Record boundary manifest even if an identical file pre-exists. Use atomic writes; failed downloads/transforms must not replace good data.
- Preserve source estimates and MOEs, CDC confidence limits and crude/age-adjusted distinction. Preserve identifiers as strings and distinguish missing/suppressed from zero.
- Provide a repeatable command to acquire/validate/load/build/export; allow individual stage commands and a local-only mode. Do not silently fall back after an error. Make reruns idempotent. If sources are inaccessible, use the committed snapshot for offline tests and label raw acquisition blocked, not complete.

### WP2 — Snowflake warehouse and ingestion

Suggested database `SLEEP_HEALTH_DB` and schemas (names configurable):

| Schema | Objects / grain |
|---|---|
| RAW | CDC_PLACES, CENSUS_ACS; source row plus release/run provenance; boundary metadata |
| STAGING | STG_CDC_SLEEP, STG_CENSUS_ACS; typed and validated at source-specific grain |
| ANALYTICS | DIM_GEOGRAPHY, DIM_METRIC, DIM_SEGMENT, FACT_OBSERVATION |
| MARTS | MART_COUNTY_SLEEP, MART_STATE_SUMMARY, MART_OUTREACH_PRIORITY |
| ML | MODEL_PREDICTIONS, MODEL_EVALUATION (or exported equivalent for local mode) |
| AUDIT | PIPELINE_RUNS, DATA_QUALITY_RESULTS |

- Prepare least-privilege, idempotent setup SQL: non-production role, database/schema, small warehouse with auto-suspend, bounded compute usage and appropriate grants. Read-only dashboard credentials separate from loader/dbt write permissions. Do not create account, activate trial, incur spending, change permissions, or deploy without necessary owner approval; if existing authorized dev account and permissions are available, proceed only within that scope. No paid actions by assumption.
- Use official Python connector (parameterized queries, safe identifiers, bulk loading/staging as appropriate). Verify object/column types, exact row counts and unique keys. Use explicit load audit, checksum and merge/upsert or replace verified partition without duplicates. Never overwrite production/shared objects.
- Configure environment variables or private local profile for account/warehouse/database/schema/role and approved authentication. Provide placeholders, no actual secrets. Use a supported authentication method such as key-pair or existing authorized configuration; private key outside repo, no hard-coded passwords. Do not use credentials from another project unless the owner authorizes it.
- Verify connection, actual warehouse SQL, successful load, reconciliation and repeat-run counts with real execution evidence. When credentials/account unavailable, build configuration and loader, test locally/mocks; mark real load and dbt build BLOCKED, never PASS.

### WP3 — dbt migration and dimensional modeling

- Convert existing `dbt/profiles.yml` configuration to safe Snowflake template; migrate adapter and SQL syntax (e.g., PostgreSQL lateral VALUES, ::text, aggregate FILTER), using Snowflake-supported expressions/conditional aggregation. Check target schema resolution, grants and source definitions.
- Implement staging models for each raw input; standardize GEOID, variable types, invalid/suppressed values, period and measure. Use intermediate join/feature transformations.
- Preserve dimensions:
  - DIM_GEOGRAPHY: one row per GEOID and boundary vintage; state FIPS, county/state labels.
  - DIM_METRIC: stable metric ID, unit, denominator, definition, estimate type, source.
  - DIM_SEGMENT: adult 18+, total population, households, poverty universe, adult 25+.
  - FACT_OBSERVATION: one row per geo_key × metric_key × segment_key × reference period × release/estimate type (as required to avoid collisions). Value, confidence bounds, MOE, provenance.
- MART_COUNTY_SLEEP: one row per county/release/year; all display fields, state, population, estimate type, CI, relevant ACS values/MOEs, completeness flags. MART_STATE_SUMMARY: county counts, coverage, unweighted mean/median, distribution, benchmark definitions. MART_OUTREACH_PRIORITY: transparent screening flags, component values, uncertainty and completeness; no opaque health ranking.
- Replace all_14_counties.sql with release/config-specific nationwide coverage validation and a separate MA count check for the frozen snapshot. Do not simply remove checks. Test unique grains, relationships, required columns and ranges.
- Run `dbt debug`, `dbt build` (or run/test with equivalent evidence), and generate docs/lineage on the actual authorized target. Ensure local fallback parity via reconciliation with frozen CSV, tolerances and release metadata. Record failures as failures.

### WP4 — Data quality and governance

- Validate expected baseline: 3,144 distinct geoids (including county equivalents), 51 state/DC codes, 14 MA counties; 3,143 sleep estimates and full ACS join for the reviewed snapshot. Treat as release-specific expectations, not timeless invariants. Investigate differences using source evidence; do not force data to match stale counts. Report separate missing/incomplete indicators.
- GEOID five-digit numeric string; no duplicates at intended grain; referential integrity; valid state FIPS/state mapping, matching boundary vintage and geometry coverage.
- Percentages in [0,100]; population/income/MOE nonnegative when applicable; finite numeric values; CI within [0,100], lower <= estimate <= upper; preserve missing estimates and bounds; ACS missing/sentinel codes mapped to null; denominator > 0 and numerator <= denominator when present. Verify units and round at presentation, not unnecessarily during transformation.
- Preserve 95% CDC CIs and ACS margins of error (different uncertainty definitions). Flag high uncertainty and absent data. Record exclusion counts and denominators by model, metric and filter. Check legitimate missing values rather than imputing target.
- Log source coverage, unmatched rows, malformed values, test outcomes, run timestamps, snapshot version and reconciliation differences. Fail critical quality gates before publishing artifacts; no silent row drops.
- Unit tests for parser, GEOID, percentage, sentinel/zero denominator, interval bounds, retries/mocks, manifest, idempotence, joins, filters and export. Integration tests for loader/warehouse/dbt only if configured; distinguish mock from live execution.

### WP5 — Statistical analysis

- Reproduce baseline descriptive statistics and pairwise complete Pearson correlation with n and missing counts for US and MA. Add Spearman sensitivity (if informative), scatter/trend visualization, distributions, median/IQR, outliers, regional patterns and uncertainty context. Document exact selection logic.
- Assess multicollinearity and provide multivariable regression (e.g., coefficients, uncertainty, VIF/diagnostics, residuals). Use robust uncertainty or acknowledge limitations incl. spatial dependence; avoid naive significance claims. Report confidence intervals only if method supported. MA n=14 is exploratory, not the training dataset.
- Compare national county-level statistics with MA on like-for-like release/estimate type; do not treat unweighted county mean as individual-level prevalence.
- Report reproducible analysis output, tables/figures and plain-English conclusions; do not copy old r values into outputs.
- Explicitly note ecological fallacy, correlation vs causation, potential circularity because CDC's PLACES model partly uses ACS inputs, estimation uncertainty, geographic comparability and single-year scope. No clinical conclusions or claims about cancer-specific outcomes.

### WP6 — Machine learning (appropriate, conditional on evidence)

- Task: estimate held-out county-level age-adjusted Short Sleep prevalence (continuous percent). NOT patient classification, insomnia diagnosis, causal model, intervention effect, or time forecast. Use 3,143 valid labels in baseline if reconfirmed. No target imputation; exclude missing labels and report exclusions.
- Candidate features: poverty, median income, bachelor's-plus; add unemployment/uninsured only if validated. Exclude target, CIs, label-derived ranking/priority and post-target features from X. Keep GEOID/state for grouping and audit, not memorized identifiers unless explicitly justified.
- Establish mean DummyRegressor baseline, LinearRegression, Ridge regression and RandomForestRegressor. Use sklearn pipelines with imputation/scaling fitted inside training folds only; report sample counts, feature list, split strategy and seed.
- Hold out entire states or geographic groups; tune only on training via GroupKFold (or equivalent group-aware folds), never tune holdout. Avoid random county-only splits as primary evidence. Compare models on same holdout and document uncertainty/geographic limitations. Spatial proximity is not fully eliminated merely by state grouping.
- Metrics: MAE in percentage points, RMSE in percentage points, R², residuals by region and data completeness; show actual vs predicted (CDC modeled estimate vs surrogate model), baseline improvement absolute/relative, and clear limitations. Compare with simple baseline; if no credible improvement, use descriptive/regression analysis as primary portfolio result and report the negative result honestly.
- Interpret coefficients and/or held-out permutation importance; explain correlated features and non-causal interpretation. Flag out-of-range model predictions and document any clipping policy; assess errors and avoid selecting a model based on the test set.
- Persist model and predictions/evaluation with training metadata (dataset hash, features, split, seed, library versions, run time); never load untrusted serialized models. If warehouse unavailable, use validated existing CSV snapshot and label offline provenance. Do not claim ML execution from scaffolding only.

### WP7 — Business intelligence and outreach simulation

- Create transparent community screening, not an overall health ranking or real allocation directive. Use relative prevalence, poverty/social barriers, completeness/uncertainty; allow thresholds or weights and show components. Document thresholds as illustrative, not clinical. Compare alternatives and investigate local context with human review. Show high-uncertainty and missing-data flags, avoid false precision and sensitive individual profiling.
- Add hypothetical budget scenario: budget, cost per outreach event, expected attendees per event; events = floor(budget / cost) for positive cost; expected attendee visits = events × attendance; spending = events × cost; remaining budget = budget − spending. Validate nonnegative inputs and positive cost, handle zero budget, decimals and rounding consistently. Attendee visits are not unique people or health outcomes. Defaults may be illustrative $50,000, $5,000/event, 150 attendee visits/event, all labeled hypothetical.
- Demonstrate value: prioritize further investigation, make trade-offs visible, support health equity and transparent planning. No invented savings, clinical benefits, patient outcome improvements, causal conclusions or affiliation.

### WP8 — Executive dashboard

Keep Dash and Plotly; refactor existing app into five coherent pages/tabs:
1. Executive Overview — selected scope, county coverage, metric/period definition, county-level benchmark, key findings, source/refresh/status.
2. Geographic Analysis — nationwide/MA/state filter, full state names, stable color range for comparisons, county hover with estimates/CIs, missing-data legend, county comparison table and export.
3. Social Determinants of Health — income, poverty, education filter, n/r, charts, multivariable analysis, plain-English interpretation and limitations.
4. Predictive Analytics — actual model run metadata, actual vs predicted, holdout MAE/RMSE/R² vs baseline, feature importance, caveats. If model not run, show unavailable/blocked, no fake metrics.
5. Business Recommendations — illustrative screening/priority components, scenario calculator, actionable research questions and constraints.

- Read Snowflake mart using least-privilege read-only access or explicitly labeled committed local snapshot. Use a repository/service data adapter, caching and graceful failure; never expose secrets or raw error details.
- Responsive, accessible design; legible labels and units, meaningful empty/error/loading states, stable map color scale, efficient geography caching, no unnecessary recomputation, plain English terminology. Keep working links, map, filters and export. Preserve provenance and consistent data scope in downloads.
- Test local app, both scopes, filter controls, chart/table consistency, missing-data behavior, CSV export and scenario calculations; visual/functional smoke tests. Use actual generated analysis artifacts rather than hard-coded findings. Do not imply a full dashboard test from a screenshot alone.

### WP9 — Automation, deployment, documentation

- Single documented local entrypoint for repeatable pipeline and analytics/model build. Add CI for lint/basic static checks, unit tests, offline data tests and app smoke checks with non-secret fixtures. Network/warehouse/dbt integrations gated and reported separately. Do not make CI depend on unavailable private secrets for offline tests.
- Support explicit refresh command; optional scheduled GitHub Actions refresh only when authorized and secret configuration confirmed. Pin source selection, retain last good artifact on failure. Never publish keys, private profiles or sensitive logs.
- Provide Render-compatible startup (Gunicorn app:server on Linux and platform PORT where appropriate), dependencies, health check and deploy instructions. Test local build; prepare preview deployment only if authorized. Do not trigger production redeploy, push/merge main, or change live Render settings without explicit approval.
- README: project overview, problem, architecture diagram, sources, metric definitions, data flow, setup commands (Windows CMD + optional POSIX), local demo and Snowflake/dbt setup, exact run/test commands, actual findings, limitations, dashboard screenshots only if generated, and reproducibility.
- docs/: data dictionary, methodology, SQL/warehouse design, dbt lineage, runbook, test evidence, model card/limitations, business scenario assumptions, interview talking points (STAR/CAR) and implementation status. Document known blockers rather than omitting them.
- A release candidate must preserve baseline features and reproducibility, with a clear distinction between completed local work and external verification. Prepare concise handoff with changed files, commands, evidence, failures, limitations and next required approvals.

## 6. Acceptance criteria and evidence checklist

Each row must be recorded as PASS, FAIL, BLOCKED, NOT RUN, or NOT APPLICABLE (with reason). A PASS requires actual execution or documented inspection of the specific criterion; no invented counts, screenshots, logs or results. Historical observations are not current test runs. For numerical comparisons use documented tolerances and actual release metadata.

| ID | Acceptance criterion | Required evidence | Initial status |
|---|---|---|---|
| A01 | Correct dev branch; main unchanged; user edits preserved; .venv/secrets ignored | git status/branch/diff/check-ignore and secret scan | NOT RUN |
| A02 | Clean environment and compatible dependencies, local app launches | python version, pip check, install/run output and local smoke test | Baseline app observed; current NOT RUN |
| A03 | CDC + ACS + boundaries acquired from correct sources with valid hash manifest | actual run log, source URLs without keys, file hashes, reference periods | BLOCKED if no key/network |
| A04 | Raw ingestion repeatable and idempotent; failure retains prior good snapshot | actual or scoped mock tests; distinguish live replay | NOT RUN |
| A05 | Real Snowflake connection, DDL, load, reconciliation and rerun without duplicates | authorized target CLI/SQL output, sanitized counts, audit record | NOT RUN / conditional |
| A06 | dbt build on Snowflake succeeds; dimensions/facts/marts at defined grain | dbt debug/build/test artifacts, lineage, query counts | NOT RUN / conditional |
| A07 | Nationwide/MA coverage; uniqueness, ranges, relationships, CIs and missingness checked | dbt tests + local tests, actual counts and mismatch investigation | NOT RUN |
| A08 | Reproducible US/MA statistical results with n, correct units and limitations | generated tables/plots and rerun evidence | NOT RUN |
| A09 | Group-aware ML evaluation vs dummy baseline, leakage controls, reproducibility | split manifest, held-out metrics/model card, actual run | NOT RUN |
| A10 | Conditional model choice honestly reported even if baseline wins | comparison + documented selection | NOT RUN |
| A11 | All five dashboard pages usable, source clearly labeled; map, filters, missing states and export correct | actual functional checks/screenshots and export comparison | NOT RUN |
| A12 | Business scenario math and validations correct; hypothetical framing and uncertainty visible | automated boundary tests and manual smoke check | NOT RUN |
| A13 | CI/offline tests succeed; external tests gated and accurately labeled | actual pytest/CI output or local CI-equivalent commands | NOT RUN |
| A14 | Documentation sufficient to reproduce setup, run, tests, source lineage, model and dashboard | inspect docs and execute documented commands when possible | NOT RUN |
| A15 | Render release configuration verified; old live deployment preserved | local deployment readiness; actual preview only if approved; no production change | NOT RUN / conditional |
| A16 | Final handoff contains evidence, blockers, changed files, explicit remaining approvals | docs/IMPLEMENTATION_STATUS.md and final report | NOT RUN |

## 7. Completion policy

Local implementation, real offline tests and documentation should proceed without repetitive questions. Real cloud integration and deployment are conditional on environment, credentials and permissions. If blocked, complete all independent tasks, provide reproducible steps and mark the blocked criterion; never fabricate a PASS. The owner must approve consequential external changes and supply any missing keys securely. No automatic main merge, production deployment, destructive changes, paid purchases, or publication. The project may be locally complete while external acceptance remains blocked; explicitly distinguish these states.

Recommended references for implementation: https://docs.snowflake.com/ and https://docs.getdbt.com/docs/local/connect-data-platform/snowflake-setup. Verify current package documentation and platform behavior when necessary. The original estimate of 5–8 development days was a planning estimate, not a deadline or promise.
