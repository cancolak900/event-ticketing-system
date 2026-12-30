"""Renders kong.yml from the template.

Kong OSS cannot read a JWKS endpoint, so the current Cognito signing keys are fetched here and
written as one JWT credential per key id (kid). Run again if Cognito ever rotates its keys.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat


def fetch_keys(url: str) -> list[dict]:
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=5) as response:
                return json.load(response)["keys"]
        except OSError as e:
            print(f"JWKS attempt {attempt + 1} failed: {e}", file=sys.stderr)
            time.sleep(2**attempt)
    sys.exit("could not load the Cognito signing keys")


def credentials(keys: list[dict]) -> list[dict]:
    return [
        {
            "key": key["kid"],
            "algorithm": "RS256",
            "rsa_public_key": jwt.PyJWK(key).key.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo).decode(),
        }
        for key in keys
    ]


def main() -> None:
    region, pool = os.environ["COGNITO_REGION"], os.environ["COGNITO_USER_POOL_ID"]
    keys = fetch_keys(f"https://cognito-idp.{region}.amazonaws.com/{pool}/.well-known/jwks.json")
    origins = [o.strip() for o in os.environ["CORS_ORIGINS"].split(",") if o.strip()]
    # JSON is valid YAML, so values can be placed in the template without quoting problems.
    text = Path("kong.template.yml").read_text()
    text = text.replace("__JWT_CREDENTIALS__", json.dumps(credentials(keys)))
    text = text.replace("__CORS_ORIGINS__", json.dumps(origins))
    text = text.replace("__RATE_LIMIT__", str(int(os.environ.get("RATE_LIMIT_PER_MINUTE", "300"))))
    Path("/config/kong.yml").write_text(text)
    print(f"kong.yml written with {len(keys)} signing keys")


if __name__ == "__main__":
    main()
