"""Session isolation tests, offline only."""

import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from session_guard import (
    ADMIN,
    BUILDER,
    LOADER,
    checked_connection,
    connection_stage,
    oauth_settings,
    writer_grants,
)


def mock_grants(cur, role):
    keys = ("privilege", "granted_on", "name", "grantee_name", "grant_option")
    cur.description = [(key,) for key in keys]
    cur.fetchall.return_value = [(*key, role, "false") for key in writer_grants(role)]


class SessionTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, SNOWFLAKE_USER="offline", SNOWFLAKE_ACCOUNT="offline")
        env.start()
        self.addCleanup(env.stop)

    def settings(self, role):
        return dict(
            oauth_settings(role),
            account="offline",
            database="SLEEP_HEALTH_DEV",
            warehouse="SLEEP_DEV_WH",
        )

    def row(self, role):
        return [
            role,
            json.dumps({"roles": "", "value": "NONE"}),
            "SLEEP_HEALTH_DEV",
            "SLEEP_DEV_WH",
            *([False] * (len(ADMIN) + 2)),
        ]

    def test_two_scopes(self):
        for role in (LOADER, BUILDER):
            factory = MagicMock()
            cur = factory.return_value.cursor.return_value.__enter__.return_value
            mock_grants(cur, role)
            cur.execute.return_value.fetchone.return_value = self.row(role)
            con = checked_connection(factory, role, **self.settings(role))
            self.assertIs(con, factory.return_value)
            self.assertEqual(factory.call_args.kwargs["oauth_scope"], "session:role:" + role)
            self.assertEqual(factory.call_args.kwargs["secondary_roles"], "NONE")
            self.assertEqual(cur.execute.call_args_list[0].args[0], "USE SECONDARY ROLES NONE")
            self.assertIn("IS_ROLE_IN_SESSION('ACCOUNTADMIN')", cur.execute.call_args_list[1].args[0])
            self.assertEqual(cur.execute.call_args.args[0], "SHOW GRANTS TO ROLE " + role)

    def test_privilege_drift(self):
        for role, count in ((LOADER, 19), (BUILDER, 16)):
            self.assertEqual(len(writer_grants(role)), count)
            for extra in (None, ("USAGE", "DATABASE", "OTHER", role, False),
                          ("USAGE", "ROLE", "UNRELATED_ROLE", role, False),
                          ("USAGE", "WAREHOUSE", "SLEEP_DEV_WH", "OTHER_ROLE", False),
                          ("USAGE", "WAREHOUSE", "SLEEP_DEV_WH", role, True)):
                factory = MagicMock()
                cur = factory.return_value.cursor.return_value.__enter__.return_value
                cur.execute.return_value.fetchone.return_value = self.row(role)
                mock_grants(cur, role)
                rows = cur.fetchall.return_value
                if extra is None:
                    rows.pop()
                else:
                    rows.append(extra)
                with self.assertRaises(RuntimeError):
                    checked_connection(factory, role, **self.settings(role))
                factory.return_value.close.assert_called_once()

    def test_rejected_before_login(self):
        for override in (
            {"role": "ACCOUNTADMIN"},
            {"warehouse": "SLEEP_DEV_WH_ADAPTIVE_BACKUP"},
            {"role": LOADER},
            {"token": "fixture"},
        ):
            factory = MagicMock()
            with self.assertRaises(ValueError):
                checked_connection(factory, BUILDER, **(self.settings(BUILDER) | override))
            factory.assert_not_called()

    def test_offline_connector_stage_mapping(self):
        def frame(filename, name, inner=None):
            code = SimpleNamespace(co_filename=filename, co_name=name)
            return SimpleNamespace(tb_frame=SimpleNamespace(f_code=code), tb_next=inner)

        for module, name, expected in [
            ("oauth_code", "_validate_oauth_code_uris", "oauth-configuration"),
            ("_http_server", "__enter__", "oauth-listener"),
            ("oauth_code", "_do_authorization_request", "oauth-authorization"),
            ("oauth_code", "_receive_authorization_callback", "oauth-callback"),
            ("oauth_code", "_ask_authorization_callback_from_user", "oauth-browser-fallback"),
            ("_oauth_base", "_post_token_request", "oauth-token-exchange"),
            ("_auth", "authenticate", "snowflake-session-login"),
            ("unknown", "authenticate", "oauth-connect"),
        ]:
            path = f"private/snowflake/connector/auth/{module}.py"
            for filename in (path, path.replace("/", "\\")):
                self.assertEqual(connection_stage(frame(filename, name)), expected)
        outer = "snowflake/connector/auth/oauth_code.py"
        self.assertEqual(connection_stage(frame(outer, "_do_authorization_request",
                                                frame(outer, "_receive_authorization_callback"))),
                         "oauth-callback")

    def test_loader_failure_boundaries(self):
        for stage, statements in [
            ("oauth-connect", 0), ("open-session-cursor", 0),
            ("disable-secondary", 1), ("session-query", 2), ("secondary-roles", 2),
        ]:
            with self.subTest(stage=stage):
                factory = MagicMock()
                con = factory.return_value
                cur = con.cursor.return_value.__enter__.return_value
                if stage == "secondary-roles":
                    row = self.row(LOADER)
                    row[1] = json.dumps({"roles": "ACCOUNTADMIN,ORGADMIN,OTHER_PROJECT", "value": "ALL"})
                    cur.execute.return_value.fetchone.return_value = row
                else:
                    target = {"oauth-connect": factory, "open-session-cursor": con.cursor,
                              "disable-secondary": cur.execute,
                              "session-query": cur.execute.return_value.fetchone}[stage]
                    target.side_effect = RuntimeError("private fixture")
                with self.assertRaisesRegex(RuntimeError, "^stage=" + stage + "$"):
                    checked_connection(factory, LOADER, **self.settings(LOADER))
                self.assertEqual(cur.execute.call_count, statements)
                if statements:
                    self.assertEqual(cur.execute.call_args_list[0].args[0], "USE SECONDARY ROLES NONE")
                if statements == 2:
                    sql = cur.execute.call_args.args[0]
                    self.assertTrue(sql.startswith("SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES(), "))
                    self.assertIn("IS_ROLE_IN_SESSION(", sql)
                self.assertEqual(con.close.call_count, int(stage != "oauth-connect"))

    def test_close_on_unverified_session(self):
        for index, value in [
            (0, "SYSADMIN"),
            (1, '{"roles":"ACCOUNTADMIN","value":"ALL"}'),
            (1, '{"roles":"","value":"ALL"}'),
            (1, None),
            (1, "{}"),
            (2, "OTHER_DEV"),
            (3, "OTHER_WH"),
            (4, None),
            *((i, True) for i in range(4, len(self.row(BUILDER)))),
        ]:
            with self.subTest(index=index, value=value):
                row = self.row(BUILDER)
                row[index] = value
                factory = MagicMock()
                cur = factory.return_value.cursor.return_value.__enter__.return_value
                cur.execute.return_value.fetchone.return_value = row
                with self.assertRaises(RuntimeError):
                    checked_connection(factory, BUILDER, **self.settings(BUILDER))
                factory.return_value.close.assert_called_once()
