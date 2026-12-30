import pytest

from app.media import image_type


@pytest.mark.parametrize("head, expected", [
    (b"\xff\xd8\xff\xe0" + b"0" * 12, "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n" + b"0" * 8, "image/png"),
    (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
    (b"RIFF\x00\x00\x00\x00WAVEfmt ", None),
    (b"<svg onload=alert(1)>", None),
    (b"", None),
])
def test_image_type_is_read_from_the_content(head, expected):
    assert image_type(head) == expected
