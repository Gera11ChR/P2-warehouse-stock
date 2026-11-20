"""Entorno Alembic de la cadena de CONTROL (base central `dms_control`).

La cadena de control es independiente de la cadena de tenants
(`alembic/env.py`) y se dirige EXCLUSIVAMENTE a `P2_CONTROL_DATABASE_URL`
nunca a `P2_DATABASE_URL`; ninguna migración de control toca una base
operativa. El rol de runtime al que se conceden INSERT/SELECT en
`security_audit` se inyecta con `-x control_runtime_role=<rol>` o con la
variable `P2_CONTROL_RUNTIME_ROLE` (por defecto `dms_control_rt`).
"""

import os
import re
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config import CONTROL_DATABASE_URL

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

_ROL_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")


def _runtime_role() -> str:
    x_args = context.get_x_argument(as_dictionary=True)
    role = (
        x_args.get("control_runtime_role")
        or os.environ.get("P2_CONTROL_RUNTIME_ROLE")
        or "dms_control_rt"
    )
    if not _ROL_RE.match(role):
        raise RuntimeError(
            f"control_runtime_role inválido: {role!r} "
            "(solo identificadores SQL simples)"
        )
    return role


config.attributes["control_runtime_role"] = _runtime_role()


def run_migrations_offline() -> None:
    context.configure(
        url=CONTROL_DATABASE_URL,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = CONTROL_DATABASE_URL
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
