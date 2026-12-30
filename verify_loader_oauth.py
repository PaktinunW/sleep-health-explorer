"""Local loader OAuth rehearsal. Live identity verification requires separate consent."""

import argparse
import getpass
import os
import time
from unittest.mock import MagicMock, patch

from session_guard import (
    CALLBACK_TIMEOUT_SECONDS,
    LOADER,
    LOOPBACK,
    VerificationFailure,
    checked_connection,
    diagnostic,
    oauth_settings,
    writer_grants,
)


def verify(factory, expected_user):
    if not expected_user.strip() or not all(
        os.environ.get(key, "").strip() for key in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER")
    ):
        raise ValueError("Missing local identity")
    con = checked_connection(
        factory,
        LOADER,
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        database="SLEEP_HEALTH_DEV",
        warehouse="SLEEP_DEV_WH",
        **oauth_settings(LOADER),
    )
    try:
        with diagnostic("warehouse-metadata"), con.cursor() as cur:
            with diagnostic("identity-query"):
                if cur.execute("SELECT CURRENT_USER()").fetchone()[0] != expected_user:
                    raise VerificationFailure("stage=identity-mismatch")
            cur.execute("SHOW WAREHOUSES LIKE 'SLEEP_DEV_WH'")
            columns = [col[0].lower() for col in cur.description]
            rows = [dict(zip(columns, row, strict=True)) for row in cur.fetchall()]
            (wh,) = [row for row in rows if row["name"] == "SLEEP_DEV_WH"]
            if wh["resource_monitor"] != "SLEEP_DEV_RUN_RM":
                raise VerificationFailure("stage=monitor-unverified")
            if (
                wh["state"] != "SUSPENDED"
                or str(wh["auto_resume"]).lower() != "false"
                or int(wh["running"])
                or int(wh["queued"])
            ):
                raise VerificationFailure("stage=warehouse-safety")
    finally:
        with diagnostic("session-close"):
            con.close()


def rehearse():
    from snowflake.connector.connection import DEFAULT_CONFIGURATION

    from test_sessions import SessionTests, mock_grants

    factory = MagicMock()
    cursors = [MagicMock() for _ in range(3)]
    factory.return_value.cursor.return_value.__enter__.side_effect = cursors
    cursors[0].execute.return_value.fetchone.return_value = SessionTests().row(LOADER)
    mock_grants(cursors[1], LOADER)
    cur = cursors[2]
    cur.execute.return_value.fetchone.return_value = ("offline",)
    cur.description = [
        (k,) for k in ("name", "state", "auto_resume", "resource_monitor", "running", "queued")
    ]
    cur.fetchall.return_value = [("SLEEP_DEV_WH", "SUSPENDED", False, "SLEEP_DEV_RUN_RM", 0, 0)]
    with patch.dict(os.environ, SNOWFLAKE_ACCOUNT="offline", SNOWFLAKE_USER="offline"):
        if (
            set(oauth_settings(LOADER)) - DEFAULT_CONFIGURATION.keys()
            or len(writer_grants(LOADER)) != 19
        ):
            raise ValueError("Connector or grants mismatch")
        verify(factory, "offline")
    settings = factory.call_args.kwargs
    if (
        settings["external_browser_timeout"] != CALLBACK_TIMEOUT_SECONDS
        or settings["oauth_socket_uri"] != LOOPBACK
        or settings["oauth_redirect_uri"] != LOOPBACK
        or settings["oauth_disable_pkce"]
        or settings["oauth_enable_refresh_tokens"]
        or settings["client_store_temporary_credential"]
        or settings["secondary_roles"] != "NONE"
        or settings["oauth_scope"] != "session:role:SLEEP_LOADER"
    ):
        raise ValueError("Unexpected callback or session settings")
    factory.return_value.close.assert_called_once()
    print("Offline loader rehearsal passed with simulated metadata. No login or Snowflake SQL.")


def check_local_settings():
    required = {
        "SNOWFLAKE_DATABASE": "SLEEP_HEALTH_DEV",
        "SNOWFLAKE_WAREHOUSE": "SLEEP_DEV_WH",
        "SNOWFLAKE_ROLE": LOADER,
    }
    if os.getenv("SLEEP_APPROVED_DEV") or any(os.getenv(k) != v for k, v in required.items()):
        raise SystemExit(
            "Stopped before login. Check loader settings and clear SLEEP_APPROVED_DEV."
        )
    for key in ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER"):
        value = os.getenv(key, "").strip()
        if not value or value.startswith("YOUR_") or value != os.getenv(key):
            raise SystemExit(f"Stopped before login. Check {key} locally.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    if not parser.parse_args().live:
        rehearse()
        return
    check_local_settings()
    import snowflake.connector

    expected = getpass.getpass("Exact Snowflake user object NAME (without SQL quotes): ")
    if not expected.strip():
        raise SystemExit("Missing user object name. No login attempted.")
    print(
        "Local settings present. No login yet. Verify the temporary loader grant and expiry in Snowsight."
    )
    if input("Only after checking the 30-minute grant, type VERIFY LOADER: ") != "VERIFY LOADER":
        raise SystemExit("Stopped before login.")
    started = time.monotonic()
    try:
        verify(snowflake.connector.connect, expected)
    except VerificationFailure as failure:
        elapsed = int(time.monotonic() - started)
        raise SystemExit(
            f"Loader verification incomplete. {failure} elapsed_total_s={elapsed} "
            f"browser_timeout_s={CALLBACK_TIMEOUT_SECONDS}. Stop without retrying."
        ) from None
    except Exception:
        raise SystemExit(
            "Loader verification incomplete. Stop and check the session and warehouse locally."
        ) from None
    print(
        "Loader identity, role checks, direct grants and warehouse suspension verified. Session closed."
    )


if __name__ == "__main__":
    main()
