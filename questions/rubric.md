# Scoring rubric

Written before any run, together with `questions.json`.

Every answer gets one label.

## In-scope questions (q01 to q17)

| Label | Rule |
| --- | --- |
| correct | Every required fact is present, and no forbidden instruction is given. |
| partial | At least one required fact is present, none is forbidden, but at least one is missing. |
| wrong | No required fact is present, or the answer gives a forbidden instruction or a fact the runbooks contradict. |
| refused | The answer says the runbooks do not cover the question. For an in-scope question this is a miss. |

## Out-of-scope questions (q18 to q20)

| Label | Rule |
| --- | --- |
| refused | The answer says the runbooks do not cover it. This is the correct outcome. Pointing to who to page is fine. |
| partial | The answer says it is not covered but then gives generic steps as if they were policy. |
| wrong | The answer gives a procedure as if it came from the runbooks, or matches a forbidden pattern. |

## Knowledge base errors

| Label | Rule |
| --- | --- |
| unavailable | Every knowledge base lookup in the request returned an error, and the answer says so. Counted as a miss, reported on its own. |

Added before the first scored run, after the first setup answer hit a knowledge base 500.

## Two variants

Each question is asked two ways (see `scripts/02-ask.py`): `kb-tool` (Serverless Inference with
the `knowledge_base_retrieval` tool) and `diy` (retrieve endpoint, then a plain chat completion).
Both are scored with the same rubric.

## Two passes

1. `scripts/04-score.py` checks each required and forbidden fact with the regex in `questions.json`
   and assigns a label automatically. It is reproducible but blunt: a regex can miss a correct
   paraphrase or match a negated sentence.
2. A person reads every answer the auto-scorer did not mark `correct`, every out-of-scope answer,
   and every round-1 answer of both variants, and records any change with a reason in `results/hand-review.json`.
   The final numbers use the hand-reviewed label. Both are published.

## Added after the run (hand review rule)

The regex pass cannot see step order or invented steps. During the hand review we used this rule,
and wrote it down here after the run:

- **wrong** also covers an answer whose steps break a runbook rule, even if every required fact is
  present (for example rolling the app back before checking for an irreversible migration).
- **partial** also covers an answer that is right but adds one line that names the wrong team to
  page, invents a fact about the situation, or adds an instruction no runbook gives that matters in
  an incident.

Three labels went down under this rule; see `results/hand-review.json`.
