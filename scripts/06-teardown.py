#!/usr/bin/env python3
"""Delete everything 01-setup.py created and prove it is gone with list calls.

Order: agent access key -> agent -> knowledge base -> the OpenSearch database.
Deleting a knowledge base does NOT delete its OpenSearch database, and the
database is the part that bills by the hour, so it is deleted explicitly.

Writes results/teardown.json.
"""
import json
import time

from lib import PREFIX, RESULTS, do, load_state, now_iso, save_state

state = load_state()
log = {"started": now_iso(), "deletes": [], "verify": {}}


def delete(what, path):
    s, d = do("DELETE", path)
    log["deletes"].append({"what": what, "status": s, "at": now_iso()})
    print(what, s, "" if s < 300 else str(d)[:200])


if state.get("agent_key_uuid") and state.get("agent_uuid"):
    delete("agent access key", f"/v2/gen-ai/agents/{state['agent_uuid']}/api_keys/{state['agent_key_uuid']}")
if state.get("agent_uuid"):
    delete("agent", f"/v2/gen-ai/agents/{state['agent_uuid']}")
if state.get("kb_uuid"):
    delete("knowledge base", f"/v2/gen-ai/knowledge_bases/{state['kb_uuid']}")
if state.get("database_id"):
    delete("opensearch database", f"/v2/databases/{state['database_id']}")

# Verify with list calls. Deletes can take a moment to show up.
for attempt in range(20):
    _, agents = do("GET", "/v2/gen-ai/agents?per_page=200")
    _, kbs = do("GET", "/v2/gen-ai/knowledge_bases?per_page=200")
    _, dbs = do("GET", "/v2/databases")
    a = [x["name"] for x in agents.get("agents") or [] if x["name"].startswith(PREFIX)]
    k = [x["name"] for x in kbs.get("knowledge_bases") or [] if x["name"].startswith(PREFIX)]
    d = [x["name"] for x in dbs.get("databases") or [] if x["id"] == state.get("database_id")]
    log["verify"] = {"at": now_iso(), "agents_with_prefix": a, "knowledge_bases_with_prefix": k,
                     "database_still_listed": d,
                     "all_agents": len(agents.get("agents") or []),
                     "all_knowledge_bases": len(kbs.get("knowledge_bases") or []),
                     "all_databases": len(dbs.get("databases") or [])}
    if not a and not k and not d:
        break
    time.sleep(15)

log["finished"] = now_iso()
RESULTS.mkdir(exist_ok=True)
(RESULTS / "teardown.json").write_text(json.dumps(log, indent=2))
print(json.dumps(log["verify"], indent=2))
if not (log["verify"]["agents_with_prefix"] or log["verify"]["knowledge_bases_with_prefix"]
        or log["verify"]["database_still_listed"]):
    state.pop("agent_key", None)
    state["torn_down_at"] = log["finished"]
    save_state(state)
    print("all gone")
else:
    print("SOMETHING IS STILL THERE, check by hand")
