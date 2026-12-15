#!/usr/bin/env python3
"""Delete everything 01-setup.py created and prove it is gone.

Order: agent (only if 08-try-agent.py made one) -> knowledge base -> the
OpenSearch database. Deleting a knowledge base does NOT delete its database,
and the database is the part that bills by the hour, so it is deleted
explicitly, but only when 01-setup.py recorded that DigitalOcean created it
for this knowledge base (database_created_by_setup). A database you passed in
yourself is never touched.

Verification: GET on each deleted resource must return 404, and the list
calls must succeed and not show it. Writes <results>/teardown.json and exits
non-zero if anything is still there.
"""
import json
import sys
import time

from lib import PREFIX, RESULTS, do, load_state, now_iso, save_state

state = load_state()
log = {"started": now_iso(), "deletes": [], "verify": {}}


def delete(what, path):
    s, d = do("DELETE", path)
    log["deletes"].append({"what": what, "status": s, "at": now_iso()})
    print(what, s, "" if s < 300 else str(d)[:200])


if state.get("agent_uuid"):
    delete("agent", f"/v2/gen-ai/agents/{state['agent_uuid']}")
if state.get("kb_uuid"):
    delete("knowledge base", f"/v2/gen-ai/knowledge_bases/{state['kb_uuid']}")
db = state.get("database_id")
if db and state.get("database_created_by_setup"):
    delete("opensearch database", f"/v2/databases/{db}")
elif db:
    print(f"database {db} was not created by 01-setup.py; leaving it alone")
    db = None

checks = {}
if state.get("agent_uuid"):
    checks["agent"] = f"/v2/gen-ai/agents/{state['agent_uuid']}"
if state.get("kb_uuid"):
    checks["knowledge_base"] = f"/v2/gen-ai/knowledge_bases/{state['kb_uuid']}"
if db:
    checks["database"] = f"/v2/databases/{db}"

ok = False
for attempt in range(40):
    gets = {name: do("GET", path)[0] for name, path in checks.items()}
    sa, agents = do("GET", "/v2/gen-ai/agents?per_page=1000")
    sk, kbs = do("GET", "/v2/gen-ai/knowledge_bases?per_page=1000")
    sd, dbs = do("GET", "/v2/databases")
    lists_ok = sa == 200 and sk == 200 and sd == 200
    a = [x["name"] for x in (agents.get("agents") or []) if x["name"].startswith(PREFIX)] if sa == 200 else None
    k = [x["name"] for x in (kbs.get("knowledge_bases") or []) if x["name"].startswith(PREFIX)] if sk == 200 else None
    d = [x["name"] for x in (dbs.get("databases") or []) if x["id"] == db] if sd == 200 else None
    log["verify"] = {"at": now_iso(), "get_status": gets, "list_status": [sa, sk, sd],
                     "agents_with_prefix": a, "knowledge_bases_with_prefix": k,
                     "database_still_listed": d}
    if lists_ok and all(s == 404 for s in gets.values()) and not a and not k and not d:
        ok = True
        break
    time.sleep(15)

log["finished"] = now_iso()
log["all_gone"] = ok
RESULTS.mkdir(exist_ok=True)
(RESULTS / "teardown.json").write_text(json.dumps(log, indent=2))
print(json.dumps(log["verify"], indent=2))
if ok:
    state["torn_down_at"] = log["finished"]
    save_state(state)
    print("all gone")
else:
    sys.exit("SOMETHING IS STILL THERE OR A CHECK FAILED; check by hand")
