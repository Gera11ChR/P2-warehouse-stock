"""REQ-AUTHN-004/008: retired headers cannot authenticate or impersonate.

T20 owner-approved A01–A07 retain all adversarial header values and observe
the real tenant boundary. Existing test names remain stable for traceability.
"""

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app import security

RUTA = "/api/v1/catalogo"


def _cliente() -> AsyncClient:
    from app.main import app

    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def _get(actor: str | bytes | None) -> Any:
    # Starlette decodifica los headers como latin-1: se envían como bytes.
    headers: dict[bytes, bytes] = {}
    if actor is not None:
        headers[b"X-Actor"] = (
            actor if isinstance(actor, bytes) else actor.encode("latin-1")
        )
    async with _cliente() as c:
        return await c.get(RUTA, headers=headers)


@pytest.fixture
def espia(tenant_access_spy: Any) -> Any:
    return tenant_access_spy


RECHAZADOS: list[tuple[str, str | bytes]] = [
    ("101_caracteres", "a" * 101),
    ("vacio", ""),
    ("solo_espacios", "   "),
    ("solo_tab", "\t"),
    ("tab_interno", "Juan\tPerez"),
    ("salto_de_linea", "Juan\nPerez"),
    ("salto_de_linea_final", "Juan\n"),
    ("retorno_de_carro", "Juan\rPerez"),
    ("nul", "Juan\x00Perez"),
    ("del", "Juan\x7fPerez"),
    ("c1_nel", b"Juan\x85Perez"),
    ("c1_x9f", b"Juan\x9fPerez"),
]


@pytest.mark.parametrize(
    "actor", [v for _, v in RECHAZADOS], ids=[n for n, _ in RECHAZADOS]
)
async def test_RF_3_actor_invalido_422_sin_consultar_scopes(
    espia: Any, actor: str | bytes
) -> None:
    resp = await _get(actor)
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert espia.checkouts == 0


async def test_RF_3_control_positivo_actor_valido_si_abre_sesion(
    client: Any, espia: Any,
) -> None:
    """A03: genuine session opens the tenant; a header alone never does."""
    resp = await _get("qa")
    assert resp.status_code == 401, resp.text
    assert espia.checkouts == 0
    resp = await client.get(RUTA)
    assert resp.status_code == 200, resp.text
    assert espia.checkouts == 1


async def test_RF_3_actor_ausente_422_sin_consultar_scopes(
    espia: Any,
) -> None:
    resp = await _get(None)
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert espia.checkouts == 0


async def test_RF_3_tabulador_por_http_422(client: Any, espia: Any) -> None:
    """A04: tab-containing forged identity is inert with and without a session."""
    resp = await _get("Juan\tPerez")
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    assert espia.checkouts == 0
    resp = await client.get(RUTA, headers={"X-Actor": "Juan\tPerez"})
    assert resp.status_code == 200, resp.text
    me = await client.get("/api/v1/auth/me")
    assert me.json()["account"]["login"] == "qa"


async def test_RF_3_salto_de_linea_y_nul_por_dependencia_directa(
    auth_context: Any, client: Any, espia: Any,
) -> None:
    """A06: verify unrecognized tokens directly, including non-HTTP LF/NUL."""
    from app.auth.errors import AuthenticationError
    from app.auth.sessions import validate_session

    assert not hasattr(security, "ActorHeader")
    invalidos = (
        "Juan\nPerez", "Juan\x00Perez", "\x00", "\x01", "\x7f", "\x9f",
        "Juan\n", "", "  ", "a" * 101,
    )
    async with auth_context.control_sm() as control:
        for token in (*invalidos, "a" * 100, "Juan Perez", "José", "qa"):
            with pytest.raises(AuthenticationError):
                await validate_session(control, token)
        principal = await validate_session(control, client.cookies["p2_session"])
        assert principal.account_id == client.identity.id
    assert espia.checkouts == 0


async def test_RF_3_openapi_declara_la_restriccion() -> None:
    from app.main import app

    contract = app.openapi()
    params = contract["paths"][RUTA]["get"].get("parameters", [])
    assert all(p["name"].lower() != "x-actor" for p in params)
    assert "ActorHeader" not in contract.get("components", {}).get("schemas", {})
    assert not hasattr(security, "ActorHeader")


@pytest.mark.parametrize(
    "actor",
    [
        "a" * 100,  # E4: exactamente 100
        "Juan Perez",  # E5: espacios internos
        "José".encode("latin-1"),  # acentos (Starlette decodifica latin-1)
        "qa",
        "p2admin",
        "demo-operador",
        "intruso",
        " qa ",  # espacios laterales con un carácter no blanco
    ],
    ids=["100_chars", "espacio_interno", "acento", "qa", "p2admin",
         "demo_operador", "intruso", "espacios_laterales"],
)
async def test_RF_3_actor_valido_200(actor: str | bytes, client: Any) -> None:
    resp = await _get(actor)
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"
    raw = actor if isinstance(actor, bytes) else actor.encode("latin-1")
    resp = await client.get(RUTA, headers={b"X-Actor": raw})
    assert resp.status_code == 200, resp.text
    me = await client.get("/api/v1/auth/me")
    assert me.json()["account"]["login"] == "qa"


async def test_RF_3_actor_valido_conserva_resolucion_de_scopes(
    client: Any, client_sin_scope: Any, client_admin: Any, auth_context: Any, session: Any,
) -> None:
    """A15: SZ cannot write the catalog; real OA retains positive creation."""
    from sqlalchemy import text

    resp = await client.post("/api/v1/catalogo", json={"descripcion": "Con scope"})
    assert resp.status_code == 403, resp.text
    assert (await session.execute(text(
        "SELECT count(*) FROM catalogo_materiales WHERE descripcion = 'Con scope'"
    ))).scalar_one() == 0
    assert auth_context.execute(
        "SELECT count(*) FROM security_audit WHERE event='denial' "
        "AND actor='qa' AND result='denied'"
    )[0][0] == 1
    resp = await client_admin.post("/api/v1/catalogo", json={"descripcion": "Con scope"})
    assert resp.status_code == 201, resp.text
    assert (await session.execute(text(
        "SELECT count(*) FROM catalogo_materiales WHERE descripcion = 'Con scope'"
    ))).scalar_one() == 1
    resp = await client_sin_scope.post(
        "/api/v1/catalogo", json={"descripcion": "Intruso"}
    )
    assert resp.status_code == 403, resp.text
    assert (await session.execute(text(
        "SELECT count(*) FROM catalogo_materiales WHERE descripcion = 'Intruso'"
    ))).scalar_one() == 0
