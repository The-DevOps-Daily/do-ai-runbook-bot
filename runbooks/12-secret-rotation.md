# Runbook: Rotate secrets and handle a leaked credential

Secrets live in HashiCorp Vault. quill-api reads them at start-up through the Vault Agent sidecar.

| Secret | Vault path | Normal rotation |
| --- | --- | --- |
| Postgres app user password | `secret/quill/prod/db` | every 90 days |
| PayRail webhook signing secret | `secret/quill/prod/payrail` | every 180 days |
| SMTP relay password | `secret/quill/prod/smtp` | every 180 days |

## Planned rotation of the Postgres password

The app user has two roles, `quill_app_a` and `quill_app_b`, so you can rotate with no downtime.

1. Set a new password on the role that is **not** in use (see `active_role` in Vault).
2. Write the new role and password to `secret/quill/prod/db` and set `active_role` to it.
3. Restart quill-api and quill-worker so they read the new secret:
   `kubectl rollout restart deploy/quill-api deploy/quill-worker -n quill`
4. After 24 hours, lock the old role: `ALTER ROLE quill_app_a NOLOGIN;` (or `_b`).

## Leaked credential

If a secret was pushed to Git, pasted in a public channel or found in logs:

1. Page **Quill Security** (see the escalation runbook). Treat it as SEV2 at least.
2. Rotate the secret **within 1 hour** of discovery, even if the leak looks harmless.
3. Removing the secret from Git history does not make it safe. Rotation is the fix.
4. Check the audit logs for use of the old credential since the leak time.
