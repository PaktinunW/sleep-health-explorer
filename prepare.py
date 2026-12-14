import csv, json
from pathlib import Path

RAW = Path("data/bronze")
OUT = Path("data/silver/county_sleep.csv")

def latest(prefix):
    lines = (RAW / "manifest.jsonl").read_text(encoding="utf-8").splitlines()
    files = [e["file"] for e in map(json.loads, lines) if e["file"].startswith(prefix)]
    if not files:
        raise SystemExit(f"No {prefix} file found. Run acquire.py first.")
    return RAW / files[-1]

def number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None

def percent(part, whole):
    if any(v is None for v in part) or not whole:
        return None
    return round(100 * sum(part) / whole, 1)

with open(latest("places_us"), encoding="utf-8-sig", newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["datavaluetypeid"] == "AgeAdjPrv" and len(r["locationid"]) == 5]
sleep = {r["locationid"]: r for r in rows}
if len(sleep) != len(rows) or len(rows) < 3000:
    raise SystemExit(f"Expected one age-adjusted row per county, 3000+, got {len(rows)} rows")

header, *data = json.loads(latest("acs2022_us").read_text(encoding="utf-8"))
acs = {d["state"] + d["county"]: d for d in (dict(zip(header, row)) for row in data)}

table = []
for geoid, s in sorted(sleep.items()):
    a = acs.get(geoid, {})
    get = lambda code: number(a.get(code))
    table.append({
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
        "bachelors_plus_pct": percent([get(f"B15003_0{n}E") for n in (22, 23, 24, 25)], get("B15003_001E")),
        "acs_matched": "yes" if a else "no",
        "state": s["stateabbr"],
    })

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=table[0].keys())
    writer.writeheader()
    writer.writerows(table)
matched = sum(r["acs_matched"] == "yes" for r in table)
missing = sum(r["short_sleep_pct"] == "" for r in table)
unmatched = [f"{r['county']} {r['state']}" for r in table if r["acs_matched"] == "no"]
print(f"No sleep estimate: {missing}. Unmatched with ACS: {len(unmatched)} {unmatched[:10]}")
print(f"Saved {OUT}: {len(table)} counties, {matched} matched with ACS")
