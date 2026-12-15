# Runbook: quill-api pods OOMKilled

quill-api pods have a memory request of 768Mi and a memory **limit of 1Gi**.

## Alert

`QuillPodOOMKilled` fires when quill-api pods are OOMKilled more than **3 times in 15 minutes**.

## Check

1. Confirm the reason: `kubectl get pods -n quill` and
   `kubectl describe pod <pod> -n quill | grep -A3 "Last State"`. Look for `Reason: OOMKilled`.
2. Check whether a deploy happened in the last 2 hours: `argocd app history quill-api-prod`.
   A memory leak after a deploy is the most common cause. Roll back with the failed deploy runbook.
3. Check the memory graph per pod in Grafana ("quill-api runtime" dashboard). A steady climb that
   resets on restart is a leak. A sudden jump points at one large request, such as an export of a
   very large invoice list.

## Mitigate

- You may raise the memory limit **temporarily to 1536Mi**, never higher, while the cause is found:
  `kubectl set resources deploy/quill-api -n quill --limits=memory=1536Mi`
  Note that Argo CD reverts this on the next sync if auto-sync is on.
- Capture a heap profile before the pod dies:
  `kubectl exec <pod> -n quill -- curl -s localhost:6060/debug/pprof/heap > heap.pprof`
  The pprof port 6060 is only reachable from inside the pod.

## Follow-up

Open a `QUILL` Jira ticket with the heap profile attached, and set the limit back to 1Gi in Git once
the fix is deployed.
