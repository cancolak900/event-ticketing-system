from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.metrics import install_metrics


def test_requests_are_counted_by_route_and_status():
    app = FastAPI()
    install_metrics(app)

    @app.get("/things/{thing_id}")
    def thing(thing_id: str):
        return {}

    client = TestClient(app)
    for address in ("/things/1", "/things/2", "/missing"):
        client.get(address)
    text = client.get("/metrics").text
    assert 'http_request_duration_seconds_count{method="GET",route="/things/{thing_id}",status="200"} 2.0' in text
    assert 'route="unknown",status="404"} 1.0' in text
    assert "/things/1" not in text
