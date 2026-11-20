"""REQ-AUTHN-002: Argon2id dependency smoke test."""

import pytest
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


def test_REQ_AUTHN_002_argon2id_hash_and_verify() -> None:
    hasher = PasswordHasher()
    digest = hasher.hash("correct horse battery staple")
    assert digest.startswith("$argon2id$")
    assert hasher.verify(digest, "correct horse battery staple")
    with pytest.raises(VerifyMismatchError):
        hasher.verify(digest, "incorrect horse battery staple")
