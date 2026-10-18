"""Run helper scripts inside the QGIS-bundled Python and read back a JSON payload.

PyQGIS cannot be imported from the repo interpreter, so the integration tests shell
out to ``paths.QGIS_LTR_BAT``. QGIS prints a lot of banner noise, so helper scripts
wrap their result in the markers below and this module extracts it.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from Tests import REPO_ROOT
from Utils import paths


PAYLOAD_START = "<<<QGIS_JSON_START>>>"
PAYLOAD_END = "<<<QGIS_JSON_END>>>"

QGIS_SCRIPTS_DIR = Path(__file__).resolve().parent / "qgis_scripts"
HAS_QGIS_LAUNCHER = bool(paths.QGIS_LTR_BAT) and Path(paths.QGIS_LTR_BAT).is_file()

# QGIS start-up plus GDAL writes; generous so a slow cold start is not a flake.
DEFAULT_TIMEOUT_SECONDS = 300


def emit_payload(payload: dict) -> None:
    """Print a result payload. Called from inside the helper scripts."""
    print(PAYLOAD_START)
    print(json.dumps(payload, default=str))
    print(PAYLOAD_END)


def run_qgis_script(script_name: str, *args: str, timeout: int = DEFAULT_TIMEOUT_SECONDS) -> dict:
    """Run ``Tests/qgis_scripts/<script_name>`` under QGIS and return its payload."""
    script_path = QGIS_SCRIPTS_DIR / script_name
    if not script_path.is_file():
        raise FileNotFoundError(f"QGIS helper script not found: {script_path}")

    env = os.environ.copy()
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        str(REPO_ROOT) if not existing_pythonpath else os.pathsep.join((str(REPO_ROOT), existing_pythonpath))
    )

    completed = subprocess.run(
        ["cmd", "/c", str(Path(paths.QGIS_LTR_BAT)), str(script_path), *args],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
        check=False,
    )

    stdout = completed.stdout or ""
    if PAYLOAD_START not in stdout or PAYLOAD_END not in stdout:
        raise AssertionError(
            f"{script_name} produced no payload (exit {completed.returncode}).\n"
            f"--- stdout ---\n{stdout[-4000:]}\n--- stderr ---\n{(completed.stderr or '')[-4000:]}"
        )

    raw = stdout.split(PAYLOAD_START, 1)[1].split(PAYLOAD_END, 1)[0]
    payload = json.loads(raw)
    payload["_returncode"] = completed.returncode
    return payload
