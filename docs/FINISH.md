# Finish Sleep Health Explorer V2

This is the current execution guide. It supersedes previous checkpoint instructions. The owner approved one bounded run subject to the existing trial, free-tier and production isolation conditions. Approval is not reusable. Use the existing CDC PLACES 2025 / 2022 sleep, ACS 2018-2022 and 2022 county boundary manifest. Keep Patient Flow, user defaults, PUBLIC, integrations, the Adaptive backup, main and production unchanged.

## Local evidence

From the repository root use the existing Windows environments.

```powershell
.\.venv-verify\Scripts\python.exe check_local.py
.\.venv-verify\Scripts\python.exe check_raw_replay.py
.\.venv-warehouse\Scripts\python.exe dbt_session.py parse
.\.venv-warehouse\Scripts\python.exe check_dbt_sessions.py
.\.venv-verify\Scripts\python.exe browser_check.py
```

The second command requires the verified local raw files. DuckDB translates Snowflake JSON expressions. The parser blocks login. The adapter test uses simulated sessions. Ignore operator messages from mocked tests. Store local reports under ignored artifacts/. Do not publish the full artifacts directory, dbt targets or logs.

## 1. Snowflake integration (A05)

One final OAuth loader invocation. No standalone browser rehearsal. Use the configured owner PowerShell session and a separate authorized Snowsight operator. Confirm remaining trial balance and monitor headroom once at execution because both change with use. Require trial-only billing, AWS Standard Gen 2 X-Small single-cluster rate of 1.35 credits/hour ([Snowflake table 1(b)](https://www.snowflake.com/legal-files/CreditConsumptionTable.pdf)), at least 0.25 credit left before the existing 0.5 threshold and no concurrent project work. If these cannot be established, stop. No new monitor or budget increase. Keep 60-second idle suspension, 300-second statement timeout, acceleration and auto-resume off. The controller verifies safety settings available to the writer before use. No inventory rerun unless drift is evident.

Start from private SNOWFLAKE_ACCOUNT and SNOWFLAKE_USER environment variables. Never place credentials in arguments, browser history exports or chat.

```powershell
$env:SNOWFLAKE_DATABASE = 'SLEEP_HEALTH_DEV'
$env:SNOWFLAKE_WAREHOUSE = 'SLEEP_DEV_WH'
$env:SNOWFLAKE_ROLE = 'SLEEP_LOADER'
$env:SLEEP_APPROVED_DEV = 'load'
try { .\.venv-warehouse\Scripts\python.exe run_dev.py load } finally { Remove-Item Env:SLEEP_APPROVED_DEV -ErrorAction SilentlyContinue }
```

Enter the exact existing Snowflake user NAME privately. At the role prompt use only the approved writer. If the previous grant is confirmed expired and the other writer absent, the operator may issue **one** new 30-minute assignment to this user. See the commented SQL in ../snowflake/role_assignment_review.sql. Check the recipient and non-null expires_on immediately. Do not extend or replace existing grants. Do not wait or poll for expiration. Use early revocation only for a grant created in this approved run and only after its connections close.

Type the requested role once. Authenticate in the same Windows environment using the intended role only. The connector sets secondary roles NONE, PKCE, a dynamic 127.0.0.1 port and a 300-second callback wait. If OAuth fails, stop OAuth. No new grant, consent retry, firewall changes or credential fallback. See the fallback assessment below.

### Operator procedure for both stages

Only at the START prompt, the existing operator may run the first statement below. Type START after the warehouse starts. Keep the second statement ready. On completion, cancellation, interruption, timeout, lost terminal or any failure, immediately suspend if running. Set an independent 150-second timer from resume. Allow 70 more seconds for shutdown. Two 220-second windows at 1.35 credits/hour project 0.165 warehouse credits. This is an estimate, not a hard cap. Stop if the first stage leaves insufficient budget for the second. At the deadline stop work and suspend even if the script is still running. Never resume twice for the same stage.

```sql
ALTER WAREHOUSE SLEEP_DEV_WH RESUME;
-- Run separately at cleanup, including after any error.
ALTER WAREHOUSE SLEEP_DEV_WH SUSPEND;
```

The writer has USAGE only. It cannot issue ALTER WAREHOUSE. The controller checks for suspension in finally for up to 100 seconds, with 60-second auto-suspend as backup. It withholds a success receipt if suspension is unconfirmed. If session access is lost, confirm suspension in Snowsight. Active statements may finish after a suspension request. No script timer or [resource monitor](https://docs.snowflake.com/en/user-guide/resource-monitors) guarantees an exact cost cutoff. No manual operation on the disabled backup.

Validate artifacts/verified-load.json against the signed-off manifest and the two identical committed passes. Each pass compares payloads, distinct GEOIDs and hashes, the boundary row and each audit row. Only this run ID is replaced. Stop on an error. A committed first pass may remain if the replay fails. Preserve valid evidence. Close the session, remove only the newly issued loader membership if still active, and confirm absence before builder access. Do not poll.

## 2. dbt execution (A06)

Only after reviewed A05 evidence. In the same configured PowerShell environment use the builder window and the operator procedure above. No reader credentials. No change to the local dashboard source.

```powershell
$env:SNOWFLAKE_ROLE = 'SLEEP_BUILDER'
$env:SLEEP_APPROVED_DEV = 'build'
try { .\.venv-warehouse\Scripts\python.exe run_dev.py build } finally { Remove-Item Env:SLEEP_APPROVED_DEV -ErrorAction SilentlyContinue }
```

One guarded builder workflow includes a context/verification connection, debug, build twice including tests, and docs generate. dbt opens its own scoped connections and may present browser consent per connection. No manual retries. Writes only to STAGING, ANALYTICS and MARTS. The wrapper stops after a failed connection. Compare ten model counts, every test status, identical county export hashes and reviewed data tolerances, source hashes and run ID. Inspect the unique artifacts/build-*/ directory for build-1 and build-2 run_results.json and dbt/catalog.json, manifest.json and index.html. Record only sanitized evidence from artifacts/verified-build.json. Confirm suspension, then clean up only the newly issued builder membership.

### If OAuth fails

[Snowflake encrypted key-pair authentication](https://docs.snowflake.com/en/user-guide/key-pair-auth) avoids browser callbacks and is supported by the Python connector. Prefer distinct least-privilege development service identities for the writer roles, encrypted PKCS#8 private keys outside Git with an OS-managed passphrase and public keys registered only to the intended identities. Never attach a key to the shared admin identity. Preserve the same session guards and negative tests. The current guard deliberately rejects private keys. No keys, users, security policy changes or fallback permissions are included. Assess actual failure and obtain separate approval before provisioning.

## 3. Render preview (A15)

Independent of Snowflake. Use one reviewed, secret-scanned commit and push to v2-snowflake-analytics only after confirming no production service deploys it. Include required public assets, both tracked data files, evaluation.json and the reviewed workflow. Never include env files, private profiles, credentials, logs or ignored data. Verify Linux Gunicorn CI. Check enough free GitHub and Render capacity to avoid overage or impact to production. No paid build, payment changes or resource upgrade.

Use render.preview.yaml for one new isolated Free service with auto-deploy off, no shared environment groups, no secrets and no database. Verify the existing production revision remains unchanged. After deployment run the command below with the actual preview origin only. The script rejects unrelated hosts.

```powershell
.\.venv-verify\Scripts\python.exe browser_check.py --preview https://sleep-health-v2-preview.onrender.com
```

Require HTTP 200 ready, exact local data fingerprint, five pages, charts, filters, downloads and mobile layout. Save artifacts/preview/ screenshots and deployment revision. Suspend only the new preview immediately after verification or failure, within 30 minutes. Leave production unchanged. Update the A16 handoff with real results.
