#!/usr/bin/env python3
"""Latency per variant from results/runs.jsonl.

Percentiles are nearest-rank over successful answers (HTTP 200). For the
kb-tool variant they are also split by whether any knowledge base lookup in
the request failed. Writes results/latency.json.
"""
import json
import math

from lib import RESULTS, check_stamp


def pct(xs, p):
    xs = sorted(xs)
    return xs[max(0, math.ceil(p / 100 * len(xs)) - 1)]


def summary(xs):
    return {"n": len(xs), "p50": round(pct(xs, 50)), "p95": round(pct(xs, 95)),
            "min": round(min(xs)), "max": round(max(xs))} if xs else {"n": 0}


runs = [json.loads(l) for l in (RESULTS / "runs.jsonl").read_text().splitlines()]
check_stamp(runs)
out = {}
for v in sorted({r["variant"] for r in runs}):
    ok = [r for r in runs if r["variant"] == v and r["status"] == 200]
    out[v] = {"all": summary([r["latency_ms"] for r in ok])}
    if v == "diy":
        out[v]["retrieve_only"] = summary([r["retrieve_ms"] for r in ok])
        out[v]["chat_only"] = summary([r["chat_ms"] for r in ok])
    else:
        out[v]["no_kb_errors"] = summary([r["latency_ms"] for r in ok if not r.get("kb_errors")])
        out[v]["with_kb_errors"] = summary([r["latency_ms"] for r in ok if r.get("kb_errors")])
        calls = [len(r.get("tool_calls") or []) for r in ok if not r.get("kb_errors")]
        out[v]["lookups_per_answer_without_errors"] = {
            "mean": round(sum(calls) / len(calls), 2), "min": min(calls), "max": max(calls)}
        all_calls = [c for r in ok for c in (r.get("tool_calls") or [])]
        out[v]["tool_calls_total"] = len(all_calls)
        out[v]["tool_calls_failed"] = sum(1 for c in all_calls if c.get("status") != "completed")
        out[v]["num_results_requested"] = sorted({c.get("num_results") for c in all_calls
                                                  if c.get("num_results") is not None})
    out[v]["refused_http_attempts"] = sum(len(r.get("refused_attempts") or []) for r in runs if r["variant"] == v)
(RESULTS / "latency.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
