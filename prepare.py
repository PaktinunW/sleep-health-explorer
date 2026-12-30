import csv
import hashlib
import io
import json
import math
from pathlib import Path

from quality import frozen, validate
from sources import PERIOD, RELEASE, YEAR, atomic, geometry

RAW = Path("data/bronze")
OUT = Path("data/silver/legacy_preview.csv")


def latest(prefix):
    lines = (RAW / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
    files = [e for e in map(json.loads, lines) if e["file"].startswith(prefix)]
    if not files:
        raise SystemExit(f"No {prefix} file found. Run acquire.py first.")
    entry = files[-1]
    path = RAW / entry["file"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"Snapshot checksum mismatch for {prefix}")
    return path


def number(text):
    if text in (None, ""):
        return None
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("Nonfinite ACS value")
    if value in {
        -111111111,
        -222222222,
        -333333333,
        -555555555,
        -666666666,
        -888888888,
        -999999999,
    }:
        return None
    if value < 0:
        raise ValueError("Unexpected negative ACS value")
    return value


def percent(part, whole):
    if any(v is None for v in part) or not whole:
        return None
    if whole < 0 or min(part) < 0 or sum(part) > whole:
        raise ValueError("Invalid ACS fraction")
    return 100 * sum(part) / whole


def current():
    pointer = RAW / "current"
    if not pointer.is_file():
        raise SystemExit("No validated raw run. Run python pipeline.py acquire first.")
    return RAW / pointer.read_text().strip()


def inputs(path):
    entries = json.loads(path.read_text())
    run = hashlib.sha256("".join(e["sha256"] for e in entries).encode()).hexdigest()
    if path.name != f"run-{run}.json":
        raise ValueError("Invalid run identifier")
    files = []
    for entry, prefix in zip(
        entries, ("places_us_sleep", "acs2022_us", "us_counties_2022"), strict=True
    ):
        file = path.parent / entry["file"]
        if (
            file.name != entry["file"]
            or not file.name.startswith(prefix + "_")
            or (
                entry["source_release"],
                entry["sleep_year"],
                entry["boundary_vintage"],
                entry["acs_period"],
                entry["estimate_type"],
                entry["measure"],
            )
            != (RELEASE, YEAR, YEAR, PERIOD, "AgeAdjPrv", "SLEEP")
            or hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]
        ):
            raise ValueError("Invalid snapshot metadata or checksum")
        files.append(file)
    return files


def counties(cdc):
    with cdc.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            # The county endpoint also returns one national aggregate.
            if (row["locationid"], row["stateabbr"]) == ("59", "US"):
                continue
            yield row


def main(path=None):
    if path:
        cdc, census, boundary = inputs(path)
    else:
        # Legacy manifest replay used by offline fixtures only.
        cdc, census = latest("places_us"), latest("acs2022_us")
    rows = list(counties(cdc))
    if any(r["datavaluetypeid"] != "AgeAdjPrv" or len(r["locationid"]) != 5 for r in rows):
        raise ValueError("Unexpected CDC type or identifier")
    sleep = {r["locationid"]: r for r in rows}
    if len(sleep) != len(rows) or len(rows) < 3000:
        raise SystemExit(f"Expected one age-adjusted row per county, 3000+, got {len(rows)} rows")

    header, *data = json.loads(census.read_text(encoding="utf-8"))
    acs = {
        d["state"] + d["county"]: d for d in (dict(zip(header, row, strict=True)) for row in data)
    }
    if len(acs) != len(data):
        raise ValueError("Duplicate ACS county")

    if path and (
        any(r.get("measureid") != "SLEEP" for r in rows)
        or any(k not in sleep and not k.startswith("72") for k in acs)
    ):
        raise ValueError("Unexpected measure or unmatched ACS geography")
    table = []
    for geoid, s in sorted(sleep.items()):
        a = acs.get(geoid, {})
        values = {
            k: number(v) for k, v in a.items() if k.startswith("B") and k.endswith(("E", "M"))
        }
        get = values.get
        table.append(
            {
                "geoid": geoid,
                "county": s["locationname"],
                "sleep_year": s["year"],
                "short_sleep_pct": s["data_value"],
                "ci_low": s["low_confidence_limit"],
                "ci_high": s["high_confidence_limit"],
                "population": get("B01003_001E"),
                "median_income": get("B19013_001E"),
                "median_income_moe": get("B19013_001M"),
                "poverty_pct": percent([get("B17001_002E")], get("B17001_001E")),
                "bachelors_plus_pct": percent(
                    [get(f"B15003_0{n}E") for n in (22, 23, 24, 25)], get("B15003_001E")
                ),
                "acs_matched": "yes" if a else "no",
                "state": s["stateabbr"],
            }
        )

    validate(table)
    output = OUT
    if path:
        frozen(table, geometry(boundary))
        output = OUT.parent / (path.stem + ".csv")
    with io.StringIO(newline="") as f:
        writer = csv.DictWriter(f, fieldnames=table[0].keys())
        writer.writeheader()
        writer.writerows(table)
        atomic(output, f.getvalue().encode("utf-8-sig"))
    matched = sum(r["acs_matched"] == "yes" for r in table)
    missing = sum(r["short_sleep_pct"] == "" for r in table)
    unmatched = [f"{r['county']} {r['state']}" for r in table if r["acs_matched"] == "no"]
    print(f"No sleep estimate: {missing}. Unmatched with ACS: {len(unmatched)} {unmatched[:10]}")
    print(f"Saved {output}: {len(table)} counties, {matched} matched with ACS")


if __name__ == "__main__":
    main(current())
