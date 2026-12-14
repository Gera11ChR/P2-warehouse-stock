// Etiquetas en español de los códigos de permiso del plan S01 §3.2 (solo
// presentación; los códigos y su alcance los define el servidor). Un código
// desconocido se muestra tal cual, sin inventar descripción.
const ETIQUETAS: Readonly<Record<string, string>> = {
  'inv_general.ver': 'Sección General: ver',
  'inv_fo.ver': 'Inventario FO: ver',
  'inv_stock.admin': 'Inventarios: administrar existencias',
  'catalogo.ver': 'Catálogo: ver',
  'catalogo.admin': 'Catálogo: administrar',
  'unidades.ver': 'Unidades: ver',
  'unidades.admin': 'Unidades: administrar',
  'unidad_inv.ver': 'Inventario por Unidad: ver',
  'unidad_config.write': 'Inventario por Unidad: configuración local',
  'transferencias.operar': 'Transferencias: operar',
  'movimiento.cancelar': 'Movimientos: cancelar',
  'consumo.ver': 'Consumo: ver',
  'consumo.operar': 'Consumo: operar',
  'actividades.ver': 'Actividades: ver',
  'actividades.crear': 'Actividades: crear',
  'referencia.ver': 'Referencia: ver',
  'referencia.write': 'Referencia: modificar',
  'reportes.ver': 'Reportes: ver',
  'auditoria_op.ver': 'Auditoría operativa: ver',
  'metricas.ver': 'Métricas: ver',
  'usuarios.admin': 'Usuarios: administrar',
  'permisos.admin': 'Permisos: administrar',
  'auditoria_org.ver': 'Auditoría de la organización: ver',
  'plataforma.admin': 'Plataforma: administrar',
  'auditoria_central.ver': 'Auditoría central: ver',
}

export function etiquetaPermiso(codigo: string): string {
  return ETIQUETAS[codigo] ?? codigo
}
