"""Optional local replay of the acquired manifest and model SQL. Never opens Snowflake."""

import json
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import duckdb

import prepare
import verify_run
import warehouse
from sources import atomic
from test_completion import Cursor, schema


class LocalReader:
    def __init__(self, db):
        self.db = db

    def cursor(self):
        return nullcontext(self)

    def execute(self, sql):
        return self.db.execute(sql.replace("marts.mart_county_sleep", "mart_county_sleep"))

    def __iter__(self):
        return iter(self.db.fetchall())


def main():
    path = prepare.current()
    meta = json.loads(path.read_bytes())
    places, census = warehouse.source_records(path)
    run = path.stem[4:]
    evidence = []
    reference = None
    with duckdb.connect() as db:
        schema(db)
        for _ in range(2):
            receipt = warehouse.load_partition(db, Cursor(db), run, meta, places, census)
            evidence.append(receipt)
        if evidence[0] != evidence[1]:
            raise ValueError("Local replay drift")
        for name in ("raw.cdc_places", "raw.census_acs", "audit.pipeline_runs"):
            db.execute(f"create view {name.split('.')[1]} as select * from {name}")
        for _ in range(2):
            for model in verify_run.MODELS:
                sql = verify_run.render(Path("dbt/models", model + ".sql"))
                db.execute(f"create or replace table {Path(model).name} as {sql}")
            for test in Path("dbt/tests").glob("*.sql"):
                if db.execute(verify_run.render(test)).fetchone() is not None:
                    raise ValueError("SQL test failed: " + test.name)
            with patch.object(warehouse, "atomic") as write:
                warehouse.reconcile(
                    run, connection=LocalReader(db), expected_hashes=receipt["hashes"]
                )
                current = write.call_args.args[1]
            if reference is not None and current != reference:
                raise ValueError("Local mart replay drift")
            reference = current
    atomic(
        Path("artifacts/local-replay.json"),
        json.dumps(dict(engine="DuckDB", passes=evidence, identical_mart=True), indent=2).encode(),
    )
    print("Real frozen inputs replayed twice in DuckDB. No live Snowflake evidence.")


if __name__ == "__main__":
    main()
