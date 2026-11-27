"""Read-only local Git telemetry. No fetch, pull or remote execution."""
import os
import subprocess
import time
from pathlib import Path

REPOSITORIES = ("DangeRussZone", "DangerussZone002", "NOVA", "Residential-Wiring-Sim-V002", "residential-wiring-simulator", "WAVE-JTED")

def collect_repositories():
    root = Path(os.getenv("NOVA_REPO_ROOT", str(Path(__file__).resolve().parent.parent)))
    rows = []
    def git(folder, *args):
        return subprocess.check_output(["git", "--no-optional-locks", "-C", str(folder), *args], stderr=subprocess.DEVNULL, timeout=8, text=True, encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    for name in REPOSITORIES:
        folder = root / name
        row = {"name": name, "branch": "", "commit": "", "state": "Unavailable"}
        if (folder / ".git").exists():
            try:
                row["branch"] = git(folder, "rev-parse", "--abbrev-ref", "HEAD")
                row["commit"] = git(folder, "rev-parse", "--short", "HEAD")
                row["state"] = "Local changes" if git(folder, "status", "--porcelain") else "Clean"
            except (OSError, subprocess.SubprocessError):
                row["state"] = "Scan failed"
        rows.append(row)
    return {"sampled_at": time.time(), "repositories": rows}
