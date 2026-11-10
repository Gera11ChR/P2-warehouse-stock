"""Operadores rápidos de inventario y "Agregar todo" — REQ-P2-INV-001..007,
REQ-P2-CON-003/004.

  * POST /api/v1/inventario/sumar-cantidad  -> fn_sumar_cantidad
  * POST /api/v1/inventario/mover           -> fn_mover_material
  * POST /api/v1/equipos/{id}/seguimientos/{id}/agregar-todo
                                            -> fn_agregar_todo_seguimiento

La suma, el descuento/acreditación y la auditoría inmutable viven en
PostgreSQL; Python solo delega (cero aritmética de stock).
"""

import ast
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.auth.permissions import Permission
from tests.helpers.authenticated import AuthenticatedClient
from tests.helpers.fabrica import (
    ALMACEN_GENERAL,
    borrador_teams,
    carga_inicial,
    crear_equipo,
    crear_material,
    fibra_carga_inicial,
    procesar,
    stock_seccion,
)

SUMAR = "/api/v1/inventario/sumar-cantidad"
MOVER = "/api/v1/inventario/mover"


async def _stock_fibra(client: AsyncClient) -> dict[int, int]:
    """Stock del Inventario FO unificado vía GET /fibra (RF-1, sin modulo)."""
    resp = await client.get("/api/v1/fibra")
    assert resp.status_code == 200, resp.text
    return {f["material_id"]: f["stock_actual"] for f in resp.json()}


async def _eventos(session, tipo: str) -> list[dict]:
    rows = (
        await session.execute(
            text(
                "SELECT usuario, material_id, cantidad, resultado, detalles "
                "FROM auditoria_eventos WHERE tipo_accion = :t ORDER BY id"
            ),
            {"t": tipo},
        )
    ).mappings()
    return [dict(r) for r in rows]


# ── +Cantidad ──────────────────────────────────────────────────────────────


@pytest.mark.critical
async def test_REQ_P2_INV_001_sumar_cantidad_general_3_mas_50_igual_53(
    client_admin: AsyncClient, session
) -> None:
    m = await crear_material(client_admin, descripcion="CAJAS NAP SANDWICH 1 X 16")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)

    resp = await client_admin.post(
        SUMAR,
        json={"destino": "GENERAL", "material_id": m["id_lista"], "cantidad": 50},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["stock_nuevo"] == 53
    assert body["reenvio_idempotente"] is False
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 53

    # Evento inmutable propio, distinto de AJUSTE_*.
    eventos = await _eventos(session, "SUMA_CANTIDAD")
    assert len(eventos) == 1
    assert eventos[0]["usuario"] == "admin-qa"
    assert eventos[0]["cantidad"] == 50
    assert eventos[0]["detalles"]["stock_anterior"] == 3
    assert eventos[0]["detalles"]["stock_nuevo"] == 53
    assert await _eventos(session, "AJUSTE_INVENTARIO") == []


async def test_sumar_cantidad_fibra_optica(
    client_admin: AsyncClient, session
) -> None:
    """RF-1: +Cantidad sobre el Inventario FO unificado (destino FO, SIN
    campos de módulo): la suma, la auditoría SUMA_CANTIDAD y la respuesta
    viven en PostgreSQL (fn_sumar_cantidad, firma 0027)."""
    m = await crear_material(client_admin, descripcion="FO unificado")
    await fibra_carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)

    resp = await client_admin.post(
        SUMAR,
        json={
            "destino": "FO",
            "material_id": m["id_lista"],
            "cantidad": 50,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["stock_nuevo"] == 53
    assert (await _stock_fibra(client_admin))[m["id_lista"]] == 53
    assert len(await _eventos(session, "SUMA_CANTIDAD")) == 1


@pytest.mark.parametrize("cantidad", [0, -5])
async def test_sumar_cantidad_cero_o_negativa_400_sin_efectos(
    client_admin: AsyncClient, session, cantidad: int
) -> None:
    m = await crear_material(client_admin, descripcion="Cantidad invalida")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=10)

    resp = await client_admin.post(
        SUMAR,
        json={"destino": "GENERAL", "material_id": m["id_lista"], "cantidad": cantidad},
    )
    assert resp.status_code == 400, resp.text
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 10
    assert await _eventos(session, "SUMA_CANTIDAD") == []


async def test_sumar_cantidad_material_inexistente_404(client_admin: AsyncClient) -> None:
    resp = await client_admin.post(
        SUMAR, json={"destino": "GENERAL", "material_id": 99999, "cantidad": 1}
    )
    assert resp.status_code == 404, resp.text


async def test_sumar_cantidad_sin_registro_de_inventario_404(
    client_admin: AsyncClient,
) -> None:
    """Sin carga inicial no hay fila de inventario: se exige primero la
    carga inicial (modelo disperso)."""
    m = await crear_material(client_admin, descripcion="Sin inventario")
    resp = await client_admin.post(
        SUMAR, json={"destino": "GENERAL", "material_id": m["id_lista"], "cantidad": 1}
    )
    assert resp.status_code == 404, resp.text
    resp = await client_admin.post(
        SUMAR,
        json={"destino": "FO", "material_id": m["id_lista"], "cantidad": 1},
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.parametrize(
    "payload",
    [
        # RF-1: `modulo` es un campo prohibido (extra_forbid) en el contrato 0027.
        {"destino": "FO", "modulo": "PAQUETE", "material_id": 1, "cantidad": 1},
        {"destino": "GENERAL", "modulo": "PAQUETE", "material_id": 1, "cantidad": 1},
        {"destino": "OTRO", "material_id": 1, "cantidad": 1},
        {"destino": "GENERAL", "material_id": 1, "cantidad": 1, "stock": 9},
    ],
)
async def test_sumar_cantidad_payload_invalido_422(
    client_admin: AsyncClient, payload: dict
) -> None:
    assert (await client_admin.post(SUMAR, json=payload)).status_code == 422


async def test_sumar_cantidad_actor_sin_alcance_403(
    client_admin: AsyncClient, client_sin_scope: AsyncClient
) -> None:
    m = await crear_material(client_admin, descripcion="Sin alcance")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=1)
    resp = await client_sin_scope.post(
        SUMAR, json={"destino": "GENERAL", "material_id": m["id_lista"], "cantidad": 1}
    )
    assert resp.status_code == 403


@pytest.mark.critical
async def test_REQ_P2_INV_007_sumar_cantidad_reenvio_idempotente(
    client_admin: AsyncClient, session
) -> None:
    """Doble submit con la misma clave: 200 con el resultado ORIGINAL y sin
    duplicar stock ni auditoría."""
    m = await crear_material(client_admin, descripcion="Idempotencia suma")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)
    payload = {
        "destino": "GENERAL",
        "material_id": m["id_lista"],
        "cantidad": 50,
        "clave_idempotencia": "suma-001",
    }
    primera = await client_admin.post(SUMAR, json=payload)
    segunda = await client_admin.post(SUMAR, json=payload)

    assert primera.status_code == segunda.status_code == 200
    assert primera.json()["stock_nuevo"] == segunda.json()["stock_nuevo"] == 53
    assert primera.json()["reenvio_idempotente"] is False
    assert segunda.json()["reenvio_idempotente"] is True
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 53
    assert len(await _eventos(session, "SUMA_CANTIDAD")) == 1


async def test_clave_distinta_si_aplica_nueva_suma(client_admin: AsyncClient) -> None:
    m = await crear_material(client_admin, descripcion="Claves distintas")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)
    base = {"destino": "GENERAL", "material_id": m["id_lista"], "cantidad": 10}
    await client_admin.post(SUMAR, json={**base, "clave_idempotencia": "k1"})
    resp = await client_admin.post(SUMAR, json={**base, "clave_idempotencia": "k2"})
    assert resp.json()["stock_nuevo"] == 23


# ── Mover ──────────────────────────────────────────────────────────────────


@pytest.mark.critical
async def test_REQ_P2_INV_003_mover_general_a_fo_cantidad_parcial(
    client_admin: AsyncClient, session
) -> None:
    """RF-1: Mover General → Inventario FO (cantidad parcial) SIN campos de
    módulo; descuento/acreditación y auditoría MOVIMIENTO_INVENTARIO viven
    en PostgreSQL (fn_mover_material, firma 0027)."""
    m = await crear_material(client_admin, descripcion="Mover parcial")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=10)

    resp = await client_admin.post(
        MOVER,
        json={
            "origen": "GENERAL",
            "destino": "FO",
            "material_id": m["id_lista"],
            "cantidad": 4,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["stock_origen"], body["stock_destino"]) == (6, 4)
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 6
    assert (await _stock_fibra(client_admin))[m["id_lista"]] == 4

    eventos = await _eventos(session, "MOVIMIENTO_INVENTARIO")
    assert len(eventos) == 1
    assert eventos[0]["cantidad"] == 4
    assert eventos[0]["detalles"]["stock_origen_despues"] == 6
    assert eventos[0]["detalles"]["stock_destino_despues"] == 4


async def test_mover_fo_a_general_y_retorno(client_admin: AsyncClient) -> None:
    """RF-1: Mover FO → GENERAL acumula sobre la fila existente; un Mover
    posterior GENERAL → FO devuelve el stock al Inventario FO unificado
    (una sola fila por material, sin módulos intermedios)."""
    m = await crear_material(client_admin, descripcion="Mover FO")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=2)
    await fibra_carga_inicial(client_admin, material_id=m["id_lista"], cantidad=9)

    # FO -> GENERAL (acumula sobre la fila existente).
    resp = await client_admin.post(
        MOVER,
        json={
            "origen": "FO",
            "destino": "GENERAL",
            "material_id": m["id_lista"],
            "cantidad": 5,
        },
    )
    assert resp.status_code == 200, resp.text
    assert (resp.json()["stock_origen"], resp.json()["stock_destino"]) == (4, 7)

    # GENERAL -> FO de regreso (misma fila unificada).
    resp = await client_admin.post(
        MOVER,
        json={
            "origen": "GENERAL",
            "destino": "FO",
            "material_id": m["id_lista"],
            "cantidad": 4,
        },
    )
    assert resp.status_code == 200, resp.text
    assert (await _stock_fibra(client_admin))[m["id_lista"]] == 8
    # Semántica dispersa: la fila General baja a 3 y se CONSERVA.
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 3


async def test_mover_stock_insuficiente_400_atomico(
    client_admin: AsyncClient, session
) -> None:
    m = await crear_material(client_admin, descripcion="Mover insuficiente")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)

    resp = await client_admin.post(
        MOVER,
        json={
            "origen": "GENERAL",
            "destino": "FO",
            "material_id": m["id_lista"],
            "cantidad": 4,
        },
    )
    assert resp.status_code == 400, resp.text
    # Ningún inventario (origen ni destino) queda modificado.
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 3
    assert m["id_lista"] not in await _stock_fibra(client_admin)
    assert await _eventos(session, "MOVIMIENTO_INVENTARIO") == []


@pytest.mark.parametrize("cantidad", [0, -1])
async def test_mover_cantidad_cero_o_negativa_400(
    client_admin: AsyncClient, cantidad: int
) -> None:
    m = await crear_material(client_admin, descripcion="Mover cantidad invalida")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)
    resp = await client_admin.post(
        MOVER,
        json={
            "origen": "GENERAL",
            "destino": "FO",
            "material_id": m["id_lista"],
            "cantidad": cantidad,
        },
    )
    assert resp.status_code == 400, resp.text
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 3


async def test_mover_destino_igual_al_origen_422_sin_efectos(
    client_admin: AsyncClient, session
) -> None:
    """RF-1: origen == destino (GENERAL→GENERAL y FO→FO) es rechazado por
    fn_mover_material (422, regla de PostgreSQL) sin efectos."""
    m = await crear_material(client_admin, descripcion="Mover igual")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=5)
    await fibra_carga_inicial(client_admin, material_id=m["id_lista"], cantidad=5)

    for payload in (
        {"origen": "GENERAL", "destino": "GENERAL"},
        {"origen": "FO", "destino": "FO"},
    ):
        resp = await client_admin.post(
            MOVER, json={**payload, "material_id": m["id_lista"], "cantidad": 1}
        )
        assert resp.status_code == 422, resp.text
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 5
    assert (await _stock_fibra(client_admin))[m["id_lista"]] == 5
    assert await _eventos(session, "MOVIMIENTO_INVENTARIO") == []


async def test_mover_origen_sin_registro_404(client_admin: AsyncClient) -> None:
    m = await crear_material(client_admin, descripcion="Mover sin registro")
    resp = await client_admin.post(
        MOVER,
        json={
            "origen": "GENERAL",
            "destino": "FO",
            "material_id": m["id_lista"],
            "cantidad": 1,
        },
    )
    assert resp.status_code == 404, resp.text


@pytest.mark.parametrize(
    "payload",
    [
        # RF-1: los campos de módulo (origen_modulo/destino_modulo) ya no
        # existen en el contrato — enviarlos → 422 (extra_forbid).
        {"origen": "FO", "destino": "GENERAL", "origen_modulo": "PAQUETE"},
        {"origen": "GENERAL", "destino": "FO", "destino_modulo": "EN_USO"},
        {"origen": "GENERAL", "destino": "FO", "destino_modulo": "PAQUETE"},
    ],
)
async def test_mover_payload_invalido_422(client_admin: AsyncClient, payload: dict) -> None:
    resp = await client_admin.post(MOVER, json={**payload, "material_id": 1, "cantidad": 1})
    assert resp.status_code == 422


@pytest.mark.critical
async def test_REQ_P2_INV_007_mover_reenvio_idempotente(
    client_admin: AsyncClient, session
) -> None:
    m = await crear_material(client_admin, descripcion="Idempotencia mover")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=10)
    payload = {
        "origen": "GENERAL",
        "destino": "FO",
        "material_id": m["id_lista"],
        "cantidad": 4,
        "clave_idempotencia": "mover-001",
    }
    primera = await client_admin.post(MOVER, json=payload)
    segunda = await client_admin.post(MOVER, json=payload)

    assert primera.status_code == segunda.status_code == 200
    assert primera.json()["reenvio_idempotente"] is False
    assert segunda.json()["reenvio_idempotente"] is True
    for r in (primera, segunda):
        assert (r.json()["stock_origen"], r.json()["stock_destino"]) == (6, 4)
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 6
    assert (await _stock_fibra(client_admin))[m["id_lista"]] == 4
    assert len(await _eventos(session, "MOVIMIENTO_INVENTARIO")) == 1


# ── "Agregar todo" ─────────────────────────────────────────────────────────


async def _equipo_con_stock(client: AsyncClient) -> tuple[dict, list[dict]]:
    """Equipo con dos materiales (50 y 30 u.) confirmados por TEAMS.

    La preparación la hace una OA real; el actor probado queda asignado a la
    Unidad por account_id y con sólo `consumo.operar`."""
    if not isinstance(client, AuthenticatedClient):
        raise TypeError("S01 authenticated scenario required")
    materiales = []
    async with AuthenticatedClient(client.context, "admin-qa") as admin:
        equipo = await crear_equipo(admin, nombre="Equipo Agregar Todo")
        for i, cantidad in enumerate((50, 30)):
            m = await crear_material(admin, descripcion=f"Material AT {i}")
            await carga_inicial(admin, material_id=m["id_lista"], cantidad=100)
            b = await borrador_teams(
                admin,
                almacen_id=1,
                equipo_id=equipo["equipo_id"],
                material_id=m["id_lista"],
                cantidad=cantidad,
            )
            await procesar(admin, b["id"])
            materiales.append(m)
    client.context.assign_unit(client.identity.login, equipo["equipo_id"])
    client.context.grant(client.identity.login, Permission.CONSUMO_OPERAR)
    return equipo, materiales


async def _abrir_seguimiento(client, equipo, material, tomada=10) -> dict:
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos",
        json={"items": [{"material_id": material["id_lista"], "cantidad_tomada": tomada}]},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _agregar_todo(equipo: dict, seguimiento: dict) -> str:
    return (
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/"
        f"{seguimiento['id']}/agregar-todo"
    )


@pytest.mark.critical
async def test_REQ_P2_CON_003_agregar_todo_carga_todo_el_inventario_del_equipo(
    client: AsyncClient, session
) -> None:
    equipo, (m1, m2) = await _equipo_con_stock(client)
    seg = await _abrir_seguimiento(client, equipo, m1, tomada=10)

    resp = await client.post(_agregar_todo(equipo, seg))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # m1 ya estaba (10 u.): solo se agrega m2 (idempotente, no duplica ni pisa).
    assert body["lineas_agregadas"] == 1
    items = {i["material_id"]: i["cantidad_tomada"] for i in body["seguimiento"]["items"]}
    assert items == {m1["id_lista"]: 10, m2["id_lista"]: 30}
    assert body["seguimiento"]["estado"] == "ABIERTA"

    eventos = await _eventos(session, "AGREGAR_TODO")
    assert len(eventos) == 1


async def test_agregar_todo_segunda_invocacion_no_duplica_lineas(
    client: AsyncClient, session
) -> None:
    equipo, (m1, _m2) = await _equipo_con_stock(client)
    seg = await _abrir_seguimiento(client, equipo, m1)

    await client.post(_agregar_todo(equipo, seg))
    resp = await client.post(_agregar_todo(equipo, seg))
    assert resp.status_code == 200, resp.text
    assert resp.json()["lineas_agregadas"] == 0
    assert len(resp.json()["seguimiento"]["items"]) == 2
    # Sin líneas nuevas, el ledger no emite un segundo evento.
    assert len(await _eventos(session, "AGREGAR_TODO")) == 1


async def test_agregar_todo_reenvio_con_clave_devuelve_resultado_original(
    client: AsyncClient,
) -> None:
    equipo, (m1, _m2) = await _equipo_con_stock(client)
    seg = await _abrir_seguimiento(client, equipo, m1)
    cuerpo = {"clave_idempotencia": "at-001"}

    primera = await client.post(_agregar_todo(equipo, seg), json=cuerpo)
    segunda = await client.post(_agregar_todo(equipo, seg), json=cuerpo)
    assert primera.status_code == segunda.status_code == 200
    assert primera.json()["lineas_agregadas"] == 1
    assert segunda.json()["lineas_agregadas"] == 1  # resultado original
    assert len(segunda.json()["seguimiento"]["items"]) == 2


async def test_REQ_P2_CON_004_agregar_todo_en_seguimiento_cerrado_409(
    client: AsyncClient,
) -> None:
    equipo, (m1, _m2) = await _equipo_con_stock(client)
    seg = await _abrir_seguimiento(client, equipo, m1)
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/{seg['id']}/cerrar",
        json={"consumidos": [{"material_id": m1["id_lista"], "cantidad_consumida": 1}]},
    )
    assert resp.status_code == 200
    resp = await client.post(_agregar_todo(equipo, seg))
    assert resp.status_code == 409, resp.text


async def test_agregar_todo_seguimiento_de_otro_equipo_404(
    client: AsyncClient, auth_context,
) -> None:
    equipo, (m1, _m2) = await _equipo_con_stock(client)
    async with AuthenticatedClient(auth_context, "admin-qa") as admin:
        otro = await crear_equipo(admin, nombre="Otro equipo")
    auth_context.assign_unit("qa", otro["equipo_id"])
    seg = await _abrir_seguimiento(client, equipo, m1)
    resp = await client.post(
        f"/api/v1/equipos/{otro['equipo_id']}/seguimientos/{seg['id']}/agregar-todo"
    )
    assert resp.status_code == 404, resp.text


async def test_agregar_todo_seguimiento_inexistente_404(client: AsyncClient) -> None:
    equipo, _ = await _equipo_con_stock(client)
    resp = await client.post(
        f"/api/v1/equipos/{equipo['equipo_id']}/seguimientos/99999/agregar-todo"
    )
    assert resp.status_code == 404, resp.text


async def test_agregar_todo_actor_no_integrante_403(
    client: AsyncClient, client_factory, auth_context
) -> None:
    equipo, (m1, _m2) = await _equipo_con_stock(client)
    seg = await _abrir_seguimiento(client, equipo, m1)
    # Identidad regular con la acción, pero sin asignación a esta Unidad.
    auth_context.grant("intruso", Permission.CONSUMO_OPERAR)
    ajeno = client_factory("intruso")
    try:
        resp = await ajeno.post(_agregar_todo(equipo, seg))
        assert resp.status_code == 403
    finally:
        await ajeno.aclose()


# ── Correcciones de seguridad (T3.2, dictamen sec-ops) ──────────────────────


async def test_clave_idempotencia_no_se_persiste_en_auditoria(
    client_admin: AsyncClient, session
) -> None:
    """A-2: la clave de idempotencia queda REDACTADA del ledger."""
    m = await crear_material(client_admin, descripcion="Redaccion clave")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=3)
    await client_admin.post(
        SUMAR,
        json={
            "destino": "GENERAL",
            "material_id": m["id_lista"],
            "cantidad": 1,
            "clave_idempotencia": "secreto-clave",
        },
    )
    eventos = await _eventos(session, "SUMA_CANTIDAD")
    assert len(eventos) == 1
    assert "clave_idempotencia" not in eventos[0]["detalles"]
    assert "secreto-clave" not in str(eventos[0]["detalles"])


@pytest.mark.parametrize("ruta,payload,clave", [
    (
        SUMAR,
        {"destino": "GENERAL", "material_id": 0, "cantidad": 5},
        "suma-cruzada",
    ),
    (
        MOVER,
        {"origen": "GENERAL", "destino": "FO",
         "material_id": 0, "cantidad": 5},
        "mover-cruzada",
    ),
])
async def test_replay_de_clave_de_otro_actor_409_sin_divulgar_resultado(
    client_admin: AsyncClient, client_factory, auth_context, session, ruta: str,
    payload: dict, clave: str
) -> None:
    """M-1: la clave de idempotencia está ligada al actor. Otro actor no
    obtiene el resultado original ni aplica cambios."""
    from sqlalchemy import text

    await session.execute(
        text(
            "INSERT INTO actor_almacen_scopes (actor_id, almacen_id) "
            "VALUES ('otro-actor', 1) ON CONFLICT DO NOTHING"
        )
    )
    await session.commit()
    m = await crear_material(client_admin, descripcion="Clave cruzada")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=10)
    payload = {**payload, "material_id": m["id_lista"], "clave_idempotencia": clave}
    primera = await client_admin.post(ruta, json=payload)
    assert primera.status_code == 200, primera.text

    auth_context.account("otro-actor", role="OA")  # segunda OA real
    otro = client_factory("otro-actor")
    try:
        resp = await otro.post(ruta, json=payload)
        assert resp.status_code == 409, resp.text
        assert "otro actor" in resp.json()["error"]["message"].lower()
        # Sin efectos adicionales: stock intacto.
        assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == (
            15 if ruta == SUMAR else 5
        )
    finally:
        await otro.aclose()


async def test_scope_general_sin_alcance_sobre_seccion_implicada_403(
    client_admin: AsyncClient, client_factory, session, auth_context,
    tenant_access_spy,
) -> None:
    """F1 (T20 audit, owner-approved; supersedes the retired A-3 premise).

    OLD meaning: an actor whose legacy section scope did not cover every
    active General section could not add/move stock (actor_almacen_scopes).
    NEW meaning (REQ-RBAC-002/006/009, Annex A R10/R11/R12, REQ-RBAC-004):
    General/FO *read* grants never authorize stock administration. A real SZ
    holding only General+FO «Ver» is denied +Cantidad and Mover with the
    canonical PERMISSION_DENIED, no operational mutation, no tenant session
    and one correlated central denial each; the real OA performs the same
    operations successfully. Section scope is retired and not seeded."""
    from sqlalchemy import text

    m = await crear_material(client_admin, descripcion="Scope general")
    await carga_inicial(client_admin, material_id=m["id_lista"], cantidad=10)
    auth_context.grant(
        "extranio", Permission.INV_GENERAL_VER, Permission.INV_FO_VER
    )
    extranio = client_factory("extranio")
    me = await extranio.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    # /auth/me rotates CSRF: use the newly issued token for the POSTs.
    extranio.headers["X-CSRF-Token"] = me.json()["csrf_token"]
    principal = me.json()
    assert principal["account"]["login"] == "extranio"
    assert principal["account"]["id"] == auth_context.accounts["extranio"].id
    assert principal["role"] == "SZ"
    assert principal["organization"]["id"] == auth_context.organizations["a"]
    assert {"inv_general.ver", "inv_fo.ver"} <= set(principal["permissions"])
    assert "inv_stock.admin" not in principal["permissions"]

    tables = (
        "secciones", "categorias", "ums", "catalogo_materiales", "equipos",
        "equipos_integrantes", "equipo_material_config", "referencia_materiales",
        "inventario_almacen", "inventario_fibra", "inventario_equipos",
        "movimientos_cabecera", "movimientos_detalle", "seguimientos",
        "seguimiento_items", "actas_reportes", "actividades_reportes",
        "operaciones_idempotencia", "auditoria_eventos",
    )

    async def snapshot() -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        async with session.begin():
            for table in tables:
                result[table] = list((await session.execute(text(
                    f"SELECT row_to_json(t)::text FROM {table} t "
                    "ORDER BY row_to_json(t)::text"
                ))).scalars().all())
        return result

    def denials() -> list[tuple]:
        return auth_context.execute(
            "SELECT details->>'code', details->>'method', result, "
            "organization_id::text, actor, target, correlation_id, at "
            "FROM security_audit WHERE event='denial' AND actor='extranio' "
            "ORDER BY id"
        )

    mover = {
        "origen": "GENERAL", "destino": "FO",
        "material_id": m["id_lista"], "cantidad": 1,
    }
    sumar = {"destino": "GENERAL", "material_id": m["id_lista"], "cantidad": 1}
    before = await snapshot()
    assert before["auditoria_eventos"]  # OA preparation is the baseline
    assert denials() == []
    checkouts = tenant_access_spy.checkouts
    traces = []
    for ruta, payload in ((SUMAR, sumar), (MOVER, mover)):
        resp = await extranio.post(ruta, json=payload)
        assert resp.status_code == 403, resp.text
        assert resp.json() == {"error": {
            "code": "PERMISSION_DENIED",
            "message": "Permiso insuficiente",
            "actor": "extranio",
            "required_scope": [],
        }}
        traces.append(resp.headers["X-Trace-Id"])
        assert tenant_access_spy.checkouts == checkouts
        assert await snapshot() == before
    assert (await stock_seccion(client_admin, ALMACEN_GENERAL))[m["id_lista"]] == 10

    rows = denials()
    assert [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in rows] == [
        ("PERMISSION_DENIED", "POST", "denied",
         auth_context.organizations["a"], "extranio", ruta)
        for ruta in (SUMAR, MOVER)
    ]
    assert [r[6] for r in rows] == traces and all(traces)
    assert all(r[7] is not None for r in rows)

    # Legitimate OA positive control: the same operations succeed.
    resp = await client_admin.post(SUMAR, json=sumar)
    assert resp.status_code == 200, resp.text
    assert resp.json()["stock_nuevo"] == 11
    resp = await client_admin.post(MOVER, json=mover)
    assert resp.status_code == 200, resp.text
    assert (resp.json()["stock_origen"], resp.json()["stock_destino"]) == (10, 1)


@pytest.mark.parametrize("ruta", [SUMAR, MOVER])
async def test_cantidad_fuera_de_rango_422(
    client_admin: AsyncClient, ruta: str
) -> None:
    """M-3 (0027): cantidades que desbordan la cota decimal NUMERIC(12,3)
    — máximo `999 999 999.999` — se rechazan en Pydantic (422) antes de
    llegar a PostgreSQL (RF-6/RF-8: desbordamiento API → 422)."""
    payload = (
        {"destino": "GENERAL", "material_id": 1, "cantidad": 2**31}
        if ruta == SUMAR
        else {
            "origen": "GENERAL",
            "destino": "FO",
            "material_id": 1,
            "cantidad": 2**31,
        }
    )
    assert (await client_admin.post(ruta, json=payload)).status_code == 422


# ── Invariante constitucional: cero aritmética de stock en Python ──────────


def test_cero_aritmetica_de_stock_en_la_capa_de_aplicacion() -> None:
    """Guarda estática por AST (REQ-P2-INV-002): ningún módulo de `app/`
    realiza operaciones aritméticas (+, -, *, /, //, %) ni asignaciones
    aumentadas sobre variables/atributos de stock o cantidades."""
    app_dir = Path(__file__).resolve().parents[1] / "app"
    sensibles = ("stock", "cantidad", "consumid")
    ops = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod)

    def _nombre(nodo: ast.AST) -> str:
        if isinstance(nodo, ast.Name):
            return nodo.id.lower()
        if isinstance(nodo, ast.Attribute):
            return nodo.attr.lower()
        if isinstance(nodo, ast.Subscript):
            clave = nodo.slice
            if isinstance(clave, ast.Constant) and isinstance(clave.value, str):
                return clave.value.lower()  # p. ej. fila["stock_actual"]
            return _nombre(nodo.value)
        return ""

    def _sensible(nodo: ast.AST) -> bool:
        return any(t in _nombre(nodo) for t in sensibles)

    ofensores = []
    for archivo in app_dir.rglob("*.py"):
        arbol = ast.parse(archivo.read_text())
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ops):
                if _sensible(nodo.left) or _sensible(nodo.right):
                    ofensores.append(f"{archivo.relative_to(app_dir)}:{nodo.lineno}")
            elif isinstance(nodo, ast.AugAssign) and isinstance(nodo.op, ops):
                if _sensible(nodo.target) or _sensible(nodo.value):
                    ofensores.append(f"{archivo.relative_to(app_dir)}:{nodo.lineno}")
    assert ofensores == []
