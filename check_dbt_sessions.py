"""Exercise dbt-snowflake's real connection factory with strictly local mock sessions."""

import os
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from dbt.adapters.snowflake.connections import SnowflakeConnectionManager, SnowflakeCredentials

import dbt_session
from session_guard import AUTH, BUILDER
from test_sessions import SessionTests, mock_grants


def simulate_build(args):
    creds = SnowflakeCredentials(
        account="offline",
        user="offline",
        database="SLEEP_HEALTH_DEV",
        schema="ANALYTICS",
        warehouse="SLEEP_DEV_WH",
        role=BUILDER,
        authenticator=AUTH,
    )
    for _ in range(2):
        con = SimpleNamespace(state="init", credentials=creds)
        SnowflakeConnectionManager.open(con)
    return SimpleNamespace(success=True)


def main():
    factory = MagicMock()
    cursor = factory.return_value.cursor.return_value.__enter__.return_value
    mock_grants(cursor, BUILDER)
    cursor.execute.return_value.fetchone.return_value = SessionTests().row(BUILDER)
    with (
        patch.dict(
            os.environ,
            dict(
                SNOWFLAKE_ACCOUNT="offline",
                SNOWFLAKE_USER="offline",
                SNOWFLAKE_DATABASE="SLEEP_HEALTH_DEV",
                SNOWFLAKE_WAREHOUSE="SLEEP_DEV_WH",
                SNOWFLAKE_ROLE=BUILDER,
                SLEEP_APPROVED_DEV="yes",
            ),
            clear=True,
        ),
        patch("snowflake.connector.connect", factory),
        patch("dbt.cli.main.dbtRunner.invoke", side_effect=simulate_build),
        patch("socket.socket.connect", side_effect=AssertionError("No network")),
    ):
        dbt_session.main(["build"])
        assert factory.call_count == 2
        assert all(
            c.kwargs["secondary_roles"] == "NONE"
            and c.kwargs["oauth_scope"] == "session:role:SLEEP_BUILDER"
            for c in factory.call_args_list
        )
        assert cursor.execute.call_count == 6
        print("Both mock dbt opens used scoped OAuth, secondary roles NONE and session checks")


if __name__ == "__main__":
    main()
