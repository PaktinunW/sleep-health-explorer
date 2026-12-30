"""Process-local dbt entry point. The pinned adapter opens a connection per worker."""

import os
import sys
from importlib.metadata import version

from session_guard import BUILDER, VerificationFailure, checked_connection


def main(args):
    offline = args == ["parse"]
    if not offline and (
        args not in (["debug"], ["build"], ["docs", "generate"])
        or os.getenv("SLEEP_APPROVED_DEV") != "yes"
    ):
        raise SystemExit("Only offline parse is available without development approval.")
    if version("dbt-snowflake") != "1.12.6" or version("snowflake-connector-python") != "4.8.0":
        raise SystemExit("Review the dbt connection guard before changing adapter versions.")

    os.environ["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"
    if offline:
        os.environ.update(SNOWFLAKE_ACCOUNT="offline", SNOWFLAKE_USER="offline")
    else:
        from warehouse import preflight

        preflight("build")
    os.environ["SLEEP_DBT_SESSION_USER"] = os.environ["SNOWFLAKE_USER"]

    import snowflake.connector
    from dbt.cli.main import dbtRunner

    def refuse_login(*args, **kwargs):
        raise RuntimeError("Offline parse must not open any Snowflake session")

    # dbt-snowflake 1.12.6 calls this factory on every open, including retries.
    # Keep the override inside this dedicated subprocess, never the Dash process.
    original = snowflake.connector.connect
    failed = False

    def guarded_open(**settings):
        nonlocal failed
        if failed:
            raise RuntimeError("Previous connection attempt failed")
        try:
            return checked_connection(original, BUILDER, **settings)
        except VerificationFailure as exc:
            failed = True
            print("GUARD", exc, file=sys.stderr, flush=True)
            raise

    snowflake.connector.connect = refuse_login if offline else guarded_open
    try:
        options = ["--project-dir", "dbt", "--profiles-dir", "dbt", "--no-partial-parse"]
        if offline:
            options.extend(["--target-path", "target/guarded-offline"])
        result = dbtRunner().invoke(args + options)
        if not result.success:
            raise SystemExit("dbt command failed")
    finally:
        snowflake.connector.connect = original


if __name__ == "__main__":
    main(sys.argv[1:])
