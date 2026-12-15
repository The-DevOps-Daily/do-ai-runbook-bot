#!/usr/bin/env python3
"""Create the knowledge base and time every step.

Steps: upload runbooks -> create knowledge base (DigitalOcean also creates an
OpenSearch database for it) -> wait for indexing -> read DO's own timestamps
for the database and the indexing job -> first answer through serverless
inference with the knowledge_base_retrieval tool.

An agent on top of the knowledge base was the original plan; agent creation
returned 403 on our account (results/agent-create-403.json, scripts/08-try-agent.py).

Writes results/setup.json (timings and resource IDs, no secrets) and
.state/state.json (IDs, mode 600).
"""
import json
import pathlib
import sys
import time

from lib import (EMBED_MODEL_UUID, PREFIX, REGION, RESULTS, ROOT,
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
    # We passed no database_id, so DigitalOcean created this database for the KB.
    # 07-teardown.py deletes a database only when this flag is set.
    state["database_created_by_setup"] = True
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


def describe():
    """Split the wait into database provisioning and indexing, from DO's own timestamps."""
    job_uuid = state["indexing_job"]["uuid"]
    s, d = do("GET", f"/v2/gen-ai/indexing_jobs/{job_uuid}")
    job = must(s, d, "get indexing job")["job"]
    s, d = do("GET", f"/v2/databases/{state['database_id']}")
    db = must(s, d, "get database")["database"]
    info = {
        "database": {"engine": db["engine"], "size": db["size"], "num_nodes": db["num_nodes"],
                     "storage_size_mib": db.get("storage_size_mib"), "region": db["region"],
                     "created_at": db["created_at"]},
        "indexing_job": {k: job.get(k) for k in ("created_at", "started_at", "finished_at", "status",
                                                 "total_tokens", "total_datasources",
                                                 "completed_datasources")},
    }
    return info, info


def first_answer():
    """One question through serverless inference with the knowledge_base_retrieval tool."""
    import os
    key = os.environ.get("MODEL_ACCESS_KEY") or sys.exit("Set MODEL_ACCESS_KEY")
    st, body, el = http(
        "POST", "https://inference.do-ai.run/v1/chat/completions",
        {"model": "anthropic-claude-5.5-haiku",
         "messages": [{"role": "system", "content": INSTRUCTION},
                      {"role": "user", "content": "Which runbook covers a full disk?"}],
         "tools": [{"type": "knowledge_base_retrieval", "knowledge_base_id": state["kb_uuid"]}],
         "tool_choice": "auto", "max_tokens": 3000},
        {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, timeout=180)
    if st != 200:
        sys.exit(f"first answer failed: HTTP {st} {str(body)[:300]}")
    text = body["choices"][0]["message"]["content"]
    print("  answer:", text[:200].replace("\n", " "))
    return text, {"answer": text, "request_seconds": round(el, 2)}


report["started_at"] = report.get("started_at") or now_iso()
step("upload_runbooks", upload)
step("create_knowledge_base", create_kb)
step("wait_for_indexing", wait_kb)
step("describe", describe)
step("first_answer", first_answer)
report["finished_at"] = now_iso()
report["database_id"] = state.get("database_id")
save()
print("setup done; total", round(sum(s["seconds"] for s in report["steps"]), 1), "s of step time")
