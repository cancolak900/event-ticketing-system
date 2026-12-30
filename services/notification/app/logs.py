import json
import logging
import time
from datetime import UTC, datetime

from fastapi import FastAPI, Request


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {"time": datetime.fromtimestamp(record.created, UTC).isoformat(), "level": record.levelname,
                "service": "notification", "message": record.getMessage(), **getattr(record, "fields", {})}
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    for name in ("notification", "worker"):
        log = logging.getLogger(name)
        log.handlers, log.propagate = [handler], False
        log.setLevel(logging.INFO)


def install_logging(app: FastAPI) -> None:
    configure_logging()
    log = logging.getLogger("notification")

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if request.url.path not in ("/health", "/metrics"):
                log.info("request", extra={"fields": {
                    "requestId": request.headers.get("x-request-id"), "method": request.method,
                    "path": request.url.path, "status": status,
                    "durationMs": round((time.perf_counter() - started) * 1000, 1)}})
