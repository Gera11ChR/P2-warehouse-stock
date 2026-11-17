"""Private MFA proof for restricted control-plane writes, never stored in sessions.

The database runtime can write session rows, so a token hash/elevated_until alone
cannot authorize a SECURITY DEFINER call. Only successful TOTP verification issues
this HttpOnly capability; the DB verifies its MAC using an owner-only key.
"""
import hashlib
import hmac
import json
from datetime import datetime

from app.auth.tokens import hash_opaque_token
from app.config import MFA_ENCRYPTION_KEY

COOKIE_NAME = "p2_account_admin"
COOKIE_PATH = "/api/v1"


def signing_key() -> bytes:
    return hashlib.sha256(b"p2/account-admin/v1\0" + MFA_ENCRYPTION_KEY.encode()).digest()


def issue_capability(*, account_id: str, organization_id: str,
                     session_token: str, expires_at: datetime) -> str:
    body = json.dumps({"v": 1, "a": account_id, "o": organization_id,
                       "s": hash_opaque_token(session_token),
                       "e": int(expires_at.timestamp())}, sort_keys=True, separators=(",", ":"))
    return body + "." + hmac.new(signing_key(), body.encode(), hashlib.sha256).hexdigest()


def matches_session(capability: str | None, *, account_id: str,
                    organization_id: str | None, session_token: str) -> bool:
    """Do not let a web caller mix one principal's session with another's proof."""
    if not capability or not organization_id or len(capability) > 1024:
        return False
    try:
        body, signature = capability.rsplit(".", 1)
        expected = hmac.new(signing_key(), body.encode(), hashlib.sha256).hexdigest()
        proof = json.loads(body)
        return (hmac.compare_digest(signature, expected) and isinstance(proof, dict)
                and proof.get("a") == account_id and proof.get("o") == organization_id
                and proof.get("s") == hash_opaque_token(session_token))
    except (ValueError, TypeError):
        return False
