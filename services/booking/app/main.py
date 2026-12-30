from fastapi import FastAPI

from app.errors import install_error_handlers
from app.logs import install_logging
from app.metrics import install_metrics
from app.routers import bookings, offers

app = FastAPI(
    title="Gişe Booking API",
    version="1.0.0",
    description="Dates, ticket stock, prices and bookings. Amounts are integers in kurus. Times are UTC.",
    docs_url="/api/v1/booking/docs",
    openapi_url="/api/v1/booking/openapi.json",
    redoc_url=None,
)
install_logging(app)
install_metrics(app)
install_error_handlers(app)
app.include_router(bookings.router)
app.include_router(offers.router)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"service": "booking", "status": "ok"}
