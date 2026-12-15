# Runbook: High 5xx rate at the edge

Traffic path: DigitalOcean Load Balancer, then ingress-nginx in namespace `edge`, then quill-api pods
in namespace `quill`.

## Alert

`QuillEdge5xxHigh` fires when more than **1%** of requests return 5xx for 5 minutes.
At more than **10%** for 5 minutes it is a SEV1 (see the escalation runbook).

## Find which layer returns the errors

1. Check whether a deploy happened in the last 30 minutes: `argocd app history quill-api-prod`.
   If yes, follow the failed deploy rollback runbook first.
2. Split errors by status code in Grafana ("Edge overview" dashboard).
   - **502**: ingress-nginx cannot reach the pods. Check `kubectl get pods -n quill` for restarts.
   - **503**: no ready endpoints. Check `kubectl get endpoints quill-api -n quill`.
   - **504**: upstream timeout. quill-api is slow; check Postgres and Redis dashboards.
   - **500**: an application error. Read `kubectl logs deploy/quill-api -n quill --since=10m`.
3. Check the load balancer health checks in the DigitalOcean control panel. The health check path is
   `/healthz` on port 8080.

## Quick mitigations

- If one pod is failing, delete it: `kubectl delete pod <pod> -n quill`.
- If all pods are slow because of load, scale quill-api from 8 to 16 replicas:
  `kubectl scale deploy/quill-api -n quill --replicas=16`.
- If one tenant sends abusive traffic, add their API key to the block list in
  `edge/ratelimit-blocklist` ConfigMap and reload ingress-nginx.

## Status page

For any customer-visible 5xx above 5%, post on the status page within 15 minutes.
