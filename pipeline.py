"""Run from repository root. Remote stages require separate development approval."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import prepare
from sources import atomic


def save_build_results():
    results = json.loads(Path("dbt/target/run_results.json").read_bytes())
    safe = [
        {k: r[k] for k in ("unique_id", "status", "execution_time")} for r in results["results"]
    ]
    atomic(Path("artifacts/dbt-build.json"), json.dumps(safe, indent=2).encode())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "stage",
        choices=[
            "public",
            "local",
            "validate",
            "acquire",
            "prepare",
            "verify-run",
            "preflight",
            "oauth-preflight",
            "load",
            "build",
            "export",
            "warehouse",
        ],
    )
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--prompt", action="store_true", help="Read Census key with echo disabled")
    args = parser.parse_args()
    if args.prompt and args.stage != "acquire":
        parser.error("--prompt applies only to acquire")
    if args.stage in ("local", "validate"):
        from quality import frozen, read_snapshot
        from sources import geometry

        rows = read_snapshot()
        frozen(rows, geometry())
        print(
            "Local snapshot:",
            len(rows),
            "rows, missing sleep:",
            [r["geoid"] for r in rows if not r["short_sleep_pct"]],
        )
        if args.stage == "local":
            import analysis

            analysis.main()
    elif args.stage == "public":
        import acquire

        acquire.check_public()
    elif args.stage == "acquire":
        import acquire

        acquire.main(prompt=args.prompt)
    elif args.stage == "prepare":
        prepare.main(args.manifest or prepare.current())
    elif args.stage == "verify-run":
        from verify_run import verify

        verify(args.manifest or prepare.current())
    else:
        import warehouse

        if args.stage == "oauth-preflight":
            warehouse.preflight("load")
            warehouse.preflight("build")
            print("Writer settings present. No login, role verification or SQL attempted.")
            return
        if args.stage == "preflight":
            warehouse.preflight("warehouse")
            try:
                warehouse.reader_key()
            except Exception:
                raise SystemExit(
                    "Cannot validate the local reader key. Check file and passphrase."
                ) from None
            prepare.main(args.manifest or prepare.current())
            print("Local inputs and reader key validated. No Snowflake connection attempted.")
            return
        if os.getenv("SLEEP_APPROVED_DEV") != "yes":
            parser.error("Development authorization required")
        try:
            warehouse.preflight(args.stage)
            run = None
            if args.stage in ("load", "warehouse"):
                manifest = args.manifest or prepare.current()
                run = manifest.stem[4:]
                warehouse.load(manifest)
            if args.stage in ("build", "warehouse"):
                for cmd in (["debug"], ["build"], ["docs", "generate"]):
                    print("Running dbt", *cmd, flush=True)
                    subprocess.run(
                        [
                            sys.executable,
                            str(Path(__file__).with_name("dbt_session.py")),
                            *cmd,
                        ],
                        check=True,
                        env={
                            k: v
                            for k, v in os.environ.items()
                            if not k.startswith("SNOWFLAKE_READER_") and k != "CENSUS_API_KEY"
                        },
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    if cmd == ["build"]:
                        save_build_results()
            if args.stage in ("export", "warehouse"):
                warehouse.reconcile(run)
        except Exception:
            raise SystemExit(
                "Development stage failed. Check private connection, run and dbt logs."
            ) from None


if __name__ == "__main__":
    main()
