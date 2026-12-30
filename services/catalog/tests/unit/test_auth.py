import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.auth import TokenVerifier, User, require_organizer
from app.errors import ApiError

ISSUER, CLIENT = "https://issuer.test/pool", "web-client"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
verifier = TokenVerifier(ISSUER, CLIENT, lambda _: KEY.public_key())


def token(key=KEY, **overrides):
    claims = {"sub": "u1", "iss": ISSUER, "client_id": CLIENT, "token_use": "access", "exp": time.time() + 60}
    return jwt.encode({k: v for k, v in (claims | overrides).items() if v is not None}, key, algorithm="RS256")


def test_access_token_gives_user_and_role():
    assert verifier.verify(token()) == User("u1", is_organizer=False)
    assert verifier.verify(token(**{"cognito:groups": ["organizer"]})) == User("u1", is_organizer=True)


@pytest.mark.parametrize("overrides", [
    {"token_use": "id"}, {"client_id": "other-app"}, {"iss": "https://evil.test"}, {"exp": time.time() - 1},
    {"exp": None}, {"sub": None},
])
def test_tokens_that_are_not_ours_or_expired_are_refused(overrides):
    with pytest.raises(jwt.PyJWTError):
        verifier.verify(token(**overrides))


def test_token_signed_with_another_key_is_refused():
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(jwt.InvalidSignatureError):
        verifier.verify(token(key=other))


def test_only_organizers_pass_the_role_check():
    organizer = User("o", True)
    assert require_organizer(organizer) is organizer
    with pytest.raises(ApiError, match="Only event organizers"):
        require_organizer(User("c", False))
