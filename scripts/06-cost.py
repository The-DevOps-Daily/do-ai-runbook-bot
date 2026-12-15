#!/usr/bin/env python3
"""Monthly cost at three usage levels, plus what this experiment cost.

Prices: DigitalOcean inference pricing docs
(docs.digitalocean.com/products/inference/details/pricing/, "last verified 12 Dec 2026")
and the Managed Databases pricing page for OpenSearch, both read on 2026-12-16.

Token counts per question are the means from the usage block of every successful
scored answer in results/runs.jsonl without a knowledge base error, per variant. completion_tokens includes the
model's reasoning tokens and is billed as output.

Writes results/cost.json.
"""
import json
import math
import statistics
from datetime import datetime, timezone

from lib import RESULTS, check_stamp

PRICES = {
    "chat_input_per_m": 0.10,      # Claude Haiku 5.5, standard, <= 100K tokens
    "chat_output_per_m": 0.50,
    "embedding_per_m": 0.02,       # BGE-M3: indexing and query vectorization
    "opensearch_month": 19.60,     # db-s-1vcpu-2gb, 1 node, 40 GiB: the size the KB created
    "opensearch_hour": 0.02917,
    "kb_retrieval_tool": 0.0,      # "do not incur additional charges other than ... per-token"
}
DAYS = 30
LEVELS = {"20 questions a day": 20, "200 a day": 200, "2,000 a day": 2000}
TOKENS_PER_QUERY = 30              # a question is 15-35 tokens; the tool may search 2-4 times

runs = [json.loads(l) for l in (RESULTS / "runs.jsonl").read_text().splitlines()]
check_stamp(runs)
setup = json.loads((RESULTS / "setup.json").read_text())
index_tokens = int(next(s for s in setup["steps"] if s["name"] == "wait_for_indexing")["total_tokens"])


def token_cost(pin, pout):
    return (pin * PRICES["chat_input_per_m"] + pout * PRICES["chat_output_per_m"]) / 1e6


variants = {}
for v in sorted({r["variant"] for r in runs}):
    # Answers where a knowledge base lookup failed used fewer tokens; leave them out so the
    # cost is what a working bot spends.
    ok = [r for r in runs if r["variant"] == v and r["status"] == 200 and r.get("usage")
          and not r.get("kb_errors")]
    pin = [r["usage"]["prompt_tokens"] for r in ok]
    pout = [r["usage"]["completion_tokens"] for r in ok]
    lookups = [len(r.get("tool_calls") or []) or 1 for r in ok]
    per_q = (token_cost(statistics.mean(pin), statistics.mean(pout))
             + statistics.mean(lookups) * TOKENS_PER_QUERY * PRICES["embedding_per_m"] / 1e6)
    levels = {}
    for name, per_day in LEVELS.items():
        q = per_day * DAYS
        tokens = q * per_q
        total = tokens + PRICES["opensearch_month"]
        levels[name] = {"questions": q, "model_and_query_tokens": round(tokens, 2),
                        "opensearch": PRICES["opensearch_month"], "total": round(total, 2),
                        "opensearch_share": round(PRICES["opensearch_month"] / total, 3)}
    variants[v] = {
        "answers": len(ok),
        "prompt_tokens": {"mean": round(statistics.mean(pin)), "median": statistics.median(pin),
                          "min": min(pin), "max": max(pin)},
        "completion_tokens": {"mean": round(statistics.mean(pout)), "median": statistics.median(pout),
                              "min": min(pout), "max": max(pout)},
        "kb_lookups_per_answer_mean": round(statistics.mean(lookups), 2),
        "cost_per_question_usd": round(per_q, 6),
        "cost_per_1000_questions_usd": round(per_q * 1000, 2),
        "levels": levels,
    }

# What the experiment itself cost, at list prices.
all_runs = runs[:]
disc = RESULTS / "discarded"
if disc.exists():
    for f in disc.glob("*.jsonl"):
        all_runs += [json.loads(l) for l in f.read_text().splitlines()]
used_in = sum((r.get("usage") or {}).get("prompt_tokens", 0) for r in all_runs)
used_out = sum((r.get("usage") or {}).get("completion_tokens", 0) for r in all_runs)
# Hand probes before the scored run (not recorded with usage): 5 kb-tool calls,
# about 17k input / 750 output tokens each, plus 2 setup answers of the same size.
probe_in, probe_out = 7 * 17000, 7 * 750
# The two ask.py examples (usage printed in results/ask-examples.txt).
probe_in, probe_out = probe_in + 2067 + 16488, probe_out + 384 + 822
# Recheck runs did not record usage: count each at the kb-tool mean from the scored run.
rechecks = sum(len(f.read_text().splitlines()) for f in RESULTS.glob("recheck-*.jsonl"))
kb_mean = variants.get("kb-tool", {})
if rechecks and kb_mean:
    probe_in += rechecks * kb_mean["prompt_tokens"]["mean"]
    probe_out += rechecks * kb_mean["completion_tokens"]["mean"]
td = RESULTS / "teardown.json"
db_created = setup["steps"][[s["name"] for s in setup["steps"]].index("describe")]["database"]["created_at"]
start = datetime.fromisoformat(db_created.replace("Z", "+00:00"))
tdj = json.loads(td.read_text()) if td.exists() else {}
# Bill until the teardown that verified the database is gone; until now if there is none.
end = (datetime.fromisoformat(tdj["finished"].replace("Z", "+00:00"))
       if tdj.get("all_gone") else datetime.now(timezone.utc))
db_hours = (end - start).total_seconds() / 3600
experiment = {
    "chat_tokens_in": used_in + probe_in, "chat_tokens_out": used_out + probe_out,
    "chat_usd": round(token_cost(used_in + probe_in, used_out + probe_out), 4),
    "chat_usd_recorded_usage_only": round(token_cost(used_in, used_out), 4),
    "chat_usd_estimated_unrecorded": round(token_cost(probe_in, probe_out), 4),
    "recheck_requests_estimated": rechecks,
    "indexing_tokens": index_tokens,
    "indexing_usd": round(index_tokens * PRICES["embedding_per_m"] / 1e6, 6),
    "opensearch_hours": round(db_hours, 2),
    "opensearch_usd_hours_rounded_up": round(math.ceil(db_hours) * PRICES["opensearch_hour"], 4),
    "teardown_verified": bool(tdj.get("all_gone")),
}
experiment["total_usd"] = round(experiment["chat_usd"] + experiment["indexing_usd"]
                                + experiment["opensearch_usd_hours_rounded_up"], 4)

out = {"prices": PRICES, "days_per_month": DAYS, "variants": variants, "experiment": experiment}
(RESULTS / "cost.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
