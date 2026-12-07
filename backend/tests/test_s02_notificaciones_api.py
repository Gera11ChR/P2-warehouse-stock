"""Contrato HTTP, aislamiento y estado personal de las notificaciones S02."""

from datetime import datetime

import pytest
from sqlalchemy import text

from app.auth import principal
from tests.test_s02_notificaciones_service import inventarios as inventarios

BASE = "/api/v1/notificaciones"
CAMPOS = {"id", "tipo", "origen", "descripcion", "cancelada", "emitida_en", "leida"}


async def _lista(cliente):
    respuesta = await cliente.get(BASE)
    assert respuesta.status_code == 200, respuesta.text
    datos = respuesta.json()
    assert datos.keys() == {"total", "items"}
    assert all(item.keys() == CAMPOS for item in datos["items"])
    assert len(datos["items"]) == min(datos["total"], 50)
    fechas = [datetime.fromisoformat(item["emitida_en"]) for item in datos["items"]]
    assert fechas == sorted(fechas, reverse=True)
    return datos


async def _items(cliente):
    datos = await _lista(cliente)
    return {item["id"]: item for item in datos["items"]}


async def _leer(cliente, clave):
    return await cliente.post(f"{BASE}/{clave}/leida")


async def _eliminar(cliente, clave):
    return await cliente.delete(f"{BASE}/{clave}")


async def _ausente(cliente, clave):
    respuestas = [await _leer(cliente, clave), await _eliminar(cliente, clave)]
    assert all(r.status_code == 404 for r in respuestas)
    assert respuestas[0].json() == respuestas[1].json()
    cuerpo = respuestas[0].json()
    assert cuerpo.keys() == {"error"}
    assert cuerpo["error"].keys() == {"code", "message", "coordinates"}
    return cuerpo


async def _estado(session):
    return (await session.execute(text("""
        SELECT account_id, tipo, ref_id, leida_en, eliminada_en
        FROM notificaciones_estado_usuario ORDER BY account_id, tipo, ref_id
    """))).all()


async def _evidencia(session):
    return (await session.execute(text("""
        SELECT (SELECT count(*) FROM auditoria_eventos),
               (SELECT count(*) FROM actas_reportes),
               (SELECT jsonb_agg(e ORDER BY id) FROM stock_episodios_criticos e)
    """))).one()


async def test_lectura_y_eliminacion_por_usuario(session, client_admin, client, inventarios):
    client.context.assign_unit(client.identity.login, inventarios.equipo_id)
    evidencia = await _evidencia(session)
    estado = await _estado(session)
    todos = await _items(client_admin)
    compartidos = await _items(client)
    assert len(todos) == 4
    assert {aviso["origen"] for aviso in todos.values()} == {
        inventarios.seccion, "Inventario FO", inventarios.unidad,
    }
    assert compartidos == {k: v for k, v in todos.items() if v["origen"] == inventarios.unidad}
    assert {v["tipo"] for v in compartidos.values()} == {"STOCK_CRITICO", "TRANSFERENCIA"}
    assert await _estado(session) == estado

    for clave, aviso in compartidos.items():
        assert aviso["leida"] is False
        rechazo = await _eliminar(client_admin, clave)
        assert rechazo.status_code == 409
        cuerpo = rechazo.json()
        assert cuerpo.keys() == {"error"}
        assert cuerpo["error"].keys() == {"code", "message", "coordinates"}
        assert cuerpo["error"]["code"] == "NOTIFICACION_NO_LEIDA"
        assert await _estado(session) == estado
        esperado = {**aviso, "leida": True}
        primera = await _leer(client_admin, clave)
        assert primera.status_code == 200 and primera.json() == esperado
        leido = await _estado(session)
        [fila] = set(leido) - set(estado)
        assert str(fila.account_id) == client_admin.identity.id
        assert fila.tipo == ("TRANSFERENCIA" if clave.startswith("t-") else "STOCK")
        assert fila.ref_id == int(clave[2:])
        assert fila.leida_en is not None and fila.eliminada_en is None
        segunda = await _leer(client_admin, clave)
        assert segunda.status_code == 200 and segunda.json() == esperado
        assert await _estado(session) == leido
        assert (await _items(client_admin))[clave] == esperado
        assert await _items(client) == compartidos
        borrado = await _eliminar(client_admin, clave)
        assert borrado.status_code == 204 and borrado.content == b""
        assert clave not in await _items(client_admin)
        assert await _items(client) == compartidos
        estado = await _estado(session)
        await _ausente(client_admin, clave)
        assert await _estado(session) == estado
    assert await _evidencia(session) == evidencia


async def test_ocultos_vencidos_malformados_e_inexistentes(
    session, client_factory, client_admin, inventarios,
):
    tc = client_factory("tc-qa")
    avisos = await _items(client_admin)
    unidad = next(k for k, v in avisos.items() if v["origen"] == inventarios.unidad)
    assert await _items(tc) == {}
    tc.context.grant("tc-qa", "inv_fo.ver")
    [fo] = await _items(tc)
    await session.execute(text("""
        UPDATE stock_episodios_criticos SET iniciado_en = now() - interval '24 hours'
        WHERE origen = 'FO'
    """))
    await session.commit()
    assert await _items(tc) == {}
    estado, evidencia = await _estado(session), await _evidencia(session)
    esperado = await _ausente(tc, "s-999999999999999999999")
    for clave in (unidad, fo, "id-malformado"):
        assert await _ausente(tc, clave) == esperado
    assert await _estado(session) == estado
    assert await _evidencia(session) == evidencia


async def test_revocacion_permiso_y_asignacion(session, client_factory, inventarios):
    tc = client_factory("tc-qa")
    tc.context.assign_unit("tc-qa", inventarios.equipo_id)
    asignados = await _items(tc)
    assert len(asignados) == 2
    assert {v["origen"] for v in asignados.values()} == {inventarios.unidad}
    tc.context.grant("tc-qa", "inv_fo.ver")
    [fo] = (await _items(tc)).keys() - asignados.keys()
    tc.context.execute(
        "DELETE FROM account_permissions WHERE account_id = %s AND permission = %s",
        (tc.identity.id, "inv_fo.ver"),
    )
    assert await _items(tc) == asignados
    await _ausente(tc, fo)
    await session.execute(text("DELETE FROM equipos_integrantes WHERE account_id = :cuenta"),
                          {"cuenta": tc.identity.id})
    await session.commit()
    assert await _items(tc) == {}


async def test_csrf(session, client_admin, inventarios):
    [clave, *_] = await _items(client_admin)
    assert (await _leer(client_admin, clave)).status_code == 200
    estado = await _estado(session)
    del client_admin.headers["X-CSRF-Token"]
    for accion in (_leer, _eliminar):
        rechazo = await accion(client_admin, clave)
        assert rechazo.status_code == 403
        assert rechazo.json()["error"]["code"] == "CSRF_FAILED"
    assert await _estado(session) == estado


@pytest.mark.parametrize("login", ["pa-qa", "tc-qa"])
async def test_denegacion_de_rutas(client_factory, monkeypatch, login):
    cliente = client_factory(login)
    await cliente.authenticate()
    if login == "tc-qa":
        # Todos los roles tenant actuales tienen permisos iniciales de lectura.
        # Simular el conjunto efectivo vacío conserva la sesión, CSRF y authorize reales.
        monkeypatch.setattr(principal, "effective_permissions", lambda role, grants: frozenset())
    referencia = await cliente.get("/api/v1/equipos")
    for respuesta in (await cliente.get(BASE), await _leer(cliente, "s-1"),
                      await _eliminar(cliente, "s-1")):
        assert respuesta.status_code == referencia.status_code
        assert respuesta.json() == referencia.json()
        if login == "tc-qa":
            assert respuesta.status_code == 403
            assert respuesta.json()["error"]["code"] == "PERMISSION_DENIED"


async def test_id_de_otro_tenant(session, tenant_b_session, client_admin, client_factory, inventarios):
    client_admin.context.account("oa-b-t08", role="OA", tenant="b")
    otro = client_factory("oa-b-t08")
    # Elegir un identificador libre en ambas bases, incluso si sus secuencias se solapan.
    consulta = text("SELECT coalesce(max(id), 0) FROM stock_episodios_criticos")
    max_a = await session.scalar(consulta)
    max_b = await tenant_b_session.scalar(consulta)
    ref = max(max_a, max_b) + 1
    await session.execute(text("UPDATE stock_episodios_criticos SET id = :id WHERE origen = 'FO'"),
                          {"id": ref})
    await session.commit()
    clave = f"s-{ref}"
    assert clave in await _items(client_admin)
    assert clave not in await _items(otro)
    estado_a, estado_b = await _estado(session), await _estado(tenant_b_session)
    assert await _ausente(otro, clave) == await _ausente(otro, "s-999999999999999999999")
    assert await _estado(session) == estado_a
    assert await _estado(tenant_b_session) == estado_b


@pytest.mark.parametrize("objeto", ["material", "unidad", "seccion"])
async def test_desactivacion_y_reactivacion(session, client_admin, inventarios, objeto):
    originales = await _items(client_admin)
    for clave in originales:
        assert (await _leer(client_admin, clave)).status_code == 200
    leidos = {k: {**v, "leida": True} for k, v in originales.items()}
    tabla, pk, ref = {
        "material": ("catalogo_materiales", "id_lista", inventarios.material_id),
        "unidad": ("equipos", "equipo_id", inventarios.equipo_id),
        "seccion": ("secciones", "almacen_id", inventarios.almacen_id),
    }[objeto]
    ocultos = {
        "material": {k for k, v in originales.items() if v["tipo"] == "STOCK_CRITICO"},
        "unidad": {k for k, v in originales.items() if v["origen"] == inventarios.unidad},
        "seccion": {k for k, v in originales.items() if v["origen"] == inventarios.seccion},
    }[objeto]
    assert len(ocultos) == {"material": 3, "unidad": 2, "seccion": 1}[objeto]
    cambiar = text(f"UPDATE {tabla} SET is_active = :activo WHERE {pk} = :ref")
    await session.execute(cambiar, {"activo": False, "ref": ref})
    await session.commit()
    assert await _items(client_admin) == {k: v for k, v in leidos.items() if k not in ocultos}
    for clave in ocultos:
        await _ausente(client_admin, clave)
    await session.execute(cambiar, {"activo": True, "ref": ref})
    await session.commit()
    assert await _items(client_admin) == leidos


async def test_accion_fuera_del_tope(session, client_admin):
    filas = (await session.execute(text("""
        WITH materiales AS (
            INSERT INTO catalogo_materiales (descripcion, u_m)
            SELECT 'Ventana T08 ' || n, 'PZ' FROM generate_series(1, 51) n
            RETURNING id_lista
        )
        INSERT INTO stock_episodios_criticos (origen, origen_id, material_id, iniciado_en)
        SELECT 'FO', 0, id_lista, now() - row_number() OVER (ORDER BY id_lista) * interval '1 minute'
        FROM materiales RETURNING id, iniciado_en
    """))).all()
    await session.commit()
    clave = f"s-{min(filas, key=lambda fila: fila.iniciado_en).id}"
    lista = await _lista(client_admin)
    assert lista["total"] == 51 and clave not in {v["id"] for v in lista["items"]}
    respuesta = await _leer(client_admin, clave)
    assert respuesta.status_code == 200 and respuesta.json()["id"] == clave
    assert (await _eliminar(client_admin, clave)).status_code == 204
    assert (await _lista(client_admin))["total"] == 50
