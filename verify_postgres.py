"""Compile with dbt-postgres and verify compiled SQL offline in single-user PostgreSQL."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import tempfile

os.environ["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"

from dbt.cli.main import dbtRunner
from quality import CSV, read_snapshot


def run(root):
    rows = read_snapshot()
    root = Path(root).resolve()
    cluster = root / "pg"
    (root / "profiles.yml").write_text("""insomnia:
  target: offline
  outputs:
    offline:
      type: postgres
      host: 127.0.0.1
      user: sleep_test
      password: unused
      dbname: postgres
      schema: analytics
      threads: 2
      port: 1
""")
    result = dbtRunner().invoke(["compile", "--project-dir", "dbt", "--profiles-dir", str(root),
                                 "--target-path", str(root / "artifacts"), "--no-use-colors",
                                 "--no-introspect", "--no-populate-cache"])
    if not result.success:
        raise RuntimeError("dbt compile failed")
    nodes = json.loads((root / "artifacts/manifest.json").read_text())["nodes"]
    with tempfile.NamedTemporaryFile(dir=root, mode="w", delete_on_close=False) as secret:
        secret.write(secrets.token_hex(24)+"\n")
        secret.close()
        subprocess.run(["initdb", "-D", cluster, "-U", "sleep_test", "--auth=scram-sha-256",
                        "--pwfile", secret.name, "--encoding=UTF8", "--locale=C"],
                       check=True, stdout=subprocess.DEVNULL)
    statements = [Path("setup.sql").read_text(), "create schema analytics",
                  "copy mart.county_sleep from '" + CSV.as_posix().replace("'", "''") + "' csv header"]
    models = [item.node for item in result.result if item.node.resource_type == "model"]
    for model in models:
        kind = model.config.materialized
        statements.append(f"create {kind} {model.relation_name} as {model.compiled_code}")
    tests = [n for n in nodes.values() if n["resource_type"] == "test"]
    if len(models) < 6 or len(tests) < 21:
        raise ValueError("Incomplete dbt graph")
    for test in tests:
        statements.append("select 1 / (count(*) = 0)::int from (\n" + test["compiled_code"] + ") failures")
    report = json.loads(Path("evaluation.json").read_text())
    checks = [f"count(*) = {len(rows)}", f"count(short_sleep_pct) = {report['n']}",
              f"count(distinct state) = {report['groups']}"]
    for name, value in report["correlations"].items():
        checks.append(f"abs(corr(short_sleep_pct, {name}) - ({value})) < 1e-9")
    statements.append("select 1 / coalesce((" + " and ".join(checks) + ")::int,0) from analytics.mart_county_sleep")
    statements.append("select 'verified_end'")
    sql = "\n".join(" ".join(line for line in stmt.splitlines() if not line.strip().startswith("--"))+";" for stmt in statements)
    proc = subprocess.run(["postgres", "--single", "-D", cluster, "-c", "exit_on_error=on", "postgres"],
                          input=sql+"\n", capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode or "verified_end" not in proc.stdout or "ERROR:" in proc.stderr:
        raise RuntimeError(proc.stderr[:800] + proc.stdout[-300:])
    print(f"PostgreSQL verified {len(models)} models, {len(tests)} tests and all three correlations")


if __name__ == "__main__":
    Path("dbt/target").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="verify-", dir="dbt/target") as scratch:
        run(scratch)
