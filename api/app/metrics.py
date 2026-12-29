from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "edxso_http_requests_total",
    "Total HTTP requests handled by FastAPI.",
    ["method", "route", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "edxso_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ["method", "route"],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

JOBS_CREATED_TOTAL = Counter(
    "edxso_jobs_created_total",
    "Total video generation jobs accepted.",
    ["idempotent_replay"],
)

JOBS_TERMINAL_TOTAL = Counter(
    "edxso_jobs_terminal_total",
    "Total jobs reaching a terminal state.",
    ["status"],
)

JOBS_RECONCILED_TOTAL = Counter(
    "edxso_jobs_reconciled_total",
    "Total stale jobs reconciled by the background reconciler.",
    ["reason"],
)

JOB_QUEUE_LENGTH = Gauge(
    "edxso_job_queue_length",
    "Number of jobs currently queued or waiting in outbox.",
)

JOB_OLDEST_AGE_SECONDS = Gauge(
    "edxso_job_oldest_age_seconds",
    "Age in seconds of the oldest non-terminal queued job.",
)

OUTBOX_PENDING_COUNT = Gauge(
    "edxso_outbox_pending_count",
    "Number of pending rows in job_outbox awaiting dispatch to Redis.",
)

WORKER_HEALTHY = Gauge(
    "edxso_worker_healthy",
    "1 if at least one fresh worker heartbeat is present in Redis, else 0.",
)

CREDIT_RESERVATIONS_OUTSTANDING = Gauge(
    "edxso_credit_reservations_outstanding",
    "Total reserved credits currently held for non-terminal jobs.",
)

AUTH_FAILURES_TOTAL = Counter(
    "edxso_auth_failures_total",
    "Total authentication or authorization failures (401/403).",
    ["status", "reason"],
)

RATE_LIMIT_HITS_TOTAL = Counter(
    "edxso_rate_limit_hits_total",
    "Total requests rejected by API rate limits.",
    ["scope"],
)

ADMIN_ACTIONS_TOTAL = Counter(
    "edxso_admin_actions_total",
    "Total privileged admin actions executed.",
    ["action"],
)
