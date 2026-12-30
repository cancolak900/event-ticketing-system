"""Prometheus metrics of a service. Every service has an identical copy; CI checks that.

They are served on /metrics, which the gateway does not route, so only the Prometheus container can read them.
"""
import time

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Histogram, generate_latest

REQUESTS = Histogram("http_request_duration_seconds", "Time to answer, by route and status",
                     ["method", "route", "status"],
                     buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10))
INTERNAL = {"/health", "/metrics"}


def install_metrics(app: FastAPI) -> None:
    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.middleware("http")
    async def measure(request: Request, call_next):
        started, status = time.perf_counter(), 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if request.url.path not in INTERNAL:
                # The template, not the address: one series per route instead of one per event.
                route = getattr(request.scope.get("route"), "path", "unknown")
                REQUESTS.labels(request.method, route, status).observe(time.perf_counter() - started)
