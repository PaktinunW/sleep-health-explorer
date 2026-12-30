import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import acquire
import prepare
import warehouse
from quality import frozen, read_snapshot, validate
from sources import BOUNDARY, geometry


class Contracts(unittest.TestCase):
    def test_oauth_writer_settings(self):
        with patch.dict("os.environ", {"SNOWFLAKE_USER": "fixture"}, clear=True):
            auth = warehouse.loader_auth()
            self.assertEqual(auth["role"], "SLEEP_LOADER")
            self.assertEqual(auth["authenticator"], "OAUTH_AUTHORIZATION_CODE")
            self.assertFalse(auth["oauth_disable_pkce"])
            self.assertFalse(auth["oauth_enable_refresh_tokens"])
            self.assertFalse(auth["client_store_temporary_credential"])
            self.assertFalse({"password", "token", "private_key"} & auth.keys())
        profile = Path("dbt/profiles.yml").read_text()
        self.assertIn("authenticator: OAUTH_AUTHORIZATION_CODE", profile)
        self.assertEqual(profile, Path("dbt/profiles.example.yml").read_text())

    def test_private_prompt(self):
        with (
            patch("sys.stdin.isatty", return_value=True),
            patch("getpass.getpass", return_value=" fixture "),
        ):
            self.assertEqual(acquire.census_key(True), "fixture")
        with patch("sys.stdin.isatty", return_value=False), self.assertRaises(SystemExit):
            acquire.census_key(True)

    def test_local_preflight(self):
        import os

        with patch.dict(os.environ, clear=True), patch("warehouse.connect") as connect:
            with self.assertRaisesRegex(SystemExit, "SNOWFLAKE_ACCOUNT"):
                warehouse.preflight("warehouse")
            os.environ.update(
                SNOWFLAKE_ACCOUNT="fixture",
                SNOWFLAKE_DATABASE="SLEEP_HEALTH_DEV",
                SNOWFLAKE_WAREHOUSE="SLEEP_DEV_WH",
                SNOWFLAKE_USER="writer",
                SNOWFLAKE_ROLE="SLEEP_BUILDER",
            )
            warehouse.preflight("build")
            with self.assertRaisesRegex(SystemExit, "READER_USER"):
                warehouse.preflight("warehouse")
            os.environ["SNOWFLAKE_DATABASE"] = "PRODUCTION"
            with self.assertRaises(ValueError):
                warehouse.preflight("build")
            connect.assert_not_called()

    def test_retry(self):
        with (
            patch("acquire.time.sleep"),
            patch(
                "acquire.requests.get",
                side_effect=[
                    acquire.requests.Timeout(),
                    Mock(status_code=429),
                    Mock(status_code=200, content=b"ok"),
                ],
            ),
        ):
            self.assertEqual(acquire.fetch("test", "fixture"), b"ok")
        with patch("acquire.requests.get", return_value=Mock(status_code=403)) as call:
            with self.assertRaises(SystemExit):
                acquire.fetch("test", "fixture")
            call.assert_called_once()

    def test_values(self):
        self.assertIsNone(prepare.number("-666666666"))
        self.assertEqual(prepare.number("0"), 0)
        self.assertIsNone(prepare.percent([1], 0))
        with self.assertRaises(ValueError):
            prepare.percent([5, 6], 10)
        with self.assertRaises(ValueError):
            prepare.number("inf")
        rows = read_snapshot()
        with self.assertRaises(ValueError):
            validate([dict(rows[0], state="MA")], 1)
        frozen(rows, geometry())

    def test_batches(self):
        cur = Mock()
        cur.execute.return_value.fetchone.return_value = (1, 1)
        for _ in range(2):
            warehouse.batches(cur, "raw.cdc_places", [("01001", {})], "run", "hash")
        self.assertEqual(cur.executemany.call_count, 2)
        self.assertEqual(cur.executemany.call_args.args[1][0][1], "01001")
        cur.execute.return_value.fetchone.return_value = (2, 1)
        with self.assertRaises(ValueError):
            warehouse.batches(cur, "raw.cdc_places", [("01001", {})], "run", "hash")

    def test_refresh(self):
        # Synthetic service responses exercising publication and failure isolation.
        rows = read_snapshot()
        fields = ["NAME"] + [v + s for v in acquire.ACS_VARS for s in "EM"] + ["state", "county"]
        acs = [fields]
        for row in rows:
            values = [100, 50000 if row["median_income"] else None, 100, 10, 100, 5, 4, 3, 2]
            acs.append(
                [
                    row["county"],
                    *[item for v in values for item in (v, 1)],
                    row["geoid"][:2],
                    row["geoid"][2:],
                ]
            )

        def fetch(name, url, params=None):
            if name == "metadata":
                return b'{"name":"County Data, 2025 release"}'
            if name == "acs":
                return json.dumps(acs).encode()
            if name == "boundaries":
                return BOUNDARY.read_bytes()
            page = io.StringIO()
            writer = csv.writer(page)
            writer.writerow(
                "measureid datavaluetypeid year locationid locationname stateabbr data_value low_confidence_limit high_confidence_limit".split()
            )
            offset = params["$offset"]
            if offset == 3000:
                writer.writerow(["SLEEP", "AgeAdjPrv", 2022, "59", "", "US", 37, 30, 42])
            for r in rows[offset : offset + params["$limit"]]:
                writer.writerow(
                    [
                        "SLEEP",
                        "AgeAdjPrv",
                        2022,
                        r["geoid"],
                        r["county"],
                        r["state"],
                        r["short_sleep_pct"],
                        r["ci_low"],
                        r["ci_high"],
                    ]
                )
            return page.getvalue().encode()

        with (
            tempfile.TemporaryDirectory() as d,
            patch.dict("os.environ", CENSUS_API_KEY="fixture-secret"),
            patch("acquire.fetch", fetch),
            patch("acquire.RAW", Path(d)),
            patch("prepare.RAW", Path(d)),
            patch("prepare.OUT", Path(d) / "legacy.csv"),
        ):
            (Path(d) / BOUNDARY.name).write_bytes(BOUNDARY.read_bytes())
            acquire.main()
            first = prepare.current()
            output = first.with_suffix(".csv")
            contents = output.read_bytes()
            acquire.main()
            self.assertEqual(first, prepare.current())
            self.assertNotIn("fixture-secret", first.read_text())
            self.assertEqual(len((Path(d) / "manifest.jsonl").read_text().splitlines()), 3)
            acs[1][7] = 150
            with self.assertRaises(ValueError):
                acquire.main()
            self.assertEqual(first, prepare.current())
            self.assertEqual(contents, output.read_bytes())

    def test_budget(self):
        from decimal import Decimal

        from planning import scenario

        self.assertEqual(scenario(50000, 5000, 150), (10, 1500, 50000, 0))
        self.assertEqual(scenario(0, 1, 0), (0, 0, 0, 0))
        self.assertEqual(scenario(0.31, 0.10, 2), (3, 6, Decimal(".30"), Decimal(".01")))
        for values in [
            (0, 0, 0),
            (-1, 5, 1),
            (1, None, 5),
            (2, 1, -1),
            (0.001, 1, 1),
            (1, 1, "NaN"),
        ]:
            with self.assertRaises(ValueError):
                scenario(*values)

    def test_controls(self):
        import app

        self.assertEqual(app.server.test_client().get("/health").status_code, 200)
        for index in range(5):
            self.assertEqual(app.navigate(str(index)).count(False), 1)
        tx, _, _ = app.update("TX", "median_income")
        self.assertEqual(list(tx.data[1].locations), ["48301"])
        self.assertEqual((tx.data[0].zmin, tx.data[0].zmax), (25, 50))
        narrowed = app.review(None, 40, 25)
        self.assertTrue(narrowed)
        self.assertLess(len(narrowed), len(app.review(None, 40)))
        self.assertTrue(all(float(r["poverty_pct"]) >= 25 for r in narrowed))
        self.assertIn("2,345", app.calculate(12345, 5000, 150))
        self.assertIn("positive", app.calculate(1, 0, 1))
        self.assertEqual(len(app.report["predictions"]), 3143)
        self.assertEqual(len({r["geoid"] for r in app.report["predictions"]}), 3143)

    def test_loader_replay_duckdb(self):
        import duckdb

        # Translate connector bind markers only. No Snowflake integration implied.
        with duckdb.connect() as db:

            class Cursor:
                def execute(self, sql, params):
                    return db.execute(sql.replace("%s", "?"), params)

                def executemany(self, sql, params):
                    return db.executemany(sql.replace("%s", "?"), params)

            db.execute("create schema raw")
            db.execute(
                "create table raw.cdc_places(run_id varchar, geoid varchar, payload varchar, source_hash varchar)"
            )
            for run in ("other", "repeat", "repeat"):
                warehouse.batches(Cursor(), "raw.cdc_places", [("01001", {})], run, "fixture")
            self.assertEqual(
                db.execute("select count(*),min(geoid) from raw.cdc_places").fetchone(),
                (2, "01001"),
            )

    def test_no_fallback(self):
        import repository

        with (
            patch.dict("os.environ", SLEEP_SOURCE="snowflake"),
            patch("warehouse.mart", side_effect=ValueError),
        ):
            with self.assertRaises(ValueError):
                repository.load.__wrapped__()
            self.assertIsNone(repository.report())

    def test_reconcile(self):
        rows = read_snapshot()
        for row in rows:
            row["run_id"] = "fixture"
        with patch("warehouse.mart", return_value=rows), patch("warehouse.atomic") as write:
            with self.assertRaisesRegex(ValueError, "raw run"):
                warehouse.reconcile("different")
            write.assert_not_called()
            warehouse.reconcile()
            write.assert_called_once()
            rows[0]["poverty_pct"] = "11.46"
            with self.assertRaisesRegex(ValueError, "drift"):
                warehouse.reconcile()
            write.assert_called_once()
