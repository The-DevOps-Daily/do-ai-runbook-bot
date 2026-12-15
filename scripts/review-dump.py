#!/usr/bin/env python3
"""Print the answers a person must read for the hand review (see questions/rubric.md):
every answer the auto-scorer did not mark correct, every out-of-scope answer, and
every round-1 answer. Run 04-score.py first.

Usage: python3 review-dump.py [qid]
"""
import json
import sys

from lib import RESULTS, ROOT

only = sys.argv[1] if len(sys.argv) > 1 else None
qs = {q["id"]: q for q in json.loads((ROOT / "questions" / "questions.json").read_text())["questions"]}
runs = {(r["variant"], r["round"], r["qid"]): r
        for r in map(json.loads, (RESULTS / "runs.jsonl").read_text().splitlines())}
scores = json.loads((RESULTS / "scores.json").read_text())["answers"]
for s in sorted(scores, key=lambda x: (x["qid"], x["variant"], x["round"])):
    if only and s["qid"] != only:
        continue
    if not (s["auto_label"] != "correct" or s["scope"] == "out" or s["round"] == 1):
        continue
    r = runs[(s["variant"], s["round"], s["qid"])]
    q = qs[s["qid"]]
    print("=" * 100)
    print(f"{s['variant']}-r{s['round']}-{s['qid']}  auto={s['auto_label']}  found={s['found']} "
          f"forbidden={s['forbidden']} retrieved={s.get('retrieved_files')}")
    print("Q:", q["question"])
    print("EXPECTED:", q["expected"])
    print("ANSWER:", (r.get("answer") or "").strip())
