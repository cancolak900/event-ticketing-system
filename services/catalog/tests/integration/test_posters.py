"""Also runs against a real bucket: leave S3_ENDPOINT empty and set MEDIA_BUCKET."""
import httpx
import pytest

from app import media
from app.config import get_settings

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200
real_s3_only = pytest.mark.skipif(bool(get_settings().s3_endpoint), reason="the emulator does not check upload policies")


@pytest.fixture
def poster(client, create, org):
    event = create()
    url = f"/api/v1/events/{event['id']}"

    class Poster:
        event_url = url

        def upload(self, content, content_type="image/png", send_type=None):
            form = client.post(url + "/poster-uploads", headers={"as": org}, json={"contentType": content_type})
            assert form.status_code == 201, form.text
            self.id = form.json()["uploadId"]
            self.key = form.json()["fields"]["key"]
            fields = form.json()["fields"]
            if send_type:
                fields["Content-Type"] = send_type
            return httpx.post(form.json()["url"], data=fields, files={"file": content}, timeout=20)

        def confirm(self, upload_id=None):
            return client.put(url + "/poster", headers={"as": org}, json={"uploadId": upload_id or self.id})

    p = Poster()
    yield p
    keys = [k for k in (getattr(p, "key", None), getattr(p, "key", "").replace("uploads/", "posters/")) if k]
    if keys:
        media._s3().delete_objects(Bucket=get_settings().media_bucket, Delete={"Objects": [{"Key": k} for k in keys]})


def test_uploaded_poster_is_shown_with_the_event(client, poster):
    assert poster.upload(PNG).status_code == 204
    assert client.get(poster.event_url).json()["posterUrl"] is None
    assert poster.confirm().status_code == 200
    image = httpx.get(client.get(poster.event_url).json()["posterUrl"], timeout=20)
    assert (image.status_code, image.content, image.headers["content-type"]) == (200, PNG, "image/png")


def test_file_that_is_not_an_image_is_refused(client, poster):
    poster.upload(b"<script>alert(1)</script>")
    r = poster.confirm()
    assert (r.status_code, r.json()["error"]["code"]) == (422, "INVALID_IMAGE")
    assert client.get(poster.event_url).json()["posterUrl"] is None


def test_confirming_without_an_upload_is_refused(poster):
    r = poster.confirm("0" * 32)
    assert (r.status_code, r.json()["error"]["code"]) == (404, "UPLOAD_NOT_FOUND")


@real_s3_only
def test_s3_refuses_large_files_and_other_types(poster):
    assert poster.upload(PNG + b"0" * media.MAX_BYTES).status_code == 400
    assert poster.upload(PNG, send_type="text/html").status_code == 403


@real_s3_only
def test_poster_is_not_readable_without_a_signature(client, poster):
    poster.upload(PNG)
    poster.confirm()
    signed = client.get(poster.event_url).json()["posterUrl"]
    assert httpx.get(signed.split("?")[0], timeout=20).status_code == 403
