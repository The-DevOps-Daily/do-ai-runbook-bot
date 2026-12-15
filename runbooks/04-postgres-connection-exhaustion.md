# Runbook: Postgres connection exhaustion

quill-api connects to Postgres through PgBouncer. PgBouncer runs in **transaction** pooling mode.

| Setting | Value |
| --- | --- |
| PgBouncer `max_client_conn` | 2000 |
| PgBouncer `default_pool_size` | 40 |
| Postgres `max_connections` | 200 |
| Postgres `idle_in_transaction_session_timeout` | 60s |

## Symptoms

- quill-api logs `FATAL: sorry, too many clients already` (Postgres is full), or
- quill-api logs `no more connections allowed (max_client_conn)` (PgBouncer is full).
- `QuillDbConnectionsHigh` fires when Postgres is above 85% of `max_connections`.

## Find the cause

1. Connect to the PgBouncer admin console: `psql -h pgbouncer.quill.internal -p 6432 -U pgbouncer pgbouncer`
2. Run `SHOW POOLS;`. A high `cl_waiting` count means clients are queueing for a server connection.
3. On the primary, look for sessions stuck in a transaction:

```sql
SELECT pid, usename, application_name, state, now() - xact_start AS xact_age
FROM pg_stat_activity
WHERE state = 'idle in transaction'
ORDER BY xact_age DESC;
```

4. Check who connects directly and skips PgBouncer:
   `SELECT application_name, count(*) FROM pg_stat_activity GROUP BY 1 ORDER BY 2 DESC;`
   Only `pgbouncer`, `pgbackrest` and `quill-migrate` should connect directly.

## Fix

- Terminate sessions that have been idle in a transaction for more than **10 minutes**:
  `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE state = 'idle in transaction' AND now() - xact_start > interval '10 minutes';`
- If a batch job or a developer laptop connects directly, block it and ask it to use PgBouncer.
- If quill-worker was scaled up, scale it back. Each worker replica holds up to 8 connections.

## Do not

- Do not raise Postgres `max_connections` above **300** without the DBA on-call. Each connection uses
  memory and the primary is sized for 300 at most.
- Do not restart the primary to clear connections. Restart PgBouncer instead:
  `kubectl rollout restart deploy/pgbouncer -n data`.
