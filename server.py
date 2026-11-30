
import os
import re
import time
import hmac
import threading
import json
import urllib.request
from collections import deque
from functools import wraps

from flask import Flask, request, jsonify, send_from_directory, redirect, Response
from flask_cors import CORS
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VEHICLE_DIR = os.path.join(BASE_DIR, "vehicle")

CLIENT_ID = os.getenv(
    "NOVA_GOOGLE_CLIENT_ID",
    "1077780634697-chorl2489hp955pq3ubf48l3o0hiostr.apps.googleusercontent.com",
)
OWNER_SUB = os.getenv("NOVA_OWNER_SUB", "").strip()
OWNER_EMAIL = os.getenv("NOVA_OWNER_EMAIL", "").strip().lower()
RELAY_TOKEN = os.getenv("NOVA_RELAY_TOKEN", "")
ORIGIN = os.getenv(
    "NOVA_ALLOWED_ORIGIN", "https://dangerussxxx.github.io"
).rstrip("/")

CORS(
    app,
    resources={
        r"/camera/.*": {"origins": [ORIGIN]},
        r"/auth/*": {"origins": [ORIGIN]},
        r"/command": {"origins": [ORIGIN]},
        r"/response": {"origins": [ORIGIN]},
        r"/deployment/status": {"origins": [ORIGIN]},
        r"/status": {"origins": [ORIGIN]},
        r"/storage/.*": {"origins": [ORIGIN]},
        r"/maintenance": {"origins": [ORIGIN]},
        r"/repositories/check": {"origins": [ORIGIN]},
    },
    allow_headers=["Authorization", "Content-Type"],
)

command_queue = deque(maxlen=200)
response_queue = deque(maxlen=500)
queue_lock = threading.Lock()
# Volatile health telemetry; a server restart resets these observations.
relay_health = {"last_seen": 0.0, "serial_open": False, "port": None,
                "last_serial_rx": 0.0, "last_command_sent": 0.0,
                "last_error": "", "last_command": ""}



def bearer():
    value = request.headers.get("Authorization", "")
    return value[7:] if value.startswith("Bearer ") else ""


def google_owner():
    token = bearer()
    if not token or not (OWNER_SUB or OWNER_EMAIL):
        return False
    try:
        claims = id_token.verify_oauth2_token(
            token, google_requests.Request(), CLIENT_ID
        )
        if claims.get("iss") not in (
            "accounts.google.com",
            "https://accounts.google.com",
        ):
            return False
        if OWNER_SUB:
            return hmac.compare_digest(
                str(claims.get("sub", "")), OWNER_SUB
            )
        return bool(claims.get("email_verified")) and hmac.compare_digest(
            str(claims.get("email", "")).lower(), OWNER_EMAIL
        )
    except Exception:
        return False


def relay_auth():
    if not RELAY_TOKEN:
        return False

    supplied = request.headers.get("X-NOVA-Relay-Token", "")
    if not supplied:
        supplied = bearer()

    return hmac.compare_digest(supplied, RELAY_TOKEN)


def require(check):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not check():
                return jsonify({"ok": False, "error": "Unauthorized"}), 401
            return fn(*args, **kwargs)
        return wrapper
    return deco


def body(limit):
    if (
        request.content_length is not None
        and request.content_length > limit
    ):
        return None

    data = request.get_data(cache=False)
    if len(data) > limit:
        return None

    try:
        return data.decode("utf-8").strip()
    except UnicodeError:
        return None


PATTERNS = [
    r"(?:led|arduino led) (?:on|off)",
    r"(?:arduino|trainer|both|all) all (?:on|off)",
    r"(?:all|both) (?:on|off)",
    r"trainer led [0-7] (?:on|off)",
    r"trainer led all (?:on|off)",
    r"trainer all (?:on|off)",
    r"(?:trainer|both)? ?blink [0-9]{1,4}",
    r"(?:trainer|both)? ?flash [0-9]{1,4} [0-9]{1,5}",
    r"speed [0-9]{1,5}",
    r"pulse [0-9]{1,5}",
    r"(?:trainer|both|morse|trainer morse|both morse)? ?sos",
    r"morse [A-Z0-9 ]{1,80}",
    r"TRAINER PATTERN (?:KNIGHT(?: RIDER)?|CHASE|REVERSE(?: CHASE)?|CENTER OUT|OUTSIDE IN|ALTERNATE|FILL|WAVE|POLICE|STROBE|[1-5])",
    r"TRAINER PATTERN SPEED (?:[0-9]{2,4})",
    r"(?:trainer )?(?:stop|status|test)",
    r"(?:stop|status|test|help|toggle)",
    r"trainer led [0-7] toggle",
    r"arduino (?:on|off)",
]

REGEX = [
    re.compile(r"^(?:" + pattern + r")$", re.I)
    for pattern in PATTERNS
]


def approved(cmd):
    if not cmd or len(cmd) > 100:
        return False

    if any(ord(c) < 32 or ord(c) > 126 for c in cmd):
        return False

    if not any(pattern.fullmatch(cmd) for pattern in REGEX):
        return False

    # Morse messages are restricted to letters, digits and spaces.
    # This is a text command, never a free-form serial instruction.
    if cmd.lower().startswith("morse "):
        message = cmd[6:]
        return (1 <= len(message) <= 80
                and message == message.strip()
                and re.fullmatch(r"[A-Za-z0-9 ]+", message) is not None)

    parts = cmd.lower().split()

    if "blink" in parts:
        return 1 <= int(parts[-1]) <= 100

    if "flash" in parts:
        n, ms = map(int, parts[-2:])
        return 1 <= n <= 100 and 20 <= ms <= 5000

    if parts[:3] == ["trainer", "pattern", "speed"]:
        return 40 <= int(parts[-1]) <= 2000

    if parts[0] in ("speed", "pulse"):
        return 20 <= int(parts[-1]) <= 5000

    return True


@app.get("/auth/me")
@require(google_owner)
def auth_me():
    return jsonify({"ok": True, "owner": True})


@app.post("/command")
@require(google_owner)
def post_command():
    cmd = body(256)

    if not approved(cmd):
        return jsonify({
            "ok": False,
            "error": "Unsupported command"
        }), 400

    with queue_lock:
        if len(command_queue) >= command_queue.maxlen:
            return jsonify({
                "ok": False,
                "error": "Queue full"
            }), 429

        command_queue.append({
            "command": cmd,
            "timestamp": time.time(),
        })

    return jsonify({"ok": True, "queued": True})


@app.get("/command")
@require(relay_auth)
def get_command():
    with queue_lock:
        cmd = command_queue.popleft()["command"] if command_queue else ""
        if cmd:
            relay_health["last_command_sent"] = time.time()
            relay_health["last_command"] = cmd
        return cmd


@app.post("/response")
@require(relay_auth)
def post_response():
    msg = body(4096)

    if not msg:
        return jsonify({
            "ok": False,
            "error": "Invalid response"
        }), 400

    with queue_lock:
        if len(response_queue) >= response_queue.maxlen:
            return jsonify({
                "ok": False,
                "error": "Queue full"
            }), 429

        response_queue.append({
            "response": msg,
            "timestamp": time.time(),
        })
        relay_health["last_serial_rx"] = time.time()

    return jsonify({"ok": True})


@app.get("/response")
@require(google_owner)
def get_response():
    with queue_lock:
        return (
            response_queue.popleft()["response"]
            if response_queue
            else ""
        )


# A single bounded, owner-requested fetch job; no arbitrary commands.
import uuid
repo_check = {"id": "", "requested_at": 0, "result": None}

@app.post("/repositories/check")
@require(google_owner)
def request_repository_check():
    with queue_lock:
        now = time.time()
        if repo_check["id"] and repo_check["result"] is None and now - repo_check["requested_at"] < 300:
            return jsonify({"id": repo_check["id"]})
        repo_check.update(id=uuid.uuid4().hex, requested_at=now, result=None)
        return jsonify({"id": repo_check["id"]})

maintenance = None
MAINT_NAMES = ("NOVA",)

@app.post("/maintenance")
@require(google_owner)
def maintenance_request():
    global maintenance
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or data.get("confirm") != "YES":
        return jsonify(error="Confirmation required"), 400
    action, name, target = data.get("action"), data.get("name"), data.get("target", "")
    if action not in ("install", "rollback", "restart") or (action != "restart" and name not in MAINT_NAMES):
        return jsonify(error="Invalid action"), 400
    if action == "install" and (not isinstance(target,str) or not re.fullmatch(r"[0-9a-f]{40}",target)):
        return jsonify(error="Invalid target"), 400
    with queue_lock:
        now = time.time()
        if now-relay_health["last_seen"] > 15 or not relay_health.get("maintenance_ready"):
            return jsonify(error="Maintenance relay offline"), 409
        if maintenance and maintenance["state"] in ("pending","running") and (maintenance["state"] == "running" or now < maintenance["expires"]):
            return jsonify(error="Maintenance already pending"), 409
        maintenance = dict(id=uuid.uuid4().hex, action=action, name=name if action != "restart" else "", target=target if action == "install" else "", expires=now+60, state="pending")
        return jsonify(id=maintenance["id"])

storage_job = None
storage_results = {}

def prune_storage_results(now):
    for key in list(storage_results):
        if storage_results[key][0] <= now:
            del storage_results[key]
    while len(storage_results) > 8:
        del storage_results[next(iter(storage_results))]

@app.post('/storage/browse')
@app.post('/storage/transfer')
@require(google_owner)
def storage_browse():
    global storage_job
    data=request.get_json(silent=True) or {}
    parts=data.get('parts') if isinstance(data,dict) else None
    if not isinstance(parts,list) or not 1<=len(parts)<=20 or any(not isinstance(x,str) or len(x)>255 for x in parts): return jsonify(error='Invalid folder'),400
    op=data.get('op','browse')
    if op not in ('browse','read','upload','delete'): return jsonify(error='Invalid operation'),400
    encoded=data.get('data','') if op=='upload' else ''
    if not isinstance(encoded,str) or len(encoded)>11184812: return jsonify(error='File exceeds 8 MiB limit'),413
    with queue_lock:
        now=time.time()
        if storage_job and storage_job['result'] is None and now<storage_job['expires']: return jsonify(error='Storage busy'),409
        prune_storage_results(now)
        storage_job=dict(id=uuid.uuid4().hex,parts=parts,op=op,data=encoded,expires=now+120,result=None)
        return jsonify(id=storage_job['id'])
@app.get('/storage/result/<job_id>')
@require(google_owner)
def storage_result(job_id):
    with queue_lock:
        now=time.time()
        prune_storage_results(now)
        if job_id in storage_results:
            result=storage_results[job_id][1]
        elif storage_job and storage_job['id']==job_id and now<storage_job['expires']:
            result=storage_job['result']
        else:
            return jsonify(error='Request expired'),404
        response=jsonify(result=result)
        response.headers['Cache-Control']='no-store'
        return response

@app.post("/relay/heartbeat")
@require(relay_auth)
def relay_heartbeat():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "error": "Invalid heartbeat"}), 400
    snapshot = payload.get("repository_status")
    clean_snapshot = None
    if isinstance(snapshot, dict) and isinstance(snapshot.get("repositories"), list):
        rows = []
        for row in snapshot["repositories"][:20]:
            if isinstance(row, dict) and row.get("name") == "NOVA":
                rows.append({key: str(row.get(key, ""))[:100] for key in ("name", "branch", "commit", "state", "remote_commit", "remote_state", "ahead", "behind")})
        stamp = snapshot.get("sampled_at")
        if isinstance(stamp, (int, float)) and 0 < stamp <= time.time() + 300:
            clean_snapshot = {"sampled_at": stamp, "repositories": rows}
    health = payload.get("system_health")
    clean_health = None
    if isinstance(health, dict):
        stamp = health.get("sampled_at")
        if type(stamp) in (int, float) and 0 < stamp <= time.time() + 300:
            clean_health = {"sampled_at": stamp}
            for key in ("cpu_percent", "ram_total_mb", "ram_available_mb", "disk_total_gb", "disk_free_gb", "disk_active_percent", "uptime_seconds", "python_count"):
                value = health.get(key)
                if type(value) in (int, float) and 0 <= value <= 1e12:
                    clean_health[key] = value
            if health.get("error"):
                clean_health["error"] = "System health sample unavailable"
    with queue_lock:
        report=payload.get('storage_report')
        if storage_job and time.time()<storage_job['expires'] and isinstance(report,dict) and report.get('id')==storage_job['id'] and storage_job['result'] is None:
            result=report.get('result')
            if isinstance(result,dict):
                storage_job['result']=result
                storage_results[storage_job['id']]=(time.time()+180,result)
                prune_storage_results(time.time())
        storage_task=dict(storage_job) if storage_job and storage_job['result'] is None and time.time()<storage_job['expires'] else None
        relay_health["maintenance_ready"] = payload.get("maintenance_ready") is True
        report = payload.get("maintenance_report")
        if maintenance and isinstance(report,dict) and report.get("id") == maintenance["id"] and report.get("state") in ("running","done","failed") and maintenance["state"] in ("pending","running"):
            maintenance.update(state=report["state"], message=str(report.get("message",""))[:250])
        if maintenance and maintenance["state"] == "pending" and time.time() > maintenance["expires"]:
            maintenance.update(state="failed", message="Request expired")
        task = dict(maintenance) if maintenance and maintenance["state"] == "pending" and relay_health["maintenance_ready"] else None
        relay_health["system_health"] = clean_health
        if clean_snapshot and repo_check["id"] and snapshot.get("check_id") == repo_check["id"]:
            repo_check["result"] = clean_snapshot
        relay_health["repository_status"] = clean_snapshot
        relay_health["last_seen"] = time.time()
        relay_health["serial_open"] = payload.get("serial_open") is True
        relay_health["port"] = "COM9" if payload.get("port") == "COM9" else None
        relay_health["last_error"] = str(payload.get("error", ""))[:160]
        job = repo_check["id"] if repo_check["result"] is None and time.time() - repo_check["requested_at"] < 300 else ""
    return jsonify({"ok": True, "repo_check_id": job, "maintenance_job": task, "storage_job": storage_task})


@app.get("/status")
@require(google_owner)
def status():
    now = time.time()
    with queue_lock:
        last_seen = relay_health["last_seen"]
        relay_online = bool(last_seen and now - last_seen < 15)
        return jsonify({
            "ok": True,
            "server_time": now,
            "commands_pending": len(command_queue),
            "responses_pending": len(response_queue),
            "relay": {
                "online": relay_online,
                "age_seconds": round(now - last_seen, 1) if last_seen else None,
                "serial_open": bool(relay_online and relay_health["serial_open"]),
                "port": relay_health["port"] if relay_online else None,
                "last_error": relay_health["last_error"] if relay_online else "",
                "last_serial_rx": relay_health["last_serial_rx"],
                "last_command_sent": relay_health["last_command_sent"],
            },
            "repository_status": relay_health.get("repository_status") if last_seen and now - last_seen < 45 else None,
            "repo_check": dict(repo_check),
            "maintenance": dict(maintenance) if maintenance else None,
            "maintenance_ready": relay_online and relay_health.get("maintenance_ready",False),
            "system_health": relay_health.get("system_health") if relay_online else None,
            "vehicle_interface": True,
        })


@app.get("/deployment/status")
@require(google_owner)
def deployment_status():
    def fetch(url, token=None):
        headers = {"User-Agent": "NOVA-Deployment-Status", "Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=6) as response:
            return json.loads(response.read(262144))
    github = {"status": "Unavailable"}
    try:
        data = fetch("https://api.github.com/repos/DangeRussXXX/NOVA/commits/main")
        github = {"status": "Online", "commit": data["sha"], "updated": data["commit"]["committer"]["date"]}
    except Exception:
        pass
    render = {"status": "Online", "commit": os.getenv("RENDER_GIT_COMMIT", ""), "deployment": "API not configured"}
    token = os.getenv("NOVA_RENDER_API_KEY", "")
    service = os.getenv("RENDER_SERVICE_ID", "") or os.getenv("NOVA_RENDER_SERVICE_ID", "")
    if token and re.fullmatch(r"srv-[a-zA-Z0-9]+", service):
        try:
            data = fetch("https://api.render.com/v1/services/" + service + "/deploys?limit=1", token)
            deploy = data[0]["deploy"]
            render.update(deployment=deploy.get("status", "Unknown"), updated=deploy.get("updatedAt", ""), latest_commit=(deploy.get("commit") or {}).get("id", ""))
        except Exception:
            render["deployment"] = "API unavailable"
    return jsonify({"github": github, "render": render, "sampled_at": time.time()})


@app.get("/health")
def health():
    return jsonify({"ok": True, "service": "NOVA"})


@app.get("/vehicle")
def vehicle_redirect():
    return redirect("/vehicle/nova-vehicle.html")


@app.get("/vehicle/")
def vehicle_home():
    return send_from_directory(
        VEHICLE_DIR, "nova-vehicle.html"
    )


@app.get("/vehicle/<path:filename>")
def vehicle_files(filename):
    return send_from_directory(VEHICLE_DIR, filename)


# External camera: short-lived viewer lease and latest frame only.
camera_lock = threading.Lock()
camera_state = {"until": 0.0, "frame": None, "received": 0.0}

@app.get("/camera/lease")
@require(relay_auth)
def camera_lease():
    with camera_lock:
        return jsonify(active=time.monotonic() < camera_state["until"])

@app.post("/camera/frame")
@require(relay_auth)
def camera_upload():
    limit = 512 * 1024
    if request.mimetype != "image/jpeg" or (request.content_length is not None and request.content_length > limit):
        return jsonify(ok=False), 400
    data = request.stream.read(limit + 1)
    if len(data) > limit or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        return jsonify(ok=False), 400
    with camera_lock:
        if time.monotonic() < camera_state["until"]:
            camera_state.update(frame=data, received=time.monotonic())
    return jsonify(ok=True)

@app.get("/camera/frame")
@require(google_owner)
def camera_view():
    with camera_lock:
        now = time.monotonic()
        if now >= camera_state["until"]:
            camera_state.update(frame=None, received=0.0)
        camera_state["until"] = now + 10
        frame = camera_state["frame"] if now - camera_state["received"] < 5 else None
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    return Response(frame or b"", status=200 if frame else 204,
                    mimetype="image/jpeg", headers=headers)

@app.post("/camera/stop")
@require(google_owner)
def camera_stop():
    with camera_lock:
        camera_state.update(until=0.0, frame=None, received=0.0)
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "10000")),
    )
