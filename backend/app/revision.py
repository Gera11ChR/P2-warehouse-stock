"""Revisión esperada de la cadena operativa de tenants (plan S01 §2.2).

El enrutamiento y el runner de migraciones usan esta constante para
fallar cerrado ante un tenant cuya revisión difiere de la esperada
(REQ-MIGR-004). Se actualiza en la misma tarea que crea la revisión
correspondiente.
"""

EXPECTED_TENANT_REVISION = "0031"
