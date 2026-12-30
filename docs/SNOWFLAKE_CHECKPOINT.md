# Development access and first run

**HOLD 2026-12-30.** Second loader invocation used. All prior authorization instructions below are historical. No further login, assignment, extension, compute or workloads.

Owner reports a suspended Standard X-Small SLEEP_DEV_WH, Query Acceleration disabled, auto-resume off, 60-second auto-suspend, 300-second timeout and zero started clusters or running or queued queries. The Adaptive backup remains disabled per the last report. No role recipients reported. Do not run setup again.

Use your existing private SQL file in Snowsight under Projects → Workspaces. Highlight one statement at a time and use Ctrl+Enter. Leave warehouses inactive. Do not rerun setup_dev.sql. Do not paste private keys, passwords or tokens into SQL.

## 1. Inspect metadata now

Use the authorized administrative role with visibility over these objects. These are metadata commands only.

```sql
SHOW WAREHOUSES LIKE 'SLEEP_DEV_WH%';
SHOW PARAMETERS LIKE 'STATEMENT_TIMEOUT_IN_SECONDS' IN WAREHOUSE SLEEP_DEV_WH;
SHOW GRANTS TO ROLE SLEEP_LOADER;
SHOW GRANTS TO ROLE SLEEP_BUILDER;
SHOW GRANTS TO ROLE SLEEP_READER;
SHOW FUTURE GRANTS IN SCHEMA SLEEP_HEALTH_DEV.MARTS;
SHOW GRANTS OF ROLE SLEEP_LOADER;
SHOW GRANTS OF ROLE SLEEP_BUILDER;
SHOW GRANTS OF ROLE SLEEP_READER;
SHOW RESOURCE MONITORS;
SHOW SECURITY INTEGRATIONS;
```

Check exact names. The Standard X-Small should be SUSPENDED with zero running and queued jobs, AUTO_RESUME false, AUTO_SUSPEND 60 and statement timeout 300. The Adaptive backup should be DISABLED. Check that warehouse USAGE references the replacement and no project grants reference the backup. Compare individual privileges with setup_dev.sql. SHOW GRANTS OF ROLE identifies recipients. Check existing monitor assignment, level, triggers and remaining quota with the account administrator. Do not replace an existing monitor.

## 2. Prepare identities and local key

Owner confirmed OIDC_GOOGLE and SNOWFLAKE$LOCAL_APPLICATION enabled. Keep both unchanged. The local writer profiles now use OAuth authorization code instead of SAML externalbrowser.

**Option B: existing Google login.** Use the existing Snowflake login name. No new writer user, integration edits or account default changes. The same identity retains its administrative capabilities in other sessions. A separate identity would offer a stronger boundary. Keep the administrator browser session separate and verify account, user and exact requested role on any future consent screen.

The [local OAuth](https://docs.snowflake.com/en/user-guide/oauth-local-applications) writer clients request PKCE and one role per connection. Python requests session:role:SLEEP_LOADER. The pipeline runs dbt in a separate process with session:role:SLEEP_BUILDER. The pinned adapter uses a process-local connector wrapper because the profile alone cannot enforce the session checks. Do not run direct dbt commands or set SLEEP_DBT_SESSION_USER yourself. The wrapper provides that variable internally. Test offline with `python dbt_session.py parse` and `python check_dbt_sessions.py` in the warehouse environment.

Each new connection requests secondary_roles=NONE and runs [USE SECONDARY ROLES NONE](https://docs.snowflake.com/en/sql-reference/sql/use-secondary-roles) before workload SQL. It checks the primary role, secondary role metadata, database, warehouse, the opposite writer, the reader and six named administrator roles using [IS_ROLE_IN_SESSION](https://docs.snowflake.com/en/sql-reference/functions/is_role_in_session). Failed verification closes the connection. Do not add role-switching SQL to project models or hooks. Before approving any real session, review direct grants, inherited custom roles and PUBLIC for unexpected privileges. Named-role checks alone cannot detect every custom administrative grant. Only run trusted project code. Verify Query Acceleration is disabled before compute approval.

The local loader and dbt/profiles.yml are prepared. Run the writer-only check from Windows CMD with private account and login identifiers. It validates settings without connecting, opening a browser, reading the reader key or loading any data. Do not use dbt debug for this check.

```bat
set "SNOWFLAKE_ACCOUNT=YOUR_ORG-YOUR_ACCOUNT"
set "SNOWFLAKE_USER=YOUR_EXISTING_SNOWFLAKE_LOGIN"
set "SNOWFLAKE_DATABASE=SLEEP_HEALTH_DEV"
set "SNOWFLAKE_WAREHOUSE=SLEEP_DEV_WH"
set "SNOWFLAKE_ROLE=SLEEP_BUILDER"
set "SLEEP_APPROVED_DEV="
.venv-warehouse\Scripts\python.exe pipeline.py oauth-preflight
```

The adapter probe uses dummy identifiers and blocks connector login. Neither check establishes live OAuth consent, identity mapping or role grants. Do not approve browser consent or run dbt against the account until separately authorized.

The reader is a separate, later decision. Keep Dash on local data. Reserve the reader key instructions below for an approved dedicated SLEEP_READER identity only. Never reuse an administrator, writer credentials or reader key across roles. Future role assignments need separate explicit approval.

For an approved new reader key, use a private, access-controlled folder outside Git in Windows CMD. Stop if the folder already exists to avoid overwriting keys. The following commands assume Git for Windows. Save the passphrase in a password manager. The final command prints only the public key.

```bat
mkdir "%USERPROFILE%\.sleep-health-reader"
cd /d "%USERPROFILE%\.sleep-health-reader"
"C:\Program Files\Git\usr\bin\openssl.exe" genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -aes-256-cbc -out reader.p8
"C:\Program Files\Git\usr\bin\openssl.exe" pkey -in reader.p8 -pubout -out reader.pub
type reader.pub
```

## 3. Administrator changes requiring separate permission

Use the [commented role review](../snowflake/role_assignment_review.sql) for Option B. Both assignments have conditional approval for the existing user only. Neither window has started. Review actual objects and grant options against setup_dev.sql, including the replacement warehouse. The loader can delete project RAW and AUDIT records. The builder can create project tables and views. Check role hierarchies and PUBLIC before granting either role. Keep the reader unassigned.

Use one 30-minute window per writer, loader first. Require a fresh privilege review and separate OAuth verification authorization and readiness before each grant. Confirm the exact recipient and expires_on after each grant. A pre-existing permanent role grant can remain permanent even when a time interval is specified. Stop on any existing assignment and do not reset it. Expiry does not cancel a running job. See [Snowflake temporary grants](https://docs.snowflake.com/en/sql-reference/sql/grant-role). Leave user defaults unchanged. Avoid other sessions with secondary roles ALL during the window because they can pick up new grants.

Use separate stage commands only after explicit workload approval. The combined warehouse command requires both roles and a separate reader and is unsuitable for these nonoverlapping windows. Do not start a grant window just to run offline preflight. OAuth consent and live verification require separate permission.

## 4. Existing monitor and serverless cost hold

Check SHOW RESOURCE MONITORS with ACCOUNTADMIN and the resource_monitor column of SHOW WAREHOUSES. Verify the applicable credit price, trial balance and expiry, acceptable overspend risk and any existing account restrictions. A zero-cost requirement means no activation. The [resource monitor scope](https://docs.snowflake.com/en/user-guide/resource-monitors) does not cover all serverless or storage costs. The statement timeout is per statement and the idle timer does not limit continuous activity.

Owner verified SLEEP_DEV_RUN_RM exclusively on SLEEP_DEV_WH, quota 1, NEVER reset, zero usage at creation and SUSPEND_IMMEDIATE at 50%. Do not recreate or reattach it. The 0.5-credit trigger is not a hard cap. Check current usage before any activation.

The owner verified Query Acceleration is disabled. [Snowflake bills acceleration separately](https://docs.snowflake.com/en/user-guide/query-acceleration-service), outside warehouse resource monitors. Keep it disabled. Recheck before any later approved activation.

## 5. Private local checks

Open CMD at the repository root. Replace the first three values locally. Use the organization-account identifier and login names. Variables apply only to this terminal. The reader passphrase prompt is hidden.

```bat
set "SNOWFLAKE_ACCOUNT=YOUR_ORG-YOUR_ACCOUNT"
set "SNOWFLAKE_USER=YOUR_EXISTING_SNOWFLAKE_LOGIN"
set "SNOWFLAKE_READER_USER=YOUR_READER_LOGIN"
set "SNOWFLAKE_DATABASE=SLEEP_HEALTH_DEV"
set "SNOWFLAKE_WAREHOUSE=SLEEP_DEV_WH"
set "SNOWFLAKE_ROLE=SLEEP_BUILDER"
set "SNOWFLAKE_READER_KEY_PATH=%USERPROFILE%\.sleep-health-reader\reader.p8"
set "DBT_SEND_ANONYMOUS_USAGE_STATS=false"
set "SLEEP_APPROVED_DEV="
.venv-warehouse\Scripts\python.exe pipeline.py preflight
```

Preflight checks files and key decryption locally. It cannot establish that the public key is registered, SSO works or the monitor is active.

## 6. Stop for separate approvals

Record distinct decisions for identity/key setup, each role assignment, the monitor and attachment, paid exposure, a time-limited manual activation, raw load, dbt writes and reader reconciliation. Require explicit permission for a repeat. A monitor is not permission to spend. Keep auto-resume off and do not run the combined command if any step lacks approval. For partial approval use only the approved stage, respecting its full behavior (build includes debug, build and docs). Check suspension and usage after every attempt.

For Option B, skip the combined warehouse command. It requires loader, builder and reader access across one run. Use separate stages only after individual approvals. Verify expiry and close each session before switching roles. Reader reconciliation remains blocked. Clear SLEEP_APPROVED_DEV after each approved stage, confirm suspension and review monitor usage. Never activate the Adaptive backup.

### Existing user approval record
Keep existing personal, administrative and Patient Flow memberships and defaults intact. Compare the original eight user grants locally before and after each temporary window. Confirm the only addition is the approved writer with the correct expiry. Stop on drift. Close unrelated sessions using secondary roles ALL before the window. Do not change global defaults.
On each guarded connection session_guard.py checks direct SHOW GRANTS TO ROLE results and rejects any role membership outside the setup_dev.sql privilege list (19 loader or 16 builder grants). Builder may also own tables and views in STAGING, ANALYTICS and MARTS. Missing metadata blocks work. Independently review PUBLIC, future grants and the full project hierarchy as an authorized administrator before each window. Connection checks cannot guarantee privileges remain unchanged during a run.

### Python OAuth checkpoint (2026-12-30)
Offline rehearsal from the repository root:
```bat
.venv-warehouse\Scripts\python.exe verify_loader_oauth.py
```
The default path uses simulated metadata. PUBLIC remains effective with secondary roles NONE. Reported Learning warehouse OPERATE, notebook and pool usage, Learning schema creation and AI privileges remain outside the project allowlist. Do not change them or exercise them. The project monitor cannot bound these costs. Do not proceed to a workload based on this review.

Owner approved loader-only OAuth and metadata verification and acknowledged PUBLIC exposure. In the configured PowerShell session use SLEEP_LOADER, clear SLEEP_APPROVED_DEV and run:
```powershell
.\.venv-warehouse\Scripts\python.exe .\verify_loader_oauth.py --live
```
Enter the exact existing user object NAME without quotes and wait at VERIFY LOADER. Close unrelated sessions using secondary roles ALL. In Snowsight recheck inactive warehouses, original user grants and zero recipients for both writers. Stop on drift. Execute only section A of snowflake/role_assignment_review.sql (one grant, then SHOW checks). Verify sole intended recipient, unchanged previous privileges and expiry 30 minutes after creation. No retries or permanent fallback. Type VERIFY LOADER only after verification. Confirm intended account, Google identity and loader-only scope. Stop on any unexpected prompt or failure. No privilege escalation or warehouse activation. After session closure check both warehouse states. After expiry verify zero recipients and original user grants. No builder action.

### Incomplete loader attempt | offline investigation
Use existing Snowsight Monitoring > Query History around the original attempt. Include client-generated statements and distinguish this session from unrelated worksheet activity. Record only the ordinal, status and numeric error code if present. Do not export query text, error bodies, identifiers, URLs, browser history or credentials.
1. Disable secondary roles
2. Read primary, secondary, database, warehouse and prohibited role context
3. Inspect direct loader grants
4. Compare current identity
5. Inspect warehouse metadata

A failed statement narrows the server-side failure. The last successful statement can still have failed local validation. Missing history alone cannot establish login failure. No retry. The new verifier emits a fixed stage and optional numeric errno for handled failures. Share only that summary after any separately approved future attempt. Metadata visibility or unexpected formats must not be bypassed. No broader access is needed for offline tests.

### Correlating historical statements without a new login
A standalone SELECT CURRENT_SECONDARY_ROLES() is not emitted by the loader verifier. Inspect the full statement locally. In Monitoring > Query History narrow to the original attempt time with client-generated statements visible, no warehouse or status filter. Display Role, Session ID and start time. Look for IS_ROLE_IN_SESSION in the compound SELECT beginning SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES(), CURRENT_DATABASE(), CURRENT_WAREHOUSE(). Filter to that session locally and look immediately before it for USE SECONDARY ROLES NONE. Do not paste session IDs or query text. A complete absence of both statements is consistent with connection or cursor failure, but filters can hide evidence. A matching successful SELECT does not prove local validation passed. ALL fails the guard. Do not change defaults or retry.

### Targeted loader diagnostics | Historical, approval consumed

Owner verified the original loader grant expired (zero recipients). The original
approval is spent. Approvals A and B received for one new window only. Start only when
the operator is ready at the local verification prompt.

- A. One new 30-minute SLEEP_LOADER grant to the same existing user only.
  Recheck zero recipients for both writers, original privileges, reviewed PUBLIC
  baseline and warehouse safety first. Verify sole recipient and expiry after
  assignment. No extensions, permanent fallback or builder assignment.
- B. One invocation of the guarded loader-only Python OAuth diagnostic with
  browser consent if required. Report only stage and optional numeric errno.
  The connector may internally retry transport operations. Stop on unexpected
  prompts or scope, and do not rerun the command. No compute or workload.

Afterward confirm Standard SUSPENDED and Adaptive DISABLED, and after expiry
verify zero recipients and unchanged original user privileges.

1. Retain historical evidence only. Standalone secondary-role lookups do not match the verifier. Five grant inspections are unattributed. No USE or combined SELECT was found. Prioritize connection setup and first cursor creation. This is not a confirmed login failure.
2. Run verify_loader_oauth.py --live in the configured PowerShell terminal. Pause before typing VERIFY LOADER. After the prechecks above, execute only the loader grant in section A of snowflake/role_assignment_review.sql once. Verify sole recipient, original user grants and 30-minute expiry before continuing. Stop on any discrepancy. Confirm inactive warehouses, auto-resume off and workload flag unset. Keep the existing account and role configuration intact.
3. Continue the waiting verifier with VERIFY LOADER once. Do not enable debug logging or share manual callback URLs. Stop on unexpected browser prompts or scope. No dbt, application queries, data reads or writes. The session sets secondary roles NONE and checks context, direct grants, identity and warehouse metadata. It closes a returned connection on success or verification failure.
4. Record only the fixed stage and optional numeric errno. Connector 4.8.0 mapping uses only known source module and function names, never frame locals. oauth-configuration and oauth-listener cover local setup. oauth-authorization, oauth-browser-fallback and oauth-callback cover browser handoff. oauth-token-exchange and snowflake-session-login distinguish token processing from session login. oauth-connect is inconclusive. These are best-effort locations, not root causes. open-session-cursor precedes the first SQL. disable-secondary and session-query concern statement execution. secondary-metadata and secondary-roles concern local validation. session-close requires independent closure confirmation.
5. Stop after the result. Verify warehouse states and grant expiry separately through authorized metadata. Do not repeat, elevate, resume or extend. Never share raw errors, tokens, URLs, identity or session IDs.

### Callback failure 251016 | offline investigation only
The second loader attempt reported oauth-callback 251016 and Edge ERR_CONNECTION_REFUSED. No further live steps authorized. Do not reload an old redirect or share URLs, tokens or logs.

Installed snowflake-connector-python 4.8.0 source under .venv-warehouse/Lib/site-packages/snowflake/connector:
- errorcode.py:33 identifies ER_OAUTH_SERVER_TIMEOUT. auth/oauth_code.py:118-136 opens the listener before browser authorization and closes it on context exit. Lines 340-371 raise the error when receive_block returns no client socket, before token exchange.
- connection.py:266,445-446,1677 supplies external_browser_timeout=120 seconds and IPv4 loopback defaults. The server helper's own 30-second fallback applies only when passed None. login_timeout controls a separate login retry budget. No changes to login/network timeouts, TLS, firewall or connector version.
- auth/_http_server.py:69-155,176-257 binds a dynamic IPv4 loopback port, sets the matching redirect, polls up to 15 times and accepts one connection. No arrival, a receive timeout or an empty connection can yield no usable socket. A redirect arriving after closure can be refused. A short elapsed time would warrant investigating an early disconnect, but the historical cause is unknown.
- verify_loader_oauth.py sets a finite 300-second browser timeout only for the loader probe. It pins both URIs to http://127.0.0.1 without a fixed port. Local HTTP is confined to loopback. No changes to remote TLS, role isolation, PKCE, state, refresh or storage controls. Future errors include elapsed_total_s from immediately before verification, not browser-only latency. Never probe the active port manually because it may consume the first connection.
- Offline command: .venv-warehouse\Scripts\python.exe -m unittest -v check_oauth_callback test_sessions test_loader_oauth
  Uses synthetic local requests, real loopback sockets and simulated polling. No Edge or OAuth provider interaction. The 160-second case advances simulated poll intervals without waiting. If a future attempt is separately approved, use the same Windows host, prepare the browser first and record only elapsed times and sanitized stage/errno. Stop after the result.
