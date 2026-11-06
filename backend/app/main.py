import math
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, OperationalError

from app.api.v1 import (
    actividades,
    ajustes,
    auditoria,
    cancelaciones,
    catalog,
    equipos,
    fibra,
    inventario,
    movimientos,
    referencia,
    reportes,
    reportes_actividades,
    reportes_unidad,
    seguimientos,
)
from app.auth.errors import AuthenticationError
from app.auth.router import router as auth_router
from app.config import ENV, settings
from app.errors import (
    AuthorizationError,
    BusinessRuleError,
    MovimientoNotFoundError,
    MovimientoStateError,
)
from app.security import authorize
from app.telemetry import emit_log, new_trace_id, trace_id_var
from app.tenancy.errors import TenantRoutingError

app = FastAPI(
    title="DMS - TELECOM Inventory API",
    version="1.0.0",
    docs_url="/docs" if ENV == "development" else None,
    redoc_url="/redoc" if ENV == "development" else None,
    openapi_url="/openapi.json" if ENV == "development" else None,
)

# Orígenes explícitos desde ALLOWED_ORIGINS (default-deny, sin ["*"] cuando
# allow_credentials=True; la autenticación viaja en cookie HttpOnly y el
# token CSRF en X-CSRF-Token). Descarga de actas XLSX: expone
# Content-Disposition para leerlo en origen cruzado.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Accept",
        "Authorization",
        "Content-Type",
        "X-CSRF-Token",
        "X-Trace-Id",
        "X-Requested-With",
    ],
    expose_headers=["Content-Disposition", "X-Trace-Id"],
    max_age=600,
)

app.include_router(auth_router, prefix="/api/v1")

for router in (
    catalog.router,
    inventario.router,
    movimientos.router,
    cancelaciones.router,
    ajustes.router,
    equipos.router,
    fibra.router,
    auditoria.router,
    seguimientos.router,
    actividades.router,
    referencia.router,
    reportes.router,
    reportes_actividades.router,
    reportes_unidad.router,
):
    app.include_router(
        router,
        prefix="/api/v1",
        dependencies=[Depends(authorize)],
    )


@app.get("/api/v1/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.middleware("http")
async def trace_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id") or new_trace_id()
    token = trace_id_var.set(trace_id)
    try:
        response = await call_next(request)
    finally:
        trace_id_var.reset(token)
    response.headers["X-Trace-Id"] = trace_id
    emit_log(
        "request_completed",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
    )
    return response


@app.exception_handler(AuthenticationError)
async def authentication_handler(
    request: Request, exc: AuthenticationError
) -> JSONResponse:
    emit_log(
        "authentication_denied",
        code=exc.code,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.to_http_detail(),
    )


@app.exception_handler(TenantRoutingError)
async def tenant_routing_handler(
    request: Request, exc: TenantRoutingError
) -> JSONResponse:
    emit_log(
        "tenant_routing_denied",
        code=exc.code,
        path=request.url.path,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.to_http_detail(),
    )


@app.exception_handler(OperationalError)
async def operational_error_handler(
    request: Request, exc: OperationalError
) -> JSONResponse:
    emit_log(
        "service_unavailable",
        path=request.url.path,
    )
    return JSONResponse(
        status_code=503,
        content={
            "error": {
                "code": "SERVICE_UNAVAILABLE",
                "message": "Servicio no disponible",
            }
        },
    )


@app.exception_handler(AuthorizationError)
async def authorization_handler(
    request: Request, exc: AuthorizationError
) -> JSONResponse:
    emit_log(
        "authorization_denied",
        code=exc.code,
        actor=exc.actor,
        path=request.url.path,
    )
    return JSONResponse(status_code=403, content=exc.to_http_detail())


@app.exception_handler(BusinessRuleError)
async def business_rule_handler(
    request: Request, exc: BusinessRuleError
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code, content=exc.to_http_detail()
    )


@app.exception_handler(MovimientoNotFoundError)
async def movimiento_not_found_handler(
    request: Request, exc: MovimientoNotFoundError
) -> JSONResponse:
    return JSONResponse(status_code=404, content=exc.to_http_detail())


@app.exception_handler(MovimientoStateError)
async def movimiento_state_handler(
    request: Request, exc: MovimientoStateError
) -> JSONResponse:
    return JSONResponse(status_code=409, content=exc.to_http_detail())


SQLSTATE_NUMERIC_VALUE_OUT_OF_RANGE = "22003"


@app.exception_handler(DBAPIError)
async def dbapi_error_handler(
    request: Request, exc: DBAPIError
) -> JSONResponse:
    """RF-2: un identificador/valor entero fuera del rango de la columna que
    PostgreSQL rechaza en el servidor (SQLSTATE 22003, NumericValueOutOfRange)
    responde HTTP 400 con el cuerpo de error canónico, en lugar de un 500.

    El predicado es EXCLUSIVO por SQLSTATE (sin fallback por mensaje ni por
    `psycopg.DataError`). Cualquier otro error de base de datos se relanza y
    conserva su tratamiento actual. El mensaje es fijo: no interpola la
    excepción ni expone SQL, parámetros o nombres internos."""
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    if sqlstate != SQLSTATE_NUMERIC_VALUE_OUT_OF_RANGE:
        raise exc
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "NUMERIC_OUT_OF_RANGE",
                "message": "Un valor numérico de la solicitud excede el "
                "rango soportado",
                "coordinates": [],
            }
        },
    )


def _sanitizar_floats_no_finitos(valor: Any) -> Any:
    """Recorre recursivamente el payload de errores de validación y
    convierte cualquier float no finito (NaN/±Infinity) a su representación
    de cadena.

    Necesario porque `JSONResponse` serializa con `json.dumps(...,
    allow_nan=False)`: si el detalle del 422 hiciera eco del `input`
    inválido (`nan`/`inf`), la serialización lanzaría `ValueError` y el 422
    exigido por RF-8 se degradaría a 500 (Drift T5-2); lo mismo ocurre con
    cadenas que contienen sustitutos Unicode sueltos. Dicts, listas y
    tuplas se recorren recursivamente; el resto de los tipos y la
    estructura `{loc, type, msg, input}` se conservan intactos.
    """
    if isinstance(valor, float) and not math.isfinite(valor):
        return str(valor)
    if isinstance(valor, str):
        # Mismo riesgo para cadenas con sustitutos Unicode sueltos
        # (U+D800..U+DFFF): no son codificables en UTF-8 y el eco del `input`
        # degradaría el 422 a 500 al serializar la respuesta (T7/F-1,
        # REQ-ACT-013/019). Se escapan textualmente (`\\ud800`).
        try:
            valor.encode("utf-8")
        except UnicodeEncodeError:
            return valor.encode("utf-8", "backslashreplace").decode("utf-8")
        return valor
    if isinstance(valor, dict):
        return {
            clave: _sanitizar_floats_no_finitos(v) for clave, v in valor.items()
        }
    if isinstance(valor, (list, tuple)):
        return [_sanitizar_floats_no_finitos(v) for v in valor]
    return valor


@app.exception_handler(RequestValidationError)
async def request_validation_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Espejo del handler por defecto de FastAPI (422 con `detail` como
    lista `{loc, type, msg, input}`), con los valores no finitos
    sanitizados a cadena ANTES de la serialización JSON para que entradas
    como `NaN`/`Infinity` respondan 422 con detalle bien formado, nunca
    500 (RF-8)."""
    errores = jsonable_encoder(_sanitizar_floats_no_finitos(exc.errors()))
    return JSONResponse(status_code=422, content={"detail": errores})
