"""Local Git telemetry and explicitly requested fetch-only update checks."""
import os
import subprocess
import time
from pathlib import Path

REPOSITORIES = ("DangeRussZone", "DangerussZone002", "NOVA", "Residential-Wiring-Sim-V002", "residential-wiring-simulator", "WAVE-JTED")

def collect_repositories(fetch=False):
    root = Path(os.getenv("NOVA_REPO_ROOT", str(Path(__file__).resolve().parent.parent)))
    rows = []
    def git(folder, *args, timeout=8):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
        return subprocess.check_output(["git", "--no-optional-locks", "-C", str(folder), *args], stderr=subprocess.DEVNULL, timeout=timeout, text=True, encoding="utf-8", errors="replace", env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    for name in REPOSITORIES:
        folder = root / name
        row = {"name": name, "branch": "", "commit": "", "state": "Unavailable", "remote_state": "Unknown"}
        if (folder / ".git").exists():
            try:
                row["branch"] = git(folder, "rev-parse", "--abbrev-ref", "HEAD")
                row["commit"] = git(folder, "rev-parse", "--short", "HEAD")
                row["state"] = "Local changes" if git(folder, "status", "--porcelain") else "Clean"
                if fetch:
                    try:
                        git(folder, "fetch", "--no-tags", "--no-recurse-submodules", "origin", timeout=25)
                        row["remote_commit"] = git(folder, "rev-parse", "--short", "@{upstream}")
                        ahead, behind = map(int, git(folder, "rev-list", "--left-right", "--count", "HEAD...@{upstream}").split())
                        row.update(ahead=ahead, behind=behind, remote_state="Diverged" if ahead and behind else "Updates available" if behind else "Local ahead" if ahead else "Up to date")
                    except (OSError, subprocess.SubprocessError, ValueError):
                        row["remote_state"] = "Check failed"
            except (OSError, subprocess.SubprocessError):
                row["state"] = "Scan failed"
        rows.append(row)
    return {"sampled_at": time.time(), "repositories": rows}
