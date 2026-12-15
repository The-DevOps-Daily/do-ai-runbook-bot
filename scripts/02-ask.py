#!/usr/bin/env python3
"""Ask the 20 questions N rounds against the agent endpoint and record every answer.

Usage: python3 02-ask.py [rounds]   (default 5)

Each round asks all 20 questions in a seeded shuffled order, one at a time.
Latency is wall-clock time of one successful non-streaming request.
A 429 or 5xx is recorded as a refused attempt and retried after a pause; its time
is never counted as latency.

Output: results/runs.jsonl, one line per answered question, each stamped with a
hash of the questions, the agent instruction and this script. The script refuses
to append to a file that holds a different stamp.
"""
import fcntl
import json
import random
import sys
import time

from lib import RESULTS, ROOT, http, load_state, now_iso, sha256_files

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 5
SEED = 20261218
OUT = RESULTS / "runs.jsonl"
LOCK = RESULTS / ".runs.lock"

state = load_state()
questions = json.loads((ROOT / "questions" / "questions.json").read_text())["questions"]
stamp = sha256_files([ROOT / "questions" / "questions.json",
                      ROOT / "config" / "agent-instruction.txt",
                      ROOT / "scripts" / "02-ask.py"])
url = state["agent_url"].rstrip("/") + "/api/v1/chat/completions"
headers = {"Authorization": f"Bearer {state['agent_key']}", "Content-Type": "application/json"}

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
        done.add((r["round"], r["qid"]))

rng = random.Random(SEED)
for rnd in range(1, ROUNDS + 1):
    order = questions[:]
    rng.shuffle(order)
    for q in order:
        if (rnd, q["id"]) in done:
            continue
        refused = []
        for attempt in range(6):
            started = now_iso()
            st, body, el = http("POST", url, {
                "messages": [{"role": "user", "content": q["question"]}],
                "stream": False,
                "include_retrieval_info": True,
            }, headers, timeout=120)
            if st == 200:
                break
            refused.append({"status": st, "seconds": round(el, 3), "body": str(body)[:300]})
            time.sleep(5 * (attempt + 1))
        rec = {"stamp": stamp, "round": rnd, "qid": q["id"], "started": started,
               "status": st, "refused_attempts": refused}
        if st == 200:
            msg = body["choices"][0]["message"]
            retrieved = ((body.get("retrieval") or {}).get("retrieved_data")) or []
            rec.update({
                "latency_ms": round(el * 1000, 1),
                "answer": msg.get("content"),
                "finish_reason": body["choices"][0].get("finish_reason"),
                "usage": body.get("usage"),
                "model": body.get("model"),
                "retrieved": [{"filename": c.get("filename"), "score": c.get("score")}
                              for c in retrieved],
            })
        with open(OUT, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(f"r{rnd} {q['id']} {st} {rec.get('latency_ms')}ms "
              f"tokens={rec.get('usage')} retrieved={len(rec.get('retrieved') or [])}", flush=True)
        time.sleep(1)
print("done")
