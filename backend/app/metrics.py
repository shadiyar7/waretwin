from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "waretwin_http_requests_total",
    "Total HTTP requests handled by FastAPI",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "waretwin_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

WS_CONNECTIONS = Gauge(
    "waretwin_ws_connections",
    "Active WebSocket client connections",
)

OUTBOX_PUBLISHED_TOTAL = Counter(
    "waretwin_outbox_published_total",
    "Total outbox events published to Kafka",
)

KAFKA_CONSUMED_TOTAL = Counter(
    "waretwin_kafka_consumed_total",
    "Total Kafka events processed by worker",
    ["event_type", "result"],
)
