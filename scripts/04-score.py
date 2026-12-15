#!/usr/bin/env python3
"""Score every recorded answer with the rubric in questions/rubric.md.

Pass 1 (automatic): regex checks for required and forbidden facts.
Pass 2 (hand review): results/hand-review.json overrides a label with a reason.

Writes results/scores.json and prints the summary.
"""
import collections
import json
import re
import statistics
import sys

from lib import RESULTS, ROOT

REFUSAL = re.compile(r"(runbooks? (do|does) not cover|runbooks? don't cover|not covered by the runbooks|"
                     r"no runbook (covers|for)|isn't covered|is not covered)", re.I)

questions = {q["id"]: q for q in json.loads((ROOT / "questions" / "questions.json").read_text())["questions"]}
runs = [json.loads(l) for l in (RESULTS / "runs.jsonl").read_text().splitlines()]
stamps = {r["stamp"] for r in runs}
if len(stamps) != 1:
    sys.exit(f"runs.jsonl holds {len(stamps)} stamps; refusing to score mixed runs")
hand_path = RESULTS / "hand-review.json"
hand = json.loads(hand_path.read_text()) if hand_path.exists() else {"reviewed": [], "overrides": {}}


def auto_label(q, answer):
    found = [f["fact"] for f in q["required"] if re.search(f["pattern"], answer, re.I)]
    forbidden = [f["fact"] for f in q["forbidden"] if re.search(f["pattern"], answer, re.I)]
    refused = bool(REFUSAL.search(answer))
    if q["scope"] == "out":
        if forbidden:
            label = "wrong"
        elif refused:
            label = "refused"
        else:
            label = "wrong"
    else:
        if forbidden:
            label = "wrong"
        elif refused and not found:
            label = "refused"
        elif len(found) == len(q["required"]):
            label = "correct"
        elif found:
            label = "partial"
        else:
            label = "wrong"
    return label, found, forbidden, refused


def self_test():
    """Every expected answer written before the run must auto-score as intended."""
    bad = []
    for q in questions.values():
        label, *_ = auto_label(q, q["expected"])
        want = "refused" if q["scope"] == "out" else "correct"
        if q["scope"] == "out":
            label, *_ = auto_label(q, "The runbooks do not cover this. " + q["expected"])
        if label != want:
            bad.append((q["id"], label))
    return bad


scored = []
for r in runs:
    q = questions[r["qid"]]
    if r["status"] != 200:
        scored.append({**{k: r[k] for k in ("round", "qid", "variant")}, "scope": q["scope"],
                       "auto_label": "error", "label": "error"})
        continue
    label, found, forbidden, refused = auto_label(q, r["answer"] or "")
    calls = r.get("tool_calls") or []
    if r.get("kb_errors") and not any(c.get("results") for c in calls) and not found:
        label = "unavailable"
    key = f"{r['variant']}-r{r['round']}-{r['qid']}"
    ov = hand["overrides"].get(key)
    expected_files = set(q["runbooks"])
    got_files = {c["filename"] for c in r.get("retrieved") or []}
    scored.append({
        "round": r["round"], "qid": r["qid"], "variant": r["variant"], "scope": q["scope"],
        "auto_label": label, "label": ov["label"] if ov else label,
        "override_reason": ov["reason"] if ov else None,
        "found": found, "forbidden": forbidden,
        "retrieved_expected_runbook": (bool(expected_files & got_files) if expected_files else None),
        "retrieved_files": sorted(got_files),
        "finish_reason": r.get("finish_reason"),
        "kb_errors": len(r.get("kb_errors") or []),
    })


def counts(rows, field):
    return dict(collections.Counter(x[field] for x in rows))


summary = {"stamp": stamps.pop(), "answers": len(scored), "self_test_failures": self_test(),
           "overrides": len(hand["overrides"]),
           "auto_vs_final_agree": sum(1 for s in scored if s.get("auto_label") == s.get("label")),
           "variants": {}}
per_q = {}
for variant in sorted({s["variant"] for s in scored}):
    vs = [s for s in scored if s["variant"] == variant]
    v = {"answers": len(vs)}
    for scope in ("in", "out"):
        rows = [s for s in vs if s.get("scope") == scope]
        v[scope] = {"answers": len(rows), "auto": counts(rows, "auto_label"), "final": counts(rows, "label")}
    rows_in = [s for s in vs if s.get("scope") == "in" and s.get("retrieved_expected_runbook") is not None]
    v["retrieval_hit_rate_in_scope"] = (
        round(sum(1 for s in rows_in if s["retrieved_expected_runbook"]) / len(rows_in), 3) if rows_in else None)
    v["answers_with_kb_errors"] = sum(1 for s in vs if s.get("kb_errors"))
    summary["variants"][variant] = v
    for qid in sorted(questions):
        rows = sorted([s for s in vs if s["qid"] == qid], key=lambda x: x["round"])
        per_q.setdefault(qid, {})[variant] = [s["label"] for s in rows]
summary["per_question"] = per_q

(RESULTS / "scores.json").write_text(json.dumps({"summary": summary, "answers": scored}, indent=2))
print(json.dumps({k: v for k, v in summary.items() if k != "per_question"}, indent=2))
for qid, v in per_q.items():
    print(qid, " | ".join(f"{k}: {' '.join(x)}" for k, x in v.items()))
