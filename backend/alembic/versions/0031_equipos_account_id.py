"""0031: equipos_integrantes.account_id — vínculo con cuentas centrales.

Revision ID: 0031
Revises: 0030
Create Date: 2026-11-05

Aditiva (REQ-MIGR-009 / REQ-MIGR-010): añade `account_id uuid NULL` a
`equipos_integrantes` (la asignación Unidad→cuenta vive en la base del
tenant y es validada por el backend contra el control central, sin FK
entre bases; REQ-RBAC-007) y un índice no único. El `usuario` legado
permanece intacto; no se elimina ni deshabilita nada. El downgrade
restaura exactamente el esquema 0030.
"""

from alembic import op
import sqlalchemy as sa

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "equipos_integrantes",
        sa.Column("account_id", sa.Uuid(), nullable=True),
    )
    op.create_index(
        "ix_equipos_integrantes_account_id",
        "equipos_integrantes",
        ["account_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_equipos_integrantes_account_id",
        table_name="equipos_integrantes",
    )
    op.drop_column("equipos_integrantes", "account_id")
