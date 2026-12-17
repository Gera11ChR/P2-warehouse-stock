"""Security headers and request size limits at the ASGI boundary."""

import re

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "frame-ancestors 'none'; object-src 'none'; base-uri 'self'"
    ),
}

_DEFAULT_LIMIT = 1024 * 1024
_BULK_LIMIT = 8 * _DEFAULT_LIMIT
_BULK_ROUTES = (
    ("POST", re.compile(rb"/api/v1/movimientos")),
    ("PATCH", re.compile(rb"/api/v1/movimientos/[^/]+")),
    ("POST", re.compile(rb"/api/v1/equipos/[^/]+/referencia")),
)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            # Starlette's outer ServerErrorMiddleware would write its 500
            # outside this wrapper. Send the same response here and let the
            # exception continue to the server so it can log the traceback.
            if not response_started:
                response = PlainTextResponse("Internal Server Error", status_code=500)
                await response(scope, receive, send_with_headers)
            raise


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("raw_path")
        if path is None:
            path = scope["path"].encode("utf-8")
        limit = _BULK_LIMIT if any(
            method == scope["method"] and pattern.fullmatch(path)
            for method, pattern in _BULK_ROUTES
        ) else _DEFAULT_LIMIT

        for length in Headers(scope=scope).getlist("content-length"):
            try:
                valid_length = length.isdecimal() and int(length) <= limit
            except ValueError:
                valid_length = False
            if not valid_length:
                await self._reject(scope, receive, send)
                return

        received = 0
        overflow = False
        response_started = False

        async def receive_with_limit() -> Message:
            nonlocal received, overflow
            if not overflow:
                message = await receive()
                if message["type"] != "http.request":
                    return message
                received += len(message.get("body", b""))
                if received <= limit:
                    return message
                overflow = True
            # FastAPI parses the body before running dependencies or the
            # handler. Stop parsing and replace its parse error with a 413.
            return {"type": "http.disconnect"}

        async def send_unless_overflow(message: Message) -> None:
            nonlocal response_started
            if not overflow or response_started:
                if message["type"] == "http.response.start":
                    response_started = True
                await send(message)

        try:
            await self.app(scope, receive_with_limit, send_unless_overflow)
        except Exception:
            if not overflow or response_started:
                raise

        if overflow and not response_started:
            await self._reject(scope, receive, send)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(
            status_code=413,
            content={"error": {
                "code": "PAYLOAD_TOO_LARGE",
                "message": "El cuerpo de la solicitud excede el tamaño permitido",
                "coordinates": None,
            }},
        )
        await response(scope, receive, send)
