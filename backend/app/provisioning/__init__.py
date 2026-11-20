"""Aprovisionamiento de tenants (plan S01 §3.7).

Este paquete agrupa el servicio de aprovisionamiento, el CLI local y la
rutina única de privilegios del rol runtime. La creación de bases y roles
privilegiados queda fuera de las rutas que atienden peticiones.
"""

from app.provisioning import grants

__all__ = ["grants"]
