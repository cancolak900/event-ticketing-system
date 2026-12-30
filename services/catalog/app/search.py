"""Event search in Meilisearch.

The index holds one document per ticket category of every date, not one per event. A filter such as
"2 tickets under 500 TRY on Friday" must be met by a single category; with one document per event, the price
of one category could match together with the stock of another. Results are made unique by event.

The index is a copy: it is always rebuilt from DynamoDB, and bookings never rely on it.
"""
import logging
import time
from datetime import date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import httpx

from app.config import get_settings
from app.errors import ApiError
from app.messaging import Unavailable

log = logging.getLogger("catalog")
ISTANBUL = ZoneInfo("Europe/Istanbul")
INDEX_SETTINGS = {
    "searchableAttributes": ["name", "city", "venue", "category", "description"],
    "filterableAttributes": ["eventId", "category", "startsAt", "salesCloseAt", "price", "available", "rating"],
    "sortableAttributes": ["price", "rating", "startsAt"],
    "distinctAttribute": "eventId",
    # An explicit sort decides first. Without one, "sort" is not used and relevance decides. The documents of one event
    # are equally relevant, so the last two rules choose which of them is shown: its next date, at the lowest price.
    "rankingRules": ["sort", "words", "typo", "proximity", "attribute", "exactness", "startsAt:asc", "price:asc"],
    "pagination": {"maxTotalHits": 10_000},
}
# The first document of an event in this order is the one shown: its next date with the cheapest ticket of that date,
# or its cheapest (dearest) ticket when sorting by price.
NEXT_DATE = ["startsAt:asc", "price:asc"]
SORTS = {"price": ["price:asc", "startsAt:asc"], "-price": ["price:desc", "startsAt:asc"],
         "-rating": ["rating:desc", *NEXT_DATE], "date": NEXT_DATE}


class SearchIndex:
    def __init__(self, url: str, key: str, name: str):
        self._name = name
        headers = {"Authorization": f"Bearer {key}"} if key else {}
        self._http = httpx.Client(base_url=url, headers=headers, timeout=2)

    def _call(self, method: str, path: str, body=None) -> dict:
        response = self._http.request(method, path, json=body)
        response.raise_for_status()
        return response.json()

    # --- writing (worker) ---

    def _write(self, method: str, path: str, body=None) -> dict:
        """Meilisearch applies writes in order in the background; this returns once it has accepted one."""
        try:
            return self._call(method, f"/indexes/{self._name}{path}", body)
        except httpx.HTTPStatusError as e:
            if e.response.status_code < 500 and e.response.status_code not in (408, 429):
                raise
            raise Unavailable("Meilisearch") from e
        except httpx.HTTPError as e:
            raise Unavailable("Meilisearch") from e

    def configure(self) -> None:
        self._write("PATCH", "/settings", INDEX_SETTINGS)

    def replace_event(self, event: dict, offers: list[dict]) -> None:
        documents = [_document(event, o) for o in offers] if event["status"] == "PUBLISHED" else []
        if documents:
            self._write("PUT", "/documents?primaryKey=id", documents)
        else:
            self._write("POST", "/documents/delete", {"filter": f'eventId = "{event["id"]}"'})

    def wait_until_idle(self, seconds: float = 10) -> None:
        """For tests and maintenance: waits for accepted writes to become searchable."""
        deadline = time.monotonic() + seconds
        while self._call("GET", f"/tasks?indexUids={self._name}&statuses=enqueued,processing&limit=1")["results"]:
            if time.monotonic() > deadline:
                raise TimeoutError("indexing did not finish")
            time.sleep(0.05)

    # --- reading (API) ---

    def _search(self, **query) -> dict:
        for attempt in (1, 2):
            try:
                return self._call("POST", f"/indexes/{self._name}/search", query)
            except httpx.HTTPError as e:
                # A kept connection can be closed just as it is used again. A search changes nothing, so ask once more.
                if attempt == 1 and isinstance(e, (httpx.NetworkError, httpx.RemoteProtocolError)):
                    continue
                log.warning("search unavailable: %s", type(e).__name__)
                raise ApiError(503, "SEARCH_UNAVAILABLE",
                               "Search is not available right now. Try again in a minute.") from e

    def search(self, *, q: str | None, date_from: date | None, date_to: date | None, quantity: int,
               min_price: int | None, max_price: int | None, category: str | None, min_rating: float | None,
               sort: str | None, page: int, page_size: int) -> tuple[list[dict], int]:
        now = int(time.time())
        filters = [f"available >= {quantity}", f"salesCloseAt > {now}", f"startsAt > {now}"]
        if date_from:
            filters.append(f"startsAt >= {_midnight(date_from)}")
        if date_to:
            filters.append(f"startsAt < {_midnight(date_to + timedelta(days=1))}")
        if min_price is not None:
            filters.append(f"price >= {min_price}")
        if max_price is not None:
            filters.append(f"price <= {max_price}")
        if category:
            filters.append(f'category = "{category}"')
        if min_rating is not None:
            filters.append(f"rating >= {min_rating}")
        order = SORTS[sort] if sort else ([] if q else NEXT_DATE)
        found = self._search(q=q or "", filter=filters, sort=order, page=page,
                             hitsPerPage=page_size, matchingStrategy="all")
        return found["hits"], found["totalHits"]


def _midnight(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=ISTANBUL).timestamp())


def _timestamp(value: str) -> int:
    return int(datetime.fromisoformat(value).timestamp())


def _document(event: dict, offer: dict) -> dict:
    count = event["reviewCount"]
    return {
        "id": offer["categoryId"], "eventId": event["id"],
        **{k: event[k] for k in ("name", "city", "venue", "category", "description", "posterKey", "reviewCount")},
        "rating": round(event["ratingSum"] / count, 1) if count else None,
        "ticketName": offer["categoryName"],
        **{k: offer[k] for k in ("price", "memberPrice", "available")},
        "startsAt": _timestamp(offer["startsAt"]), "salesCloseAt": _timestamp(offer["salesCloseAt"]),
    }


@lru_cache
def get_index() -> SearchIndex:
    s = get_settings()
    return SearchIndex(s.meili_url, s.meili_key, s.search_index)
