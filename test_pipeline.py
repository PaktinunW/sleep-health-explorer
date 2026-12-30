import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import duckdb
from jinja2 import Template

import acquire
import analysis
import app
import prepare
from quality import CSV, read_snapshot, validate


class PipelineTests(unittest.TestCase):
    def test_contract(self):
        rows = read_snapshot()
        for change in (
            dict(geoid=rows[1]["geoid"]),
            dict(ci_low="90"),
            dict(poverty_pct="nan"),
            dict(ci_high=""),
            dict(sleep_year="2021"),
            dict(median_income=""),
            dict(bachelors_plus_pct=""),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate([dict(rows[0], **change), rows[1]], expected=2)

    def test_dashboard(self):
        self.assertEqual(app.server.test_client().get("/").status_code, 200)
        for metric in app.METRICS:
            county_map, scatter, table = app.update("MA", metric)
            self.assertEqual(len(county_map.data[0].locations), 14)
            self.assertEqual(len(scatter.data[0].x), 14)
            self.assertEqual(len(table.children), 15)
        self.assertIn("3,143 of 3,144", app.describe(None))
        exported = csv.DictReader(io.StringIO(app.export(1, None)["content"]))
        self.assertEqual(list(exported), app.rows)

    def test_model(self):
        result = analysis.evaluate(app.rows)
        self.assertEqual((result["n"], result["groups"]), (3143, 51))
        self.assertLess(result["mae"], result["baseline"])
        self.assertIn("National benchmark", analysis.summary())
        report = json.loads(analysis.REPORT.read_text())
        for metric in ("mae", "baseline"):
            self.assertAlmostEqual(result[metric], report[metric], places=8)
        with patch.object(analysis, "fingerprint", return_value="changed"):
            self.assertIn("unavailable", analysis.summary())

    def test_ingestion(self):
        places = io.StringIO()
        writer = csv.writer(places)
        writer.writerow(
            [
                "datavaluetypeid",
                "locationid",
                "locationname",
                "stateabbr",
                "year",
                "data_value",
                "low_confidence_limit",
                "high_confidence_limit",
            ]
        )
        acs = [["state", "county", *[v + "E" for v in acquire.ACS_VARS], "B19013_001M"]]
        for r in app.rows:
            writer.writerow(["AgeAdjPrv", r["geoid"], r["county"], r["state"], "2022", 37, 30, 42])
            acs.append([r["geoid"][:2], r["geoid"][2:], 500, 50000, 100, 13, 100, 12, 5, 2, 1, 800])
        with tempfile.TemporaryDirectory() as folder:
            raw = Path(folder)
            output = raw / "out.csv"
            with (
                patch.object(acquire, "RAW", raw),
                patch.object(prepare, "RAW", raw),
                patch.object(prepare, "OUT", output),
            ):
                acquire.save("places_us_sleep", ".csv", places.getvalue().encode(), "fixture")
                for _ in range(2):
                    acquire.save("acs2022_us", ".json", json.dumps(acs).encode(), "fixture")
                self.assertEqual(len((raw / "manifest.jsonl").read_text().splitlines()), 2)
                prepare.main()
                with output.open(encoding="utf-8-sig") as source:
                    result = list(csv.DictReader(source))
                self.assertEqual(len(result), 3144)
                self.assertEqual(result[0]["poverty_pct"], "13.0")
                self.assertEqual(result[0]["bachelors_plus_pct"], "20.0")
                prepare.latest("acs2022_us").write_text("corrupt fixture")
                with self.assertRaisesRegex(ValueError, "checksum"):
                    prepare.main()

    def test_acquisition_redaction(self):
        with patch.object(
            acquire.requests, "get", side_effect=acquire.requests.RequestException("test-marker")
        ):
            with self.assertRaises(SystemExit) as failure:
                acquire.fetch("fixture", "https://example.invalid")
        self.assertNotIn("test-marker", str(failure.exception))

    def test_snowflake_load_contract(self):
        sql = Path("snowflake/load.sql").read_text().lower()
        ddl = sql.split("create table mart.county_sleep (")[1].split(");")[0]
        self.assertEqual(
            [field.split()[0] for field in ddl.split(",")],
            CSV.read_text(encoding="utf-8-sig").splitlines()[0].split(","),
        )
        self.assertIn("geoid varchar(5)", ddl)
        self.assertIn("on_error=abort_statement", sql)
        self.assertNotIn("create or replace", sql)
        self.assertNotIn("truncate table", sql)

    def test_dash_routes(self):
        client = app.server.test_client()
        for url in ("/_dash-layout", "/_dash-dependencies"):
            self.assertEqual(client.get(url).status_code, 200)
        output = next(key for key in app.app.callback_map if "map.figure" in key)
        for state, count in (("DC", 1), ("AK", 30), (None, 3143)):
            response = client.post(
                "/_dash-update-component",
                json={
                    "output": output,
                    "outputs": [
                        {"id": k, "property": v}
                        for k, v in (
                            ("map", "figure"),
                            ("scatter", "figure"),
                            ("table", "children"),
                        )
                    ],
                    "inputs": [
                        {"id": "state", "property": "value", "value": state},
                        {"id": "metric", "property": "value", "value": "poverty_pct"},
                    ],
                    "state": [],
                    "changedPropIds": ["state.value"],
                },
            )
            self.assertEqual(response.status_code, 200)
            data = response.get_json()["response"]
            self.assertEqual(len(data["map"]["figure"]["data"][0]["locations"]), count)
            self.assertEqual(len(data["scatter"]["figure"]["data"][0]["x"]), count)

    def test_review(self):
        self.assertEqual(len(app.review(None, 40)), 26)
        self.assertEqual(app.review(None, 60), [])
        tx = app.export_review(1, "TX", 30)
        rows = list(csv.DictReader(io.StringIO(tx["content"])))
        self.assertTrue(rows)
        self.assertTrue(all(r["state"] == "TX" and float(r["ci_low"]) >= 30 for r in rows))
        self.assertEqual(len(app.review(None, 0)), 3143)

    def test_sql(self):
        def render(path):
            return Template(path.read_text()).render(
                ref=lambda name: name, source=lambda schema, name: name
            )

        with duckdb.connect() as db:
            db.execute(
                "create table county_sleep as select * from read_csv(?, types={'geoid':'VARCHAR'})",
                [str(CSV)],
            )
            for model in (
                "staging/stg_county_sleep",
                "dim_geography",
                "dim_metric",
                "dim_segment",
                "fact_observation",
                "mart_county_sleep",
                "mart_state_summary",
                "mart_outreach_priority",
            ):
                sql = render(Path("dbt/models", model + ".sql"))
                db.execute(f"create table {Path(model).name} as {sql}")
            for path in Path("dbt/tests").glob("*.sql"):
                self.assertEqual(db.execute(render(path)).fetchall(), [], path.name)
            self.assertEqual(
                db.execute("""
                select geoid, county, state, short_sleep_pct, poverty_pct, median_income,
                       bachelors_plus_pct, population, ci_low, ci_high, median_income_moe
                from mart_county_sleep except
                select geoid, county, state, short_sleep_pct, poverty_pct, median_income,
                       bachelors_plus_pct, population, ci_low, ci_high, median_income_moe
                from county_sleep
            """).fetchall(),
                [],
            )
            db.execute("update fact_observation set value=-1 where metric_key='population'")
            self.assertTrue(db.execute(render(Path("dbt/tests/valid_ranges.sql"))).fetchone())
