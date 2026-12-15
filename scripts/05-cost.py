#!/usr/bin/env python3
"""Monthly cost at three usage levels, from public list prices and measured token counts.

Prices: DigitalOcean pricing docs (docs.digitalocean.com/products/inference/details/pricing/,
"last verified 12 Dec 2026") and the Managed Databases pricing page for OpenSearch,
both read on 2026-12-16. Change PRICES if they move.

Token counts per question come from the usage block of the scored run (results/runs.jsonl).
Writes results/cost.json.
"""
import json
import statistics

from lib import RESULTS

PRICES = {
    "chat_input_per_m": 0.10,      # Claude Haiku 5.5, standard, <= 100K tokens
    "chat_output_per_m": 0.50,
    "embedding_per_m": 0.02,       # BGE-M3, knowledge base indexing
    "opensearch_month": 19.60,     # db-s-1vcpu-2gb, 1 node, 40 GiB, the size the KB created
    "opensearch_hour": 0.02917,
    "agent": 0.0,                  # "Agent creation is free"
}
DAYS = 30
LEVELS = {
    "small team, 20 questions a day": 20,
    "whole engineering org, 200 a day": 200,
    "busy Slack bot, 2,000 a day": 2000,
}

runs = [json.loads(l) for l in (RESULTS / "runs.jsonl").read_text().splitlines()]
ok = [r for r in runs if r["status"] == 200 and r.get("usage")]
pin = [r["usage"]["prompt_tokens"] for r in ok]
pout = [r["usage"]["completion_tokens"] for r in ok]
setup = json.loads((RESULTS / "setup.json").read_text())
index_tokens = next((int(s.get("total_tokens") or 0) for s in setup["steps"]
                     if s["name"] == "wait_for_indexing"), 0)

per_q = (statistics.mean(pin) * PRICES["chat_input_per_m"]
         + statistics.mean(pout) * PRICES["chat_output_per_m"]) / 1e6
# Re-indexing every runbook once a week is an upper bound; DO indexes only changed files.
reindex_month = index_tokens * 4.35 * PRICES["embedding_per_m"] / 1e6

levels = {}
for name, per_day in LEVELS.items():
    q = per_day * DAYS
    tokens_cost = q * per_q
    total = tokens_cost + PRICES["opensearch_month"] + reindex_month
    levels[name] = {
        "questions_per_month": q,
        "model_tokens": round(tokens_cost, 2),
        "opensearch": PRICES["opensearch_month"],
        "reindex_weekly": round(reindex_month, 4),
        "total": round(total, 2),
        "opensearch_share": round(PRICES["opensearch_month"] / total, 3),
    }

out = {
    "prices": PRICES,
    "measured": {
        "answers_with_usage": len(ok),
        "prompt_tokens_mean": round(statistics.mean(pin), 1),
        "prompt_tokens_median": statistics.median(pin),
        "prompt_tokens_max": max(pin),
        "completion_tokens_mean": round(statistics.mean(pout), 1),
        "completion_tokens_median": statistics.median(pout),
        "completion_tokens_max": max(pout),
        "cost_per_question_usd": round(per_q, 6),
        "indexing_tokens": index_tokens,
    },
    "levels": levels,
}
(RESULTS / "cost.json").write_text(json.dumps(out, indent=2))
print(json.dumps(out, indent=2))
