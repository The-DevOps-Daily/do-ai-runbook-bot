#!/usr/bin/env python3
"""Try to put a DigitalOcean agent on top of the knowledge base.

This was the original plan. On our account every POST /v2/gen-ai/agents returned
403 {"id":"forbidden","message":"failed to create agent"}, for several models and
regions, while the same token could create knowledge bases. Our attempts are in
results/agent-create-403.json.

If it works for you, the script prints the agent endpoint URL. Create an endpoint
access key in the control panel (or POST /v2/gen-ai/agents/{uuid}/api_keys) and
call <url>/api/v1/chat/completions. 06-teardown.py deletes the agent.
"""
import json
import sys

from lib import PREFIX, REGION, ROOT, do, load_state, save_state

CHAT_MODEL_UUID = "c64c95f5-c369-11f1-aee4-4e013e2ddde4"  # Claude Haiku 5.5
project_id = sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: 07-try-agent.py <project-id>")
state = load_state()
s, d = do("POST", "/v2/gen-ai/agents", {
    "name": f"{PREFIX}runbook-bot",
    "model_uuid": CHAT_MODEL_UUID,
    "instruction": (ROOT / "config" / "agent-instruction.txt").read_text().strip(),
    "region": REGION,
    "project_id": project_id,
    "tags": ["dd-lab"],
    "knowledge_base_uuid": [state["kb_uuid"]],
})
print(s, json.dumps(d)[:500])
if s < 300:
    state["agent_uuid"] = d["agent"]["uuid"]
    save_state(state)
    print("agent created; wait for deployment.status STATUS_RUNNING, then read deployment.url")
