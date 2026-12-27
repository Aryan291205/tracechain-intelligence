"""Prometheus metrics instrumentation for TRACECHAIN INTELLIGENCE."""
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from fastapi import Response

HTTP_REQUESTS_TOTAL = Counter(
    "tracechain_http_requests_total",
    "Total HTTP requests handled by TRACECHAIN API",
    ["method", "path", "status_code"],
)

HTTP_REQUEST_LATENCY = Histogram(
    "tracechain_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0),
)

SECURITY_EVENTS_TOTAL = Counter(
    "tracechain_security_events_total",
    "Count of security-relevant audit events",
    ["action"],
)


def metrics_response() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
