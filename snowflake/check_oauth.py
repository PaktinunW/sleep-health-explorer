"""Offline compatibility probe. Run with the warehouse venv from the project root."""

from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import yaml
from dbt.adapters.snowflake.connections import SnowflakeCredentials
from snowflake.connector.connection import DEFAULT_CONFIGURATION, OAUTH_AUTHORIZATION_CODE

with patch("snowflake.connector.connect", side_effect=AssertionError("network forbidden")):
    opts = yaml.safe_load(Path("snowflake/oauth.profiles.example.yml").read_text())["insomnia"][
        "outputs"
    ]["dev_oauth"]
    opts.update(account="offline", user="offline")
    del opts["type"], opts["threads"]
    auth = SnowflakeCredentials(**opts).auth_args()
    assert auth["authenticator"] == OAUTH_AUTHORIZATION_CODE
    assert not any(auth.get(k) for k in ("password", "token", "oauth_client_secret", "private_key"))
    assert DEFAULT_CONFIGURATION["oauth_disable_pkce"][0] is False
    assert DEFAULT_CONFIGURATION["oauth_enable_refresh_tokens"][0] is False
    assert not any(
        line.strip() and not line.startswith("--")
        for line in Path("snowflake/budget_review.sql").read_text().splitlines()
    )
    print(
        version("dbt-snowflake"),
        version("snowflake-connector-python"),
        auth["authenticator"],
        "PKCE on, refresh off, budget inert",
    )
