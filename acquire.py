"""Download raw US county snapshots: CDC PLACES, Census ACS and county boundaries."""
import csv
import hashlib
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

RAW = Path("data/bronze")
ACS_YEAR = 2022  # 2018-2022, aligned with the 2022 BRFSS sleep data

ACS_VARS = [
    "B01003_001",                                          # total population
    "B19013_001",                                          # median household income
    "B17001_001", "B17001_002",                            # poverty universe, below poverty
    "B15003_001", "B15003_022", "B15003_023",              # education universe, bachelor's, master's
    "B15003_024", "B15003_025",                            # professional, doctorate
]


def fetch(name, url, params=None):
    try:
        r = requests.get(url, params=params, timeout=60)
    except requests.RequestException as e:
        # Do not print the exception: it can contain the API key.
        raise SystemExit(f"{name}: request failed ({type(e).__name__})")
    if not r.ok:
        raise SystemExit(f"{name}: HTTP {r.status_code}")
    return r.content


def save(name, suffix, content, source_url):
    """Store an immutable snapshot named by its hash, so reruns add no duplicates."""
    RAW.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(content).hexdigest()
    path = RAW / f"{name}_{digest[:12]}{suffix}"
    if path.exists():
        print(f"{name}: unchanged")
        return
    path.write_bytes(content)
    entry = {
        "file": path.name,
        "source_url": source_url,
        "sha256": digest,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }
    with open(RAW / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    print(f"{name}: saved {path}")


def main():
    key = os.environ.get("CENSUS_API_KEY")
    if not key:
        raise SystemExit("Set CENSUS_API_KEY first.")

    # 1. CDC PLACES, 2025 release
    url = "https://data.cdc.gov/resource/swc5-untb.csv"
    params = {"measureid": "SLEEP", "$limit": 50000}
    content = fetch("places", url, params)
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    counties = {row["locationid"] for row in rows if len(row["locationid"]) == 5}
    if len(counties) < 3000:
        raise SystemExit(f"places: expected 3000+ US counties, got {len(counties)}")
    save("places_us_sleep", ".csv", content, requests.Request("GET", url, params=params).prepare().url)

    # 2. Census ACS 5-year: estimates (E) and margins of error (M)
    url = f"https://api.census.gov/data/{ACS_YEAR}/acs/acs5"
    fields = ["NAME"] + [v + s for v in ACS_VARS for s in ("E", "M")]
    params = {"get": ",".join(fields), "for": "county:*"}
    content = fetch("acs", url, {**params, "key": key})
    try:
        table = json.loads(content)
    except ValueError:
        raise SystemExit("acs: response was not JSON. Check your API key.")
    if len(table) - 1 < 3000:
        raise SystemExit(f"acs: expected 3000+ US counties, got {len(table) - 1}")
    # The saved URL leaves out the key.
    save(f"acs{ACS_YEAR}_us", ".json", content, requests.Request("GET", url, params=params).prepare().url)

    # 3. County boundaries, simplified so the national map stays fast
    url = f"https://www2.census.gov/geo/tiger/GENZ{ACS_YEAR}/shp/cb_{ACS_YEAR}_us_county_20m.zip"
    save(f"us_counties_{ACS_YEAR}", ".zip", fetch("boundaries", url), url)


if __name__ == "__main__":
    main()
