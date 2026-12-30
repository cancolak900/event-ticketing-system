from fastapi import FastAPI

app = FastAPI(
    title="Catalog API",
    version="1.0.0",
    docs_url="/api/v1/catalog/docs",
    openapi_url="/api/v1/catalog/openapi.json",
)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"service": "catalog", "status": "ok"}
