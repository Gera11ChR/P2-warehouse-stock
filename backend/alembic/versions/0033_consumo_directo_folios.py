"""Consumo directo por Unidad y folios inmutables (S03)."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def _cargar_sql(archivo: str, *nombres: str) -> tuple[str, ...]:
    """Carga las definiciones congeladas de las revisiones anteriores."""
    ruta = Path(__file__).with_name(archivo)
    spec = spec_from_file_location(ruta.stem, ruta)
    assert spec is not None and spec.loader is not None
    modulo = module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return tuple(getattr(modulo, nombre) for nombre in nombres)


_CIERRE_0027, = _cargar_sql(
    "0027_fo_unificado_valor_unitario.py", "FN_CERRAR_SEGUIMIENTO_NUEVA"
)
_PROCESAR_0028, _CANCELAR_0028 = _cargar_sql(
    "0028_purga_legacy_fo.py", "FN_PROCESAR_NUEVA_0028", "FN_CANCELAR_NUEVA_0028"
)
_ACTIVIDAD_0029, _PENDIENTE_0029 = _cargar_sql(
    "0029_actividades_unidad.py", "_FN_CREAR_ACTIVIDAD", "_FN_ACTIVIDAD_PENDIENTE"
)


def _sustituir(texto: str, anterior: str, nuevo: str) -> str:
    if texto.count(anterior) != 1:
        raise RuntimeError(f"0033: definición previa inesperada para {anterior!r}")
    return texto.replace(anterior, nuevo, 1)


_PREBLOQUEO_UNIDAD = """    -- Bloquear las filas existentes de la Unidad antes del inventario de almacén.
    PERFORM ie.equipo_id
    FROM inventario_equipos ie
    WHERE (ie.material_id, ie.equipo_id) IN (
        SELECT DISTINCT md.material_id,
               CASE v_cabecera.tipo_movimiento
                   WHEN 'TEAMS' THEN v_cabecera.destino_equipo_id
                   WHEN 'DEVOL' THEN v_cabecera.origen_equipo_id
               END
        FROM movimientos_detalle md
        WHERE md.movimiento_id = p_movimiento_id
    )
    ORDER BY ie.material_id ASC, ie.equipo_id ASC
    FOR UPDATE;

"""

_MARCA_PROCESAR = "    -- El tipo de sección DESTINO se resuelve una vez (DEVOL)."
_PROCESAR = _sustituir(_PROCESAR_0028, _MARCA_PROCESAR, _PREBLOQUEO_UNIDAD + _MARCA_PROCESAR)
_MARCA_CANCELAR = "    -- Destino (DEVOL): una vez. Origen (TEAMS): POR LÍNEA (0026)."
_CANCELAR = _sustituir(_CANCELAR_0028, _MARCA_CANCELAR, _PREBLOQUEO_UNIDAD + _MARCA_CANCELAR)


_SIGUIENTE_FOLIO = """
CREATE FUNCTION fn_siguiente_folio_consumo() RETURNS INT LANGUAGE plpgsql AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(3300000001);
    RETURN (SELECT COALESCE(MAX(folio_num), 0) + 1 FROM consumo_folios);
END;
$$;
"""

_ASIGNAR_FOLIO = """
    v_folio := fn_siguiente_folio_consumo();
    v_folio_texto := 'C-' || lpad(v_folio::text, GREATEST(4, length(v_folio::text)), '0');
"""

_MATERIALES_FOLIO = """
    SELECT COALESCE(jsonb_agg(jsonb_build_object(
        'material_id', si.material_id,
        'codigo', cm.codigo,
        'descripcion', cm.descripcion,
        'u_m', cm.u_m,
        'cantidad_consumida', si.cantidad_consumida,
        'valor_unitario', {precio}
    ) ORDER BY si.material_id), '[]'::jsonb)
    FROM seguimiento_items si
    JOIN catalogo_materiales cm ON cm.id_lista = si.material_id
    WHERE si.seguimiento_id = {seguimiento} AND si.cantidad_consumida > 0
"""

# El cierre legado conserva sus validaciones y eventos por línea. Ambos
# cierres reutilizan el acta de 0027 con el folio en su snapshot.
_CIERRE_LEGADO, _MARCA_ACTA, _ACTA_Y_FIN = _CIERRE_0027.partition(
    "    -- 7. ACTA DE CONSUMO: snapshot jsonb persistido en la MISMA transacción.\n"
)
_FIN = "END;\n$$ LANGUAGE plpgsql;\n"
if not _MARCA_ACTA or not _ACTA_Y_FIN.endswith(_FIN):
    raise RuntimeError("0033: no se encontró el bloque del acta de 0027")

_ACTA_Y_FOLIO = _sustituir(
    _ACTA_Y_FIN.removesuffix(_FIN).replace("p_seguimiento_id", "v_seguimiento.id"),
    "        'acta_tipo', 'CONSUMO',\n",
    "        'acta_tipo', 'CONSUMO',\n        'folio', v_folio_texto,\n",
) + f"""
    INSERT INTO consumo_folios (
        folio_num, seguimiento_id, equipo_id, acta_id, fecha_cierre, materiales
    )
    SELECT v_folio, v_seguimiento.id, v_seguimiento.equipo_id, v_acta_id,
           v_seguimiento.closed_at,
           ({_MATERIALES_FOLIO.format(precio="cm.valor_unitario", seguimiento="v_seguimiento.id")});
"""

_CIERRE_LEGADO = _sustituir(
    _CIERRE_LEGADO,
    "    v_acta_id INT;\n",
    "    v_acta_id INT;\n    v_folio INT;\n    v_folio_texto TEXT;\n",
)
_CIERRE_LEGADO = _sustituir(
    _CIERRE_LEGADO,
    "    WHERE id = p_seguimiento_id;",
    "    WHERE id = p_seguimiento_id\n    RETURNING * INTO v_seguimiento;",
)
_CIERRE_LEGADO = _sustituir(
    _CIERRE_LEGADO, "        ORDER BY ie.material_id\n", "        ORDER BY ie.material_id ASC, ie.equipo_id ASC\n",
)
_CIERRE_LEGADO += _ASIGNAR_FOLIO + _ACTA_Y_FOLIO + _FIN

_LINEAS_DIRECTAS = "jsonb_to_recordset(p_items) AS linea(material_id INT, cantidad_consumida NUMERIC)"
_CIERRE_DIRECTO = f"""
CREATE FUNCTION fn_cerrar_consumo_directo (
    p_equipo_id INT,
    p_items JSONB,
    p_usuario TEXT,
    p_observaciones TEXT,
    p_clave TEXT,
    p_zona TEXT
)
RETURNS JSONB AS $$
DECLARE
    v_actor_previo TEXT;
    v_resultado JSONB;
    v_linea RECORD;
    v_fila_inv RECORD;
    v_material_ids INT[] := '{{}}';
    v_saldos JSONB := '{{}}'::jsonb;
    v_stock NUMERIC(12,3);
    v_seguimiento seguimientos%ROWTYPE;
    v_snapshot_acta JSONB;
    v_acta_id INT;
    v_folio INT;
    v_folio_texto TEXT;
BEGIN
    IF p_clave IS NULL OR btrim(p_clave) = '' OR length(p_clave) > 100 THEN
        RAISE EXCEPTION 'La clave de idempotencia es obligatoria (1 a 100 caracteres).';
    END IF;

    INSERT INTO operaciones_idempotencia (tipo_operacion, clave, actor)
    VALUES ('CONSUMO_DIRECTO', p_clave, p_usuario)
    ON CONFLICT (tipo_operacion, clave) DO NOTHING;
    IF NOT FOUND THEN
        -- ON CONFLICT espera al escritor. Esta sentencia lee su resultado
        -- confirmado antes de decidir si corresponde un replay en la API.
        SELECT actor, resultado INTO v_actor_previo, v_resultado
        FROM operaciones_idempotencia
        WHERE tipo_operacion = 'CONSUMO_DIRECTO' AND clave = p_clave;

        IF v_actor_previo IS DISTINCT FROM p_usuario THEN
            RAISE EXCEPTION 'La clave de idempotencia ya fue utilizada por otro actor.';
        END IF;
        IF (v_resultado->>'equipo_id')::INT IS DISTINCT FROM p_equipo_id THEN
            RAISE EXCEPTION 'La clave de idempotencia ya fue utilizada para otra Unidad.'
                USING ERRCODE = '23505';
        END IF;
        RAISE EXCEPTION 'La operación CONSUMO_DIRECTO ya fue ejecutada para esta clave de idempotencia.';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM equipos WHERE equipo_id = p_equipo_id AND is_active) THEN
        RAISE EXCEPTION 'La unidad ID % no existe o se encuentra inactiva.', p_equipo_id;
    END IF;
    IF jsonb_typeof(p_items) IS DISTINCT FROM 'array' OR p_items = '[]'::jsonb THEN
        RAISE EXCEPTION 'La lista de consumo debe contener al menos un material.';
    END IF;

    FOR v_linea IN SELECT * FROM {_LINEAS_DIRECTAS}
    LOOP
        IF v_linea.material_id = ANY(v_material_ids) THEN
            RAISE EXCEPTION 'Material ID LISTA % duplicado en la lista de consumidos.', v_linea.material_id;
        END IF;
        IF NOT EXISTS (
            SELECT 1 FROM catalogo_materiales WHERE id_lista = v_linea.material_id AND is_active
        ) THEN
            RAISE EXCEPTION 'Material ID LISTA % no existe o está inactivo.', v_linea.material_id;
        END IF;
        IF v_linea.cantidad_consumida IS NULL OR v_linea.cantidad_consumida <= 0 THEN
            RAISE EXCEPTION 'La cantidad consumida debe ser mayor que cero.';
        END IF;
        IF v_linea.cantidad_consumida <> ROUND(v_linea.cantidad_consumida, 3) THEN
            RAISE EXCEPTION 'La cantidad admite máximo 3 decimales.';
        END IF;
        IF v_linea.cantidad_consumida > 999999999.999 THEN
            RAISE EXCEPTION 'La cantidad consumida está fuera de rango.';
        END IF;
        v_material_ids := array_append(v_material_ids, v_linea.material_id);
    END LOOP;

    -- Validar solo contra las filas encontradas y bloqueadas por esta lectura.
    FOR v_fila_inv IN
        SELECT ie.material_id, ie.stock_actual
        FROM inventario_equipos ie
        WHERE ie.equipo_id = p_equipo_id AND ie.material_id = ANY(v_material_ids)
        ORDER BY ie.material_id ASC, ie.equipo_id ASC
        FOR UPDATE
    LOOP
        v_saldos := v_saldos || jsonb_build_object(v_fila_inv.material_id::TEXT, v_fila_inv.stock_actual);
    END LOOP;
    FOR v_linea IN SELECT * FROM {_LINEAS_DIRECTAS} ORDER BY material_id
    LOOP
        v_stock := COALESCE((v_saldos->>v_linea.material_id::TEXT)::NUMERIC, 0);
        IF v_stock < v_linea.cantidad_consumida THEN
            RAISE EXCEPTION 'Stock insuficiente en la Unidad ID % para el material ID LISTA %. Disponible: %, Consumido: %',
                p_equipo_id, v_linea.material_id, v_stock, v_linea.cantidad_consumida;
        END IF;
    END LOOP;

    INSERT INTO seguimientos (equipo_id, fecha, observaciones, usuario, estado, closed_at)
    VALUES (p_equipo_id, (now() AT TIME ZONE p_zona)::DATE, p_observaciones, p_usuario, 'CERRADA', now())
    RETURNING * INTO v_seguimiento;

    INSERT INTO seguimiento_items (seguimiento_id, material_id, cantidad_tomada, cantidad_consumida)
    SELECT v_seguimiento.id, linea.material_id, linea.cantidad_consumida, linea.cantidad_consumida
    FROM {_LINEAS_DIRECTAS}
    ORDER BY linea.material_id;

    UPDATE inventario_equipos ie
    SET stock_actual = ie.stock_actual - si.cantidad_consumida, updated_at = now()
    FROM seguimiento_items si
    WHERE ie.equipo_id = p_equipo_id AND ie.material_id = si.material_id
      AND si.seguimiento_id = v_seguimiento.id;

    {_ASIGNAR_FOLIO}

    FOR v_linea IN
        SELECT si.material_id, si.cantidad_tomada, si.cantidad_consumida, ie.stock_actual
        FROM seguimiento_items si
        JOIN inventario_equipos ie ON ie.equipo_id = p_equipo_id AND ie.material_id = si.material_id
        WHERE si.seguimiento_id = v_seguimiento.id
        ORDER BY si.material_id
    LOOP
        INSERT INTO auditoria_eventos (
            usuario, tipo_accion, material_id, equipo_origen_id, cantidad, resultado, detalles
        ) VALUES (
            p_usuario, 'SEGUIMIENTO_CERRADO', v_linea.material_id, p_equipo_id,
            v_linea.cantidad_consumida, 'EXITO', jsonb_build_object(
                'seguimiento_id', v_seguimiento.id,
                'cantidad_tomada', v_linea.cantidad_tomada,
                'cantidad_consumida', v_linea.cantidad_consumida,
                'stock_remanente_equipo', v_linea.stock_actual,
                'fecha_cierre', v_seguimiento.closed_at,
                'observaciones_cierre', p_observaciones,
                'folio', v_folio_texto
            )
        );
    END LOOP;

    {_ACTA_Y_FOLIO.replace("p_observaciones_cierre", "p_observaciones")}

    v_resultado := jsonb_build_object(
        'seguimiento_id', v_seguimiento.id, 'equipo_id', p_equipo_id,
        'folio_num', v_folio, 'acta_id', v_acta_id
    );
    UPDATE operaciones_idempotencia SET resultado = v_resultado
    WHERE tipo_operacion = 'CONSUMO_DIRECTO' AND clave = p_clave;
    RETURN v_resultado;
{_FIN}
"""

_PRECIO_ACTIVIDAD = "'valor_unitario', COALESCE(precio_folio.valor_unitario, cm.valor_unitario)"
_JOIN_CATALOGO = "JOIN catalogo_materiales cm ON cm.id_lista = si.material_id"
_ACTIVIDAD = _sustituir(
    _ACTIVIDAD_0029, "    v_materiales jsonb;", "    v_materiales jsonb;\n    v_materiales_folio jsonb;"
)
_ACTIVIDAD = _sustituir(
    _ACTIVIDAD,
    "    -- 3. Defensa en profundidad",
    """    SELECT materiales INTO v_materiales_folio
    FROM consumo_folios
    WHERE seguimiento_id = p_seguimiento_id AND equipo_id = p_equipo_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Seguimiento inexistente para la Unidad.';
    END IF;

    -- 3. Defensa en profundidad""",
)
_ACTIVIDAD = _sustituir(_ACTIVIDAD, "'valor_unitario', cm.valor_unitario", _PRECIO_ACTIVIDAD)
_ACTIVIDAD = _sustituir(
    _ACTIVIDAD, _JOIN_CATALOGO, _JOIN_CATALOGO + """
      LEFT JOIN jsonb_to_recordset(v_materiales_folio)
          AS precio_folio(material_id INT, valor_unitario NUMERIC)
          ON precio_folio.material_id = si.material_id""",
)
_PENDIENTE = _sustituir(_PENDIENTE_0029, "'valor_unitario', cm.valor_unitario", _PRECIO_ACTIVIDAD)
_PENDIENTE = _sustituir(
    _PENDIENTE, _JOIN_CATALOGO, _JOIN_CATALOGO + """
              LEFT JOIN jsonb_to_recordset(cf.materiales)
                  AS precio_folio(material_id INT, valor_unitario NUMERIC)
                  ON precio_folio.material_id = si.material_id""",
)
_PENDIENTE = _sustituir(
    _PENDIENTE,
    "  FROM seguimientos s",
    "  FROM seguimientos s\n  JOIN consumo_folios cf ON cf.seguimiento_id = s.id AND cf.equipo_id = s.equipo_id",
)

_BACKFILL = f"""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM seguimientos WHERE estado = 'CERRADA' AND closed_at IS NULL) THEN
        RAISE EXCEPTION '0033: existe un seguimiento CERRADA sin closed_at.';
    END IF;

    INSERT INTO consumo_folios (
        folio_num, seguimiento_id, equipo_id, acta_id, fecha_cierre, materiales
    )
    SELECT row_number() OVER (ORDER BY s.closed_at, s.id), s.id, s.equipo_id,
           (SELECT a.id FROM actas_reportes a WHERE a.tipo = 'CONSUMO' AND a.seguimiento_id = s.id),
           s.closed_at, ({_MATERIALES_FOLIO.format(precio="NULL::numeric", seguimiento="s.id")})
    FROM seguimientos s
    WHERE s.estado = 'CERRADA';

    IF (SELECT COUNT(*) FROM consumo_folios) <>
       (SELECT COUNT(*) FROM seguimientos WHERE estado = 'CERRADA') THEN
        RAISE EXCEPTION '0033: el total de folios no coincide con los seguimientos cerrados.';
    END IF;
END;
$$;
"""

_LIMITAR_ACL = """
DO $$
DECLARE
    rol NAME;
BEGIN
    REVOKE ALL ON TABLE public.consumo_folios FROM PUBLIC;
    -- Ajustar los grants heredados en este tenant sin conceder acceso
    -- a roles de otros tenants que no figuran en la ACL de esta tabla.
    FOR rol IN
        SELECT DISTINCT r.rolname
        FROM pg_class c
        CROSS JOIN LATERAL aclexplode(c.relacl) grant_actual
        JOIN pg_roles r ON r.oid = grant_actual.grantee
        WHERE c.oid = 'public.consumo_folios'::regclass
          AND r.rolname ~ '^dms_[A-Za-z0-9_]+_rt$'
    LOOP
        EXECUTE format('REVOKE ALL ON TABLE public.consumo_folios FROM %I', rol);
        EXECUTE format('GRANT SELECT, INSERT ON TABLE public.consumo_folios TO %I', rol);
    END LOOP;
END;
$$;
"""


def upgrade() -> None:
    op.create_table(
        "consumo_folios",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("folio_num", sa.Integer, nullable=False),
        sa.Column("seguimiento_id", sa.Integer, nullable=False),
        sa.Column("equipo_id", sa.Integer, nullable=False),
        sa.Column("acta_id", sa.Integer),
        sa.Column("fecha_cierre", sa.DateTime(timezone=True), nullable=False),
        sa.Column("materiales", JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("folio_num > 0", name="ck_consumo_folios_num_positivo"),
        sa.UniqueConstraint("folio_num", name="uq_consumo_folios_num"),
        sa.UniqueConstraint("seguimiento_id", name="uq_consumo_folios_seguimiento"),
        sa.ForeignKeyConstraint(
            ["seguimiento_id"], ["seguimientos.id"], name="fk_consumo_folios_seguimiento", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["equipo_id"], ["equipos.equipo_id"], name="fk_consumo_folios_equipo", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["acta_id"], ["actas_reportes.id"], name="fk_consumo_folios_acta", ondelete="RESTRICT"
        ),
    )
    op.create_index("ix_consumo_folios_equipo_num", "consumo_folios", ["equipo_id", sa.text("folio_num DESC")])
    op.execute(
        "CREATE TRIGGER tg_ledger_consumo_folios_inmutable "
        "BEFORE UPDATE OR DELETE ON consumo_folios "
        "FOR EACH ROW EXECUTE FUNCTION fn_bloquear_mutacion_ledger()"
    )
    op.execute("LOCK TABLE seguimientos, consumo_folios IN EXCLUSIVE MODE")
    op.execute(_BACKFILL)
    for definicion in (
        _SIGUIENTE_FOLIO, _CIERRE_DIRECTO, _CIERRE_LEGADO, _PROCESAR, _CANCELAR,
        _ACTIVIDAD, _PENDIENTE, _LIMITAR_ACL,
    ):
        op.execute(definicion)


def downgrade() -> None:
    for definicion in (_CIERRE_0027, _PROCESAR_0028, _CANCELAR_0028, _ACTIVIDAD_0029, _PENDIENTE_0029):
        op.execute(definicion)
    op.execute("DROP FUNCTION fn_cerrar_consumo_directo(INT, JSONB, TEXT, TEXT, TEXT, TEXT)")
    op.execute("DROP FUNCTION fn_siguiente_folio_consumo()")
    op.execute("DROP TRIGGER tg_ledger_consumo_folios_inmutable ON consumo_folios")
    op.drop_table("consumo_folios")
