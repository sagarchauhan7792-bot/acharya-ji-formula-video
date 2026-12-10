"""Local one-shot publisher after the saved description fetch finishes.

This runs on the user's computer; GitHub Pages does not execute Python.
"""

import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


SITE = Path(__file__).resolve().parent
SOURCE = Path(sys.argv[1]).resolve()
FETCH_LOG = Path(sys.argv[2]).resolve()
STATUS_LOG = SITE / "refresh-status.log"


def log(message):
    with STATUS_LOG.open("a", encoding="utf-8") as output:
        output.write(f"{datetime.now(timezone.utc).isoformat()} {message}\n")


def run(*command):
    log("Running: " + " ".join(command))
    result = subprocess.run(command, cwd=SITE, capture_output=True, text=True, encoding="utf-8")
    log(result.stdout[-3000:])
    if result.returncode:
        log(result.stderr[-3000:])
        raise RuntimeError(f"Command failed ({result.returncode}): {' '.join(command)}")


try:
    deadline = time.monotonic() + 2 * 60 * 60
    log("Waiting for description fetch to finish")
    while time.monotonic() < deadline:
        if FETCH_LOG.exists() and "RETRY DONE:" in FETCH_LOG.read_text(encoding="utf-8", errors="replace"):
            break
        time.sleep(30)
    else:
        raise TimeoutError("Description fetch did not finish within two hours")

    run(sys.executable, "build.py", str(SOURCE))
    run("git", "add", "index.html", "dashboard/index.html")
    staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=SITE)
    if staged.returncode:
        run("git", "commit", "-m", "Refresh catalog description coverage")
        run("git", "push", "origin", "main")
    log("REFRESH DONE")
except Exception as exc:
    log("REFRESH FAILED: " + repr(exc))
