#!/usr/bin/env python3
"""Re-check the knowledge base error rate some time after the scored run.

In the scored run, 128 of 251 knowledge_base_retrieval tool calls failed with
"Knowledge base is temporarily unavailable", while 100 of 100 direct calls to
the retrieve endpoint succeeded. This script asks each question once more
through the tool, and right after each one calls the retrieve endpoint
directly with the same query the model used, so both paths are compared in the
same minute.

Usage: python3 03-recheck-tool.py <label>
Writes results/recheck-<label>.jsonl. Answers are not scored.
"""
import json
import os
import sys
import time

from lib import RESULTS, ROOT, http, load_state, now_iso, token

label = sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: 03-recheck-tool.py <label>")
OUT = RESULTS / f"recheck-{label}.jsonl"
if OUT.exists():
    sys.exit(f"{OUT} exists")
state = load_state()
KB = state["kb_uuid"]
key = os.environ.get("MODEL_ACCESS_KEY") or sys.exit("Set MODEL_ACCESS_KEY")
INSTRUCTION = (ROOT / "config" / "agent-instruction.txt").read_text().strip()
questions = json.loads((ROOT / "questions" / "questions.json").read_text())["questions"]

for q in questions:
    started = now_iso()
    st, body, el = http("POST", "https://inference.do-ai.run/v1/chat/completions", {
        "model": "anthropic-claude-5.5-haiku",
        "messages": [{"role": "system", "content": INSTRUCTION},
                     {"role": "user", "content": q["question"]}],
        "tools": [{"type": "knowledge_base_retrieval", "knowledge_base_id": KB}],
        "tool_choice": "auto", "max_tokens": 3000,
    }, {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, timeout=180)
    calls = []
    if st == 200:
        for a in body["choices"][0]["message"].get("annotations") or []:
            tu = a.get("tool_use") or {}
            if a.get("type") == "tool_use":
                calls.append({"status": tu.get("status"), "error": (tu.get("error") or "")[:200],
                              "arguments": tu.get("arguments")})
    # Same query, direct retrieve endpoint, same minute.
    direct = []
    for c in calls[:2]:
        try:
            query = json.loads(c["arguments"] or "{}").get("query") or q["question"]
        except json.JSONDecodeError:
            query = q["question"]
        st2, b2, el2 = http("POST", f"https://kbaas.do-ai.run/v1/{KB}/retrieve",
                            {"query": query, "num_results": 5},
                            {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
        direct.append({"status": st2, "results": len((b2 or {}).get("results") or []) if st2 == 200 else 0,
                       "ms": round(el2 * 1000, 1)})
    rec = {"label": label, "qid": q["id"], "started": started, "status": st,
           "latency_ms": round(el * 1000, 1), "tool_calls": calls, "direct_retrieve": direct}
    with open(OUT, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(q["id"], st, f"tool {sum(c['status'] == 'completed' for c in calls)}/{len(calls)} ok",
          f"direct {sum(d['status'] == 200 for d in direct)}/{len(direct)} ok", flush=True)
    time.sleep(1)
