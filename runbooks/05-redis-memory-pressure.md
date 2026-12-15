# Runbook: Redis memory pressure

Quillstack runs two separate Redis instances. They behave very differently when memory runs out.

| Instance | Use | `maxmemory` | Eviction policy |
| --- | --- | --- | --- |
| `redis-cache` | HTTP response and session cache | 6 GB | `allkeys-lru` |
| `redis-queue` | Background job queue for quill-worker | 4 GB | `noeviction` |

## Alert

`QuillRedisMemoryHigh` fires when either instance uses more than **90%** of `maxmemory`.

## redis-cache

Evictions on `redis-cache` are normal and safe: least recently used keys are dropped.
Only act if the hit rate drops below 80% (Grafana dashboard "Redis cache").

- Find big keys: `redis-cli -h redis-cache.quill.internal --bigkeys`
- If one tenant fills the cache, you may delete their keys with
  `redis-cli -h redis-cache.quill.internal --scan --pattern 'tenant:<id>:*' | xargs redis-cli -h redis-cache.quill.internal unlink`
- `FLUSHDB` on `redis-cache` is allowed as a last resort. Expect a short latency spike.

## redis-queue

`redis-queue` never evicts. When it is full, new jobs fail with `OOM command not allowed`.

1. Check the queue lengths: `redis-cli -h redis-queue.quill.internal llen queue:render` and `llen queue:email`.
2. If the render queue is large, follow the queue backlog runbook to add workers.
3. If the dead jobs set is large, export it and then trim it:
   `redis-cli -h redis-queue.quill.internal zcard dead`

**Never run `FLUSHALL` or `FLUSHDB` on `redis-queue`.** It deletes unprocessed customer jobs, such as
invoice emails, and they cannot be recovered.

## Escalate

If `redis-queue` stays above 95% for 15 minutes, page the platform on-call lead. The instance can be
resized to 8 GB from the DigitalOcean control panel; a resize causes about 30 seconds of downtime.
