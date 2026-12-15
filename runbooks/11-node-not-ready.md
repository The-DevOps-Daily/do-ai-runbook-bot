# Runbook: Kubernetes node NotReady

Cluster: `prod-ams3` (DigitalOcean Kubernetes). Node pools: `pool-general` (8 nodes) and
`pool-render` (4 nodes, for pdf-engine only).

## Alert

`KubeNodeNotReady` fires when a node has been NotReady for **5 minutes**.

## Check

1. `kubectl get nodes -o wide`
2. `kubectl describe node <node>` and read Conditions. Look for `MemoryPressure`, `DiskPressure`
   or `KubeletNotReady`.
3. Check whether DigitalOcean reports a problem with the Droplet behind the node in the control panel.

## Replace the node

Nodes are cattle. Do not SSH in to repair a node; replace it.

1. Cordon the node so no new pods land on it: `kubectl cordon <node>`
2. Drain it:

```bash
kubectl drain <node> --ignore-daemonsets --delete-emptydir-data --timeout=10m
```

3. If the drain hangs on a PodDisruptionBudget, check `kubectl get pdb -A`. quill-api has a PDB of
   `minAvailable: 6`; if fewer than 7 quill-api pods are running, scale up first instead of forcing it.
4. Recycle the node from the DigitalOcean control panel (Kubernetes, node pool, Recycle) or with
   `doctl kubernetes cluster node-pool delete-node prod-ams3 pool-general <node-id>`.
   The pool creates a replacement automatically.

## pool-render nodes

pdf-engine pods only run on `pool-render`. If two of its four nodes are NotReady, the render queue
will back up; follow the queue backlog runbook at the same time.

## Escalate

If more than 2 nodes are NotReady at once, it is probably a cluster or region problem. Declare a SEV2
and open a DigitalOcean support ticket.
