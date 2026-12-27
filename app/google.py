"""Google sign-in: verify the ID token that Google's button hands to the browser."""
import os

import jwt

from .errors import TwiggyError

CERTS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ["accounts.google.com", "https://accounts.google.com"]
_keys = jwt.PyJWKClient(CERTS_URL, cache_keys=True, timeout=10)


def client_id() -> str | None:
    return os.environ.get("GOOGLE_CLIENT_ID", "").strip() or None


def verify_google_token(credential) -> dict:
    cid = client_id()
    if not cid:
        raise TwiggyError("GOOGLE_DISABLED", "Google sign-in is not set up on this server", 404)
    try:
        key = _keys.get_signing_key_from_jwt(str(credential or "")).key
        claims = jwt.decode(str(credential), key, algorithms=["RS256"], audience=cid, issuer=ISSUERS,
                            options={"require": ["exp", "aud", "iss", "sub"]}, leeway=30)
    except jwt.PyJWTError:
        raise TwiggyError("INVALID_CREDENTIALS", "Google sign-in failed. Please try again.", 401)
    if not claims.get("email") or claims.get("email_verified") not in (True, "true"):
        raise TwiggyError("INVALID_CREDENTIALS", "Your Google account has no verified email", 401)
    return claims
