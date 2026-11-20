"""Primitivas de autenticación de S01 (T9).

Contraseñas Argon2id, sesiones opacas con caducidad, CSRF, throttling de
login y autenticación local. La identidad y la autorización por ruta se
integran en T16; este paquete no abre conexiones de tenant ni expone
endpoints.
"""

from app.auth import (
    authentication,
    csrf,
    errors,
    passwords,
    sessions,
    throttle,
    tokens,
    totp,
)
from app.auth.authentication import authenticate_login
from app.auth.csrf import (
    new_csrf_token,
    origin_is_allowed,
    require_allowed_origin,
    rotate_csrf_token,
    verify_csrf,
)
from app.auth.errors import (
    AuthenticationError,
    AuthenticationThrottledError,
    CsrfError,
    MfaChallengeClosedError,
    MfaError,
    MfaRequiredError,
    MfaThrottledError,
)
from app.auth.passwords import (
    DUMMY_PASSWORD_HASH,
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    PasswordVerification,
    hash_password,
    needs_rehash,
    validate_password_policy,
    verify_and_rehash,
    verify_password,
)
from app.auth.sessions import (
    SESSION_COOKIE_NAME,
    AccountRecord,
    IssuedSession,
    SessionPrincipal,
    clear_session_cookie,
    create_session,
    revoke_account_sessions,
    revoke_session,
    session_cookie,
    validate_session,
)
from app.auth.throttle import (
    ThrottleDecision,
    login_key,
    login_throttle_decision,
    source_key,
)
from app.auth.tokens import (
    SESSION_TOKEN_BYTES,
    generate_opaque_token,
    hash_opaque_token,
)
from app.auth.totp import (
    MfaElevation,
    MfaThrottleDecision,
    TotpEnrollment,
    elevation_is_valid,
    enroll_totp,
    mfa_throttle_decision,
    require_elevation,
    verify_totp,
)

__all__ = [
    "authentication",
    "csrf",
    "errors",
    "passwords",
    "sessions",
    "throttle",
    "tokens",
    "totp",
    "authenticate_login",
    "new_csrf_token",
    "origin_is_allowed",
    "require_allowed_origin",
    "rotate_csrf_token",
    "verify_csrf",
    "AuthenticationError",
    "AuthenticationThrottledError",
    "CsrfError",
    "MfaChallengeClosedError",
    "MfaError",
    "MfaRequiredError",
    "MfaThrottledError",
    "DUMMY_PASSWORD_HASH",
    "MAX_PASSWORD_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "PasswordVerification",
    "hash_password",
    "needs_rehash",
    "validate_password_policy",
    "verify_and_rehash",
    "verify_password",
    "SESSION_COOKIE_NAME",
    "AccountRecord",
    "IssuedSession",
    "SessionPrincipal",
    "clear_session_cookie",
    "create_session",
    "revoke_account_sessions",
    "revoke_session",
    "session_cookie",
    "validate_session",
    "ThrottleDecision",
    "login_key",
    "login_throttle_decision",
    "source_key",
    "SESSION_TOKEN_BYTES",
    "generate_opaque_token",
    "hash_opaque_token",
    "MfaElevation",
    "MfaThrottleDecision",
    "TotpEnrollment",
    "elevation_is_valid",
    "enroll_totp",
    "mfa_throttle_decision",
    "require_elevation",
    "verify_totp",
]

