"""T07: aislamiento real de tenant y Unidad para las sesiones SZ y TC."""

from dataclasses import dataclass

import psycopg
import pytest
from httpx import Response
from psycopg import sql
from sqlalchemy import event
from sqlalchemy.pool import Pool

from tests.helpers.authenticated import AuthContext, AuthenticatedClient
from tests.helpers.fabrica import borrador_teams, procesar

pytestmark = pytest.mark.critical

_EQUIPOS = "/api/v1/equipos"
_REPORTES = "/api/v1/reportes"


@dataclass(frozen=True)
class Unidad:
    id: int
    material_id: int
    almacen_id: int
    marcador: str
    seguimiento_pendiente: int

    @property
    def nombre(self) -> str:
        return f"Unidad {self.marcador}"


def _consumo(material_id: int, clave: str) -> dict:
    return {
        "clave_idempotencia": clave,
        "items": [{"material_id": material_id, "cantidad_consumida": 1}],
    }


def _actividad(seguimiento_id: int) -> dict:
    return {
        "seguimiento_id": seguimiento_id,
        "vehiculo": "Camioneta T07",
        "clientes": "Cliente T07",
        "direcciones": "Calle T07",
        "actividades": ["Instalación de fibra"],
    }


async def _sembrar_unidad(
    context: AuthContext, client_factory, tenant: str, url: str, marcador: str
) -> Unidad:
    with psycopg.connect(url) as conn:
        [(equipo_id,)] = conn.execute(
            "INSERT INTO equipos (nombre) VALUES (%s) RETURNING equipo_id",
            (f"Unidad {marcador}",),
        ).fetchall()
        [(material_id,)] = conn.execute(
            "INSERT INTO catalogo_materiales (codigo, descripcion, u_m) "
            "VALUES (%s, %s, 'PZ') RETURNING id_lista",
            (marcador, marcador),
        ).fetchall()
        [(almacen_id,)] = conn.execute(
            "SELECT almacen_id FROM secciones WHERE tipo = 'GENERAL' "
            "ORDER BY almacen_id LIMIT 1"
        ).fetchall()
        conn.execute(
            "INSERT INTO inventario_almacen (almacen_id, material_id, stock_actual) "
            "VALUES (%s, %s, 12)",
            (almacen_id, material_id),
        )
        conn.execute(
            "INSERT INTO referencia_materiales (equipo_id, material_id, cantidad_semanal) "
            "VALUES (%s, %s, 2)",
            (equipo_id, material_id),
        )

    login = f"semilla-t07-{tenant}"
    context.account(login, role="SZ", tenant=tenant)
    context.grant(login, "transferencias.operar", "consumo.operar", "actividades.crear")
    context.assign_unit(login, equipo_id, tenant=tenant)
    operador = client_factory(login)
    traslado = await borrador_teams(
        operador, almacen_id=almacen_id, equipo_id=equipo_id,
        material_id=material_id, cantidad=8,
    )
    await procesar(operador, traslado["id"])

    ruta = f"{_EQUIPOS}/{equipo_id}"
    cierre = await operador.post(f"{ruta}/consumos", json=_consumo(material_id, marcador))
    assert cierre.status_code == 201, cierre.text
    actividad = await operador.post(
        f"{ruta}/actividades", json=_actividad(cierre.json()["seguimiento_id"])
    )
    assert actividad.status_code == 201, actividad.text
    pendiente = await operador.post(
        f"{ruta}/consumos", json=_consumo(material_id, f"{marcador}-pendiente")
    )
    assert pendiente.status_code == 201, pendiente.text
    return Unidad(
        equipo_id, material_id, almacen_id, marcador, pendiente.json()["seguimiento_id"]
    )


def _huella(url: str) -> dict[str, str]:
    """Huella de las filas operativas, incluidos saldos, seguimientos y ledger."""
    with psycopg.connect(url) as conn:
        tablas = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ).fetchall()
        huella = {}
        for (tabla,) in tablas:
            [(digest,)] = conn.execute(sql.SQL(
                "SELECT md5(COALESCE(jsonb_agg(to_jsonb(t) ORDER BY "
                "to_jsonb(t)::text)::text, '[]')) FROM public.{} t"
            ).format(sql.Identifier(tabla))).fetchall()
            huella[tabla] = digest
        return huella


def _verificar_huella(
    url: str, antes: dict[str, str], alcance: str, respuesta: Response
) -> None:
    despues = _huella(url)
    if antes != despues:
        tablas = sorted(tabla for tabla in despues if antes.get(tabla) != despues[tabla])
        pytest.exit(
            f"T07 {alcance}: {respuesta.request.method} {respuesta.request.url.path} "
            f"(HTTP {respuesta.status_code}) cambió filas de {tablas}", returncode=1,
        )


def _denegado(respuesta: Response, alcance: str, estados: tuple[int, ...]) -> None:
    if respuesta.is_success:
        pytest.exit(
            f"T07 {alcance}: {respuesta.request.method} {respuesta.request.url.path} "
            f"devolvió HTTP {respuesta.status_code}: {respuesta.text}", returncode=1,
        )
    assert respuesta.status_code in estados, respuesta.text


def _vigilar_marcador(cliente: AuthenticatedClient, excluida: Unidad, alcance: str) -> None:
    async def observar(respuesta: Response) -> None:
        await respuesta.aread()
        if excluida.marcador in respuesta.text:
            pytest.exit(
                f"T07 {alcance}: {respuesta.request.method} {respuesta.request.url.path} "
                f"(HTTP {respuesta.status_code}) devolvió el marcador {excluida.marcador}",
                returncode=1,
            )

    cliente.event_hooks["response"].append(observar)


async def _comprobar_listados(cliente: AuthenticatedClient, unidad: Unidad) -> None:
    listado = await cliente.get(_EQUIPOS)
    assert listado.status_code == 200, listado.text
    assert [(u["equipo_id"], u["nombre"]) for u in listado.json()] == [
        (unidad.id, unidad.nombre)
    ]

    for reporte, campo in (("entrega", "actas"), ("consumo", "actas"), ("actividades", "items")):
        respuesta = await cliente.get(f"{_REPORTES}/{reporte}")
        assert respuesta.status_code == 200, respuesta.text
        filas = respuesta.json()[campo]
        assert filas and {(f["equipo_id"], f["equipo_nombre"]) for f in filas} == {
            (unidad.id, unidad.nombre)
        }, respuesta.text
        assert unidad.marcador in respuesta.text

    for reporte in ("inventario", "referencia"):
        respuesta = await cliente.get(f"{_REPORTES}/{reporte}", params={"equipo_id": unidad.id})
        assert respuesta.status_code == 200, respuesta.text
        datos = respuesta.json()
        assert (datos["equipo_id"], datos["equipo_nombre"]) == (unidad.id, unidad.nombre)
        assert [fila["descripcion"] for fila in datos["lineas"]] == [unidad.marcador]


@pytest.mark.parametrize("rol", ["SZ", "TC"], ids=["ISO-001.1-SZ", "ISO-001.2-TC"])
async def test_aislamiento_entre_organizaciones(
    auth_context: AuthContext, client_factory, tenant_access_spy, rol: str
) -> None:
    url_a = auth_context.info["legacy_native_url"]
    url_b = auth_context.info["tenant_b_native_url"]
    unidad_a = await _sembrar_unidad(auth_context, client_factory, "a", url_a, f"T07-A-{rol}")
    unidad_b = await _sembrar_unidad(auth_context, client_factory, "b", url_b, f"T07-B-{rol}")
    with psycopg.connect(url_a) as conn:
        assert conn.execute(
            "SELECT 1 FROM equipos WHERE equipo_id = %s", (unidad_b.id,)
        ).fetchone() is None
    antes = _huella(url_b)

    login = f"aislamiento-t07-{rol.lower()}"
    auth_context.account(login, role=rol)
    auth_context.grant(
        login, "unidades.ver", "unidad_inv.ver", "inv_general.ver", "consumo.operar"
    )
    auth_context.assign_unit(login, unidad_a.id)
    cliente = client_factory(login)
    alcance = f"{rol} A → B"
    _vigilar_marcador(cliente, unidad_b, alcance)

    # El spy cuenta las sesiones de tenant. El pool identifica la base física
    # incluso al reutilizar un motor que ya abrió conexiones durante la siembra.
    bases = set()
    sesiones_antes = tenant_access_spy.checkouts

    def observar_checkout(conexion, _registro, _proxy) -> None:
        base = conexion.driver_connection.info.dbname
        if base != auth_context.database:
            bases.add(base)

    def verificar_base() -> None:
        if "dms_t_b_test" in bases:
            pytest.exit(f"T07 {alcance}: checkout de la base dms_t_b_test", returncode=1)

    async def verificar_respuesta(_respuesta: Response) -> None:
        verificar_base()

    cliente.event_hooks["response"].insert(0, verificar_respuesta)
    event.listen(Pool, "checkout", observar_checkout)
    try:
        await cliente.authenticate()
        await _comprobar_listados(cliente, unidad_a)
        inventario = await cliente.get(f"{_EQUIPOS}/{unidad_a.id}/inventario")
        assert inventario.status_code == 200, inventario.text
        assert [fila["codigo"] for fila in inventario.json()] == [unidad_a.marcador]
        general = await cliente.get(f"/api/v1/inventario/secciones/{unidad_a.almacen_id}")
        assert general.status_code == 200, general.text
        assert [fila["codigo"] for fila in general.json()] == [unidad_a.marcador]

        ruta_b = f"{_EQUIPOS}/{unidad_b.id}"
        detalle = await cliente.get(ruta_b)
        _denegado(detalle, alcance, (403, 404))
        escritura = await cliente.post(
            f"{ruta_b}/consumos", json=_consumo(unidad_b.material_id, f"T07-A-B-{rol}")
        )
        _verificar_huella(url_b, antes, alcance, escritura)
        _denegado(escritura, alcance, (403, 404))
    finally:
        event.remove(Pool, "checkout", observar_checkout)
        verificar_base()

    assert tenant_access_spy.checkouts > sesiones_antes
    assert bases == {"p2_test"}


@pytest.mark.parametrize("rol", ["SZ", "TC"], ids=["ISO-002.1-SZ", "ISO-002.2-TC"])
async def test_aislamiento_entre_unidades(auth_context: AuthContext, client_factory, rol: str) -> None:
    url = auth_context.info["legacy_native_url"]
    u1 = await _sembrar_unidad(auth_context, client_factory, "a", url, "T07-U1")
    u2 = await _sembrar_unidad(auth_context, client_factory, "a", url, "T07-U2")
    login = f"aislamiento-t07-{rol.lower()}"
    auth_context.account(login, role=rol)
    auth_context.assign_unit(login, u1.id)
    cliente = client_factory(login)
    alcance = f"{rol} U1 → U2"
    _vigilar_marcador(cliente, u2, alcance)

    await cliente.authenticate()
    await _comprobar_listados(cliente, u1)
    for sufijo in ("", "/inventario", "/seguimientos", "/actividades", "/referencia"):
        propia = await cliente.get(f"{_EQUIPOS}/{u1.id}{sufijo}")
        assert propia.status_code == 200, propia.text
        ajena = await cliente.get(f"{_EQUIPOS}/{u2.id}{sufijo}")
        _denegado(ajena, alcance, (403,))
        assert ajena.json()["error"]["code"] == "AUTHORIZATION_FAILED"

    for reporte in ("entrega", "consumo", "actividades", "inventario", "referencia"):
        ajeno = await cliente.get(f"{_REPORTES}/{reporte}", params={"equipo_id": u2.id})
        _denegado(ajeno, alcance, (403,))

    if rol == "TC":
        antes = _huella(url)
        for recurso, payload in (
            ("consumos", _consumo(u2.material_id, "T07-otro-equipo")),
            ("actividades", _actividad(u2.seguimiento_pendiente)),
        ):
            escritura = await cliente.post(f"{_EQUIPOS}/{u2.id}/{recurso}", json=payload)
            _verificar_huella(url, antes, alcance, escritura)
            _denegado(escritura, alcance, (403,))
            assert escritura.json()["error"]["code"] == "AUTHORIZATION_FAILED"
