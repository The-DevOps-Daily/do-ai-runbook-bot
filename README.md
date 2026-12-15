# do-ai-runbook-bot

A runbook Q&A bot on a DigitalOcean knowledge base and Serverless Inference (Claude Haiku 5.5),
built two ways: retrieve the chunks yourself and pass them in (`diy`), or let the model search
through the built-in `knowledge_base_retrieval` tool (`kb-tool`). Setup timed step by step,
20 fixed questions scored against answers written before the run, latency over repeated runs,
and the monthly cost at three usage levels.

The runbooks are for **Quillstack**, a made-up invoicing service. They are written for this test;
they are not anyone's real runbooks.

Write-up: _link added when the post is live_

## Run it

```bash
cp .env.example .env            # a DigitalOcean token (GenAI + databases) and a model access key
set -a; . ./.env; set +a
cd scripts
python3 01-setup.py [project-id]  # upload runbooks, create the KB (and its OpenSearch database), time each step
python3 02-ask.py 5               # 20 questions x 5 rounds x 2 variants, records every answer
python3 03-recheck-tool.py later  # tool vs direct retrieve error rate, some time after the run
python3 04-score.py               # rubric: auto pass + hand-review overrides
python3 05-latency.py             # p50/p95 per variant
python3 06-cost.py                # monthly cost at three usage levels + what the run cost
python3 07-teardown.py            # delete the KB AND the OpenSearch database; verify with list calls
python3 08-try-agent.py <project> # optional: an agent on top (returned 403 on our account)
```

Python 3.11, standard library only. The token is read from the environment, never from argv.

New runs write to `results-local/` so they never mix with ours. Our published runs are in
`results/`; to re-score or re-cost them, run the scripts with `RESULTS_DIR=results`.

**Run `07-teardown.py` when you are done.** The knowledge base creates a Managed OpenSearch
database that bills by the hour, and deleting the knowledge base does not delete it. The script
deletes that database only when `01-setup.py` recorded that DigitalOcean created it for this
knowledge base; a database you passed in yourself is left alone.

Ask one question from the terminal:

```bash
export MODEL_ACCESS_KEY=... KB_UUID=...   # KB_UUID is in .state/state.json after 01-setup.py
python3 ask.py "redis-queue is at 96% memory, can I FLUSHDB it?"          # kb-tool
DIGITALOCEAN_TOKEN=... python3 ask.py --diy "redis-queue is at 96% memory, can I FLUSHDB it?"
```

## Files

| Path | What it is |
| --- | --- |
| `runbooks/` | 15 Markdown runbooks for the made-up service |
| `config/agent-instruction.txt` | The instruction (system prompt) both variants use |
| `questions/questions.json` | 20 questions (17 covered, 3 not covered) with expected answers and regex facts, committed before the first run |
| `questions/rubric.md` | Labels: correct, partial, wrong, refused, unavailable |
| `results/setup.json` | Per-step timings and every poll |
| `results/kb-chunks.json` | Chunking settings and chunks per file (one each) |
| `results/runs.jsonl` | All 200 scored answers with latency, tokens, retrieved files and tool errors |
| `results/latency.json` | p50/p95 per variant |
| `results/recheck-*.jsonl` | Later re-checks of the tool vs direct retrieve |
| `results/agent-create-403.json` | Our agent create attempts and their 403 responses |
| `results/discarded/` | Two runs we threw away and why (see the commit log) |
| `results/hand-review.json` | Every hand override of the auto-scorer, with the reason |
| `results/scores.json` | Final labels |
| `results/cost.json` | Measured tokens and monthly cost |
| `results/teardown.json` | Deletes and the list calls that show nothing is left |

## Results

Claude Haiku 5.5, 20 questions x 5 rounds per variant, 15 Dec 2026, `tor1`.

| | diy (retrieve top 3, then answer) | kb-tool (built-in tool) |
| --- | --- | --- |
| Covered questions correct | 82 of 85 (2 partial, 1 wrong) | 56 of 85 (1 partial, 28 knowledge base unavailable) |
| Not covered, refused | 15 of 15 | 11 of 15 (4 unavailable) |
| Wrong answers | 1 | 0 |
| Latency p50 / p95 (n=100) | 4.07 s / 6.58 s | 6.54 s / 14.79 s |
| Input tokens per answer, mean | 2,000 | 14,160 (answers with no failed search) |
| Cost per 1,000 questions | $0.50 | $1.82 |

128 of 251 tool searches failed with "Knowledge base is temporarily unavailable"; 100 of 100
direct retrieve calls in the same 24 minutes succeeded. Two rechecks 20 and 30 minutes later:
the tool failed 56 of 107 searches, direct retrieve with the same queries succeeded 79 of 79.

Hand review covered all 200 answers (`results/hand-review.json`, `results/second-review-flags.txt`):
the regex pass alone had diy 78 and kb-tool 52 correct; 13 labels went up, 3 went down.

This run cost about $0.38 at list prices (`results/cost.json`). Every resource was deleted and
verified gone (`results/teardown.json`).

Monthly cost (30 days, list prices): the OpenSearch database the knowledge base creates is a
fixed $19.60. Totals: $19.90 / $20.69 at 20 questions a day, $22.59 / $30.55 at 200, $49.51 /
$129.10 at 2,000 (diy / kb-tool).

Setup: 12 min 29 s from first API call to searchable (6 min 35 s creating the OpenSearch database,
5 min 42 s indexing 6,356 tokens).

## License

MIT
