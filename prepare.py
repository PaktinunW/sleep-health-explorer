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

with open(latest("places"), encoding="utf-8-sig", newline="") as f:
    rows = [r for r in csv.DictReader(f) if r["datavaluetypeid"] == "AgeAdjPrv"]
sleep = {r["locationid"]: r for r in rows}
if len(sleep) != len(rows) or len(rows) != 14:
    raise SystemExit(f"Expected one age-adjusted row for 14 counties, got {len(rows)} rows")

header, *data = json.loads(latest("acs").read_text(encoding="utf-8"))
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
    })

OUT.parent.mkdir(parents=True, exist_ok=True)
with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=table[0].keys())
    writer.writeheader()
    writer.writerows(table)
matched = sum(r["acs_matched"] == "yes" for r in table)
print(f"Saved {OUT}: {len(table)} counties, {matched} matched with ACS")
