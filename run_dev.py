"""Two separately scoped development stages. No grants or warehouse administration."""

import argparse
import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import prepare
import warehouse
from session_guard import BUILDER, LOADER, VerificationFailure, checked_connection, oauth_settings
from sources import atomic

OUT = Path("artifacts")
# AWS Standard Gen 2 XS, one cluster. Two 220s windows cost 0.165 compute
# credits at the published rate. Allow 70s per window for shutdown.
HOURLY_CREDITS = 1.35
WINDOW = 220
SHUTDOWN_RESERVE = 70
MODELS = (
    "staging.stg_cdc_sleep",
    "staging.stg_census_acs",
    "staging.stg_county_sleep",
    "analytics.dim_geography",
    "analytics.dim_metric",
    "analytics.dim_segment",
    "analytics.fact_observation",
    "marts.mart_county_sleep",
    "marts.mart_state_summary",
    "marts.mart_outreach_priority",
)


def safety(con, expected):
    with con.cursor() as cur:
        cur.execute("show warehouses like 'SLEEP_DEV_WH'")
        keys = [c[0].lower() for c in cur.description]
        rows = [dict(zip(keys, r, strict=True)) for r in cur.fetchall()]
    (wh,) = [r for r in rows if r["name"] == "SLEEP_DEV_WH"]
    if (
        wh["state"] != expected
        or wh["type"].upper() != "STANDARD"
        or str(wh.get("generation")) != "2"
        or str(wh.get("max_cluster_count")) != "1"
        or wh["size"].upper().replace("-", "") != "XSMALL"
        or str(wh["auto_resume"]).lower() != "false"
        or int(wh["auto_suspend"]) != 60
        or str(wh["enable_query_acceleration"]).lower() != "false"
        or wh["resource_monitor"] != "SLEEP_DEV_RUN_RM"
        or int(wh["running"])
        or int(wh["queued"])
    ):
        raise VerificationFailure("stage=warehouse-safety")


def remaining(deadline):
    seconds = int(deadline - time.monotonic())
    if seconds <= 0:
        raise VerificationFailure("stage=window-ended")
    return seconds


def dbt_call(command, deadline, target):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("SNOWFLAKE_", "DBT_", "CENSUS_", "SLEEP_"))
    }
    for name in ("ACCOUNT", "USER", "DATABASE", "WAREHOUSE", "ROLE"):
        key = "SNOWFLAKE_" + name
        env[key] = os.environ[key]
    env.update(
        SLEEP_APPROVED_DEV="yes",
        DBT_TARGET_PATH=str(target.resolve()),
        DBT_LOG_LEVEL_FILE="none",
        DBT_SEND_ANONYMOUS_USAGE_STATS="false",
    )
    print("dbt", *command, flush=True)
    try:
        result = subprocess.run(
            [sys.executable, "dbt_session.py", *command],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=remaining(deadline),
        )
    except subprocess.TimeoutExpired:
        raise VerificationFailure("stage=dbt-window-ended") from None
    if result.returncode:
        match = re.search(
            rb"^GUARD (stage=[a-z-]+(?: errno=[0-9]{1,6})?)$",
            result.stderr.replace(b"\r", b""),
            re.M,
        )
        if match:
            raise VerificationFailure(match[1].decode("ascii"))
        raise VerificationFailure("stage=dbt-" + "-".join(command))


def results(target):
    data = json.loads((target / "run_results.json").read_bytes())
    manifest = json.loads((target / "manifest.json").read_bytes())
    nodes = data["results"]
    status = {r["unique_id"]: r["status"] for r in nodes}
    models = {"model.insomnia." + name.split(".")[1] for name in MODELS}
    tests = {key for key in status if key.startswith("test.insomnia.")}
    expected_tests = {key for key in manifest["nodes"] if key.startswith("test.insomnia.")}
    if (
        not tests
        or tests != expected_tests
        or len(status) != len(nodes)
        or set(status) != models | tests
        or any(status[k] != "success" for k in models)
        or any(status[k] != "pass" for k in tests)
    ):
        raise VerificationFailure("stage=dbt-results")
    return status


def build(con, loader, deadline, folder):
    target = folder / "dbt"
    dbt_call(["debug"], deadline, target)
    evidence = []
    for index in (1, 2):
        current = folder / f"build-{index}"
        dbt_call(["build"], deadline, current)
        status = results(current)
        remaining(deadline)
        with con.cursor() as cur:
            counts = {}
            for name in MODELS:
                remaining(deadline)
                counts[name] = cur.execute("select count(*) from " + name).fetchone()[0]
        remaining(deadline)
        warehouse.reconcile(loader["run"], connection=con, expected_hashes=loader["hashes"])
        digest = hashlib.sha256((OUT / "mart.csv").read_bytes()).hexdigest()
        evidence.append(dict(counts=counts, statuses=status, mart_sha256=digest))
        if index == 2 and evidence[0] != evidence[1]:
            raise VerificationFailure("stage=dbt-replay-drift")
    dbt_call(["docs", "generate"], deadline, target)
    for file in ("catalog.json", "manifest.json"):
        nodes = json.loads((target / file).read_bytes())["nodes"]
        if not all("model.insomnia." + name.split(".")[1] in nodes for name in MODELS):
            raise VerificationFailure("stage=dbt-docs")
    return evidence


def approved_window(con, action):
    safety(con, "SUSPENDED")
    print(f"AWS Gen 2 XS, {HOURLY_CREDITS} credits/hour. Operator: resume SLEEP_DEV_WH once.")
    print(f"Suspend on completion, error or at {WINDOW - SHUTDOWN_RESERVE}s, whichever is first.")
    deadline = time.monotonic() + WINDOW - SHUTDOWN_RESERVE
    try:
        if input("After approved resume, type START: ") != "START":
            raise VerificationFailure("stage=cancelled")
        safety(con, "STARTED")
        remaining(deadline)
        result = action(deadline)
        remaining(deadline)
        return result
    finally:
        print(
            "Operator: suspend SLEEP_DEV_WH now if running. Auto-resume must stay off.", flush=True
        )
        # USAGE cannot issue ALTER WAREHOUSE. Verify operator or automatic suspension.
        for attempt in range(21):
            try:
                safety(con, "SUSPENDED")
                print("Suspension verified.")
                break
            except VerificationFailure:
                if attempt == 20:
                    raise VerificationFailure("stage=suspension-unconfirmed") from None
                time.sleep(5)


def run(stage):
    role = LOADER if stage == "load" else BUILDER
    if os.getenv("SLEEP_APPROVED_DEV") != stage or os.getenv("SNOWFLAKE_ROLE") != role:
        raise SystemExit("Missing stage-specific approval or incorrect project role.")
    warehouse.preflight(stage)
    path = prepare.current()
    prepare.inputs(path)
    if stage == "load":
        prepare.main(path)
    else:
        proof = json.loads((OUT / "verified-load.json").read_bytes())
        if (
            proof["stage"] != "load"
            or proof.get("suspension_verified") is not True
            or len(proof["passes"]) != 2
            or proof["passes"][0] != proof["passes"][1]
            or proof["passes"][0]["run"] != path.stem[4:]
            or proof["passes"][0]["hashes"]
            != [entry["sha256"] for entry in json.loads(path.read_bytes())]
        ):
            raise VerificationFailure("stage=load-evidence")
        loader = proof["passes"][0]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = OUT / f"{stage}-{stamp}"
    folder.mkdir(parents=True, exist_ok=False)
    import snowflake.connector

    name = getpass.getpass("Exact user object NAME, without SQL quotes: ")
    if (
        not name.strip()
        or input("After authorized grant and expiry verification type " + role + ": ") != role
    ):
        raise SystemExit("Cancelled before login.")
    started = time.monotonic()
    try:
        connection = checked_connection(
            snowflake.connector.connect,
            role,
            account=os.environ["SNOWFLAKE_ACCOUNT"],
            database="SLEEP_HEALTH_DEV",
            warehouse="SLEEP_DEV_WH",
            **oauth_settings(role),
        )
    except VerificationFailure:
        print(f"elapsed_total_s={int(time.monotonic() - started)}. No workload started.")
        raise
    with connection as con:
        with con.cursor() as cur:
            identity, region = cur.execute("select current_user(), current_region()").fetchone()
            if identity != name:
                raise VerificationFailure("stage=identity-mismatch")
            if not re.fullmatch(r"(?:PUBLIC\.)?AWS_[A-Z0-9_]+", region or ""):
                raise VerificationFailure("stage=cloud-rate-unverified")

        def work(deadline):
            if stage == "load":
                return warehouse.load(path, connection=con, passes=2, deadline=deadline)
            return build(con, loader, deadline, folder)

        passes = approved_window(con, work)
    if len(passes) != 2 or passes[0] != passes[1]:
        raise VerificationFailure("stage=replay")
    receipt = json.dumps(
        dict(stage=stage, started_utc=stamp, passes=passes, suspension_verified=True), indent=2
    ).encode()
    atomic(folder / "receipt.json", receipt)
    atomic(OUT / f"verified-{stage}.json", receipt)
    print("Verified two passes. Evidence:", folder / "receipt.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["load", "build"])
    args = parser.parse_args()
    try:
        run(args.stage)
    except VerificationFailure as exc:
        raise SystemExit(f"{exc}. Stop. Confirm suspension. No automatic retry.") from None
    except Exception as exc:
        code = getattr(exc, "errno", None)
        detail = f" errno={code}" if type(code) is int and 0 <= code <= 999999 else ""
        raise SystemExit(f"stage={args.stage}{detail}. Stop. Confirm suspension.") from None
