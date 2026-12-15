"""Small helpers shared by the scripts. Standard library only.

The DigitalOcean token is read from the DIGITALOCEAN_TOKEN environment variable
and never passed on a command line.
"""
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
STATE = ROOT / ".state" / "state.json"
# Published evidence is in results/. New runs go to results-local/ unless RESULTS_DIR says otherwise,
# so a fresh checkout never mixes its runs with ours. To re-score ours: RESULTS_DIR=results.
RESULTS = ROOT / os.environ.get("RESULTS_DIR", "results-local")
API = "https://api.digitalocean.com"

PREFIX = "dd-lab-"
REGION = "tor1"
# Claude Haiku 5.5 on DigitalOcean, $0.10 / $0.50 per 1M tokens (pricing page, Dec 2026)
CHAT_MODEL_UUID = "c64c95f5-c369-11f1-aee4-4e013e2ddde4"
# BGE-M3 embeddings, $0.02 per 1M tokens
EMBED_MODEL_UUID = "78836a83-26d0-11f1-b074-4e013e2ddde4"


def token():
    t = os.environ.get("DIGITALOCEAN_TOKEN")
    if not t:
        sys.exit("Set DIGITALOCEAN_TOKEN (a token with the GenAI scope) in the environment.")
    return t


def http(method, url, body=None, headers=None, timeout=120, raw=None):
    """Return (status, parsed_json_or_text, elapsed_seconds)."""
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            text = r.read().decode()
            status = r.status
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        status = e.code
    elapsed = time.monotonic() - t0
    try:
        return status, json.loads(text) if text else {}, elapsed
    except json.JSONDecodeError:
        return status, text, elapsed


def do(method, path, body=None):
    status, data, _ = http(
        method,
        API + path,
        body,
        {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"},
    )
    return status, data


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(state):
    STATE.parent.mkdir(mode=0o700, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(STATE)


def sha256_files(paths):
    h = hashlib.sha256()
    for p in sorted(str(p) for p in paths):
        h.update(p.encode())
        h.update(pathlib.Path(p).read_bytes())
    return h.hexdigest()[:16]


def run_stamp():
    """The stamp 02-ask.py writes: questions, instruction and the runner itself."""
    return sha256_files([ROOT / "questions" / "questions.json",
                         ROOT / "config" / "agent-instruction.txt",
                         ROOT / "scripts" / "02-ask.py"])


def check_stamp(runs):
    stamps = {r["stamp"] for r in runs}
    if len(stamps) != 1:
        sys.exit(f"runs hold {len(stamps)} stamps; refusing to mix runs")
    stamp = next(iter(stamps))
    if stamp != run_stamp():
        print(f"warning: runs were stamped {stamp}, current inputs hash to {run_stamp()} "
              "(the inputs changed, or the repo sits at a different path)", file=sys.stderr)
    return stamp


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
