"""CORS explícito para desarrollo local, LAN y WSL2."""

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.config import Settings, settings


def test_allowed_origins_se_leen_desde_el_entorno(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173, http://192.168.1.75:5173/",
    )

    config = Settings()

    assert config.allowed_origins == [
        "http://localhost:5173",
        "http://192.168.1.75:5173",
    ]


def test_allowed_origins_por_defecto_son_solo_locales(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)

    config = Settings()

    assert config.allowed_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_allowed_origins_normaliza_mayusculas_y_barra_final(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        "HTTP://LocalHost:5173/, http://127.0.0.1:5173",
    )

    config = Settings()

    assert config.allowed_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


@pytest.mark.parametrize(
    "origen",
    [
        "*",
        "https://*.example.com",
        "ftp://localhost:5173",
        "http://localhost:5173/api",
        "http://localhost:5173?debug=1",
        "http://user:pass@localhost:5173",
        "",
    ],
)
def test_allowed_origins_rechaza_valores_inseguros(
    monkeypatch: pytest.MonkeyPatch, origen: str
) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", origen)

    with pytest.raises(ValidationError):
        Settings()


async def test_preflight_permite_origen_configurado(client: AsyncClient) -> None:
    origen = settings.allowed_origins[0]

    response = await client.options(
        "/api/v1/catalogo",
        headers={
            "Origin": origen,
            "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "X-CSRF-Token, Content-Type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origen
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "PATCH" in response.headers["access-control-allow-methods"]
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "x-csrf-token" in allowed
    assert "x-actor" not in allowed
    rejected = await client.options(
        "/api/v1/catalogo", headers={
            "Origin": origen, "Access-Control-Request-Method": "PATCH",
            "Access-Control-Request-Headers": "X-Actor",
        },
    )
    assert rejected.status_code == 400


async def test_preflight_deniega_origen_no_configurado(
    client: AsyncClient,
) -> None:
    response = await client.options(
        "/api/v1/catalogo",
        headers={
            "Origin": "http://origen-no-permitido.invalid",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


async def test_respuesta_real_expone_cabeceras_permitidas(
    client: AsyncClient,
) -> None:
    origen = settings.allowed_origins[0]

    response = await client.get(
        "/api/v1/ruta-inexistente", headers={"Origin": origen}
    )

    assert response.headers["access-control-allow-origin"] == origen
    expuestas = response.headers["access-control-expose-headers"].lower()
    assert "content-disposition" in expuestas
    assert "x-trace-id" in expuestas


async def test_respuesta_real_no_autoriza_origen_ajeno(
    client: AsyncClient,
) -> None:
    response = await client.get(
        "/api/v1/ruta-inexistente",
        headers={"Origin": "http://origen-no-permitido.invalid"},
    )

    assert "access-control-allow-origin" not in response.headers
