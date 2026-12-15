#!/usr/bin/env python3
"""Ask the runbook bot one question from the terminal.

    export MODEL_ACCESS_KEY=...     # Serverless Inference model access key
    export KB_UUID=...              # knowledge base UUID (in .state/state.json after 01-setup.py)
    ./ask.py "redis-queue is at 96% memory, can I FLUSHDB it?"

    # DIY path: retrieve 3 chunks yourself, then one plain chat call.
    # Needs a DigitalOcean token with genai:read for the retrieve endpoint.
    export DIGITALOCEAN_TOKEN=...
    ./ask.py --diy "redis-queue is at 96% memory, can I FLUSHDB it?"

Keys come from the environment, never from the command line.
"""
import json
import os
import pathlib
import sys
import time
import urllib.request

MODEL = "anthropic-claude-5.5-haiku"
INSTRUCTION = (pathlib.Path(__file__).parent / "config" / "agent-instruction.txt").read_text().strip()
args = sys.argv[1:]
diy = bool(args) and args[0] == "--diy"
question = " ".join(args[1:] if diy else args) or sys.exit("usage: ask.py [--diy] <question>")
kb = os.environ["KB_UUID"]


def post(url, body, key):
    req = urllib.request.Request(url, method="POST", data=json.dumps(body).encode())
    req.add_header("Authorization", f"Bearer {key}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


t0 = time.monotonic()
if diy:
    hits = post(f"https://kbaas.do-ai.run/v1/{kb}/retrieve",
                {"query": question, "num_results": 3}, os.environ["DIGITALOCEAN_TOKEN"])["results"]
    context = "\n\n".join(f"--- {h['filename']} ---\n{h['text_content']}" for h in hits)
    body = {"model": MODEL, "max_tokens": 3000, "messages": [
        {"role": "system", "content": INSTRUCTION + "\n\nThe runbook excerpts retrieved from the "
         "knowledge base for this question are below.\n\n" + context},
        {"role": "user", "content": question}]}
    sources = [h["filename"] for h in hits]
else:
    body = {"model": MODEL, "max_tokens": 3000, "tool_choice": "auto",
            "tools": [{"type": "knowledge_base_retrieval", "knowledge_base_id": kb}],
            "messages": [{"role": "system", "content": INSTRUCTION},
                         {"role": "user", "content": question}]}
    sources = None
resp = post("https://inference.do-ai.run/v1/chat/completions", body, os.environ["MODEL_ACCESS_KEY"])
msg = resp["choices"][0]["message"]
if sources is None:
    sources = []
    for a in msg.get("annotations") or []:
        out = (a.get("tool_use") or {}).get("output") or "{}"
        try:
            sources += [r["metadata"]["item_name"] for r in json.loads(out).get("results", [])]
        except (json.JSONDecodeError, KeyError, TypeError):
            sources.append("(lookup failed)")
print(msg["content"])
u = resp.get("usage") or {}
print(f"\n[{time.monotonic() - t0:.1f}s, {u.get('prompt_tokens')} in / {u.get('completion_tokens')} out] "
      f"sources: {', '.join(sorted(set(sources))) or 'none'}")
