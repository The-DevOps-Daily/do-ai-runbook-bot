# Runbook: TLS certificate close to expiry on the public edge

Scope: the public certificates for `api.quillstack.example` and `app.quillstack.example`.
These are issued by cert-manager with Let's Encrypt on the `prod-ams3` Kubernetes cluster.
Internal service certificates are out of scope for this runbook.

## Alert

`QuillCertExpiringSoon` fires when a public certificate expires in less than **14 days**.
cert-manager normally renews at 30 days, so this alert means renewal has failed for two weeks.

## Check the certificate

1. `kubectl get certificate -n edge`
2. `kubectl describe certificate quill-api-tls -n edge` and read the Events section.
3. Check the latest order and challenge:
   `kubectl get order,challenge -n edge`
4. The most common causes are:
   - The HTTP-01 challenge path `/.well-known/acme-challenge/` is blocked by a WAF rule.
   - The DNS record for the name does not point at the edge load balancer any more.

## Force a renewal

After you fix the cause, force a renewal:

```bash
cmctl renew quill-api-tls -n edge
```

Wait for `READY=True` in `kubectl get certificate -n edge`. This usually takes 1 to 3 minutes.

## Rate limits

Let's Encrypt allows **5 duplicate certificates per week** for the same set of names. Do not run
`cmctl renew` in a loop. If you hit the limit, switch the issuer to `letsencrypt-backup`
(ZeroSSL) in the Certificate resource and renew once.

## Escalate

If the certificate expires in less than **72 hours** and renewal still fails, declare a SEV2 and
upload the emergency certificate stored in Vault at `secret/quill/prod/tls-emergency`.
