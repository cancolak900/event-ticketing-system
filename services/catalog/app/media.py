"""Event posters in a private S3 bucket.

The browser uploads straight to uploads/ with a short-lived signed form. Confirming checks the real file
and copies it to posters/, so what was checked is what gets shown. Unconfirmed uploads expire after a day.
"""
import uuid
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import get_settings
from app.errors import ApiError

MAX_BYTES = 5 * 1024 * 1024
UPLOAD_SECONDS = 300
VIEW_SECONDS = 3600


@lru_cache
def _s3(for_browser: bool = False):
    s = get_settings()
    config = Config(signature_version="s3v4", connect_timeout=2, read_timeout=5,
                    s3={"addressing_style": "path" if s.s3_endpoint else "virtual"})
    # The regional endpoint is explicit because signed URLs for the global one can be redirected.
    local = s.s3_public_endpoint if for_browser and s.s3_public_endpoint else s.s3_endpoint
    endpoint = local or f"https://s3.{s.aws_region}.amazonaws.com"
    return boto3.client("s3", region_name=s.aws_region, endpoint_url=endpoint, config=config)


def image_type(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def start_upload(event_id: str, content_type: str) -> dict:
    upload_id = uuid.uuid4().hex
    form = _s3(for_browser=True).generate_presigned_post(
        get_settings().media_bucket, f"uploads/{event_id}/{upload_id}",
        Fields={"Content-Type": content_type},
        Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, MAX_BYTES]],
        ExpiresIn=UPLOAD_SECONDS)
    return {"upload_id": upload_id, "url": form["url"], "fields": form["fields"], "max_bytes": MAX_BYTES,
            "expires_in": UPLOAD_SECONDS}


def confirm_upload(event_id: str, upload_id: str) -> str:
    """Returns the key of the stored poster."""
    bucket, source = get_settings().media_bucket, f"uploads/{event_id}/{upload_id}"
    try:
        found = _s3().get_object(Bucket=bucket, Key=source, Range="bytes=0-15")
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            raise ApiError(404, "UPLOAD_NOT_FOUND", "The image was not uploaded or has expired. Upload it again.")
        raise
    size = int(found["ContentRange"].rsplit("/", 1)[1])
    actual = image_type(found["Body"].read())
    if actual is None or size > MAX_BYTES:
        raise ApiError(422, "INVALID_IMAGE", "Use a JPEG, PNG or WebP file up to 5 MB.")
    target = f"posters/{event_id}/{upload_id}"
    _s3().copy_object(Bucket=bucket, Key=target, CopySource={"Bucket": bucket, "Key": source},
                      CopySourceIfMatch=found["ETag"], MetadataDirective="REPLACE", ContentType=actual,
                      CacheControl="public, max-age=31536000, immutable")
    return target


def poster_url(key: str | None) -> str | None:
    if key is None:
        return None
    s = get_settings()
    if s.media_base_url:
        return f"{s.media_base_url.rstrip('/')}/{key}"
    return _s3(for_browser=True).generate_presigned_url("get_object", Params={"Bucket": s.media_bucket, "Key": key},
                                        ExpiresIn=VIEW_SECONDS)
