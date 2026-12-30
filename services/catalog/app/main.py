from fastapi import FastAPI

from app.errors import install_error_handlers
from app.logs import install_logging
from app.metrics import install_metrics
from app.routers import events

app = FastAPI(
    title="Gişe Catalog API",
    version="1.0.0",
    description="Events, search, posters and reviews. Prices and ticket stock belong to the Booking API. Times are UTC.",
    docs_url="/api/v1/catalog/docs",
    openapi_url="/api/v1/catalog/openapi.json",
    redoc_url=None,
)
install_logging(app)
install_metrics(app)
install_error_handlers(app)
app.include_router(events.router)
app.include_router(events.internal)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"service": "catalog", "status": "ok"}
