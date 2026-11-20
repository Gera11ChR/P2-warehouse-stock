"""Errores de resolución de tenant, seguros para el cliente.

Un fallo de mapeo o de estado (organización ausente, no ACTIVE, sin
contexto) es una denegación 403. Un fallo técnico (control caído, base de
tenant inalcanzable, credencial ausente o revisión inesperada) es un 503.
Los mensajes no incluyen hosts, bases, roles ni credenciales.
"""


class TenantRoutingError(Exception):
    status_code: int = 503
    code: str = "TENANT_UNAVAILABLE"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code

    def to_http_detail(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
            }
        }


class TenantAccessDenied(TenantRoutingError):
    status_code = 403
    code = "TENANT_ACCESS_DENIED"


class TenantUnavailable(TenantRoutingError):
    status_code = 503
    code = "TENANT_UNAVAILABLE"
