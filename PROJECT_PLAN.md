# Sleep Health Explorer acceptance checklist

Local verification on 2026-12-29. See [README](README.md) for setup and interpretation.

## Completed

- [x] Inventory the baseline and retain Dash, PostgreSQL, CSV export, maps and three comparisons.
- [x] Compile all project Python modules. Run the nine unittest cases on Python 3.14.11, all passed.
- [x] Exercise source acquisition error redaction, deduplication, ACS calculations, checksum rejection and CSV output with offline fixtures.
- [x] Validate all 3,144 real records across 51 jurisdictions. All matched ACS and boundaries. Preserve the single missing sleep estimate in exports.
- [x] Compare DuckDB results to the source CSV and confirm rejection of deliberately invalid values in memory.
- [x] Compile the full graph with dbt Core 1.12.8 and dbt-postgres 1.11.0 on Python 3.12.16. Execute all 6 models and 21 compiled test queries on PostgreSQL 19 in single-user mode. All tests returned zero failures. Verify 15,720 facts and 3,144 mart rows.
- [x] Match the three SQL correlations to Python within 1e-9. Refit 51 held-out folds, verify the baseline and ensure stale reports are hidden.
- [x] Exercise Dash layout, dependencies, graph callbacks and state and national outputs through the Flask test client. Check all comparison metrics and both CSV exports.
- [x] Verify the Snowflake loader column order, GEOID type and abort-on-error setting statically.
- [x] Document a planning example, appropriate interpretation, measured results and limitations.

## Outstanding and scope limits

- [ ] Connected dbt build. Sandbox loopback denial (WinError 10013) prevents client/server testing. Offline compilation and single-user execution validate SQL but do not exercise adapter materialization transactions or grants.
- [ ] Browser rendering and click-through. No connected browser session or local browser automation package was available. Dash server responses were tested in process.
- [ ] Live CDC/Census refresh. Raw source manifests are absent and no API key was accessed. Fixture results are separate from the national snapshot.
- [ ] Snowflake execution requires approval, credentials and a warehouse. No external deployment or GitHub push was attempted.
- [ ] Measure actual outreach impact after adoption. No cost savings or health outcomes have been established.
