"""Contraseñas Argon2id y política mínima (REQ-AUTHN-002, plan §3.4).

Solo se persiste el hash codificado de Argon2id. La contraseña en claro no
se registra, devuelve ni incluye en excepciones. El rehash se ofrece a la
capa de login para actualizar parámetros sin exigir al usuario cambiarla.
"""

from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import (
    HashingError,
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

_HASHER = PasswordHasher()
_DUMMY_PASSWORD = "dummy-password-for-timing-only"
DUMMY_PASSWORD_HASH = _HASHER.hash(_DUMMY_PASSWORD)


@dataclass(frozen=True)
class PasswordVerification:
    valid: bool
    updated_hash: str | None = None


def validate_password_policy(password: str) -> None:
    if not isinstance(password, str):
        raise ValueError("la contraseña debe ser texto")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise ValueError(
            "la contraseña debe tener entre "
            f"{MIN_PASSWORD_LENGTH} y {MAX_PASSWORD_LENGTH} caracteres"
        )


def hash_password(password: str) -> str:
    validate_password_policy(password)
    return _HASHER.hash(password)


def needs_rehash(encoded_hash: str) -> bool:
    try:
        return bool(_HASHER.check_needs_rehash(encoded_hash))
    except (InvalidHashError, VerificationError):
        return False


def verify_and_rehash(
    password: str, encoded_hash: str
) -> PasswordVerification:
    if not encoded_hash:
        return PasswordVerification(valid=False)
    try:
        _HASHER.verify(encoded_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return PasswordVerification(valid=False)

    if not _HASHER.check_needs_rehash(encoded_hash):
        return PasswordVerification(valid=True)
    try:
        return PasswordVerification(
            valid=True, updated_hash=_HASHER.hash(password)
        )
    except HashingError:
        return PasswordVerification(valid=True)


def verify_password(password: str, encoded_hash: str) -> bool:
    return verify_and_rehash(password, encoded_hash).valid
