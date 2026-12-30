import httpx
import pytest

from app.errors import ApiError
from app.search import SearchIndex


def index(*answers):
    """An index whose HTTP calls give these answers one after the other."""
    calls = []

    def answer(request):
        calls.append(request)
        result = answers[len(calls) - 1]
        if isinstance(result, Exception):
            raise result
        return httpx.Response(200, json=result)

    search = SearchIndex("http://meili", "", "tickets")
    search._http = httpx.Client(base_url="http://meili", transport=httpx.MockTransport(answer))
    return search, calls


def test_a_dropped_connection_is_tried_once_more():
    search, calls = index(httpx.RemoteProtocolError("closed"), {"hits": []})
    assert search._search(q="x") == {"hits": []}
    assert len(calls) == 2


def test_an_outage_is_reported_after_the_second_try():
    search, calls = index(httpx.ConnectError("down"), httpx.ConnectError("down"))
    with pytest.raises(ApiError) as e:
        search._search(q="x")
    assert (e.value.status, e.value.code, len(calls)) == (503, "SEARCH_UNAVAILABLE", 2)


def test_a_timeout_is_not_repeated():
    search, calls = index(httpx.ReadTimeout("slow"))
    with pytest.raises(ApiError):
        search._search(q="x")
    assert len(calls) == 1
