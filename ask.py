#!/usr/bin/env python3
"""Ask the runbook bot one question from the terminal.

    export AGENT_URL=https://<id>.agents.do-ai.run
    export AGENT_KEY=...            # endpoint access key, never on the command line
    ./ask.py "disk on quill-api-3 is at 97%, what do I clean first?"

Prints the answer and the runbooks the knowledge base returned.
"""
import json
import os
import sys
import time
import urllib.request

url = os.environ["AGENT_URL"].rstrip("/") + "/api/v1/chat/completions"
question = " ".join(sys.argv[1:]) or sys.exit("usage: ask.py <question>")
req = urllib.request.Request(url, method="POST", data=json.dumps({
    "messages": [{"role": "user", "content": question}],
    "stream": False,
    "include_retrieval_info": True,
}).encode())
req.add_header("Authorization", f"Bearer {os.environ['AGENT_KEY']}")
req.add_header("Content-Type", "application/json")
t0 = time.monotonic()
with urllib.request.urlopen(req, timeout=120) as r:
    body = json.load(r)
elapsed = time.monotonic() - t0
print(body["choices"][0]["message"]["content"])
sources = sorted({c.get("filename") for c in (body.get("retrieval") or {}).get("retrieved_data") or []})
print(f"\n[{elapsed:.1f}s] sources: {', '.join(s for s in sources if s) or 'none'}")
