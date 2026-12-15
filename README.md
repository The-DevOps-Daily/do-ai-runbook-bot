# do-ai-runbook-bot

A runbook Q&A bot on DigitalOcean's agent platform (an agent plus a knowledge base), with the
setup timed step by step, 20 fixed questions scored against answers written before the run,
latency over repeated runs, and the monthly cost at three usage levels.

The runbooks are for **Quillstack**, a made-up invoicing service. They are written for this test;
they are not anyone's real runbooks.

Write-up: _link added when the post is live_

## Run it

```bash
cp .env.example .env            # put a DigitalOcean token with the GenAI scope in it
set -a; . ./.env; set +a
cd scripts
python3 01-setup.py [project-id]  # upload runbooks, create KB + agent + access key, time each step
python3 02-ask.py 5               # 20 questions x 5 rounds, non-streaming, records every answer
python3 03-stream.py 2            # time to first token with stream=true
python3 04-score.py               # rubric: auto pass + hand-review overrides
python3 05-cost.py                # monthly cost at three usage levels
python3 06-teardown.py            # delete key, agent, KB AND the OpenSearch database; verify with list calls
```

Python 3.11, standard library only. The token is read from the environment, never from argv.

**Run `06-teardown.py` when you are done.** The knowledge base creates a Managed OpenSearch
database that bills by the hour, and deleting the knowledge base does not delete it.

Ask one question from the terminal:

```bash
export AGENT_URL=... AGENT_KEY=...   # printed into .state/state.json by 01-setup.py
./ask.py "redis-queue is at 96% memory, can I FLUSHDB it?"
```

## Files

| Path | What it is |
| --- | --- |
| `runbooks/` | 15 Markdown runbooks for the made-up service |
| `config/agent-instruction.txt` | The agent instruction |
| `questions/questions.json` | 20 questions (17 covered, 3 not covered) with expected answers and regex facts, committed before the first run |
| `questions/rubric.md` | Labels: correct, partial, wrong, refused |
| `results/setup.json` | Per-step timings and every poll |
| `results/runs.jsonl` | Every scored answer with latency, tokens and the retrieved files |
| `results/stream.jsonl` | Streaming time to first token |
| `results/hand-review.json` | Every hand override of the auto-scorer, with the reason |
| `results/scores.json` | Final labels |
| `results/cost.json` | Measured tokens and monthly cost |
| `results/teardown.json` | Deletes and the list calls that show nothing is left |

## Results

_Filled in from `results/` after the run._

## License

MIT
