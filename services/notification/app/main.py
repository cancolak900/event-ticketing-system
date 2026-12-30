from fastapi import FastAPI

app = FastAPI(
    title="Notification API",
    version="1.0.0",
    docs_url="/api/v1/notification/docs",
    openapi_url="/api/v1/notification/openapi.json",
)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"service": "notification", "status": "ok"}
