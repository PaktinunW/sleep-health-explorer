"""Replay a real raw run in memory. This checks model logic without connecting to Snowflake."""

import csv
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import duckdb
from jinja2 import StrictUndefined, Template

import prepare
from acquire import ACS_VARS
from quality import frozen, read_snapshot
from sources import atomic, geometry
from warehouse import FIELDS, source_records

MODELS = (
    "staging/stg_cdc_sleep",
    "staging/stg_census_acs",
    "staging/stg_county_sleep",
    "dim_geography",
    "dim_metric",
    "dim_segment",
    "fact_observation",
    "mart_county_sleep",
    "mart_state_summary",
    "mart_outreach_priority",
)


def render(path):
    sql = Template(path.read_text(), undefined=StrictUndefined).render(
        ref=lambda name: name,
        source=lambda schema, name: name,
        target={"type": "snowflake"},
        config=lambda **kwargs: "",
    )
    # DuckDB uses different JSON syntax and FLOAT is single precision.
    sql = sql.replace("parse_json(", "json(").replace("::float", "::double")
    return re.sub(r"\bp:(\w+)", r"json_extract_string(p, '$.\1')", sql)


def compare(rows, reference, rounded=False):
    expected = {r["geoid"]: r for r in reference}
    if len(rows) != len(expected) or {r["geoid"] for r in rows} != set(expected):
        raise ValueError("County key mismatch")
    maximum = 0
    for row in rows:
        for key in FIELDS:
            a, b = row[key], expected[row["geoid"]][key]
            if a == b:
                continue
            if not a or not b or key in ("geoid", "state", "county", "acs_matched"):
                raise ValueError(f"Mismatch at {row['geoid']} {key}")
            delta = abs(float(a) - float(b))
            derived = key in ("poverty_pct", "bachelors_plus_pct")
            if not delta <= (0.0500001 if rounded and derived else 1e-8):
                raise ValueError(f"Drift at {row['geoid']} {key}")
            if derived:
                maximum = max(maximum, delta)
    return maximum


def verify(path):
    metadata = json.loads(path.read_bytes())
    endpoints = (
        "https://data.cdc.gov/resource/swc5-untb.csv",
        "https://api.census.gov/data/2022/acs/acs5",
        "https://www2.census.gov/geo/tiger/GENZ2022/shp/cb_2022_us_county_20m.zip",
    )
    for entry, endpoint in zip(metadata, endpoints, strict=True):
        url = urlsplit(entry["source_url"])
        if url._replace(query="").geturl() != endpoint or any(
            name.lower() == "key" for name in parse_qs(url.query, keep_blank_values=True)
        ):
            raise ValueError("Unexpected source URL or credential parameter")
    prepare.main(path)
    places, census = source_records(path)
    run = path.stem[4:]
    fields = {code + s for code in ACS_VARS for s in "EM"}
    if not all(fields <= record.keys() for _, record in census):
        raise ValueError("Incomplete ACS estimate/MOE schema")
    with (prepare.OUT.parent / (path.stem + ".csv")).open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    frozen(rows, geometry())
    delta = compare(rows, read_snapshot(), rounded=True)
    with duckdb.connect() as db:
        db.execute(
            "create table pipeline_runs as select ? as run_id, current_timestamp as loaded_at",
            [run],
        )
        for table, records, meta in zip(
            ("cdc_places", "census_acs"), (places, census), metadata[:2]
        ):
            db.execute(
                f"create table {table}(run_id varchar, geoid varchar primary key, payload varchar, source_hash varchar)"
            )
            db.executemany(
                f"insert into {table} values (?,?,?,?)",
                [(run, k, json.dumps(v), meta["sha256"]) for k, v in records],
            )
        counts = {}
        for name in MODELS:
            sql = render(Path("dbt/models", name + ".sql"))
            table = Path(name).name
            db.execute(f"create table {table} as {sql}")
            counts[table] = db.execute(f"select count(*) from {table}").fetchone()[0]
        tests = sorted(Path("dbt/tests").glob("*.sql"))
        for test in tests:
            if db.execute(render(test)).fetchone() is not None:
                raise ValueError(f"Local SQL test failed: {test.name}")
        result = db.execute("select " + ",".join(FIELDS) + " from mart_county_sleep").fetchall()
        mart = [
            dict(zip(FIELDS, ("" if v is None else str(v) for v in r), strict=True)) for r in result
        ]
        compare(mart, rows)
    evidence = dict(
        engine="DuckDB local simulation",
        run=run,
        counts=counts,
        tests=[t.name for t in tests],
        acs_columns=len(fields),
        excluded_pr=sum(k.startswith("72") for k, _ in census),
        max_demo_rounding_pp=delta,
    )
    atomic(Path("artifacts/raw-check.json"), json.dumps(evidence, indent=2).encode())
    print(json.dumps(evidence))
