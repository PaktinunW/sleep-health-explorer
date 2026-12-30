import csv
import math
import re
from pathlib import Path

from sources import FIPS

CSV = Path(__file__).parent / "data/silver/county_sleep.csv"
FEATURES = ("poverty_pct", "median_income", "bachelors_plus_pct")
TARGET = "short_sleep_pct"


def validate(rows, expected=3144):
    seen = set()
    missing = 0
    for row in rows:
        key = row["geoid"]
        if not re.fullmatch("[0-9]{5}", key) or key in seen:
            raise ValueError(f"Invalid or duplicate GEOID {key}")
        seen.add(key)
        if (
            str(row["sleep_year"]) != "2022"
            or not row["county"].strip()
            or FIPS.get(key[:2]) != row["state"]
            or row["acs_matched"] != "yes"
        ):
            raise ValueError(f"Invalid metadata for {key}")
        interval = [row[k] for k in ("ci_low", TARGET, "ci_high")]
        if all(v in ("", None) for v in interval):
            missing += 1
        elif (
            any(v in ("", None) for v in interval)
            or not 0 <= float(interval[0]) <= float(interval[1]) <= float(interval[2]) <= 100
        ):
            raise ValueError(f"Invalid sleep interval for {key}")
        for field in (*FEATURES, "median_income_moe", "population"):
            value = row[field]
            if (
                value in ("", None)
                and field in ("median_income", "median_income_moe")
                and row[TARGET] in ("", None)
            ):
                continue
            if value in ("", None):
                raise ValueError(f"Missing {field} for {key}")
            x = float(value)
            if not math.isfinite(x) or x < 0 or (field.endswith("_pct") and x > 100):
                raise ValueError(f"Invalid {field} for {key}")
    if expected == 3144 and len({r["state"] for r in rows}) != 51:
        raise ValueError("Expected 50 states and DC")
    if len(seen) != expected or missing > 1:
        raise ValueError(f"Unexpected coverage: {len(seen)} counties, {missing} missing sleep")


def frozen(rows, shapes):
    validate(rows)
    if (
        set(shapes) != {r["geoid"] for r in rows}
        or sum(r["state"] == "MA" for r in rows) != 14
        or any(
            [r["geoid"] for r in rows if r[k] in ("", None)] != ["48301"]
            for k in (TARGET, "median_income")
        )
    ):
        raise ValueError("Boundary or missingness drift from reviewed 2022 baseline")


def read_snapshot():
    with CSV.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    validate(rows)
    return rows


if __name__ == "__main__":
    print(f"Validated {len(read_snapshot())} counties")
