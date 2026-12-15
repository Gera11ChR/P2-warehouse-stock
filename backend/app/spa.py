"""Servicio opcional del build del frontend en el mismo origen (red-deploy).

REQ-APP-001: el montaje en ``/`` nunca coincide con rutas ``/api``; así el
enrutador de la API conserva sus respuestas actuales (404 JSON, 405 por
método) y el SPA jamás responde a una ruta de la API. ``StaticFiles`` ya
rechaza rutas que salen del directorio (REQ-APP-001.4).
"""

from pathlib import Path

from starlette.routing import Match, Mount
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

API_PREFIX = "/api"


def _route_path(scope: Scope) -> str:
    path: str = scope.get("path", "")
    root_path: str = scope.get("root_path", "")
    if root_path and path.startswith(root_path):
        return path[len(root_path):]
    return path


class SpaMount(Mount):
    """``Mount`` en ``/`` que excluye ``/api`` y todo lo que no sea HTTP."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if scope["type"] != "http":
            return Match.NONE, {}
        path = _route_path(scope)
        if path == API_PREFIX or path.startswith(API_PREFIX + "/"):
            return Match.NONE, {}
        return super().matches(scope)


def spa_mount(directory: Path) -> SpaMount:
    return SpaMount(
        "/", app=StaticFiles(directory=directory, html=True), name="spa"
    )
