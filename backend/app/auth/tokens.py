"""Tokens opacos y su representación persistida (plan S01 §3.4).

El valor en claro solo se entrega al cliente en la respuesta/cookie; la
base de control guarda exclusivamente el SHA-256 hexadecimal.
"""

import hashlib
import secrets

SESSION_TOKEN_BYTES = 32


def generate_opaque_token(nbytes: int = SESSION_TOKEN_BYTES) -> str:
    if nbytes < 16:
        raise ValueError("el token opaco requiere al menos 16 bytes")
    return secrets.token_urlsafe(nbytes)


def hash_opaque_token(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("token opaco inválido")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
