# Runbook: Roll back a failed quill-api deploy

quill-api is deployed by Argo CD. The production application is `quill-api-prod`.

## When to roll back

Roll back without waiting for a fix when, within 30 minutes of a deploy:

- the 5xx rate is above **2% for 5 minutes**, or
- p95 latency of `POST /v1/invoices` is above **1.5 seconds for 10 minutes**, or
- the invoice render queue grows for 15 minutes in a row.

Rolling back is cheaper than debugging in production. Debug after the rollback.

## Steps

1. Pause automatic sync so Argo CD does not re-apply the bad version:
   `argocd app set quill-api-prod --sync-policy none`
2. List the deploy history and pick the last good revision ID:
   `argocd app history quill-api-prod`
3. Roll back:
   `argocd app rollback quill-api-prod <ID>`
4. Watch the pods become ready: `kubectl rollout status deploy/quill-api -n quill`
5. Post in `#quill-incidents` with the bad and good revision IDs.
6. Turn automatic sync back on only after the fix is merged:
   `argocd app set quill-api-prod --sync-policy automated`

## Database migrations

Every migration in `db/migrations` is marked `reversible` or `irreversible` in its header.

- If the bad release ran only reversible migrations, roll back the app first, then run
  `quill-migrate down --to <version>` from the toolbox pod.
- **Never roll back past an irreversible migration.** The old code cannot read the new schema.
  Roll forward with a hotfix instead, and page the release owner.

## After the rollback

Open a ticket in the `QUILL` Jira project with the label `rollback` within one business day.
