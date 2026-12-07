"""0032: clasificación de stock y estado de notificaciones.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-03

Define los estados de salud de stock y añade las tablas de episodios
críticos y estado de notificaciones por cuenta.
"""

from alembic import op
import sqlalchemy as sa

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

# Tabla, origen, identificador de origen y bloqueo para los eventos por fila.
_FILAS = (
    ("inventario_almacen", "GENERAL", "fila.almacen_id", "pg_advisory_xact_lock_shared"),
    ("inventario_fibra", "FO", "0", "pg_advisory_xact_lock_shared"),
    ("inventario_equipos", "UNIDAD", "fila.equipo_id", "pg_advisory_xact_lock_shared"),
    ("equipo_material_config", "UNIDAD", "fila.equipo_id", "pg_advisory_xact_lock"),
)
_EVENTOS = {
    "inventario_almacen": "INSERT OR DELETE OR UPDATE OF stock_actual",
    "inventario_fibra": "INSERT OR DELETE OR UPDATE OF stock_actual",
    "inventario_equipos": "INSERT OR DELETE OR UPDATE OF stock_actual",
    "equipo_material_config": "INSERT OR DELETE OR UPDATE OF stock_minimo_local",
    "catalogo_materiales": "UPDATE OF stock_minimo",
}


def upgrade() -> None:
    op.execute(
        """
        LOCK TABLE inventario_almacen, inventario_fibra, inventario_equipos,
                   catalogo_materiales, equipo_material_config
        IN SHARE ROW EXCLUSIVE MODE
        """
    )

    op.execute(
        """
        CREATE FUNCTION fn_estado_stock(p_stock NUMERIC, p_minimo INTEGER)
        RETURNS TEXT
        LANGUAGE sql
        IMMUTABLE
        PARALLEL SAFE
        AS $$
            SELECT CASE
                WHEN p_minimo IS NULL THEN 'SIN_MINIMO'
                WHEN p_stock <= p_minimo::NUMERIC THEN 'CRITICO'
                WHEN p_stock <= p_minimo::NUMERIC * 1.25 THEN 'BAJO'
                ELSE 'OPTIMO'
            END
        $$
        """
    )

    op.create_table(
        "stock_episodios_criticos",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("origen", sa.Text(), nullable=False),
        sa.Column("origen_id", sa.Integer(), nullable=False),
        sa.Column(
            "material_id",
            sa.Integer(),
            sa.ForeignKey("catalogo_materiales.id_lista", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("iniciado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("cerrado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "inicializado_en_activacion",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.CheckConstraint(
            "origen IN ('GENERAL','FO','UNIDAD')",
            name="ck_stock_episodios_criticos_origen",
        ),
    )
    op.create_index(
        "ux_episodio_abierto",
        "stock_episodios_criticos",
        ["origen", "origen_id", "material_id"],
        unique=True,
        postgresql_where=sa.text("cerrado_en IS NULL"),
    )
    op.create_index(
        "ix_stock_episodios_criticos_iniciado_en",
        "stock_episodios_criticos",
        ["iniciado_en"],
    )

    op.create_table(
        "notificaciones_estado_usuario",
        sa.Column("account_id", sa.Uuid(), primary_key=True),
        sa.Column("tipo", sa.Text(), primary_key=True),
        sa.Column("ref_id", sa.BigInteger(), primary_key=True),
        sa.Column("leida_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("eliminada_en", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "tipo IN ('STOCK','TRANSFERENCIA')",
            name="ck_notificaciones_estado_usuario_tipo",
        ),
        sa.CheckConstraint(
            "eliminada_en IS NULL OR leida_en IS NOT NULL",
            name="ck_notificaciones_estado_usuario_leida_antes_de_eliminar",
        ),
    )

    op.execute(
        """
        CREATE FUNCTION fn_s02_reconciliar_episodio(
            p_origen TEXT, p_origen_id INT, p_material_id INT
        ) RETURNS VOID LANGUAGE plpgsql VOLATILE AS $$
        DECLARE
            v_stock NUMERIC;
            v_minimo INT;
        BEGIN
            CASE p_origen
            WHEN 'GENERAL' THEN
                SELECT i.stock_actual, c.stock_minimo INTO v_stock, v_minimo
                FROM inventario_almacen i
                JOIN catalogo_materiales c ON c.id_lista = i.material_id
                WHERE i.almacen_id = p_origen_id AND i.material_id = p_material_id;
            WHEN 'FO' THEN
                SELECT i.stock_actual, c.stock_minimo INTO v_stock, v_minimo
                FROM inventario_fibra i
                JOIN catalogo_materiales c ON c.id_lista = i.material_id
                WHERE p_origen_id = 0 AND i.material_id = p_material_id;
            WHEN 'UNIDAD' THEN
                SELECT i.stock_actual, COALESCE(cfg.stock_minimo_local, c.stock_minimo)
                INTO v_stock, v_minimo
                FROM inventario_equipos i
                JOIN catalogo_materiales c ON c.id_lista = i.material_id
                LEFT JOIN equipo_material_config cfg USING (equipo_id, material_id)
                WHERE i.equipo_id = p_origen_id AND i.material_id = p_material_id;
            END CASE;

            IF FOUND AND fn_estado_stock(v_stock, v_minimo) = 'CRITICO' THEN
                INSERT INTO stock_episodios_criticos
                    (origen, origen_id, material_id, iniciado_en)
                VALUES (p_origen, p_origen_id, p_material_id, now())
                ON CONFLICT (origen, origen_id, material_id)
                    WHERE cerrado_en IS NULL DO NOTHING;
            ELSE
                UPDATE stock_episodios_criticos SET cerrado_en = now()
                WHERE origen = p_origen AND origen_id = p_origen_id
                  AND material_id = p_material_id AND cerrado_en IS NULL;
            END IF;
        END;
        $$
        """
    )

    for tabla, origen, origen_id, bloqueo in _FILAS:
        op.execute(
            f"""
            CREATE FUNCTION fn_s02_{tabla}() RETURNS trigger LANGUAGE plpgsql AS $$
            DECLARE
                fila {tabla}%ROWTYPE;
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    fila := OLD;
                ELSE
                    fila := NEW;
                END IF;
                PERFORM {bloqueo}(hashtext('s02:material'), fila.material_id);
                PERFORM fn_s02_reconciliar_episodio('{origen}', {origen_id}, fila.material_id);
                RETURN NULL;
            END;
            $$
            """
        )

    op.execute(
        """
        CREATE FUNCTION fn_s02_catalogo_materiales() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE
            registro RECORD;
        BEGIN
            PERFORM pg_advisory_xact_lock(hashtext('s02:material'), NEW.id_lista);
            FOR registro IN
                SELECT 'GENERAL' AS origen, almacen_id AS origen_id
                FROM inventario_almacen WHERE material_id = NEW.id_lista
                UNION ALL
                SELECT 'FO', 0 FROM inventario_fibra WHERE material_id = NEW.id_lista
                UNION ALL
                SELECT 'UNIDAD', equipo_id FROM inventario_equipos WHERE material_id = NEW.id_lista
            LOOP
                PERFORM fn_s02_reconciliar_episodio(registro.origen, registro.origen_id, NEW.id_lista);
            END LOOP;
            RETURN NULL;
        END;
        $$
        """
    )

    for tabla, eventos in _EVENTOS.items():
        op.execute(
            f"""
            CREATE CONSTRAINT TRIGGER tg_s02_{tabla}
            AFTER {eventos} ON {tabla}
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
            EXECUTE FUNCTION fn_s02_{tabla}()
            """
        )

    op.execute(
        """
        INSERT INTO stock_episodios_criticos
            (origen, origen_id, material_id, iniciado_en, inicializado_en_activacion)
        SELECT origen, origen_id, material_id, now(), true
        FROM (
            SELECT 'GENERAL' AS origen, i.almacen_id AS origen_id,
                   i.material_id, i.stock_actual, c.stock_minimo AS minimo
            FROM inventario_almacen i
            JOIN catalogo_materiales c ON c.id_lista = i.material_id

            UNION ALL

            SELECT 'FO', 0, i.material_id, i.stock_actual, c.stock_minimo
            FROM inventario_fibra i
            JOIN catalogo_materiales c ON c.id_lista = i.material_id

            UNION ALL

            SELECT 'UNIDAD', i.equipo_id, i.material_id, i.stock_actual,
                   COALESCE(cfg.stock_minimo_local, c.stock_minimo)
            FROM inventario_equipos i
            JOIN catalogo_materiales c ON c.id_lista = i.material_id
            LEFT JOIN equipo_material_config cfg USING (equipo_id, material_id)
        ) AS inventario
        WHERE fn_estado_stock(stock_actual, minimo) = 'CRITICO'
        """
    )


def downgrade() -> None:
    for tabla in _EVENTOS:
        op.execute(f"DROP TRIGGER tg_s02_{tabla} ON {tabla}")
    for tabla in _EVENTOS:
        op.execute(f"DROP FUNCTION fn_s02_{tabla}()")
    op.execute("DROP FUNCTION fn_s02_reconciliar_episodio(TEXT, INT, INT)")

    op.drop_table("notificaciones_estado_usuario")
    op.drop_index(
        "ix_stock_episodios_criticos_iniciado_en",
        table_name="stock_episodios_criticos",
    )
    op.drop_index("ux_episodio_abierto", table_name="stock_episodios_criticos")
    op.drop_table("stock_episodios_criticos")
    op.execute("DROP FUNCTION fn_estado_stock(NUMERIC, INTEGER)")
