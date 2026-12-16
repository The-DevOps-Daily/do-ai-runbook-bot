# Scoring rubric

Written before any run, together with `questions.json`. Edited after the run so that it describes
only the retrieve-then-answer path in this repo; the commit history has the version used for scoring.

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

## Two passes

1. `scripts/04-score.py` checks each required and forbidden fact with the regex in `questions.json`
   and assigns a label automatically. It is reproducible but blunt: a regex can miss a correct
   paraphrase or match a negated sentence.
2. An LLM review pass reads every answer the auto-scorer did not mark `correct`, every out-of-scope
   answer and every round-1 answer. A second, separate model reads the other answers against the
   runbooks, and each of its flags is rechecked against the runbook text. Every change is recorded
   with a reason in `results/review.json`. The final numbers use the reviewed label. Both are published.

## Added after the run (review rule)

The regex pass cannot see step order or invented steps. During the review we used this rule,
and wrote it down here after the run:

- **wrong** also covers an answer whose steps break a runbook rule, even if every required fact is
  present (for example rolling the app back before checking for an irreversible migration).
- **partial** also covers an answer that is right but adds one line that names the wrong team to
  page, invents a fact about the situation, or adds an instruction no runbook gives that matters in
  an incident.

Two labels went down under this rule; see `results/review.json`.
