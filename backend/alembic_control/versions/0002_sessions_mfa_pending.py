"""Add pending MFA to control sessions and revoke unrevoked admin sessions."""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE sessions ADD COLUMN mfa_pending boolean NOT NULL DEFAULT false"
    )
    op.execute(
        """
        UPDATE sessions AS s
        SET revoked_at = now()
        FROM accounts AS a
        WHERE s.account_id = a.id
          AND a.role IN ('PA', 'OA')
          AND s.revoked_at IS NULL
        """
    )

    config = op.get_context().config
    if config is None:
        raise RuntimeError("contexto de migración sin configuración de entorno")
    role = config.attributes["control_runtime_role"]
    bind = op.get_bind()
    role_exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}
    ).first() is not None
    if role_exists:
        identifier = bind.dialect.identifier_preparer.quote_identifier(role)
        op.execute(
            f"GRANT SELECT (mfa_pending), INSERT (mfa_pending) "
            f"ON TABLE sessions TO {identifier}"
        )


def downgrade() -> None:
    op.execute("ALTER TABLE sessions DROP COLUMN mfa_pending")
