# do-ai-runbook-bot

A runbook Q&A bot on a DigitalOcean knowledge base and Serverless Inference (Claude Haiku 5.5).
The client calls the knowledge base retrieve endpoint for the top 3 chunks and passes them to the
model in one chat completion (`diy` in the results). Setup timed step by step, 20 fixed questions
scored against answers written before the run, latency over repeated runs, and the monthly cost at
three usage levels.

The runbooks are for **Quillstack**, a made-up invoicing service. They are written for this test;
they are not anyone's real runbooks.

Write-up: _link added when the post is live_

## Run it

```bash
cp .env.example .env            # a DigitalOcean token (GenAI + databases) and a model access key
set -a; . ./.env; set +a
cd scripts
python3 01-setup.py [project-id]  # upload runbooks, create the KB (and its OpenSearch database), time each step
python3 02-ask.py 5               # 20 questions x 5 rounds, records every answer
python3 04-score.py               # rubric: auto pass + review overrides
python3 05-latency.py             # p50/p95: whole answer, retrieve call, chat call
python3 06-cost.py                # monthly cost at three usage levels + what the run cost
python3 07-teardown.py            # delete the KB AND the OpenSearch database; verify with list calls
python3 08-try-agent.py <project> # optional: an agent on top (returned 403 on our account)
```

Python 3.11, standard library only. The token is read from the environment, never from argv.

New runs write to `results-local/` so they never mix with ours. Our published runs are in
`results/`; to re-score or re-cost them, run the scripts with `RESULTS_DIR=results`. They were
recorded with an earlier version of `02-ask.py`, so the scripts print a stamp warning for them.

**Run `07-teardown.py` when you are done.** The knowledge base creates a Managed OpenSearch
database that bills by the hour, and deleting the knowledge base does not delete it. The script
deletes that database only when `01-setup.py` recorded that DigitalOcean created it for this
knowledge base; a database you passed in yourself is left alone.

Ask one question from the terminal:

```bash
export MODEL_ACCESS_KEY=... KB_UUID=...   # KB_UUID is in .state/state.json after 01-setup.py
export DIGITALOCEAN_TOKEN=...              # genai:read is enough for the retrieve endpoint
python3 ask.py "redis-queue is at 96% memory, can I FLUSHDB it?"
```

## Files

| Path | What it is |
| --- | --- |
| `runbooks/` | 15 Markdown runbooks for the made-up service |
| `config/agent-instruction.txt` | The instruction (system prompt) |
| `questions/questions.json` | 20 questions (17 covered, 3 not covered) with expected answers and regex facts, committed before the first run |
| `questions/rubric.md` | Labels: correct, partial, wrong, refused |
| `results/setup.json` | Per-step timings and every poll |
| `results/kb-chunks.json` | Chunking settings and chunks per file (one each) |
| `results/runs.jsonl` | All 100 scored answers with latency, tokens and retrieved files |
| `results/latency.json` | p50/p95 for the whole answer, the retrieve call and the chat call |
| `results/agent-create-403.json` | Our agent create attempts and their 403 responses |
| `results/discarded/` | An attempt with `max_tokens` 1200 that we threw away (one answer cut off mid-sentence) |
| `results/review.json` | Every review override of the auto-scorer, with the reason |
| `results/second-review-flags.txt` | The second review pass's flags |
| `results/scores.json` | Final labels |
| `results/cost.json` | Measured tokens and monthly cost |
| `results/teardown.json` | Deletes and the list calls that show nothing is left |

## Results

Claude Haiku 5.5, 20 questions x 5 rounds, 15 Dec 2026, `tor1`.

| | Retrieve top 3, then answer |
| --- | --- |
| Covered questions correct | 82 of 85 (2 partial, 1 wrong) |
| Not covered, refused | 15 of 15 |
| At least one expected runbook in the top 3 | 85 of 85 |
| Latency p50 / p95 (n=100) | 4.07 s / 6.58 s |
| Retrieve call p50 / p95 | 0.73 s / 0.96 s |
| Input / output tokens per answer, mean | 2,000 / 596 |
| Cost per 1,000 questions | $0.50 |

All 100 retrieve calls succeeded on the first try.

Review (`results/review.json`, `results/second-review-flags.txt`): an LLM review pass read 37
answers in full, and a second, separate model checked the other 63 and flagged 25. The regex pass
alone had 78 correct; 7 labels went up, 2 went down.

The runs in this repo cost about $0.11 at list prices (`results/cost.json`). Every resource was deleted
and verified gone (`results/teardown.json`).

Monthly cost (30 days, list prices): the OpenSearch database the knowledge base creates is a
fixed $19.60. Totals: $19.90 at 20 questions a day, $22.59 at 200, $49.51 at 2,000.

Setup: 12 min 29 s from first API call to searchable (6 min 35 s creating the OpenSearch database,
5 min 42 s indexing 6,356 tokens).

## License

MIT
