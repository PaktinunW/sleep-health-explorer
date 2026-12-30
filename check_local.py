"""Run local readiness checks with no cloud credentials or live stages."""

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "artifacts" / "readiness.json"


def check_preview():
    import yaml

    (service,) = yaml.safe_load((ROOT / "render.preview.yaml").read_text())["services"]
    if service != {
        "type": "web",
        "name": "sleep-health-v2-preview",
        "runtime": "python",
        "branch": "v2-snowflake-analytics",
        "plan": "free",
        "autoDeployTrigger": "off",
        "buildCommand": "python -m pip install -r requirements.txt",
        "startCommand": "gunicorn --bind 0.0.0.0:$PORT app:server",
        "healthCheckPath": "/health",
        "envVars": [
            {"key": "PYTHON_VERSION", "value": "3.10.19"},
            {"key": "SLEEP_SOURCE", "value": "local"},
        ],
    }:
        raise SystemExit("Preview configuration changed. Review before release.")
    profile = yaml.safe_load((ROOT / "dbt/profiles.example.yml").read_text())
    writer = profile["insomnia"]["outputs"]["snowflake"]
    if (writer["database"], writer["warehouse"], writer["role"]) != (
        "SLEEP_HEALTH_DEV",
        "SLEEP_DEV_WH",
        "SLEEP_BUILDER",
    ):
        raise SystemExit("Unexpected dbt target")


def main():
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("SNOWFLAKE_", "SLEEP_", "DBT_", "CENSUS_"))
    }
    env.update(SLEEP_SOURCE="local", PIP_DISABLE_PIP_VERSION_CHECK="1")
    entries = []
    REPORT.parent.mkdir(exist_ok=True)
    verify = ".venv-verify/Scripts/python.exe"
    warehouse = ".venv-warehouse/Scripts/python.exe"
    files = sorted(p.name for p in ROOT.glob("*.py"))
    for command in [
        [verify, "-m", "pip", "check"],
        [warehouse, "-m", "pip", "check"],
        [verify, "-m", "ruff", "check", *files],
        [verify, "-m", "compileall", "-q", *files],
        [verify, "pipeline.py", "validate"],
        [verify, "check_preview_files.py"],
        [verify, "-m", "unittest", "discover"],
        [warehouse, "-m", "unittest", "check_oauth_callback"],
        [warehouse, "-c", "from check_local import check_preview; check_preview()"],
        ["git", "diff", "--check"],
    ]:
        print(" ".join(command[:4]), flush=True)
        executable = "git" if command[0] == "git" else str(ROOT / command[0])
        result = subprocess.run([executable, *command[1:]], cwd=ROOT, env=env)
        entries.append(dict(command=command, exit=result.returncode))
        REPORT.write_text(
            json.dumps(dict(utc=datetime.now(timezone.utc).isoformat(), checks=entries), indent=2)
        )
    raise SystemExit(int(any(entry["exit"] for entry in entries)))


if __name__ == "__main__":
    main()
