# ADR 0001: Use PostgreSQL as the ingestion job queue

**Status:** accepted

Ingestion jobs run from a few times an hour to once a month. A dedicated broker (Celery + Redis/RabbitMQ) would add a service and a failure mode for very little throughput. Jobs live in `ingestion_jobs` and are claimed with `UPDATE … WHERE id = (SELECT … FOR UPDATE SKIP LOCKED)`, which is safe with several workers. Redis is kept optional: the system works without it, and only caching and rate limiting use it.

**Consequences:** job history, logs and data share one transactional store and one backup. If throughput ever needs a broker, the runner's `run_job(job_id)` interface stays the same.
