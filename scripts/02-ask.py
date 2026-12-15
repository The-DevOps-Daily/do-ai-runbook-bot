#!/usr/bin/env python3
"""Ask the 20 questions N rounds, two ways, and record every answer.

Usage: python3 02-ask.py [rounds]   (default 5)

Variant "kb-tool": one Serverless Inference call with the knowledge_base_retrieval
tool. The model decides what to search for and how many results to fetch.

Variant "diy": the client calls the knowledge base retrieve endpoint itself
(num_results=3), puts the chunks in the system prompt, then makes one plain
chat completion. Same model, same instruction.

Each round asks all 20 questions in a seeded shuffled order; for each question
both variants run back to back, alternating which goes first. Latency is the
wall-clock time of the successful request(s). A 429 or 5xx HTTP status is
recorded as a refused attempt and retried after a pause; its time is never
counted as latency. A knowledge base error inside a successful response is
recorded as kb_errors and kept, because that is what the user sees.

Output: results/runs.jsonl, stamped with a hash of the questions, the
instruction and this script. Refuses to append to a file with another stamp.
"""
import fcntl
import json
import os
import random
import sys
import time

from lib import RESULTS, ROOT, http, load_state, now_iso, sha256_files, token

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5
SEED = 20261218
MODEL = "anthropic-claude-5.5-haiku"
MAX_TOKENS = 3000  # 1200 truncated 2 of the first 18 answers: reasoning tokens count against it
DIY_RESULTS = 3
INFERENCE = "https://inference.do-ai.run/v1/chat/completions"
OUT = RESULTS / "runs.jsonl"
LOCK = RESULTS / ".runs.lock"

state = load_state()
KB = state["kb_uuid"]
RETRIEVE = f"https://kbaas.do-ai.run/v1/{KB}/retrieve"
MODEL_KEY = os.environ.get("MODEL_ACCESS_KEY") or sys.exit("Set MODEL_ACCESS_KEY")
INSTRUCTION = (ROOT / "config" / "agent-instruction.txt").read_text().strip()
questions = json.loads((ROOT / "questions" / "questions.json").read_text())["questions"]
stamp = sha256_files([ROOT / "questions" / "questions.json",
                      ROOT / "config" / "agent-instruction.txt",
                      ROOT / "scripts" / "02-ask.py"])
inf_headers = {"Authorization": f"Bearer {MODEL_KEY}", "Content-Type": "application/json"}
kb_headers = {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"}


def call(url, body, headers, refused):
    """POST with retries on 429/5xx. Returns (status, body, seconds of the good attempt)."""
    for attempt in range(6):
        st, data, el = http("POST", url, body, headers, timeout=180)
        if st == 200:
            return st, data, el
        refused.append({"url": url.split("/v1/")[0], "status": st, "seconds": round(el, 3),
                        "body": str(data)[:300]})
        if st not in (429, 500, 502, 503, 504, 529):
            return st, data, el
        time.sleep(5 * (attempt + 1))
    return st, data, el


def kb_tool(q, refused):
    st, body, el = call(INFERENCE, {
        "model": MODEL,
        "messages": [{"role": "system", "content": INSTRUCTION},
                     {"role": "user", "content": q["question"]}],
        "tools": [{"type": "knowledge_base_retrieval", "knowledge_base_id": KB}],
        "tool_choice": "auto",
        "max_tokens": MAX_TOKENS,
    }, inf_headers, refused)
    rec = {"status": st}
    if st != 200:
        return rec
    msg = body["choices"][0]["message"]
    calls, files, errors = [], [], []
    for a in msg.get("annotations") or []:
        if a.get("type") != "tool_use":
            continue
        tu = a.get("tool_use") or {}
        try:
            args = json.loads(tu.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {"raw": tu.get("arguments")}
        out = tu.get("output") or ""
        try:
            out_j = json.loads(out)
        except (json.JSONDecodeError, TypeError):
            out_j = None
        results = (out_j or {}).get("results") if isinstance(out_j, dict) else None
        if results is None or tu.get("status") != "completed":
            raw = {k: v for k, v in tu.items() if k != "output"}
            raw["output_head"] = str(out)[:300]
            errors.append(raw)
        if results:
            files += [((r.get("metadata") or {}).get("item_name")) for r in results]
        calls.append({"query": args.get("query"), "num_results": args.get("num_results"),
                      "status": tu.get("status"), "results": len(results or [])})
    rec.update({
        "latency_ms": round(el * 1000, 1),
        "answer": msg.get("content"),
        "finish_reason": body["choices"][0].get("finish_reason"),
        "usage": body.get("usage"),
        "tool_calls": calls,
        "kb_errors": errors,
        "retrieved": [{"filename": f} for f in files],
    })
    return rec


def diy(q, refused):
    st, kb, el_r = call(RETRIEVE, {"query": q["question"], "num_results": DIY_RESULTS},
                        kb_headers, refused)
    if st != 200:
        return {"status": st, "stage": "retrieve"}
    chunks = kb.get("results") or []
    context = "\n\n".join(f"--- {c.get('filename')} ---\n{c.get('text_content', '')}" for c in chunks)
    system = (INSTRUCTION + "\n\nThe runbook excerpts retrieved from the knowledge base for this "
              "question are below.\n\n" + context)
    st, body, el_c = call(INFERENCE, {
        "model": MODEL,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": q["question"]}],
        "max_tokens": MAX_TOKENS,
    }, inf_headers, refused)
    if st != 200:
        return {"status": st, "stage": "chat"}
    return {
        "status": 200,
        "latency_ms": round((el_r + el_c) * 1000, 1),
        "retrieve_ms": round(el_r * 1000, 1),
        "chat_ms": round(el_c * 1000, 1),
        "answer": body["choices"][0]["message"].get("content"),
        "finish_reason": body["choices"][0].get("finish_reason"),
        "usage": body.get("usage"),
        "kb_errors": [],
        "retrieved": [{"filename": c.get("filename"), "score": c.get("score")} for c in chunks],
    }


RESULTS.mkdir(exist_ok=True)
lock = open(LOCK, "w")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    sys.exit("another runner holds the lock")

done = set()
if OUT.exists():
    for line in OUT.read_text().splitlines():
        r = json.loads(line)
        if r["stamp"] != stamp:
            sys.exit(f"{OUT} has stamp {r['stamp']}, this run is {stamp}; move the old file away")
        done.add((r["round"], r["qid"], r["variant"]))

rng = random.Random(SEED)
for rnd in range(1, ROUNDS + 1):
    order = questions[:]
    rng.shuffle(order)
    for i, q in enumerate(order):
        variants = [("kb-tool", kb_tool), ("diy", diy)]
        if (rnd + i) % 2:
            variants.reverse()
        for name, fn in variants:
            if (rnd, q["id"], name) in done:
                continue
            refused = []
            started = now_iso()
            rec = {"stamp": stamp, "round": rnd, "qid": q["id"], "variant": name,
                   "started": started, "model": MODEL}
            rec.update(fn(q, refused))
            rec["refused_attempts"] = refused
            with open(OUT, "a") as f:
                f.write(json.dumps(rec) + "\n")
            u = rec.get("usage") or {}
            print(f"r{rnd} {q['id']} {name:7} {rec['status']} {rec.get('latency_ms')}ms "
                  f"in={u.get('prompt_tokens')} out={u.get('completion_tokens')} "
                  f"calls={len(rec.get('tool_calls') or [])} kb_err={len(rec.get('kb_errors') or [])} "
                  f"refused={len(refused)}", flush=True)
            time.sleep(1)
print("done")
