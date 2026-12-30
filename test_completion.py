"""Local transaction, shutdown and replay tests. DuckDB is not Snowflake."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import duckdb

import run_dev
import warehouse
from session_guard import VerificationFailure


class Cursor:
    def __init__(self, db):
        self.db = db
        self.corrupt = False

    def execute(self, sql, params=()):
        if self.corrupt and sql.startswith("select geoid,payload"):
            sql = sql.replace("geoid,payload", "geoid,'{}'")
        return self.db.execute(sql.replace("%s", "?"), params)

    def executemany(self, sql, rows):
        return self.db.executemany(sql.replace("%s", "?"), rows)


def schema(db):
    for name in ("raw", "audit"):
        db.execute("create schema " + name)
    for name in ("cdc_places", "census_acs"):
        db.execute(
            f"create table raw.{name}(run_id varchar, geoid varchar, payload varchar, source_hash varchar)"
        )
    db.execute("create table raw.boundaries(run_id varchar, vintage integer, source_hash varchar)")
    db.execute(
        "create table audit.pipeline_runs(run_id varchar, loaded_at timestamp, manifest varchar)"
    )
    db.execute(
        "create table audit.data_quality_results(run_id varchar, checked_at timestamp, result varchar)"
    )


class DevTests(unittest.TestCase):
    def test_two_pass_rollback(self):
        with duckdb.connect() as db:
            schema(db)
            cur = Cursor(db)
            args = (
                db,
                cur,
                "fixture",
                [{"sha256": key} for key in "abc"],
                [("01001", {"source": "one"})],
                [("01001", {"source": "two"})],
            )
            first = warehouse.load_partition(*args)
            self.assertEqual(first, warehouse.load_partition(*args))
            cur.corrupt = True
            with self.assertRaisesRegex(ValueError, "payload"):
                warehouse.load_partition(*args)
            self.assertEqual(
                db.execute("select count(*) from audit.pipeline_runs").fetchone(), (1,)
            )
            self.assertEqual(db.execute("select count(*) from raw.census_acs").fetchone(), (1,))
            with self.assertRaises(TimeoutError):
                warehouse.load_partition(*args, deadline=0)

    @patch("builtins.print")
    @patch("builtins.input", return_value="START")
    def test_suspension_after_success_or_failure(self, _input, _print):
        for error in (None, ValueError("failure"), KeyboardInterrupt()):
            action = MagicMock(side_effect=error)
            with patch.object(run_dev, "safety") as verify:
                if error:
                    with self.assertRaises(type(error)):
                        run_dev.approved_window(None, action)
                else:
                    run_dev.approved_window(None, action)
                self.assertEqual(
                    [c.args[1] for c in verify.call_args_list],
                    ["SUSPENDED", "STARTED", "SUSPENDED"],
                )

    def test_warehouse_drift(self):
        con = MagicMock()
        cur = con.cursor.return_value.__enter__.return_value
        row = dict(
            name="SLEEP_DEV_WH",
            state="SUSPENDED",
            type="STANDARD",
            generation=2,
            max_cluster_count=1,
            size="X-Small",
            auto_resume=False,
            auto_suspend=60,
            enable_query_acceleration=False,
            resource_monitor="SLEEP_DEV_RUN_RM",
            running=0,
            queued=0,
        )
        cur.description = [(k,) for k in row]
        cur.fetchall.return_value = [list(row.values())]
        run_dev.safety(con, "SUSPENDED")
        for key, value in [
            ("state", "STARTED"),
            ("type", "ADAPTIVE"),
            ("generation", "1"),
            ("generation", None),
            ("max_cluster_count", 2),
            ("auto_resume", True),
            ("enable_query_acceleration", True),
            ("resource_monitor", None),
        ]:
            cur.fetchall.return_value = [list((row | {key: value}).values())]
            with self.assertRaises(VerificationFailure):
                run_dev.safety(con, "SUSPENDED")

    def test_trial_budget(self):
        self.assertEqual(run_dev.HOURLY_CREDITS, 1.35)
        self.assertLessEqual(2 * run_dev.WINDOW * run_dev.HOURLY_CREDITS / 3600, 0.167)
        self.assertGreaterEqual(run_dev.SHUTDOWN_RESERVE, 60)

    def test_no_authorization(self):
        with patch.dict("os.environ", {}, clear=True):
            for stage in ("load", "build"):
                with self.assertRaises(SystemExit):
                    run_dev.run(stage)

    def test_dbt_results(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            models = [
                dict(unique_id="model.insomnia." + m.split(".")[1], status="success")
                for m in run_dev.MODELS
            ]
            test = dict(unique_id="test.insomnia.fixture", status="pass")
            (path / "manifest.json").write_text(json.dumps({"nodes": {test["unique_id"]: {}}}))
            for rows in (models + [test], models, models + [test | {"status": "fail"}]):
                (path / "run_results.json").write_text(json.dumps(dict(results=rows)))
                if rows == models + [test]:
                    self.assertEqual(len(run_dev.results(path)), len(rows))
                else:
                    with self.assertRaises(VerificationFailure):
                        run_dev.results(path)

    def test_missing_suspension_blocks_success(self):
        with (
            patch.object(
                run_dev,
                "safety",
                side_effect=[None, None] + [VerificationFailure("stage=warehouse-safety")] * 21,
            ),
            patch("builtins.input", return_value="START"),
            patch("time.sleep"),
            patch("builtins.print"),
        ):
            with self.assertRaisesRegex(VerificationFailure, "suspension-unconfirmed"):
                run_dev.approved_window(None, MagicMock())

    def test_connected_sequence_simulation(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            models = {"model.insomnia." + m.split(".")[1]: {} for m in run_dev.MODELS}
            refs = models | {"test.insomnia.fixture": {}}
            commands = []

            def simulate(command, deadline, path):
                commands.append(command)
                path.mkdir(exist_ok=True)
                (path / "manifest.json").write_text(json.dumps({"nodes": refs}))
                if command == ["docs", "generate"]:
                    (path / "catalog.json").write_text(json.dumps({"nodes": models}))
                if command == ["build"]:
                    rows = [
                        dict(unique_id=k, status="success" if k in models else "pass") for k in refs
                    ]
                    (path / "run_results.json").write_text(json.dumps(dict(results=rows)))

            con = MagicMock()
            cur = con.cursor.return_value.__enter__.return_value
            cur.execute.return_value.fetchone.return_value = (1,)
            (folder / "mart.csv").write_bytes(b"fixture only")
            with (
                patch.object(run_dev, "OUT", folder),
                patch.object(run_dev, "dbt_call", simulate),
                patch.object(warehouse, "reconcile") as compare,
            ):
                output = run_dev.build(
                    con,
                    {"run": "fixture", "hashes": ["a", "b"]},
                    run_dev.time.monotonic() + 60,
                    folder,
                )
                self.assertEqual(output[0], output[1])
                self.assertEqual(compare.call_count, 2)
                self.assertEqual(commands, [["debug"], ["build"], ["build"], ["docs", "generate"]])
