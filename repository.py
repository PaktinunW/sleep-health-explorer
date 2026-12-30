"""Process-lifetime snapshot. No cross-source fallback."""

import json
import os
from functools import lru_cache

import analysis
from quality import frozen, read_snapshot
from sources import geometry


@lru_cache(maxsize=1)
def load():
    shapes = geometry()
    source = os.getenv("SLEEP_SOURCE", "local")
    if source == "snowflake":
        from warehouse import mart

        rows = mart()
        label = "Snowflake development mart | loaded " + rows[0]["loaded_at"]
    elif source == "local":
        rows = read_snapshot()
        label = "Local snapshot " + analysis.fingerprint()[:12] + " | extraction date unknown"
    else:
        raise ValueError("Unknown source")
    frozen(rows, shapes)
    for r in rows:
        r.update(
            source=source,
            source_release="2025",
            acs_period="2018-2022",
            estimate_type="AgeAdjPrv",
            boundary_vintage="2022",
            state_fips=r["geoid"][:2],
        )
    return rows, shapes, label


def report():
    try:
        result = json.loads(analysis.REPORT.read_text())
        if (
            os.getenv("SLEEP_SOURCE", "local") == "local"
            and result["snapshot"] == analysis.fingerprint()
            and {"predictions", "metrics", "model", "regression"} <= result.keys()
        ):
            return result
    except (OSError, ValueError, KeyError):
        pass
    return None
