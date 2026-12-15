#!/usr/bin/env python3
"""Record how the knowledge base chunked the runbooks.

Saves the data source settings (chunking algorithm and size) and asks the
retrieve endpoint for up to 100 results for a broad query, then counts the
chunks per file. Writes results/kb-chunks.json.
"""
import collections
import json

from lib import RESULTS, do, http, load_state, token

state = load_state()
kb = state["kb_uuid"]
s, d = do("GET", f"/v2/gen-ai/knowledge_bases/{kb}/data_sources?per_page=100")
sources = [{"file": (x.get("file_upload_data_source") or {}).get("original_file_name"),
            "bytes": (x.get("file_upload_data_source") or {}).get("size_in_bytes"),
            "chunking_algorithm": x.get("chunking_algorithm"),
            "chunking_options": x.get("chunking_options")}
           for x in d.get("knowledge_base_data_sources") or []]
st, r, _ = http("POST", f"https://kbaas.do-ai.run/v1/{kb}/retrieve",
                {"query": "runbook steps alert escalate check", "num_results": 100},
                {"Authorization": f"Bearer {token()}", "Content-Type": "application/json"})
results = (r or {}).get("results") or []
per_file = collections.Counter(x.get("filename") for x in results)
out = {"data_sources_status": s, "data_sources": sorted(sources, key=lambda x: x["file"] or ""),
       "retrieve_status": st, "total_results": (r or {}).get("total_results"),
       "results_returned": len(results), "chunks_per_file": dict(sorted(per_file.items())),
       "chunk_chars": sorted(len(x.get("text_content") or "") for x in results)}
(RESULTS / "kb-chunks.json").write_text(json.dumps(out, indent=2))
print(json.dumps({k: v for k, v in out.items() if k != "data_sources"}, indent=2))
print({(x["chunking_algorithm"], json.dumps(x["chunking_options"])) for x in sources})
