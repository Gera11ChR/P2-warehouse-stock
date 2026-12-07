"""Predicados de visibilidad de S02 sobre el tenant descartable."""

from dataclasses import dataclass, replace
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.principal import Principal, load_principal_fields
from app.schemas.notificacion import NotificacionOut, NotificacionesOut
from app.services.notificaciones import notificaciones_visibles
from tests.helpers.authenticated import AuthContext
from tests.helpers.fabrica import (
    borrador_devol,
    borrador_teams,
    cancelar,
    carga_inicial,
    crear_equipo,
    crear_material,
    fibra_ajuste,
    fibra_carga_inicial,
    procesar,
    seccion_fo,
)


async def _principal(contexto: AuthContext, login: str) -> Principal:
    cuenta = contexto.accounts[login]
    async with contexto.control_sm() as control:
        campos = await load_principal_fields(
            control,
            account_id=cuenta.id,
            login=cuenta.login,
            role=cuenta.role,
            organization_id=cuenta.organization_id,
        )
    return Principal(
        account_id=cuenta.id,
        login=cuenta.login,
        display_name=cuenta.login,
        role=cuenta.role,
        organization_id=cuenta.organization_id,
        organization=campos.organization,
        permissions=campos.permissions,
        persistent=False,
        elevated_until=None,
        session_token="",
        mfa_enrolled=campos.mfa_enrolled,
    )


@pytest.fixture
async def oa(client_admin) -> Principal:
    return await _principal(client_admin.context, client_admin.identity.login)


@dataclass(frozen=True)
class Escenario:
    material_id: int
    descripcion: str
    almacen_id: int
    seccion: str
    equipo_id: int
    unidad: str
    movimiento_id: int


@pytest.fixture
async def inventarios(session, client_admin) -> Escenario:
    nombre_seccion = f"General T07 {uuid4().hex}"
    almacen_id = (
        await session.execute(
            text("""
                INSERT INTO secciones (nombre, tipo) VALUES (:nombre, 'GENERAL')
                RETURNING almacen_id
            """),
            {"nombre": nombre_seccion},
        )
    ).scalar_one()
    await session.commit()

    material = await crear_material(
        client_admin, descripcion="Material crítico T07", stock_minimo=8
    )
    equipo = await crear_equipo(client_admin, nombre="Unidad T07")
    material_id = material["id_lista"]
    equipo_id = equipo["equipo_id"]
    await carga_inicial(
        client_admin, almacen_id=almacen_id, material_id=material_id, cantidad=12
    )
    await fibra_carga_inicial(client_admin, material_id=material_id, cantidad=8)
    movimiento = await borrador_teams(
        client_admin, almacen_id=almacen_id, equipo_id=equipo_id,
        material_id=material_id, cantidad=4,
    )
    await procesar(client_admin, movimiento["id"])
    return Escenario(
        material_id, material["descripcion"], almacen_id, nombre_seccion,
        equipo_id, equipo["nombre"], movimiento["id"],
    )


def _por_id(resultado: NotificacionesOut) -> dict[str, NotificacionOut]:
    assert resultado.total == len(resultado.items)
    por_id = {item.id: item for item in resultado.items}
    assert len(por_id) == resultado.total
    return por_id


async def _episodios(session: AsyncSession) -> dict[str, list[tuple]]:
    """Identidades y fechas persistidas, incluidas las de episodios cerrados."""
    filas = await session.execute(text("""
        SELECT origen, id, iniciado_en, cerrado_en, inicializado_en_activacion
        FROM stock_episodios_criticos ORDER BY id
    """))
    episodios: dict[str, list[tuple]] = {}
    for origen, *datos in filas:
        episodios.setdefault(origen, []).append(tuple(datos))
    return episodios


async def test_stock_publica_contenido_resuelve_y_reingresa(
    session, client_admin, oa, inventarios,
):
    e = inventarios
    episodios = await _episodios(session)
    avisos = _por_id(await notificaciones_visibles(session, oa))
    assert len(avisos) == 4
    for origen, etiqueta in [
        ("GENERAL", e.seccion), ("FO", "Inventario FO"), ("UNIDAD", e.unidad),
    ]:
        [(ref_id, iniciado, cerrado, activacion)] = episodios[origen]
        assert cerrado is None
        assert activacion is False
        assert avisos[f"s-{ref_id}"].model_dump() == {
            "id": f"s-{ref_id}", "tipo": "STOCK_CRITICO", "origen": etiqueta,
            "descripcion": e.descripcion, "cancelada": False,
            "emitida_en": iniciado, "leida": False,
        }

    viejo = f"s-{episodios['FO'][0][0]}"
    await fibra_ajuste(client_admin, material_id=e.material_id, nuevo_stock=9)
    assert (await notificaciones_visibles(session, oa, notificacion_id=viejo)).total == 0
    assert viejo not in _por_id(await notificaciones_visibles(session, oa))
    await fibra_ajuste(client_admin, material_id=e.material_id, nuevo_stock=8)

    anterior, nuevo = (await _episodios(session))["FO"]
    assert anterior[2] is not None
    assert nuevo[2] is None
    actuales = _por_id(await notificaciones_visibles(session, oa))
    assert actuales.keys() == (avisos.keys() - {viejo}) | {f"s-{nuevo[0]}"}
    assert actuales[f"s-{nuevo[0]}"].emitida_en == nuevo[1]


async def test_transferencia_multiorigen_devolucion_borrador_y_cancelacion(
    session, client_admin, oa,
):
    fo = (await seccion_fo(client_admin))["almacen_id"]
    unidad = await crear_equipo(client_admin, nombre="Unidad multiorigen T07")
    equipo_id = unidad["equipo_id"]
    materiales = [
        (await crear_material(client_admin, descripcion=f"Material T07 {n}"))["id_lista"]
        for n in range(3)
    ]
    await carga_inicial(client_admin, material_id=materiales[0], cantidad=50)
    for material_id in materiales[1:]:
        await fibra_carga_inicial(client_admin, material_id=material_id, cantidad=50)
    respuesta = await client_admin.post("/api/v1/movimientos", json={
        "tipo_movimiento": "TEAMS",
        "destino_equipo_id": equipo_id,
        "detalle": [
            {"material_id": material_id, "cantidad": 4, "origen_almacen_id": origen}
            for material_id, origen in zip(materiales, [1, fo, fo], strict=True)
        ],
    })
    assert respuesta.status_code == 201, respuesta.text
    movimiento_id = respuesta.json()["id"]
    assert await notificaciones_visibles(session, oa) == NotificacionesOut(total=0, items=[])

    await procesar(client_admin, movimiento_id)
    confirmaciones = (
        await session.execute(text("""
            SELECT created_at FROM auditoria_eventos
            WHERE tipo_accion = 'TEAMS_TRANSFERENCIA'
              AND detalles->>'movimiento_id' = :movimiento
        """), {"movimiento": str(movimiento_id)})
    ).scalars().all()
    assert len(confirmaciones) == 3
    item = NotificacionOut(
        id=f"t-{movimiento_id}", tipo="TRANSFERENCIA", origen=unidad["nombre"],
        descripcion=None, cancelada=False, emitida_en=min(confirmaciones), leida=False,
    )
    assert await notificaciones_visibles(session, oa) == NotificacionesOut(total=1, items=[item])

    await cancelar(client_admin, movimiento_id, motivo="Cancelación T07")
    item_cancelado = item.model_copy(update={"cancelada": True})
    assert await notificaciones_visibles(session, oa) == NotificacionesOut(
        total=1, items=[item_cancelado],
    )

    otro = await borrador_teams(
        client_admin, almacen_id=1, equipo_id=equipo_id,
        material_id=materiales[0], cantidad=4,
    )
    await procesar(client_admin, otro["id"])
    antes = _por_id(await notificaciones_visibles(session, oa))
    devolucion = await borrador_devol(
        client_admin, equipo_id=equipo_id, almacen_id=1,
        material_id=materiales[0], cantidad=1,
    )
    await procesar(client_admin, devolucion["id"])
    assert _por_id(await notificaciones_visibles(session, oa)) == antes


async def test_ventana_de_24_horas_y_detalles_historicos_invalidos(
    session, oa, inventarios,
):
    e = inventarios
    ahora = (await session.execute(text("SELECT now()"))).scalar_one()
    limite = ahora - timedelta(hours=24)
    aun_vigente = limite + timedelta(minutes=1)
    await session.execute(text("""
        UPDATE stock_episodios_criticos
        SET iniciado_en = CASE WHEN origen = 'FO' THEN :vigente ELSE :limite END
    """), {"vigente": aun_vigente, "limite": limite})
    ids_transferencia = (
        await session.execute(text("""
            INSERT INTO movimientos_cabecera
                (tipo_movimiento, estado, usuario, origen_almacen_id, destino_equipo_id)
            VALUES ('TEAMS', 'CONFIRMADO', 'qa', :almacen, :equipo),
                   ('TEAMS', 'CONFIRMADO', 'qa', :almacen, :equipo),
                   ('TEAMS', 'CONFIRMADO', 'qa', :almacen, :equipo),
                   ('TEAMS', 'BORRADOR', 'qa', :almacen, :equipo)
            RETURNING id
        """), {"almacen": e.almacen_id, "equipo": e.equipo_id})
    ).scalars().all()
    vigente, vencida, sin_confirmacion, borrador = ids_transferencia
    # Sembrar únicamente eventos sintéticos en el ledger de pruebas.
    await session.execute(text("""
        INSERT INTO auditoria_eventos (tipo_accion, detalles, created_at)
        VALUES ('TEAMS_TRANSFERENCIA', jsonb_build_object(
                   'movimiento_id', CAST(:movimiento AS text)), :fecha)
    """), [
        {"movimiento": str(vigente), "fecha": aun_vigente},
        {"movimiento": str(vigente), "fecha": ahora - timedelta(minutes=1)},
        {"movimiento": str(vencida), "fecha": limite},
        {"movimiento": str(vencida), "fecha": aun_vigente},
        {"movimiento": str(borrador), "fecha": aun_vigente},
        {"movimiento": "id inválido", "fecha": aun_vigente},
        {"movimiento": str(sin_confirmacion) * 40, "fecha": aun_vigente},
    ])
    await session.execute(text("""
        INSERT INTO auditoria_eventos (tipo_accion, detalles, created_at)
        VALUES ('TEAMS_TRANSFERENCIA', '[]', :fecha),
               ('TEAMS_TRANSFERENCIA', NULL, :fecha),
               ('DEVOL_DEVOLUCION', jsonb_build_object(
                   'movimiento_id', CAST(:movimiento AS text)), :fecha)
    """), {"fecha": aun_vigente, "movimiento": str(sin_confirmacion)})

    [(episodio_fo, *_)] = (await _episodios(session))["FO"]
    avisos = _por_id(await notificaciones_visibles(session, oa))
    assert avisos.keys() == {f"t-{e.movimiento_id}", f"t-{vigente}", f"s-{episodio_fo}"}
    assert avisos[f"t-{vigente}"].emitida_en == aun_vigente
    assert avisos[f"s-{episodio_fo}"].emitida_en == aun_vigente
    assert (await notificaciones_visibles(session, oa, notificacion_id=f"t-{vencida}")).total == 0


async def test_episodios_de_activacion_expiran_sin_renotificacion(
    session, client_admin, oa, inventarios,
):
    e = inventarios
    # Representación de las filas de backfill comprobadas en la prueba de migración.
    await session.execute(text("""
        UPDATE stock_episodios_criticos
        SET inicializado_en_activacion = true, iniciado_en = now() - interval '23 hours 59 minutes'
    """))
    episodios = await _episodios(session)
    ids = {f"s-{ref}" for filas in episodios.values() for ref, *_ in filas}
    assert len(ids) == 3
    items = _por_id(await notificaciones_visibles(session, oa))
    assert items.keys() == ids | {f"t-{e.movimiento_id}"}

    await session.execute(text("""
        UPDATE stock_episodios_criticos SET iniciado_en = now() - interval '24 hours'
    """))
    vencidos = await _episodios(session)
    assert _por_id(await notificaciones_visibles(session, oa)).keys() == {f"t-{e.movimiento_id}"}
    await session.commit()
    await fibra_ajuste(client_admin, material_id=e.material_id, nuevo_stock=7)

    assert await _episodios(session) == vencidos
    assert (await session.execute(text("""
        SELECT fn_estado_stock(i.stock_actual, m.stock_minimo)
        FROM inventario_fibra i JOIN catalogo_materiales m ON m.id_lista = i.material_id
        WHERE i.material_id = :material_id
    """), {"material_id": e.material_id})).scalar_one() == "CRITICO"
    assert _por_id(await notificaciones_visibles(session, oa)).keys() == {f"t-{e.movimiento_id}"}
    for notificacion_id in ids:
        assert (await notificaciones_visibles(session, oa, notificacion_id=notificacion_id)).total == 0


async def _snapshot(session: AsyncSession) -> dict[str, list[str]]:
    snapshot = {}
    for tabla in (
        "stock_episodios_criticos", "notificaciones_estado_usuario",
        "auditoria_eventos", "actas_reportes",
    ):
        filas = await session.execute(text(f"""
            SELECT row_to_json(fila)::text FROM {tabla} fila ORDER BY 1
        """))
        snapshot[tabla] = list(filas.scalars())
    return snapshot


async def _estado(session, principal, notificacion_id, *, eliminada=False):
    prefijo, ref_id = notificacion_id.split("-")
    await session.execute(text("""
        INSERT INTO notificaciones_estado_usuario (account_id, tipo, ref_id, leida_en, eliminada_en)
        VALUES (:cuenta, :tipo, :ref_id, now(), CASE WHEN :eliminada THEN now() END)
    """), {
        "cuenta": principal.account_id, "tipo": "STOCK" if prefijo == "s" else "TRANSFERENCIA",
        "ref_id": int(ref_id), "eliminada": eliminada,
    })


@pytest.mark.parametrize("objeto", ["material", "unidad", "seccion"])
async def test_desactivacion_y_reactivacion_conservan_episodio_y_lectura(
    session, oa, inventarios, objeto,
):
    e = inventarios
    avisos = _por_id(await notificaciones_visibles(session, oa))
    assert len(avisos) == 4
    for id_aviso in avisos:
        await _estado(session, oa, id_aviso)
    await session.commit()
    originales = _por_id(await notificaciones_visibles(session, oa))
    assert originales == {
        id_aviso: aviso.model_copy(update={"leida": True}) for id_aviso, aviso in avisos.items()
    }
    tabla, pk, referencia, etiquetas = {
        "material": ("catalogo_materiales", "id_lista", e.material_id, (e.seccion, "Inventario FO", e.unidad)),
        "unidad": ("equipos", "equipo_id", e.equipo_id, (e.unidad,)),
        "seccion": ("secciones", "almacen_id", e.almacen_id, (e.seccion,)),
    }[objeto]
    ocultos = {
        aviso.id for aviso in originales.values()
        if aviso.origen in etiquetas and (objeto != "material" or aviso.tipo == "STOCK_CRITICO")
    }
    assert len(ocultos) == {"material": 3, "unidad": 2, "seccion": 1}[objeto]
    cambiar = text(f"UPDATE {tabla} SET is_active = :activa WHERE {pk} = :referencia")
    antes = await _snapshot(session)
    await session.execute(cambiar, {"activa": False, "referencia": referencia})
    await session.commit()

    desactivado = await _snapshot(session)
    for tabla_estado in ("stock_episodios_criticos", "notificaciones_estado_usuario", "actas_reportes"):
        assert desactivado[tabla_estado] == antes[tabla_estado]
    # El trigger histórico del catálogo audita su propio cambio de is_active.
    assert len(desactivado["auditoria_eventos"]) == len(antes["auditoria_eventos"]) + (objeto == "material")
    assert set(antes["auditoria_eventos"]) <= set(desactivado["auditoria_eventos"])
    assert _por_id(await notificaciones_visibles(session, oa)) == {
        id_aviso: aviso for id_aviso, aviso in originales.items() if id_aviso not in ocultos
    }
    for id_aviso in ocultos:
        assert (await notificaciones_visibles(session, oa, notificacion_id=id_aviso)).total == 0
    assert await _snapshot(session) == desactivado

    await session.execute(cambiar, {"activa": True, "referencia": referencia})
    await session.commit()
    reactivado = await _snapshot(session)
    assert reactivado["stock_episodios_criticos"] == antes["stock_episodios_criticos"]
    assert _por_id(await notificaciones_visibles(session, oa)) == originales
    assert await _snapshot(session) == reactivado


async def test_permisos_por_origen_unidades_asignadas_y_estado_por_cuenta(
    session, client_admin, oa, inventarios,
):
    e = inventarios
    otro = await crear_equipo(client_admin, nombre="Otra unidad T07")
    traslado = await borrador_teams(
        client_admin, almacen_id=e.almacen_id, equipo_id=otro["equipo_id"],
        material_id=e.material_id, cantidad=3,
    )
    await procesar(client_admin, traslado["id"])
    contexto = client_admin.context
    contexto.assign_unit("tc-qa", e.equipo_id)
    tc = await _principal(contexto, "tc-qa")
    todos = _por_id(await notificaciones_visibles(session, oa))
    assert len(todos) == 6
    asignados = {clave: aviso for clave, aviso in todos.items() if aviso.origen == e.unidad}
    assert len(asignados) == 2
    assert _por_id(await notificaciones_visibles(session, tc)) == asignados
    assert (await notificaciones_visibles(session, tc, notificacion_id=f"t-{traslado['id']}")).total == 0

    stock, transferencia = sorted(asignados)
    solo_stock = replace(tc, permissions=tc.permissions - {"unidades.ver"})
    solo_transferencias = replace(tc, permissions=tc.permissions - {"unidad_inv.ver"})
    assert _por_id(await notificaciones_visibles(session, solo_stock)) == {stock: todos[stock]}
    assert _por_id(await notificaciones_visibles(session, solo_transferencias)) == {
        transferencia: todos[transferencia],
    }
    for permiso, etiqueta in [("inv_general.ver", e.seccion), ("inv_fo.ver", "Inventario FO")]:
        limitado = replace(oa, permissions=frozenset({permiso}))
        assert _por_id(await notificaciones_visibles(session, limitado)) == {
            clave: aviso for clave, aviso in todos.items() if aviso.origen == etiqueta
        }

    await _estado(session, tc, stock)
    await _estado(session, tc, transferencia, eliminada=True)
    assert _por_id(await notificaciones_visibles(session, tc)) == {
        stock: todos[stock].model_copy(update={"leida": True}),
    }
    assert (await notificaciones_visibles(session, tc, notificacion_id=transferencia)).total == 0
    assert _por_id(await notificaciones_visibles(session, oa)) == todos


async def test_total_orden_tope_y_consulta_por_id_fuera_de_la_lista(
    session, oa, inventarios,
):
    e = inventarios
    ids_fo = (
        await session.execute(text("""
            WITH materiales AS (
                INSERT INTO catalogo_materiales (descripcion, u_m)
                SELECT 'Material ventana T07 ' || n, 'PZ' FROM generate_series(1, 51) n
                RETURNING id_lista
            )
            INSERT INTO stock_episodios_criticos (origen, origen_id, material_id, iniciado_en)
            SELECT 'FO', 0, id_lista, now() - row_number() OVER (ORDER BY id_lista) * interval '1 minute'
            FROM materiales RETURNING id, iniciado_en
        """))
    ).all()
    resultado = await notificaciones_visibles(session, oa)
    assert resultado.total == 55
    assert len(resultado.items) == 50
    fechas = [item.emitida_en for item in resultado.items]
    assert fechas == sorted(fechas, reverse=True)
    assert f"t-{e.movimiento_id}" in {item.id for item in resultado.items}
    ref_id, fecha = min(ids_fo, key=lambda fila: fila.iniciado_en)
    fuera_del_tope = f"s-{ref_id}"
    assert fuera_del_tope not in {item.id for item in resultado.items}
    filtrado = await notificaciones_visibles(session, oa, notificacion_id=fuera_del_tope)
    assert filtrado.total == 1
    [aviso] = filtrado.items
    assert (aviso.id, aviso.emitida_en) == (fuera_del_tope, fecha)

    for invalido in ("", "s-1\n", "x-1", "t-1 OR true", "t-999999999999999999999"):
        assert await notificaciones_visibles(session, oa, notificacion_id=invalido) == NotificacionesOut(
            total=0, items=[],
        )
