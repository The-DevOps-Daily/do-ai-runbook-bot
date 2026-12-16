#!/usr/bin/env python3
"""Ask the runbook bot one question from the terminal.

Retrieve the top 3 chunks from the knowledge base, put them in the system
prompt, then make one plain chat completion.

    export MODEL_ACCESS_KEY=...     # Serverless Inference model access key
    export KB_UUID=...              # knowledge base UUID (in .state/state.json after 01-setup.py)
    export DIGITALOCEAN_TOKEN=...   # token with genai:read, for the retrieve endpoint
    ./ask.py "redis-queue is at 96% memory, can I FLUSHDB it?"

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
question = " ".join(sys.argv[1:]) or sys.exit("usage: ask.py <question>")
kb = os.environ["KB_UUID"]


def post(url, body, key):
    req = urllib.request.Request(url, method="POST", data=json.dumps(body).encode())
    req.add_header("Authorization", f"Bearer {key}")
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


t0 = time.monotonic()
hits = post(f"https://kbaas.do-ai.run/v1/{kb}/retrieve",
            {"query": question, "num_results": 3}, os.environ["DIGITALOCEAN_TOKEN"])["results"]
context = "\n\n".join(f"--- {h['filename']} ---\n{h['text_content']}" for h in hits)
body = {"model": MODEL, "max_tokens": 3000, "messages": [
    {"role": "system", "content": INSTRUCTION + "\n\nThe runbook excerpts retrieved from the "
     "knowledge base for this question are below.\n\n" + context},
    {"role": "user", "content": question}]}
resp = post("https://inference.do-ai.run/v1/chat/completions", body, os.environ["MODEL_ACCESS_KEY"])
print(resp["choices"][0]["message"]["content"])
u = resp.get("usage") or {}
print(f"\n[{time.monotonic() - t0:.1f}s, {u.get('prompt_tokens')} in / {u.get('completion_tokens')} out] "
      f"sources: {', '.join(sorted({h['filename'] for h in hits})) or 'none'}")
