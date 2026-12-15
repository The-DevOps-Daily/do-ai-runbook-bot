#!/usr/bin/env python3
"""Create the knowledge base and the agent, and time every step.

Steps: upload runbooks -> create knowledge base (DigitalOcean also creates an
OpenSearch database for it) -> wait for indexing -> create agent -> wait for
the agent endpoint -> create an endpoint access key -> first answer.

Writes results/setup.json (timings and resource IDs, no secrets) and
.state/state.json (IDs and the agent key, mode 600).
"""
import json
import pathlib
import sys
import time

from lib import (CHAT_MODEL_UUID, EMBED_MODEL_UUID, PREFIX, REGION, RESULTS, ROOT,
                 do, http, load_state, now_iso, save_state)

PROJECT_ID = sys.argv[1] if len(sys.argv) > 1 else None
RUNBOOKS = sorted((ROOT / "runbooks").glob("*.md"))
INSTRUCTION = (ROOT / "config" / "agent-instruction.txt").read_text().strip()
OUT = RESULTS / "setup.json"
POLL = 10

state = load_state()
report = json.loads(OUT.read_text()) if OUT.exists() else {"steps": [], "polls": []}


def step(name, fn):
    if any(s["name"] == name and s.get("ok") for s in report["steps"]):
        print(f"skip {name} (done)")
        return None
    t0 = time.time()
    print(f"{now_iso()} {name} ...", flush=True)
    result, extra = fn()
    t1 = time.time()
    rec = {"name": name, "started": t0, "ended": t1, "seconds": round(t1 - t0, 1), "ok": True}
    rec.update(extra or {})
    report["steps"].append(rec)
    save()
    print(f"  {rec['seconds']}s", flush=True)
    return result


def save():
    RESULTS.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2))
    save_state(state)


def must(status, data, what):
    if status >= 300:
        save()
        sys.exit(f"{what} failed: HTTP {status} {json.dumps(data)[:800]}")
    return data


def upload():
    files = [{"file_name": p.name, "file_size": str(p.stat().st_size)} for p in RUNBOOKS]
    s, d = do("POST", "/v2/gen-ai/knowledge_bases/data_sources/file_upload_presigned_urls",
              {"files": files})
    d = must(s, d, "presigned urls")
    uploads = []
    for u in d["uploads"]:
        p = ROOT / "runbooks" / u["original_file_name"]
        st, body, _ = http("PUT", u["presigned_url"], raw=p.read_bytes(),
                           headers={"Content-Type": "text/markdown"})
        if st >= 300:
            sys.exit(f"upload {p.name} failed: HTTP {st} {str(body)[:300]}")
        uploads.append({"original_file_name": p.name, "size_in_bytes": str(p.stat().st_size),
                        "stored_object_key": u["object_key"]})
    state["uploads"] = uploads
    return uploads, {"files": len(uploads), "bytes": sum(p.stat().st_size for p in RUNBOOKS)}


def create_kb():
    body = {
        "name": f"{PREFIX}runbooks",
        "embedding_model_uuid": EMBED_MODEL_UUID,
        "region": REGION,
        "tags": ["dd-lab"],
        "datasources": [{"file_upload_data_source": u} for u in state["uploads"]],
    }
    if PROJECT_ID:
        body["project_id"] = PROJECT_ID
    s, d = do("POST", "/v2/gen-ai/knowledge_bases", body)
    d = must(s, d, "create knowledge base")
    kb = d["knowledge_base"]
    state["kb_uuid"] = kb["uuid"]
    state["database_id"] = kb.get("database_id")
    return kb, {"kb_uuid": kb["uuid"], "database_id": kb.get("database_id")}


def wait_kb():
    started_job = False
    deadline = time.time() + 60 * 60
    while time.time() < deadline:
        s, d = do("GET", f"/v2/gen-ai/knowledge_bases/{state['kb_uuid']}")
        d = must(s, d, "get knowledge base")
        kb = d.get("knowledge_base", {})
        job = kb.get("last_indexing_job") or {}
        state["database_id"] = kb.get("database_id") or state.get("database_id")
        poll = {"t": time.time(), "database_status": d.get("database_status"),
                "job_status": job.get("status"), "job_phase": job.get("phase"),
                "job_uuid": job.get("uuid"), "job_tokens": job.get("total_tokens")}
        report["polls"].append(poll)
        save()
        print(f"  {now_iso()} db={poll['database_status']} job={poll['job_status']} "
              f"phase={poll['job_phase']} tokens={poll['job_tokens']}", flush=True)
        if job.get("status") in ("INDEX_JOB_STATUS_COMPLETED", "INDEX_JOB_STATUS_NO_CHANGES"):
            state["indexing_job"] = job
            return job, {"indexing_job_uuid": job.get("uuid"), "total_tokens": job.get("total_tokens"),
                         "job_started_by_script": started_job}
        if job.get("status") in ("INDEX_JOB_STATUS_FAILED", "INDEX_JOB_STATUS_CANCELLED",
                                 "INDEX_JOB_STATUS_PARTIAL"):
            state["indexing_job"] = job
            save()
            sys.exit(f"indexing ended with {job.get('status')}: {json.dumps(job)[:800]}")
        # If the database is online and no job ever started, start one.
        if (not job and not started_job and d.get("database_status") == "ONLINE"):
            s2, d2 = do("POST", "/v2/gen-ai/indexing_jobs",
                        {"knowledge_base_uuid": state["kb_uuid"]})
            must(s2, d2, "start indexing job")
            started_job = True
        time.sleep(POLL)
    sys.exit("knowledge base not ready after 60 minutes")


def create_agent():
    body = {
        "name": f"{PREFIX}runbook-bot",
        "model_uuid": CHAT_MODEL_UUID,
        "instruction": INSTRUCTION,
        "description": "Runbook Q&A bot for a fictional service (DevOps Daily lab)",
        "region": REGION,
        "tags": ["dd-lab"],
        "knowledge_base_uuid": [state["kb_uuid"]],
    }
    if PROJECT_ID:
        body["project_id"] = PROJECT_ID
    s, d = do("POST", "/v2/gen-ai/agents", body)
    d = must(s, d, "create agent")
    a = d["agent"]
    state["agent_uuid"] = a["uuid"]
    return a, {"agent_uuid": a["uuid"]}


def wait_agent():
    deadline = time.time() + 30 * 60
    while time.time() < deadline:
        s, d = do("GET", f"/v2/gen-ai/agents/{state['agent_uuid']}")
        a = must(s, d, "get agent")["agent"]
        dep = a.get("deployment") or {}
        report["polls"].append({"t": time.time(), "agent_status": dep.get("status")})
        save()
        print(f"  {now_iso()} agent={dep.get('status')}", flush=True)
        if dep.get("status") == "STATUS_RUNNING" and dep.get("url"):
            state["agent_url"] = dep["url"]
            settings = {k: a.get(k) for k in ("k", "max_tokens", "temperature", "top_p",
                                               "retrieval_method", "provide_citations",
                                               "reasoning_effort", "region")}
            settings["model"] = (a.get("model") or {}).get("name")
            state["agent_settings"] = settings
            return a, {"agent_settings": settings}
        if dep.get("status") == "STATUS_FAILED":
            sys.exit(f"agent deployment failed: {json.dumps(dep)[:500]}")
        time.sleep(POLL)
    sys.exit("agent not running after 30 minutes")


def create_key():
    s, d = do("POST", f"/v2/gen-ai/agents/{state['agent_uuid']}/api_keys",
              {"agent_uuid": state["agent_uuid"], "name": f"{PREFIX}runbook-bot-key"})
    info = must(s, d, "create agent key")["api_key_info"]
    state["agent_key"] = info["secret_key"]
    state["agent_key_uuid"] = info["uuid"]
    return info["uuid"], {"agent_key_uuid": info["uuid"]}


def first_answer():
    # The endpoint can return errors for a short while after it reports RUNNING.
    attempts = []
    for i in range(30):
        st, body, el = http(
            "POST", state["agent_url"].rstrip("/") + "/api/v1/chat/completions",
            {"messages": [{"role": "user", "content": "Which runbook covers a full disk?"}],
             "stream": False, "include_retrieval_info": True},
            {"Authorization": f"Bearer {state['agent_key']}", "Content-Type": "application/json"})
        attempts.append({"status": st, "seconds": round(el, 2)})
        if st == 200:
            text = body["choices"][0]["message"]["content"]
            print("  answer:", text[:200].replace("\n", " "))
            return text, {"attempts": attempts, "answer": text}
        print(f"  HTTP {st}: {str(body)[:200]}")
        time.sleep(10)
    sys.exit("no answer after 30 attempts")


report["started_at"] = report.get("started_at") or now_iso()
step("upload_runbooks", upload)
step("create_knowledge_base", create_kb)
step("wait_for_indexing", wait_kb)
step("create_agent", create_agent)
step("wait_for_agent_endpoint", wait_agent)
step("create_access_key", create_key)
step("first_answer", first_answer)
report["finished_at"] = now_iso()
report["database_id"] = state.get("database_id")
save()
print("setup done; total", round(sum(s["seconds"] for s in report["steps"]), 1), "s of step time")
