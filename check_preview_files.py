"""Exercise only the runtime files intended for the public snapshot preview."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from sources import atomic

RUNTIME = (
    "app.py",
    "analysis.py",
    "quality.py",
    "planning.py",
    "repository.py",
    "sources.py",
    "evaluation.json",
    "assets/style.css",
    "requirements.txt",
    "render.preview.yaml",
    "data/silver/county_sleep.csv",
    "data/bronze/us_counties_2022_337192bcf434.zip",
)


def main():
    root = Path(__file__).resolve().parent
    hashes = {}
    with tempfile.TemporaryDirectory() as folder:
        for name in RUNTIME:
            path = root / name
            if path.resolve() != path or not path.is_file():
                raise ValueError("Unsafe or missing preview file")
            dst = Path(folder) / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dst)
            hashes[name] = hashlib.sha256(dst.read_bytes()).hexdigest()
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(
                ("DBT_", "CENSUS_", "SLEEP_", "SNOWFLAKE_", "PYTHONPATH", "RENDER_")
            )
        }
        env["SLEEP_SOURCE"] = "local"
        # Execute from the isolated directory. No reader credentials or warehouse dependencies.
        subprocess.run(
            [
                sys.executable,
                "-c",
                """
import app
client = app.server.test_client()
assert client.get('/health').data == b'ready'
assert client.get('/').status_code == 200
assert app.report and app.source_label.startswith('Local snapshot ')
layout = client.get('/_dash-layout')
assert layout.status_code == 200 and all(name.encode() in layout.data for name in app.pages)
assert client.get('/assets/style.css').status_code == 200
print('Isolated Flask preview passed: health, five tabs, source label, report and CSS')
""",
            ],
            cwd=folder,
            env=env,
            check=True,
        )
    atomic(root / "artifacts/preview-files.json", json.dumps(hashes, indent=2).encode())


if __name__ == "__main__":
    main()
