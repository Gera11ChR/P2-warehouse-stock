// T28 — visibilidad de navegación según los permisos que el servidor devuelve
// en /auth/me (REQ-UI-002 / REQ-UI-004). Es solo representación: la
// autorización real la aplica el backend en cada ruta (default-deny); ocultar
// una entrada nunca sustituye esa comprobación. Los códigos de permiso son los
// del plan S01 §3.2 y la semántica "cualquiera de" replica ROUTE_PERMISSIONS
// de la lectura principal de cada pantalla.

export const PAGE_PERMISSIONS: Readonly<Record<string, readonly string[]>> = {
  'seccion-general': ['inv_general.ver'],
  'fibra-optica': ['inv_fo.ver'],
  'inventario-por-equipos': ['unidades.ver'],
  transferencias: ['transferencias.operar'],
  reportes: ['reportes.ver'],
  auditoria: ['auditoria_op.ver'],
  usuarios: ['usuarios.admin'],
  permisos: ['permisos.admin'],
  // S05 (REQ-NAV-001/002): la administración de catálogo exige catalogo.admin;
  // catalogo.ver (SZ/TC) solo alimenta los selectores de los formularios.
  catalogo: ['catalogo.admin'],
  plataforma: ['plataforma.admin'],
  // S06 (Q8/Q10): Métricas exige metricas.ver; el alcance de cada métrica
  // (General/FO o Unidad asignada) lo decide el servidor.
  metricas: ['metricas.ver'],
}

/** Orden de aterrizaje: primera pantalla permitida para la cuenta. */
export const ORDEN_PAGINAS: readonly string[] = [
  'seccion-general',
  'fibra-optica',
  'inventario-por-equipos',
  'transferencias',
  'reportes',
  'auditoria',
  // S06 (D6): tras «auditoria», de modo que ningún rol cambia de aterrizaje.
  'metricas',
  'usuarios',
  'permisos',
  'catalogo',
  'plataforma',
]

export function puedeVerPagina(
  permisos: readonly string[],
  page: string,
): boolean {
  const requeridos = PAGE_PERMISSIONS[page]
  if (requeridos === undefined) return false
  return requeridos.some((codigo) => permisos.includes(codigo))
}

export function primeraPaginaVisible(permisos: readonly string[]): string | null {
  return ORDEN_PAGINAS.find((page) => puedeVerPagina(permisos, page)) ?? null
}

// Etiquetas oficiales en español (spec §3). El código de rol viene del servidor.
const ETIQUETAS_ROL: Readonly<Record<string, string>> = {
  PA: 'Administrador de Plataforma',
  OA: 'Administrador',
  SZ: 'Supervisor Zonal',
  TC: 'Técnico Cuadrilla',
}

export function etiquetaRol(rol: string): string {
  return ETIQUETAS_ROL[rol] ?? rol
}
