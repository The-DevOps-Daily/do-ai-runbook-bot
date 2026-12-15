# Runbook: Postgres backup and point-in-time restore

## How backups work

- pgBackRest takes a **full backup every Sunday at 01:00 UTC** and a **differential backup every other
  night at 02:00 UTC**.
- WAL is archived continuously to the Spaces bucket `quill-pgbackrest` in region `ams3`.
- Retention is **14 days** of full backups. Anything older cannot be restored.
- A restore drill runs on the first Tuesday of each month on the `pg-restore-drill` Droplet.

## Check the last backup

```bash
sudo -u postgres pgbackrest --stanza=quill info
```

The `QuillBackupStale` alert fires when the newest backup is more than 30 hours old.

## Point-in-time restore

Use this when data was deleted or corrupted by mistake. **Never restore over the production primary.**
Always restore to a new host and copy the data back.

1. Create a new Droplet from the `pg-restore` snapshot.
2. Pick the target time, a few seconds before the bad change, in UTC.
3. Restore:

```bash
sudo -u postgres pgbackrest --stanza=quill --delta \
  --type=time --target="2026-01-15 10:41:00+00" \
  --target-action=promote restore
```

4. Start Postgres and check the data: `sudo systemctl start postgresql`.
5. Copy the missing rows back to production with `pg_dump --data-only -t <table>` and review the
   import with a second engineer.

A restore of the full database takes about **40 minutes**.

## Escalate

Page the Quill DBA service for every restore. A restore is at least a SEV2.
