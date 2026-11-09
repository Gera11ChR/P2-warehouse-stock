"""T20: owned, disposable T6 cluster for both regression bootstraps.

No URL supplied by the shell or a developer .env is a bootstrap target.
The legacy migration tests require the *name* p2_test; that database is a
new clone inside this private cluster, never the existing application DB.
"""

from contextlib import ExitStack
import os
from typing import Any

import psycopg

from tests.helpers.entorno_aislado import crear_entorno_aislado

_stack = ExitStack()
_info: dict[str, Any] | None = None


def suite_environment() -> dict[str, Any]:
    global _info
    if _info is not None:
        return _info
    try:
        info = _stack.enter_context(crear_entorno_aislado())
        with psycopg.connect(info["admin_url"], autocommit=True) as conn:
            conn.execute("CREATE DATABASE p2_test TEMPLATE dms_t_tpl")
        legacy = f"postgresql+psycopg://p2admin@/p2_test?host={info['sock']}"
        os.environ.update(
            P2_ENV="development",
            ALLOWED_ORIGINS="http://localhost:5173,http://127.0.0.1:5173",
            P2_ADMIN_DATABASE_URL=info["admin_url"],
            P2_TEST_DATABASE_URL=legacy,
            P2_DATABASE_URL=legacy,
            P2_CONTROL_DATABASE_URL=info["control_url"],
        )
        # Application configuration must not inherit durable developer secrets.
        for name in ("P2_MFA_ENCRYPTION_KEY", "P2_MFA_ENCRYPTION_KEYS",
                     "P2_TENANT_SECRETS_FILE"):
            os.environ.pop(name, None)
        _info = {**info, "legacy_url": legacy,
                 "legacy_native_url": legacy.replace("+psycopg", "")}
        return _info
    except BaseException:
        _stack.close()
        raise


def close_suite_environment() -> None:
    _stack.close()
