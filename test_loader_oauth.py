"""Offline checks of the metadata-only loader verifier."""
import os
import unittest
from unittest.mock import MagicMock, patch

import test_sessions
import verify_loader_oauth as probe


class ProbeTests(unittest.TestCase):
    @patch.dict(os.environ, SNOWFLAKE_ACCOUNT="offline", SNOWFLAKE_USER="offline",
                SNOWFLAKE_ROLE="SLEEP_LOADER", SNOWFLAKE_DATABASE="SLEEP_HEALTH_DEV",
                SNOWFLAKE_WAREHOUSE="SLEEP_DEV_WH", SLEEP_APPROVED_DEV="")
    def test_before_grant(self):
        probe.check_local_settings()
        for key, value in (("SNOWFLAKE_ACCOUNT", ""), ("SNOWFLAKE_USER", "YOUR_LOGIN"),
                           ("SNOWFLAKE_ROLE", "SLEEP_BUILDER"), ("SLEEP_APPROVED_DEV", "yes")):
            with patch.dict(os.environ, {key: value}), self.assertRaises(SystemExit):
                probe.check_local_settings()
        package = MagicMock()
        with (patch("sys.argv", ["probe", "--live"]), patch("getpass.getpass", return_value="offline"),
              patch("builtins.input", return_value=""),
              patch.dict("sys.modules", {"snowflake": package, "snowflake.connector": package.connector})):
            with self.assertRaises(SystemExit):
                probe.main()
            package.connector.connect.assert_not_called()

    @patch.dict(os.environ, SNOWFLAKE_ACCOUNT="offline", SNOWFLAKE_USER="offline")
    def test_reject_and_close(self):
        for identity, state, resume in (("wrong", "SUSPENDED", False),
                                        ("offline", "STARTED", False),
                                        ("offline", "SUSPENDED", True)):
            with self.subTest(identity=identity, state=state, resume=resume):
                con = MagicMock()
                cur = con.cursor.return_value.__enter__.return_value
                cur.execute.return_value.fetchone.return_value = (identity,)
                keys = ("name", "state", "auto_resume", "resource_monitor", "running", "queued")
                cur.description = [(key,) for key in keys]
                cur.fetchall.return_value = [("SLEEP_DEV_WH", state, resume, "SLEEP_DEV_RUN_RM", 0, 0)]
                with patch.object(probe, "checked_connection", return_value=con):
                    stage = "identity-mismatch" if identity == "wrong" else "warehouse-safety"
                    with self.assertRaisesRegex(probe.VerificationFailure, "stage=" + stage):
                        probe.verify(MagicMock(), "offline")
                con.close.assert_called_once()

    @patch.dict(os.environ, SNOWFLAKE_ACCOUNT="offline", SNOWFLAKE_USER="offline")
    def test_redacted_failures(self):
        for stage in ("oauth-connect", "disable-secondary", "session-query", "secondary-metadata",
                      "direct-grants", "identity-query", "warehouse-metadata", "monitor-unverified",
                      "session-close"):
            with self.subTest(stage=stage):
                factory = MagicMock()
                con = factory.return_value
                first, grants, last = MagicMock(), MagicMock(), MagicMock()
                con.cursor.return_value.__enter__.side_effect = [first, grants, last]
                row = test_sessions.SessionTests().row(probe.LOADER)
                first.execute.return_value.fetchone.return_value = row
                test_sessions.mock_grants(grants, probe.LOADER)
                last.execute.return_value.fetchone.return_value = ("offline",)
                last.description = [("name",), ("resource_monitor",)]
                last.fetchall.return_value = [("SLEEP_DEV_WH", None)]
                error = RuntimeError("private-user https://example.invalid/?code=secret")
                error.errno = 390001
                if stage == "secondary-metadata":
                    row[1] = "private-user"
                elif stage != "monitor-unverified":
                    target = {
                        "oauth-connect": factory, "disable-secondary": first.execute,
                        "session-query": first.execute.return_value.fetchone,
                        "direct-grants": grants.execute, "identity-query": last.execute,
                        "warehouse-metadata": last.fetchall, "session-close": con.close,
                    }[stage]
                    target.side_effect = error
                with self.assertRaises(probe.VerificationFailure) as result:
                    probe.verify(factory, "offline")
                suffix = "" if stage in ("secondary-metadata", "monitor-unverified") else " errno=390001"
                self.assertEqual(str(result.exception), "stage=" + stage + suffix)
                self.assertEqual(con.close.call_count, int(stage != "oauth-connect"))
