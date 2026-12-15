# Runbook: PayRail webhook failures

PayRail is the payment provider. It sends payment events to `POST /webhooks/payrail` on quill-api.
quill-api verifies the `PayRail-Signature` header with the signing secret from Vault.

## Alert

`QuillWebhookFailures` fires when more than **20** PayRail webhooks fail in 10 minutes.

## Check

1. Read the quill-api logs for webhook errors:
   `kubectl logs deploy/quill-api -n quill --since=30m | grep payrail`
2. The common errors:
   - `signature mismatch`: the signing secret in Vault does not match PayRail. This almost always
     happens right after a rotation of `secret/quill/prod/payrail`. Check that quill-api was
     restarted after the rotation.
   - `timestamp outside tolerance`: the clock on a node is off by more than 5 minutes. Check
     `chronyc tracking` on the node, or replace the node.
   - `404`: an ingress change broke the `/webhooks/payrail` route.
3. Check the PayRail dashboard (Developers, Webhooks) for the delivery status codes PayRail saw.

## Replay missed events

PayRail retries failed deliveries for **72 hours** with backoff. After you fix the cause:

- Events younger than 72 hours are retried automatically; you can also click "Resend" in the
  PayRail dashboard to speed them up.
- Events older than 72 hours are not retried. Reconcile them with
  `quill-admin payrail reconcile --since <timestamp>` from the toolbox pod.

Webhook handling is idempotent on the PayRail event ID, so replaying an event twice is safe.

## Escalate

If payments are not marked as paid for more than 30 minutes for all customers, declare a SEV1.
