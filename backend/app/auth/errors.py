"""Errores genéricos de autenticación (REQ-AUTHN-003, REQ-AUTHN-012).

Las respuestas no distinguen si falló el usuario, la contraseña, la cuenta
inactiva o el bloqueo por intentos. El código interno permite a la capa
HTTP mapear 401, 403 o 429 sin revelar la causa al cliente.
"""


class AuthenticationError(Exception):
    def __init__(
        self,
        message: str = "Credenciales inválidas",
        *,
        code: str = "AUTHENTICATION_FAILED",
        status_code: int = 401,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code

    def to_http_detail(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
            }
        }


class AuthenticationThrottledError(AuthenticationError):
    def __init__(
        self,
        retry_after_seconds: int,
        message: str = "Demasiados intentos; intente más tarde",
    ) -> None:
        super().__init__(
            message,
            code="AUTHENTICATION_THROTTLED",
            status_code=429,
        )
        self.retry_after_seconds = retry_after_seconds


class CsrfError(AuthenticationError):
    def __init__(self, message: str = "Solicitud no válida") -> None:
        super().__init__(
            message,
            code="CSRF_FAILED",
            status_code=403,
        )


class MfaLoginRequiredError(AuthenticationError):
    def __init__(self) -> None:
        super().__init__(
            "Verificación TOTP requerida",
            code="MFA_LOGIN_REQUIRED",
            status_code=401,
        )


class MfaEnrollmentRequiredError(AuthenticationError):
    def __init__(self) -> None:
        super().__init__(
            "La cuenta requiere configurar TOTP; contacte al administrador del servidor",
            code="MFA_ENROLLMENT_REQUIRED",
            status_code=403,
        )


class MfaError(AuthenticationError):
    def __init__(
        self,
        message: str = "Código de verificación inválido",
        *,
        code: str = "MFA_FAILED",
        status_code: int = 401,
    ) -> None:
        super().__init__(message, code=code, status_code=status_code)


class MfaRequiredError(MfaError):
    def __init__(
        self,
        message: str = "Se requiere verificación MFA",
    ) -> None:
        super().__init__(
            message,
            code="MFA_REQUIRED",
            status_code=403,
        )


class MfaChallengeClosedError(MfaError):
    def __init__(
        self,
        message: str = "Verificación MFA no disponible; intente más tarde",
    ) -> None:
        super().__init__(
            message,
            code="MFA_CHALLENGE_CLOSED",
            status_code=429,
        )


class MfaThrottledError(MfaError):
    def __init__(
        self,
        retry_after_seconds: int,
        message: str = "Verificación MFA no disponible; intente más tarde",
    ) -> None:
        super().__init__(
            message,
            code="MFA_THROTTLED",
            status_code=429,
        )
        self.retry_after_seconds = retry_after_seconds
