"""Capa de acceso a la base de datos central de control (plan S01 §3).

Contiene el engine/sesión de control, las consultas sobre el ledger
central y el escritor inmutable de `security_audit` (REQ-RBAC-009).
Ningún módulo de este paquete importa `app.db` ni abre conexiones
operativas de tenant.
"""

from app.control import audit, engine, queries

__all__ = ["audit", "engine", "queries"]
