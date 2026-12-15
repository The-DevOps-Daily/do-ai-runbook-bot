# Runbook: Invoice render queue backlog

quill-worker pulls jobs from `queue:render` on `redis-queue` and renders invoice PDFs.

## Alert

`QuillRenderBacklog` fires when `queue:render` holds more than **50,000** jobs for 10 minutes,
or when the oldest job is older than 15 minutes.

## Check

1. Queue length: `redis-cli -h redis-queue.quill.internal llen queue:render`
2. Worker count and health: `kubectl get deploy quill-worker -n quill` and
   `kubectl logs deploy/quill-worker -n quill --since=10m | grep -i error`
3. If workers log `PDF engine timeout`, the render engine is the bottleneck, not the worker count.
   Adding workers will not help. Restart the render engine: `kubectl rollout restart deploy/pdf-engine -n quill`.

## Add workers

The normal replica count is 6. Scale up in steps:

```bash
kubectl scale deploy/quill-worker -n quill --replicas=12
```

The hard maximum is **20 replicas**. Each replica holds up to 8 Postgres connections through PgBouncer,
and more than 20 replicas exhausts the PgBouncer pool. Watch `QuillDbConnectionsHigh` while scaling.

The HorizontalPodAutoscaler for quill-worker is disabled on purpose. Do not enable it during an
incident.

## Poison jobs

A job that fails 5 times moves to the `dead` sorted set. If the same invoice ID fails again and again,
pause it with `quill-admin job pause <invoice_id>` from the toolbox pod and open a ticket.

## Scale back

When the backlog is below 1,000 jobs, scale back to 6 replicas:
`kubectl scale deploy/quill-worker -n quill --replicas=6`.
