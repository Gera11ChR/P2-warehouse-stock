"""Esquema inicial de la base de datos central de CONTROL (plan S01 §2.1).

Revision ID: 0001
Revises:
Create Date: 2026-11-05

Ocho tablas del plan §2.1: organizations, accounts, account_permissions,
sessions, security_audit, legacy_actor_map, provisioning_requests y
migration_manifest. Incluye CHECKs (rol de cuenta, estado de organización,
PA ⇔ sin organización), unicidad global de `lower(login)`, triggers
append-only en `security_audit` (UPDATE/DELETE/TRUNCATE rechazados) y la
concesión al rol de runtime de SOLO INSERT/SELECT en `security_audit`
(REVOKE ALL FROM PUBLIC primero). El rol se lee de
`config.attributes["control_runtime_role"]` inyectado por `env.py`.
"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
CREATE TABLE organizations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug text NOT NULL UNIQUE,
    display_name text NOT NULL,
    db_name text NOT NULL,
    db_host text NOT NULL,
    db_port integer NOT NULL,
    runtime_role text NOT NULL,
    state text NOT NULL,
    failed_step text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_organizations_state CHECK (
        state IN (
            'PROVISIONING',
            'PENDING_ADMIN_ACTIVATION',
            'ACTIVE',
            'FAILED',
            'SUSPENDED'
        )
    )
)
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE accounts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    login text NOT NULL,
    display_name text NOT NULL,
    role text NOT NULL,
    organization_id uuid REFERENCES organizations(id),
    active boolean NOT NULL DEFAULT false,
    password_hash text,
    totp_secret_enc text,
    totp_last_step bigint,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_accounts_role CHECK (role IN ('PA', 'OA', 'SZ', 'TC')),
    CONSTRAINT ck_accounts_pa_org CHECK (
        (role = 'PA') = (organization_id IS NULL)
    )
)
"""
        )
    )
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX uq_accounts_login_lower "
            "ON accounts (lower(login))"
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE account_permissions (
    account_id uuid NOT NULL REFERENCES accounts(id),
    permission text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, permission)
)
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE sessions (
    token_hash text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES accounts(id),
    csrf_hash text NOT NULL,
    persistent boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    revoked_at timestamptz,
    elevated_until timestamptz,
    totp_failures integer NOT NULL DEFAULT 0
)
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE security_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    organization_id uuid,
    actor text NOT NULL,
    event text NOT NULL,
    result text NOT NULL,
    target text,
    details jsonb NOT NULL DEFAULT '{}'::jsonb,
    correlation_id text
)
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE OR REPLACE FUNCTION fn_bloquear_mutacion_security_audit()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'security_audit es append-only (ledger inmutable): '
        'UPDATE, DELETE y TRUNCATE están prohibidos.'
        USING ERRCODE = 'P0001';
END;
$$ LANGUAGE plpgsql;
"""
        )
    )
    op.execute(
        sa.text(
            """
CREATE TRIGGER tg_security_audit_inmutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON security_audit
FOR EACH STATEMENT EXECUTE FUNCTION fn_bloquear_mutacion_security_audit()
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE legacy_actor_map (
    legacy_actor text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES accounts(id),
    created_at timestamptz NOT NULL DEFAULT now()
)
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE provisioning_requests (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    slug text NOT NULL,
    display_name text NOT NULL,
    first_oa_login text NOT NULL,
    first_oa_name text NOT NULL,
    requested_by text NOT NULL,
    status text NOT NULL,
    result text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""
        )
    )

    op.execute(
        sa.text(
            """
CREATE TABLE migration_manifest (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rollout text NOT NULL,
    database text NOT NULL,
    from_revision text,
    to_revision text NOT NULL,
    dry_run boolean NOT NULL DEFAULT false,
    outcome text NOT NULL,
    error text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_migration_manifest_rollout_database
        UNIQUE (rollout, database)
)
"""
        )
    )

    op.execute(
        sa.text("REVOKE ALL ON security_audit FROM PUBLIC")
    )

    ctx = op.get_context()
    if ctx.config is None:
        raise RuntimeError(
            "contexto de migración sin configuración de entorno"
        )
    role = ctx.config.attributes["control_runtime_role"]
    role_exists = (
        op.get_bind()
        .execute(
            sa.text("SELECT 1 FROM pg_roles WHERE rolname = :r"),
            {"r": role},
        )
        .first()
        is not None
    )
    if role_exists:
        op.execute(
            sa.text(f'GRANT INSERT, SELECT ON security_audit TO "{role}"')
        )
    else:
        print(
            f"aviso: el rol de runtime {role!r} no existe aún; "
            "no se concedieron privilegios sobre security_audit"
        )


def downgrade() -> None:
    op.execute(
        sa.text("DROP TABLE IF EXISTS migration_manifest")
    )
    op.execute(
        sa.text("DROP TABLE IF EXISTS provisioning_requests")
    )
    op.execute(
        sa.text("DROP TABLE IF EXISTS legacy_actor_map")
    )
    op.execute(sa.text("DROP TABLE IF EXISTS security_audit"))
    op.execute(sa.text("DROP TABLE IF EXISTS sessions"))
    op.execute(sa.text("DROP TABLE IF EXISTS account_permissions"))
    op.execute(sa.text("DROP TABLE IF EXISTS accounts"))
    op.execute(sa.text("DROP TABLE IF EXISTS organizations"))
    op.execute(
        sa.text(
            "DROP FUNCTION IF EXISTS fn_bloquear_mutacion_security_audit()"
        )
    )
