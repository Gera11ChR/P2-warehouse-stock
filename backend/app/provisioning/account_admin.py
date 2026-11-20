"""Idempotent owner-only installation of the bounded account administration gate.

No table DML is granted to runtime. The capability key is derived from the existing
MFA encryption configuration, never embedded in function definitions or audit.
"""
import json
import os
from pathlib import Path
import stat

import psycopg
from psycopg import sql

from app.auth.account_capability import signing_key
from app.auth.permissions import ROLE_SZ, ROLE_TC, ceiling_for_role, permissions_for_role
from app.config import (MFA_ELEVATION_TTL_SECONDS, SESSION_IDLE_SECONDS,
                        SESSION_ABSOLUTE_SECONDS, PERSISTENT_SESSION_IDLE_SECONDS,
                        PERSISTENT_SESSION_ABSOLUTE_SECONDS)


def install_account_admin(conn: psycopg.Connection, runtime_role: str = "dms_control_rt", *,
                          verify_key: bool = False) -> None:
    with conn.transaction():
        row = conn.execute("SELECT current_user, pg_get_userbyid(datdba) FROM pg_database "
                           "WHERE datname=current_database()").fetchone()
        if row is None or row[0] != row[1]:
            raise RuntimeError("account administration gate must be installed by the control database owner")
        conn.execute("CREATE TABLE IF NOT EXISTS public.account_admin_key "
                     "(singleton boolean PRIMARY KEY CHECK(singleton), file_path text NOT NULL)")
        key_owner = conn.execute("SELECT pg_get_userbyid(relowner) FROM pg_class "
                                 "WHERE oid='public.account_admin_key'::regclass").fetchone()
        function_owner = conn.execute("SELECT pg_get_userbyid(proowner) FROM pg_proc "
            "WHERE oid=to_regprocedure('public.manage_organization_account(text,text,jsonb)')").fetchone()
        if key_owner != (row[0],) or (function_owner is not None and function_owner != (row[0],)):
            raise RuntimeError("refusing account administration objects owned by another role")
        conn.execute("REVOKE ALL ON public.account_admin_key FROM PUBLIC")
        conn.execute(sql.SQL("REVOKE ALL ON public.account_admin_key FROM {}").format(sql.Identifier(runtime_role)))
        directory, oid = conn.execute("SELECT current_setting('data_directory'), oid::bigint "
                                      "FROM pg_database WHERE datname=current_database()").fetchone()  # type: ignore[misc]
        key_path = Path(directory) / f"p2_account_admin_{oid}.key"
        try:
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            fd = os.open(key_path, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                        or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size != 32):
                    raise RuntimeError("unsafe account administration capability key file")
                if verify_key and stream.read() != signing_key():
                    raise RuntimeError("persistent MFA capability key differs; no key rotation authorized")
        else:
            with os.fdopen(fd, "wb") as stream:
                stream.write(signing_key())
        conn.execute("INSERT INTO public.account_admin_key VALUES (true,%s) ON CONFLICT DO NOTHING", (str(key_path),))
        existing = conn.execute("SELECT file_path FROM public.account_admin_key WHERE singleton").fetchone()
        if existing != (str(key_path),):
            raise RuntimeError("refusing unexpected capability key file reference")
        configurable = {r: sorted(ceiling_for_role(r) - permissions_for_role(r)) for r in (ROLE_SZ, ROLE_TC)}
        initial = {r: sorted(permissions_for_role(r)) for r in (ROLE_SZ, ROLE_TC)}
        template = Path(__file__).with_name("account_admin.sql").read_text()
        statement = sql.SQL(template).format(
            configurable=sql.Literal(json.dumps(configurable)), initial=sql.Literal(json.dumps(initial)),
            ttl=sql.Literal(MFA_ELEVATION_TTL_SECONDS), idle=sql.Literal(SESSION_IDLE_SECONDS),
            absolute=sql.Literal(SESSION_ABSOLUTE_SECONDS),
            persistent_idle=sql.Literal(PERSISTENT_SESSION_IDLE_SECONDS),
            persistent_absolute=sql.Literal(PERSISTENT_SESSION_ABSOLUTE_SECONDS))
        conn.execute(statement)
        conn.execute("REVOKE ALL ON FUNCTION public.manage_organization_account(text,text,jsonb) FROM PUBLIC")
        conn.execute(sql.SQL("GRANT EXECUTE ON FUNCTION public.manage_organization_account(text,text,jsonb) TO {}")
                     .format(sql.Identifier(runtime_role)))
