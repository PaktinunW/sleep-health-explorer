"""Download raw US county snapshots: CDC PLACES, Census ACS and county boundaries."""

import csv
import hashlib
import io
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from sources import PERIOD, RELEASE, atomic
from sources import YEAR as ACS_YEAR

RAW = Path("data/bronze")
PAGE = 1000
# 2018-2022, aligned with the 2022 BRFSS sleep data

ACS_VARS = [
    "B01003_001",  # total population
    "B19013_001",  # median household income
    "B17001_001",
    "B17001_002",  # poverty universe, below poverty
    "B15003_001",
    "B15003_022",
    "B15003_023",  # education universe, bachelor's, master's
    "B15003_024",
    "B15003_025",  # professional, doctorate
]


def fetch(name, url, params=None):
    for attempt in range(3):
        try:
            r = requests.get(url, params=params, timeout=60, allow_redirects=False)
            if r.status_code == 200 and r.content:
                return r.content
            if r.status_code != 429 and r.status_code < 500:
                raise SystemExit(f"{name}: HTTP {r.status_code} or empty response")
        except (requests.Timeout, requests.ConnectionError):
            pass
        except requests.RequestException:
            raise SystemExit(f"{name}: request failed") from None
        if attempt < 2:
            time.sleep(2**attempt)
    raise SystemExit(f"{name}: retry limit reached")


def save(name, suffix, content, source_url):
    digest = hashlib.sha256(content).hexdigest()
    path = RAW / f"{name}_{digest[:12]}{suffix}"
    if path.exists():
        if path.read_bytes() != content:
            raise ValueError("Conflicting snapshot")
    else:
        atomic(path, content)
    entry = dict(
        file=path.name,
        source_url=source_url,
        sha256=digest,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
        source_release=RELEASE,
        boundary_vintage=ACS_YEAR,
        acs_period=PERIOD,
        sleep_year=ACS_YEAR,
        measure="SLEEP",
        estimate_type="AgeAdjPrv",
    )
    manifest = RAW / "manifest.jsonl"
    history = manifest.read_bytes() if manifest.exists() else b""
    if not any(json.loads(line)["file"] == path.name for line in history.splitlines()):
        atomic(manifest, history + json.dumps(entry).encode() + b"\n")
    return entry


def places(url, params):
    out = io.StringIO()
    header = None
    seen = set()
    for offset in range(0, 5000, PAGE):
        content = fetch("places", url, dict(params, **{"$offset": offset}))
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
        if header is None:
            header = reader.fieldnames
            writer = csv.DictWriter(out, header)
            writer.writeheader()
        if header != reader.fieldnames:
            raise ValueError("CDC schema drift")
        page = list(reader)
        for row in page:
            if (row["measureid"], row["datavaluetypeid"], row["year"]) != (
                "SLEEP",
                "AgeAdjPrv",
                str(ACS_YEAR),
            ) or row["locationid"] in seen:
                raise ValueError("Unexpected CDC grain")
            seen.add(row["locationid"])
            writer.writerow(row)
        if len(page) < PAGE:
            return out.getvalue().encode()
    raise ValueError("CDC paging limit exceeded")


def public_sources():
    metadata = json.loads(fetch("metadata", "https://data.cdc.gov/api/views/swc5-untb"))
    if f"County Data, {RELEASE} release" not in metadata["name"]:
        raise ValueError("Unexpected PLACES release")
    url = "https://data.cdc.gov/resource/swc5-untb.csv"
    params = dict(
        measureid="SLEEP",
        year=ACS_YEAR,
        datavaluetypeid="AgeAdjPrv",
        **{"$limit": PAGE, "$order": "locationid"},
    )
    cdc = save(
        "places_us_sleep",
        ".csv",
        places(url, params),
        requests.Request("GET", url, params=params).prepare().url,
    )
    url = f"https://www2.census.gov/geo/tiger/GENZ{ACS_YEAR}/shp/cb_{ACS_YEAR}_us_county_20m.zip"
    boundary = save(f"us_counties_{ACS_YEAR}", ".zip", fetch("boundaries", url), url)
    return cdc, boundary


def check_public():
    from prepare import counties
    from quality import frozen, read_snapshot
    from sources import geometry

    cdc, boundary = public_sources()
    rows = read_snapshot()
    frozen(rows, geometry(RAW / boundary["file"]))
    fields = [
        "locationid",
        "stateabbr",
        "locationname",
        "data_value",
        "low_confidence_limit",
        "high_confidence_limit",
    ]
    local = ["geoid", "state", "county", "short_sleep_pct", "ci_low", "ci_high"]
    observed = sorted(tuple(r[k] for k in fields) for r in counties(RAW / cdc["file"]))
    if observed != sorted(tuple(r[k] for k in local) for r in rows):
        raise ValueError("CDC county data differs from demo")
    print(len(observed), "county matches", cdc["sha256"], boundary["sha256"])


def census_key(prompt=False):
    if prompt:
        import getpass
        import sys
        import warnings

        if not sys.stdin.isatty():
            raise SystemExit("Use a local interactive terminal for hidden input.")
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            try:
                key = getpass.getpass("Census API key (hidden): ")
            except (EOFError, getpass.GetPassWarning):
                raise SystemExit("Hidden input unavailable. Use CENSUS_API_KEY.") from None
    else:
        key = os.environ.get("CENSUS_API_KEY", "")
    if not key.strip():
        raise SystemExit("Set CENSUS_API_KEY privately or run pipeline.py acquire --prompt.")
    return key.strip()


def main(prompt=False):
    import prepare

    key = census_key(prompt)
    cdc, boundary = public_sources()
    url = f"https://api.census.gov/data/{ACS_YEAR}/acs/acs5"
    fields = ["NAME"] + [v + s for v in ACS_VARS for s in ("E", "M")]
    params = {"get": ",".join(fields), "for": "county:*"}
    content = fetch("acs", url, {**params, "key": key})
    if key.encode() in content:
        raise SystemExit("Unexpected Census response")
    try:
        header, *data = json.loads(content)
        if not set(fields + ["state", "county"]) <= set(header) or len(data) < 3000:
            raise ValueError
    except (ValueError, TypeError):
        raise SystemExit("Invalid ACS schema or coverage") from None
    acs = save(
        f"acs{ACS_YEAR}_us",
        ".json",
        content,
        requests.Request("GET", url, params=params).prepare().url,
    )
    entries = [cdc, acs, boundary]
    run = hashlib.sha256("".join(e["sha256"] for e in entries).encode()).hexdigest()
    path = RAW / f"run-{run}.json"
    if not path.exists():
        atomic(path, json.dumps(entries, indent=2).encode())
    prepare.main(path)
    atomic(RAW / "current", path.name.encode())
    print(path)


if __name__ == "__main__":
    main()
