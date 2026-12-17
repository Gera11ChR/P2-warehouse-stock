"""T01 acceptance tests for HTTP security headers and request size limits."""

from collections.abc import AsyncIterator
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from httpx import ASGITransport, AsyncClient, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.types import Message, Receive, Scope, Send

from app.api.v1 import usuarios
from app.auth.errors import AuthenticationError
from app.auth.principal import get_principal
from app.http_security import BodySizeLimitMiddleware, SecurityHeadersMiddleware
from app.main import app
from app.spa import spa_mount
from tests.helpers.fabrica import crear_equipo, crear_material

MIB = 1024 * 1024
USUARIOS = "/api/v1/usuarios"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXPECTED_HEADERS = {
    "strict-transport-security": "max-age=31536000; includeSubDomains",
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "content-security-policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    ),
}


def _assert_headers(response: Response) -> None:
    for name, value in EXPECTED_HEADERS.items():
        assert response.headers.get_list(name) == [value]


def _assert_too_large(response: Response) -> None:
    assert response.status_code == 413, response.text
    assert response.json() == {"error": {
        "code": "PAYLOAD_TOO_LARGE",
        "message": "El cuerpo de la solicitud excede el tamaño permitido",
        "coordinates": None,
    }}
    _assert_headers(response)


def _http_scope(method: str, path: str) -> Scope:
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.5"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "server": ("testserver", 443),
        "client": ("127.0.0.1", 12345),
    }


@pytest.fixture
async def http_client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="https://testserver"
    ) as client:
        yield client


async def test_HTTP_001_1_health(http_client: AsyncClient) -> None:
    response = await http_client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.content == b'{"status":"ok"}'
    assert response.headers["content-type"] == "application/json"
    _assert_headers(response)


async def test_HTTP_001_2_spa(
    http_client: AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assets = tmp_path / "assets"
    assets.mkdir()
    html = b'<!doctype html><script src="/assets/index-abc.js"></script>'
    js = b"console.log('SPA');\n"
    (tmp_path / "index.html").write_bytes(html)
    (assets / "index-abc.js").write_bytes(js)
    monkeypatch.setattr(app.router, "routes", [*app.router.routes, spa_mount(tmp_path)])

    root = await http_client.get("/")
    asset = await http_client.get("/assets/index-abc.js")
    assert root.status_code == asset.status_code == 200
    assert root.headers["content-type"] == "text/html; charset=utf-8"
    assert root.content == html
    assert "javascript" in asset.headers["content-type"]
    assert asset.content == js
    _assert_headers(root)
    _assert_headers(asset)


@pytest.mark.parametrize(("path", "status"), [("/", 404), ("/api/v1/auth/me", 401)])
async def test_HTTP_001_3_errors(
    http_client: AsyncClient, path: str, status: int
) -> None:
    response = await http_client.get(path)
    assert response.status_code == status
    _assert_headers(response)


async def test_HTTP_001_4_unhandled_error(
    http_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def broken(request: Request) -> None:
        raise RuntimeError("test application exception")

    path = "/api/v1/test-unhandled-error"
    monkeypatch.setattr(app.router, "routes", [*app.router.routes, Route(path, broken)])
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="https://testserver",
    ) as client:
        response = await client.get(path)

    assert response.status_code == 500
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    assert response.content == b"Internal Server Error"
    _assert_headers(response)
    # The server still receives the exception for traceback logging.
    with pytest.raises(RuntimeError, match="test application exception"):
        await http_client.get(path)


async def test_HTTP_002_1_stack_and_xlsx(client_admin: AsyncClient) -> None:
    classes = [middleware.cls for middleware in app.user_middleware[:2]]
    assert classes == [SecurityHeadersMiddleware, BodySizeLimitMiddleware]
    assert all(not issubclass(cls, BaseHTTPMiddleware) for cls in classes)

    equipo = await crear_equipo(client_admin, nombre="Unidad Reporte HTTP")
    material = await crear_material(client_admin, descripcion="Material Reporte HTTP")
    equipo_id = equipo["equipo_id"]
    reference = await client_admin.post(
        f"/api/v1/equipos/{equipo_id}/referencia",
        json={"lineas": [{"material_id": material["id_lista"], "cantidad_semanal": 2}]},
    )
    assert reference.status_code == 201, reference.text

    response = await client_admin.get(
        "/api/v1/reportes/referencia", params={"equipo_id": equipo_id, "formato": "xlsx"}
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == XLSX_TYPE
    assert response.headers["content-disposition"].startswith(
        f'attachment; filename="acta-referencia-unidad-{equipo_id}-'
    )
    assert response.headers["content-disposition"].endswith('.xlsx"')
    with ZipFile(BytesIO(response.content)) as workbook:
        assert "xl/workbook.xml" in workbook.namelist()
        assert workbook.testzip() is None
    _assert_headers(response)


@pytest.mark.parametrize("streamed", [False, True], ids=["normal", "streamed"])
async def test_HTTP_002_1_asgi_body_and_existing_headers(streamed: bool) -> None:
    start: Message = {"type": "http.response.start", "status": 200, "headers": [
        (b"content-type", b"application/octet-stream"),
        (b"referrer-policy", b"same-origin"),
    ]}
    chunks: list[Message] = [
        {"type": "http.response.body", "body": b"\x00\xff", "more_body": streamed},
    ]
    if streamed:
        chunks.append({"type": "http.response.body", "body": b"\xff\x00", "more_body": False})
    sent: list[Message] = []

    async def stream(scope: Scope, receive: Receive, send: Send) -> None:
        await send(start)
        for index, chunk in enumerate(chunks, start=1):
            await send(chunk)
            # The downstream send runs before the producer can send the next chunk.
            assert sent[index] is chunk

    async def receive() -> Message:
        pytest.fail("The middleware must not read an unused request body")

    async def send(message: Message) -> None:
        sent.append(message)

    stack = SecurityHeadersMiddleware(BodySizeLimitMiddleware(stream))
    await stack(_http_scope("GET", "/"), receive, send)
    assert sent == [start, *chunks]
    response = Response(sent[0]["status"], headers=sent[0]["headers"])
    assert response.headers.get_list("content-type") == ["application/octet-stream"]
    for name, default in EXPECTED_HEADERS.items():
        expected = "same-origin" if name == "referrer-policy" else default
        assert response.headers.get_list(name) == [expected]


@pytest.mark.parametrize("scope_type", ["lifespan", "websocket"])
async def test_HTTP_002_1_non_http_scopes_pass_through(scope_type: str) -> None:
    scope: Scope = {"type": scope_type}

    async def receive() -> Message:
        pytest.fail("The middleware must not read a non-HTTP scope")

    async def send(message: Message) -> None:
        pytest.fail("The middleware must not send on a non-HTTP scope")

    async def inner(inner_scope: Scope, inner_receive: Receive, inner_send: Send) -> None:
        assert inner_scope is scope
        assert inner_receive is receive
        assert inner_send is send

    await SecurityHeadersMiddleware(BodySizeLimitMiddleware(inner))(scope, receive, send)


@pytest.fixture
def auth_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    async def authenticate(request: Request) -> None:
        calls.append(request.url.path)
        raise AuthenticationError()

    async def create_user(*args: object) -> None:
        pytest.fail("An oversized request reached the user creation handler")

    monkeypatch.setitem(app.dependency_overrides, get_principal, authenticate)
    monkeypatch.setattr(usuarios, "create_user", create_user)
    return calls


@pytest.mark.parametrize("length", ["1048577", "invalid"])
async def test_HTTP_004_1_rejects_declared_length_before_reading(
    http_client: AsyncClient, auth_calls: list[str], length: str
) -> None:
    async def unread_body() -> AsyncIterator[bytes]:
        pytest.fail("The middleware read a body with an invalid or oversized length")
        yield b""

    response = await http_client.post(
        USUARIOS, headers={"Content-Length": length}, content=unread_body()
    )
    _assert_too_large(response)
    assert auth_calls == []


async def test_HTTP_004_2_rejects_stream_and_stops_reading(
    http_client: AsyncClient, auth_calls: list[str]
) -> None:
    async def chunks() -> AsyncIterator[bytes]:
        yield b"{}"
        yield b" " * (MIB - 2)
        yield b" "
        pytest.fail("The middleware read past the size limit")

    response = await http_client.post(
        USUARIOS, content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert "content-length" not in response.request.headers
    assert response.request.headers["transfer-encoding"] == "chunked"
    _assert_too_large(response)
    assert auth_calls == []


async def test_HTTP_004_2_asgi_stream_forwards_chunks_and_sends_one_413() -> None:
    chunks: list[Message] = [
        {"type": "http.request", "body": b"{}", "more_body": True},
        {"type": "http.request", "body": b" " * (MIB - 2), "more_body": True},
        {"type": "http.request", "body": b" ", "more_body": True},
    ]
    requested = 0
    read = 0
    sent: list[Message] = []

    async def receive() -> Message:
        nonlocal read
        assert read < requested, "The guard read ahead of the consumer"
        chunk = chunks[read]
        read += 1
        return chunk

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal requested
        for requested, chunk in enumerate(chunks[:2], start=1):
            assert await receive() is chunk
        requested += 1
        assert await receive() == {"type": "http.disconnect"}
        assert await receive() == {"type": "http.disconnect"}
        # The wrapped send suppresses the response from the inner parser.
        await PlainTextResponse("parse error", status_code=400)(scope, receive, send)
        assert sent == []

    async def send(message: Message) -> None:
        sent.append(message)

    stack = SecurityHeadersMiddleware(BodySizeLimitMiddleware(inner))
    await stack(_http_scope("POST", USUARIOS), receive, send)
    assert read == 3
    assert [message["type"] for message in sent] == [
        "http.response.start", "http.response.body"
    ]
    assert not sent[1].get("more_body", False)
    _assert_too_large(Response(
        sent[0]["status"], headers=sent[0]["headers"], content=sent[1]["body"]
    ))


@pytest.mark.parametrize(("method", "path"), [
    ("POST", "/api/v1/movimientos"),
    ("PATCH", "/api/v1/movimientos/1"),
    ("POST", "/api/v1/equipos/1/referencia"),
])
async def test_HTTP_004_3_bulk_allowance(
    http_client: AsyncClient, auth_calls: list[str], method: str, path: str
) -> None:
    headers = {"Content-Type": "application/json"}
    response = await http_client.request(
        method, path, headers=headers, content=b"{}" + b" " * (2 * MIB - 2)
    )
    assert response.status_code == 401, response.text
    assert auth_calls == [path]

    too_large = await http_client.request(
        method, path, headers=headers, content=b"{}" + b" " * (8 * MIB - 1)
    )
    assert too_large.request.headers["content-length"] == "8388609"
    _assert_too_large(too_large)
    assert auth_calls == [path]


async def test_HTTP_004_4_allows_exact_limit(
    http_client: AsyncClient, auth_calls: list[str]
) -> None:
    response = await http_client.post(
        USUARIOS,
        headers={"Content-Type": "application/json"},
        content=b"{}" + b" " * (MIB - 2),
    )
    assert response.request.headers["content-length"] == "1048576"
    assert response.status_code == 401, response.text
    assert auth_calls == [USUARIOS]
