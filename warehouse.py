"""Explicit opt-in to a dedicated development database. No DDL or grants."""

import csv
import json
import os
import time
from contextlib import nullcontext
from pathlib import Path

import prepare
from quality import CSV, frozen
from session_guard import LOADER, checked_connection, oauth_settings
from sources import atomic, geometry

FIELDS = (
    "geoid county sleep_year short_sleep_pct ci_low ci_high population median_income "
    "median_income_moe poverty_pct bachelors_plus_pct acs_matched state"
).split()
EXTRA = "state_fips,source_release,boundary_vintage,acs_period,estimate_type,run_id,source_hash,acs_hash,loaded_at".split(
    ","
)


def target():
    env = os.environ
    database = env["SNOWFLAKE_DATABASE"]
    warehouse = env["SNOWFLAKE_WAREHOUSE"]
    if database != "SLEEP_HEALTH_DEV" or warehouse != "SLEEP_DEV_WH":
        raise ValueError("Expected isolated development target")
    return database, warehouse


def preflight(stage):
    """Check local prerequisites without creating a session or starting compute."""
    env = os.environ
    required = ["SNOWFLAKE_ACCOUNT", "SNOWFLAKE_DATABASE", "SNOWFLAKE_WAREHOUSE"]
    if stage != "export":
        required.append("SNOWFLAKE_USER")
    if stage in ("build", "warehouse"):
        required.append("SNOWFLAKE_ROLE")
    if stage in ("export", "warehouse"):
        required.extend(["SNOWFLAKE_READER_USER", "SNOWFLAKE_READER_KEY_PATH"])
    missing = [key for key in required if not env.get(key, "").strip()]
    if missing:
        raise SystemExit("Missing development settings: " + ", ".join(missing))
    target()
    if stage in ("build", "warehouse") and env["SNOWFLAKE_ROLE"] != "SLEEP_BUILDER":
        raise SystemExit("Expected SLEEP_BUILDER")
    if stage in ("export", "warehouse"):
        key = Path(env["SNOWFLAKE_READER_KEY_PATH"]).resolve()
        if not key.is_file() or key.is_relative_to(Path(__file__).resolve().parent):
            raise SystemExit("Reader key must be an existing file outside this repository")
        if env["SNOWFLAKE_READER_USER"].casefold() == env.get("SNOWFLAKE_USER", "").casefold():
            raise SystemExit("Use a separate reader identity")


def reader_key():
    """Decrypt a project reader key in memory. Never pass the secret to dbt."""
    import getpass
    import sys
    import warnings

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey

    pem = Path(os.environ["SNOWFLAKE_READER_KEY_PATH"]).read_bytes()
    password = None
    if b"BEGIN ENCRYPTED PRIVATE KEY" in pem:
        password = os.getenv("SNOWFLAKE_READER_KEY_PASSPHRASE")
        if not password:
            if not sys.stdin.isatty():
                raise ValueError("Encrypted reader key requires a private input channel")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                password = getpass.getpass("Reader key passphrase (hidden): ")
    key = serialization.load_pem_private_key(pem, password.encode() if password else None)
    if not isinstance(key, RSAPrivateKey) or key.key_size < 2048:
        raise ValueError("Expected a project RSA key of at least 2048 bits")
    return key


def loader_auth():
    return oauth_settings(LOADER)


def connect(reader=False):
    import snowflake.connector

    env = os.environ
    database, warehouse = target()
    auth = (
        dict(
            user=env["SNOWFLAKE_READER_USER"],
            role="SLEEP_READER",
            private_key=reader_key(),
        )
        if reader
        else loader_auth()
    )
    settings = dict(
        account=env["SNOWFLAKE_ACCOUNT"],
        database=database,
        warehouse=warehouse,
        login_timeout=30,
        **auth,
    )
    if reader:
        return snowflake.connector.connect(**settings)
    return checked_connection(snowflake.connector.connect, LOADER, **settings)


def check_time(deadline):
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError("Development window ended")


def batches(cur, table, records, run, digest, deadline=None):
    if table not in ("raw.cdc_places", "raw.census_acs"):
        raise ValueError("Unexpected source")
    items = [(run, key, json.dumps(row), digest) for key, row in records]
    cur.execute(f"delete from {table} where run_id=%s", (run,))
    for i in range(0, len(items), 100):
        check_time(deadline)
        cur.executemany(f"insert into {table} values (%s,%s,%s,%s)", items[i : i + 100])
    counts = cur.execute(
        f"select count(*),count(distinct geoid) from {table} where run_id=%s", (run,)
    ).fetchone()
    if counts != (len(items), len(items)):
        raise ValueError("Raw reconciliation failed")
    return len(items)


def verify_schema(cur):
    for table in ("raw.cdc_places", "raw.census_acs"):
        columns = cur.execute(f"describe table {table}").fetchall()
        if (
            [r[0] for r in columns] != ["RUN_ID", "GEOID", "PAYLOAD", "SOURCE_HASH"]
            or columns[1][1] != "VARCHAR(5)"
            or not all(r[1].startswith("VARCHAR") for r in columns)
        ):
            raise ValueError("Unexpected raw schema")


def source_records(path):
    cdc, acs, _ = prepare.inputs(path)
    places = [(r["locationid"], r) for r in prepare.counties(cdc)]
    header, *data = json.loads(acs.read_bytes())
    census = [
        (r["state"] + r["county"], r) for r in (dict(zip(header, row, strict=True)) for row in data)
    ]
    if len(places) != 3144:
        raise ValueError("Unexpected CDC grain")
    return places, census


def load(path, *, connection=None, passes=1, deadline=None):
    if passes not in (1, 2):
        raise ValueError("Only one load and one replay supported")
    prepare.main(path)
    run = path.stem[4:]
    meta = json.loads(path.read_text())
    places, census = source_records(path)
    evidence = []
    with connect() if connection is None else nullcontext(connection) as con, con.cursor() as cur:
        verify_schema(cur)
        for _ in range(passes):
            evidence.append(load_partition(con, cur, run, meta, places, census, deadline))
    return evidence


def load_partition(con, cur, run, meta, places, census, deadline=None):
    check_time(deadline)
    cur.execute("begin")
    try:
        for table in ("raw.boundaries", "audit.pipeline_runs", "audit.data_quality_results"):
            cur.execute(f"delete from {table} where run_id=%s", (run,))
        counts = [
            batches(cur, name, rows, run, entry["sha256"], deadline)
            for name, rows, entry in zip(
                ("raw.cdc_places", "raw.census_acs"), (places, census), meta[:2]
            )
        ]
        cur.execute("insert into raw.boundaries values (%s,2022,%s)", (run, meta[2]["sha256"]))
        cur.execute(
            "insert into audit.data_quality_results values (%s,current_timestamp,%s)",
            (run, json.dumps(dict(cdc=counts[0], acs=counts[1], contract="passed"))),
        )
        cur.execute(
            "insert into audit.pipeline_runs values (%s,current_timestamp,%s)",
            (run, json.dumps(meta)),
        )
        for table, records, entry in zip(
            ("raw.cdc_places", "raw.census_acs"), (places, census), meta[:2], strict=True
        ):
            rows = cur.execute(
                f"select geoid,payload,source_hash from {table} where run_id=%s", (run,)
            ).fetchall()
            actual = {key: json.loads(payload) for key, payload, _ in rows}
            if (
                len(rows) != len(actual)
                or actual != dict(records)
                or any(digest != entry["sha256"] for _, _, digest in rows)
            ):
                raise ValueError("Loaded payload or source digest differs from manifest")
        for column, table, expected in (
            ("manifest", "audit.pipeline_runs", meta),
            (
                "result",
                "audit.data_quality_results",
                dict(cdc=counts[0], acs=counts[1], contract="passed"),
            ),
        ):
            records = cur.execute(
                f"select {column} from {table} where run_id=%s", (run,)
            ).fetchall()
            if len(records) != 1 or json.loads(records[0][0]) != expected:
                raise ValueError("Audit reconciliation failed")
        if cur.execute(
            "select vintage,source_hash from raw.boundaries where run_id=%s", (run,)
        ).fetchall() != [(2022, meta[2]["sha256"])]:
            raise ValueError("Boundary reconciliation failed")
        check_time(deadline)
        con.commit()
    except Exception:
        con.rollback()
        raise
    print(run, counts)
    return dict(
        run=run,
        cdc=counts[0],
        acs=counts[1],
        boundaries=1,
        audit_rows=2,
        hashes=[entry["sha256"] for entry in meta],
    )


def mart(connection=None):
    fields = FIELDS + EXTRA
    with (
        connect(True) if connection is None else nullcontext(connection) as con,
        con.cursor() as cur,
    ):
        cur.execute("select " + ",".join(fields) + " from marts.mart_county_sleep order by geoid")
        rows = [
            dict(zip(fields, ("" if v is None else str(v) for v in row), strict=True))
            for row in cur
        ]
    frozen(rows, geometry())
    if len({r["run_id"] for r in rows}) != 1 or any(
        [r[k] for k in EXTRA[:5]] != [r["geoid"][:2], "2025", "2022", "2018-2022", "AgeAdjPrv"]
        for r in rows
    ):
        raise ValueError("Mart provenance mismatch")
    return rows


def reconcile(expected_run=None, *, connection=None, expected_hashes=None):
    import io

    rows = mart() if connection is None else mart(connection)
    if expected_hashes and any(
        (r["source_hash"], r["acs_hash"]) != tuple(expected_hashes[:2]) for r in rows
    ):
        raise ValueError("Mart source hashes differ from loader evidence")
    if expected_run and any(row["run_id"] != expected_run for row in rows):
        raise ValueError("Mart does not match the requested raw run")
    with CSV.open(encoding="utf-8-sig") as f:
        baseline = {r["geoid"]: r for r in csv.DictReader(f)}
    for row in rows:
        for key in FIELDS:
            a, b = row[key], baseline[row["geoid"]][key]
            if a == b:
                continue
            if (
                not a
                or not b
                or key in ("county", "state", "acs_matched", "geoid")
                or abs(float(a) - float(b))
                > (0.0500001 if key in ("poverty_pct", "bachelors_plus_pct") else 1e-8)
            ):
                raise ValueError(f"Mart drift at {row['geoid']} {key}")
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=FIELDS + EXTRA)
    writer.writeheader()
    writer.writerows(rows)
    atomic(Path("artifacts/mart.csv"), out.getvalue().encode())
    print("Reconciled", len(rows), rows[0]["run_id"])
    return len(rows)
