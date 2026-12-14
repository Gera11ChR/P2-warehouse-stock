// Conjuntos de permisos por rol (plan S01 §3.2 / backend app/auth/permissions.py)
// usados SOLO como fixtures de prueba; el código de producción nunca los
// incorpora: los permisos llegan siempre desde /auth/me.
const COMUNES_TC = [
  'unidades.ver',
  'unidad_inv.ver',
  'consumo.ver',
  'actividades.ver',
  'referencia.ver',
  'reportes.ver',
  'catalogo.ver',
  'metricas.ver',
]

export const PERMISOS_POR_ROL = {
  PA: ['auditoria_central.ver', 'plataforma.admin'],
  OA: [
    'inv_general.ver',
    'inv_fo.ver',
    'inv_stock.admin',
    'catalogo.ver',
    'catalogo.admin',
    'unidades.ver',
    'unidades.admin',
    'unidad_inv.ver',
    'unidad_config.write',
    'transferencias.operar',
    'movimiento.cancelar',
    'consumo.ver',
    'consumo.operar',
    'actividades.ver',
    'actividades.crear',
    'referencia.ver',
    'referencia.write',
    'reportes.ver',
    'auditoria_op.ver',
    'usuarios.admin',
    'permisos.admin',
    'auditoria_org.ver',
    'metricas.ver',
  ],
  SZ: COMUNES_TC,
  TC: [...COMUNES_TC, 'consumo.operar', 'actividades.crear'],
} as const
