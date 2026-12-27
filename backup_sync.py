"""Uploads the schedule already sent from this Mac to the `state` branch (site.json)."""
import base64, json, os, shutil, subprocess
from pathlib import Path

DIR = Path(__file__).resolve().parent
PUSHED = DIR / "pushed.json"
GH = shutil.which("gh") or "/opt/homebrew/bin/gh"

def gh(env, *args):
    return subprocess.run([GH, *args], env=env, capture_output=True, text=True, timeout=30, check=True).stdout

def publish(cfg, hours_by_date, reminded=()):
    """Keep a short history of hours per date; upload only when something is new."""
    history = json.loads(PUSHED.read_text()) if PUSHED.exists() else {}
    new = {}
    for date, hours in hours_by_date.items():
        seen = history.get(date, [])
        new[date] = seen if hours in seen else (seen + [hours])[-10:]
    old = history.get("reminders", [])
    new["reminders"] = (old + [k for k in reminded if k not in old])[-20:]
    if new == history:
        return
    token = gh(dict(os.environ), "auth", "token", "-u", cfg["github_user"]).strip()
    env = dict(os.environ, GH_TOKEN=token)
    api = f"repos/{cfg['github_repo']}/contents/site.json"
    sha = json.loads(gh(env, "api", f"{api}?ref=state"))["sha"]
    content = base64.b64encode(json.dumps(new, ensure_ascii=False).encode()).decode()
    gh(env, "api", "-X", "PUT", api, "-f", "message=Update site state", "-f", "branch=state",
       "-f", f"content={content}", "-f", f"sha={sha}")
    PUSHED.write_text(json.dumps(new, ensure_ascii=False))

def publish_snapshot(cfg, schedule, name="site_snapshot"):
    """Upload what the site shows now and wake the workflow. Does nothing if unchanged."""
    local = DIR / ("snapshot.json" if name == "site_snapshot" else f"{name}.local.json")
    body = json.dumps(schedule, ensure_ascii=False, sort_keys=True)
    if local.exists() and local.read_text() == body:
        return False
    token = gh(dict(os.environ), "auth", "token", "-u", cfg["github_user"]).strip()
    env = dict(os.environ, GH_TOKEN=token)
    api = f"repos/{cfg['github_repo']}/contents/{name}.json"
    try:
        sha = ["-f", "sha=" + json.loads(gh(env, "api", f"{api}?ref=state"))["sha"]]
    except subprocess.CalledProcessError:
        sha = []  # first upload
    gh(env, "api", "-X", "PUT", api, "-f", "message=Update site snapshot", "-f", "branch=state",
       "-f", "content=" + base64.b64encode(body.encode()).decode(), *sha)
    local.write_text(body)
    gh(env, "workflow", "run", "check.yml", "--repo", cfg["github_repo"])
    return True
