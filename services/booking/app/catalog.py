"""Synchronous fallback for event data that has not arrived through the message broker yet."""
from typing import Protocol

import httpx

from app.config import get_settings
from app.errors import ApiError


class Catalog(Protocol):
    def get_event(self, event_id: str) -> dict | None: ...


class HttpCatalog:
    def __init__(self, base_url: str):
        self._client = httpx.Client(base_url=base_url, timeout=3)

    def get_event(self, event_id: str) -> dict | None:
        try:
            response = self._client.get(f"/internal/events/{event_id}")
            if response.status_code == 404:
                return None
            return response.raise_for_status().json()
        except httpx.HTTPError as e:
            raise ApiError(503, "CATALOG_UNAVAILABLE", "The event cannot be checked right now. Try again shortly.") from e


_catalog: HttpCatalog | None = None


def get_catalog() -> Catalog:
    global _catalog
    if _catalog is None:
        _catalog = HttpCatalog(get_settings().catalog_url)
    return _catalog
