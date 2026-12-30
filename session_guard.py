"""OAuth writer isolation shared by the Python loader and the dbt subprocess."""

import json
import os
from contextlib import contextmanager

LOADER = "SLEEP_LOADER"
BUILDER = "SLEEP_BUILDER"
AUTH = "OAUTH_AUTHORIZATION_CODE"
CALLBACK_TIMEOUT_SECONDS = 300
LOOPBACK = "http://127.0.0.1"
ADMIN = ("ACCOUNTADMIN", "SECURITYADMIN", "USERADMIN", "SYSADMIN", "ORGADMIN", "GLOBALORGADMIN")


class VerificationFailure(RuntimeError):
    """Only fixed stage labels and numeric connector error codes reach the CLI."""


def connection_stage(trace):
    """Best effort for connector 4.8.0. Never format tracebacks or read frame locals."""
    stages = {
        ("auth/_http_server.py", "__init__"): "oauth-listener",
        ("auth/_http_server.py", "__enter__"): "oauth-listener",
        ("auth/oauth_code.py", "_validate_client_credentials_with_defaults"): "oauth-configuration",
        ("auth/oauth_code.py", "_validate_oauth_code_uris"): "oauth-configuration",
        ("auth/oauth_code.py", "_do_authorization_request"): "oauth-authorization",
        ("auth/oauth_code.py", "_receive_authorization_callback"): "oauth-callback",
        ("auth/oauth_code.py", "_ask_authorization_callback_from_user"): "oauth-browser-fallback",
        ("auth/oauth_code.py", "_do_token_request"): "oauth-token-exchange",
        ("auth/_oauth_base.py", "_get_request_token_response"): "oauth-token-exchange",
        ("auth/_oauth_base.py", "_post_token_request"): "oauth-token-exchange",
        ("auth/_auth.py", "authenticate"): "snowflake-session-login",
    }
    stage = "oauth-connect"
    while trace is not None:
        code = trace.tb_frame.f_code
        path = code.co_filename.replace("\\", "/")
        _, found, relative = path.rpartition("snowflake/connector/")
        if found:
            stage = stages.get((relative, code.co_name), stage)
        trace = trace.tb_next
    return stage


@contextmanager
def diagnostic(stage):
    try:
        yield
    except VerificationFailure:
        raise
    except Exception as exc:
        if stage == "oauth-connect":
            stage = connection_stage(exc.__traceback__)
        code = getattr(exc, "errno", None)
        suffix = f" errno={code}" if type(code) is int and 0 <= code <= 999999 else ""
        raise VerificationFailure(f"stage={stage}{suffix}") from None


def oauth_settings(role):
    if role not in (LOADER, BUILDER):
        raise ValueError("Unexpected project role")
    return {
        "user": os.environ["SNOWFLAKE_USER"],
        "role": role,
        "authenticator": AUTH,
        "oauth_scope": f"session:role:{role}",
        "external_browser_timeout": CALLBACK_TIMEOUT_SECONDS,
        "oauth_socket_uri": LOOPBACK,
        "oauth_redirect_uri": LOOPBACK,
        "secondary_roles": "NONE",
        "oauth_disable_pkce": False,
        "oauth_enable_refresh_tokens": False,
        "client_store_temporary_credential": False,
    }


def writer_grants(role):
    """Direct privileges from snowflake/setup_dev.sql."""
    grants = {("USAGE", "WAREHOUSE", "SLEEP_DEV_WH"), ("USAGE", "DATABASE", "SLEEP_HEALTH_DEV")}
    for schema in ("RAW", "AUDIT"):
        grants.add(("USAGE", "SCHEMA", "SLEEP_HEALTH_DEV." + schema))
    tables = ["RAW.CDC_PLACES", "RAW.CENSUS_ACS", "AUDIT.PIPELINE_RUNS"]
    if role == LOADER:
        tables.extend(["RAW.BOUNDARIES", "AUDIT.DATA_QUALITY_RESULTS"])
    elif role == BUILDER:
        for schema in ("STAGING", "ANALYTICS", "MARTS"):
            for privilege in ("USAGE", "CREATE TABLE", "CREATE VIEW"):
                grants.add((privilege, "SCHEMA", "SLEEP_HEALTH_DEV." + schema))
    else:
        raise ValueError("Unexpected writer")
    for table in tables:
        for privilege in ("SELECT", "INSERT", "DELETE") if role == LOADER else ("SELECT",):
            grants.add((privilege, "TABLE", "SLEEP_HEALTH_DEV." + table))
    return grants


def verify_writer_grants(cur, role):
    missing = writer_grants(role)
    # Reject every direct role membership. Expanded results also contain PUBLIC,
    # which the administrator reviews separately before each temporary grant.
    cur.execute(f"SHOW GRANTS TO ROLE {role}")
    columns = [column[0].lower() for column in cur.description]
    for row in cur.fetchall():
        grant = dict(zip(columns, row, strict=True))
        if grant["grantee_name"] != role or str(grant["grant_option"]).lower() != "false":
            raise ValueError("Inherited or delegable privilege")
        key = grant["privilege"], grant["granted_on"], grant["name"]
        if key in missing:
            missing.remove(key)
        elif not (
            role == BUILDER
            and key[0] == "OWNERSHIP"
            and key[1] in ("TABLE", "VIEW")
            and key[2].startswith(
                (
                    "SLEEP_HEALTH_DEV.STAGING.",
                    "SLEEP_HEALTH_DEV.ANALYTICS.",
                    "SLEEP_HEALTH_DEV.MARTS.",
                )
            )
        ):
            raise ValueError("Unexpected writer privilege")
    if missing:
        raise ValueError("Incomplete writer privileges")


def checked_connection(factory, expected, **settings):
    """Reject configuration drift before OAuth and session drift before workload SQL."""
    required = oauth_settings(expected)
    required.update(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        database="SLEEP_HEALTH_DEV",
        warehouse="SLEEP_DEV_WH",
    )
    if any(
        settings.get(k) != required[k]
        for k in ("account", "user", "role", "authenticator", "database", "warehouse")
    ) or any(
        settings.get(k)
        for k in (
            "password",
            "token",
            "private_key",
            "private_key_file",
            "oauth_client_secret",
            "oauth_client_id",
            "connection_name",
        )
    ):
        raise ValueError("Unexpected Snowflake writer configuration")
    settings.update(required)
    with diagnostic("oauth-connect"):
        con = factory(**settings)
    try:
        # Fixed role names only. IS_ROLE_IN_SESSION also checks inherited roles.
        denied = (*ADMIN, BUILDER if expected == LOADER else LOADER, "SLEEP_READER")
        checks = ", ".join(f"IS_ROLE_IN_SESSION('{role}')" for role in denied)
        with diagnostic("open-session-cursor"), con.cursor() as cur:
            with diagnostic("disable-secondary"):
                cur.execute("USE SECONDARY ROLES NONE")
            with diagnostic("session-query"):
                row = cur.execute(
                    "SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES(), CURRENT_DATABASE(), "
                    "CURRENT_WAREHOUSE(), " + checks
                ).fetchone()
                role, secondary, database, warehouse, *flags = row
        if role != expected:
            raise VerificationFailure("stage=primary-role")
        if database != required["database"] or warehouse != required["warehouse"]:
            raise VerificationFailure("stage=database-warehouse-context")
        with diagnostic("secondary-metadata"):
            active = json.loads(secondary)
            if active["roles"] not in ("", []) or active["value"] not in ("NONE", "", []):
                raise VerificationFailure("stage=secondary-roles")
        if len(flags) != len(denied) or any(flag is not False for flag in flags):
            raise VerificationFailure("stage=prohibited-role-check")
        with diagnostic("direct-grants"), con.cursor() as cur:
            verify_writer_grants(cur, expected)
    except Exception:
        with diagnostic("session-close"):
            con.close()
        raise
    return con
