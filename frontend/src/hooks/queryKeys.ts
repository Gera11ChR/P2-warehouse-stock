import type { QueryClient } from '@tanstack/react-query'
import type {
  ReporteActividadesParams,
  ReporteParams,
  ReporteUnidadTipo,
  TipoMovimiento,
} from '../types'
import type { ReporteTipo } from '../utils/reporteExport'
import type { MetricasScope } from '../schemas/metricas'
import type {
  MoverMaterialPayload,
  SumarCantidadPayload,
} from '../utils/operadorPayload'

// ============================================================================
// CLAVES DE QUERY E INVALIDACIONES (capa de estado — State-Agent)
//
// Única fuente de las claves nuevas del cambio reportes-consumo-management y
// de las reglas de invalidación tras mutaciones. Regla:
//
//   Mutación → HTTP success → invalidateQueries() → GET del estado persistido
//   → React renderiza lo que devuelve el servidor.
//
// NUNCA se parchea el cache con stock calculado en el cliente. Las claves
// preexistentes (['stock', id], ['fibra'], ['equipo', id], ['movimientos'],
// ['secciones'], ['auditoria']) se conservan. `['fibra']` es el Inventario FO
// único (RF-1): ya no existe la clave por módulo.
//
// Valor Total (RF-4/RF-5): TODA mutación que cambie existencias o Valor
// Unitario invalida además ['inventario', 'resumen-general'] mediante
// `invalidarResumenGeneral`. React nunca calcula el total.
// ============================================================================

export const queryKeys = {
  /** Valor Total del inventario (GET /inventario/resumen-general). */
  resumenGeneral: () => ['inventario', 'resumen-general'] as const,
  /** Folios de consumo de una Unidad (lista + detalle anidado bajo el prefijo). */
  folios: (equipoId: number | null) => ['folios', equipoId] as const,
  folio: (equipoId: number | null, folioNum: number | null) =>
    ['folios', equipoId, folioNum] as const,
  /** Lista de seguimientos de un equipo (+ detalle anidado bajo el prefijo). */
  seguimientos: (equipoId: number | null) =>
    ['seguimientos', equipoId] as const,
  seguimiento: (equipoId: number | null, seguimientoId: number | null) =>
    ['seguimientos', equipoId, 'detalle', seguimientoId] as const,
  /** Historial de actividades confirmadas de la Unidad (GET .../actividades). */
  actividades: (equipoId: number | null) =>
    ['actividades', equipoId] as const,
  /** Inventario autónomo del equipo (hook useEquipoInventario). */
  equipo: (equipoId: number | null) => ['equipo', equipoId] as const,
  /** Prefijo de TODAS las actas (Entrega y Consumo). */
  reportes: () => ['reportes'] as const,
  /** Prefijo de las actas de un tipo; con `params` es la clave del listado. */
  actas: (tipo: ReporteTipo, params?: ReporteParams) =>
    params === undefined
      ? (['reportes', 'actas', tipo] as const)
      : (['reportes', 'actas', tipo, params] as const),
  /** Listado del reporte de actividades (GET /reportes/actividades): con
   *  `params` es la clave del listado filtrado. No colisiona con
   *  ['reportes','actas',…] ni con ['actividades', equipoId]. */
  reporteActividades: (params?: ReporteActividadesParams) =>
    params === undefined
      ? (['reportes', 'actividades'] as const)
      : (['reportes', 'actividades', params] as const),
  /** Reporte de Inventario / Referencia de una Unidad (GET
   *  /reportes/inventario|referencia?formato=json; paquete
   *  2026-10-28-reportes-inventario-referencia). Sin `equipoId` es el prefijo
   *  del tipo. Cuelga de ['reportes', 'unidad', …]: no colisiona con
   *  ['reportes','actas',…], ['reportes','actividades',…] ni con
   *  ['referencia', equipoId] (la mutación de Referencia sigue invalidando
   *  SOLO esta última, REQ-REF-017). */
  reporteUnidad: (tipo: ReporteUnidadTipo, equipoId?: number | null) =>
    equipoId === undefined
      ? (['reportes', 'unidad', tipo] as const)
      : (['reportes', 'unidad', tipo, equipoId] as const),
  /** Referencia de materiales de la Unidad (GET
   *  /equipos/{equipoId}/referencia; paquete 2026-10-referencia-materiales-unidades).
   *  Tras una mutación exitosa SOLO se invalida esta clave (REQ-REF-017):
   *  jamás inventarios, catálogo, reportes, actividades ni auditoría. */
  referencia: (equipoId: number) => ['referencia', equipoId] as const,
  /** Campana de notificaciones (GET /notificaciones; S02 T11). */
  notificaciones: () => ['notificaciones'] as const,
  /** Métricas S06 (solo lectura; sin invalidaciones: Q11, `staleTime` global). */
  metricasEstadoStock: (scope: MetricasScope, equipoId: number | null) =>
    ['metricas', 'estado-stock', scope, equipoId] as const,
  metricasCobertura: (scope: MetricasScope, equipoId: number | null) =>
    ['metricas', 'cobertura', scope, equipoId] as const,
  metricasValorCategoria: (scope: MetricasScope, equipoId: number | null) =>
    ['metricas', 'valor-categoria', scope, equipoId] as const,
}

/** Campana (REQ-NOTIF-012): recarga los avisos visibles desde el servidor. */
export function invalidarNotificaciones(
  queryClient: QueryClient,
): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.notificaciones() })
}

/** Valor Total (RF-4/RF-5): recarga el estado persistido tras una mutación
 *  que cambió existencias o Valor Unitario. */
export function invalidarResumenGeneral(
  queryClient: QueryClient,
): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.resumenGeneral() })
}

/** Folios de la Unidad (lista y detalles): un cierre de consumo crea un folio
 *  y una actividad lo registra; el selector re-lee el estado persistido. */
export function invalidarFolios(
  queryClient: QueryClient,
  equipoId: number,
): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.folios(equipoId) })
}

/** Seguimientos del equipo (lista y detalles) + su inventario. Por regla de
 *  plan §4.1 toda mutación de seguimientos refresca además el Valor Total
 *  (el backend es quien decide si cambió). */
export function invalidarSeguimientoEquipo(
  queryClient: QueryClient,
  equipoId: number,
): Promise<void> {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: queryKeys.seguimientos(equipoId) }),
    queryClient.invalidateQueries({ queryKey: queryKeys.equipo(equipoId) }),
    invalidarFolios(queryClient, equipoId),
    invalidarResumenGeneral(queryClient),
  ]).then(() => undefined)
}

/** Actas de un tipo (el listado de Reportes se recarga si está montado; si no,
 *  queda obsoleto y se refetcha al abrir la pantalla pese al staleTime). */
export function invalidarActas(
  queryClient: QueryClient,
  tipo: ReporteTipo,
): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: queryKeys.actas(tipo) })
}

/** Actividades de la Unidad: tras confirmar se recargan folios, historial
 *  por Unidad, el listado de Reportes › Actividades y auditoría; React
 *  re-renderiza el estado PERSISTIDO (folio y fecha los asigna PostgreSQL).
 *  NUNCA se parchea el cache con datos del cliente.
 *
 *  Nota: `usePatchConfigLocal` invalida el prefijo literal ['reportes'] y
 *  marca también este listado como obsoleto (inocuo: lectura idempotente). */
export function invalidarActividadesEquipo(
  queryClient: QueryClient,
  equipoId: number,
): Promise<void> {
  return Promise.all([
    invalidarFolios(queryClient, equipoId),
    queryClient.invalidateQueries({ queryKey: queryKeys.actividades(equipoId) }),
    queryClient.invalidateQueries({ queryKey: queryKeys.reporteActividades() }),
    invalidarAuditoria(queryClient),
  ]).then(() => undefined)
}

/** Auditoría (ledger): toda operación de stock agrega eventos. */
export function invalidarAuditoria(queryClient: QueryClient): Promise<void> {
  return queryClient.invalidateQueries({ queryKey: ['auditoria'] })
}

/** Inventarios afectados por una operación rápida (+Cantidad / Mover):
 *  GENERAL → ['stock'] (cualquier sección GENERAL); FO → ['fibra'] (único).
 *  Se deduplican; origen Y destino se recargan, además de auditoría y Valor
 *  Total. */
export function invalidarInventariosRapidos(
  queryClient: QueryClient,
  extremos: { inventario: SumarCantidadPayload['destino'] }[],
): Promise<void> {
  const claves = new Map<string, readonly unknown[]>()
  for (const { inventario } of extremos) {
    claves.set(inventario === 'GENERAL' ? 'stock' : 'fibra', [
      inventario === 'GENERAL' ? 'stock' : 'fibra',
    ])
  }
  return Promise.all([
    ...[...claves.values()].map((queryKey) =>
      queryClient.invalidateQueries({ queryKey }),
    ),
    invalidarAuditoria(queryClient),
    invalidarResumenGeneral(queryClient),
  ]).then(() => undefined)
}

export function invalidarTrasSumar(
  queryClient: QueryClient,
  payload: SumarCantidadPayload,
): Promise<void> {
  return invalidarInventariosRapidos(queryClient, [
    { inventario: payload.destino },
  ])
}

export function invalidarTrasMover(
  queryClient: QueryClient,
  payload: MoverMaterialPayload,
): Promise<void> {
  return invalidarInventariosRapidos(queryClient, [
    { inventario: payload.origen },
    { inventario: payload.destino },
  ])
}

/** Tras una confirmación (procesar) de un movimiento: movimientos, secciones,
 *  stocks (General y FO), inventario de equipos, auditoría y Valor Total; si
 *  es TEAMS, las actas de Entrega (el trigger de PostgreSQL ya la registró en la misma
 *  transacción: aquí solo se recarga lo persistido). */
export function invalidarTrasConfirmarMovimiento(
  queryClient: QueryClient,
  tipo: TipoMovimiento | null,
): Promise<void> {
  const trabajos: Promise<void>[] = [
    queryClient.invalidateQueries({ queryKey: ['movimientos'] }),
    queryClient.invalidateQueries({ queryKey: ['secciones'] }),
    queryClient.invalidateQueries({ queryKey: ['stock'] }),
    queryClient.invalidateQueries({ queryKey: ['fibra'] }),
    queryClient.invalidateQueries({ queryKey: ['equipo'] }),
    invalidarAuditoria(queryClient),
    invalidarResumenGeneral(queryClient),
    // S02 T11 (REQ-NOTIF-012): la confirmación propia puede abrir avisos de
    // stock o de transferencia; la campana se recarga desde el servidor.
    invalidarNotificaciones(queryClient),
  ]
  // Sin tipo conocido (p. ej. borrador procesado desde el historial antes de
  // cargar la lista) se recarga por precaución: invalidar es barato y un acta
  // obsoleta no.
  if (tipo === 'TEAMS' || tipo === null) {
    trabajos.push(invalidarActas(queryClient, 'entrega'))
  }
  return Promise.all(trabajos).then(() => undefined)
}

// T29 — administración de cuentas y permisos (GET /usuarios, GET /permisos).
// Se invalidan ambas tras cualquier mutación: el estado de la cuenta, sus
// concesiones y sus permisos efectivos los decide el servidor.
export const adminQueryKeys = {
  usuarios: () => ['usuarios'] as const,
  permisos: () => ['permisos'] as const,
}

export function invalidarAdministracion(queryClient: QueryClient) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: adminQueryKeys.usuarios() }),
    queryClient.invalidateQueries({ queryKey: adminQueryKeys.permisos() }),
  ])
}

// T30 — panel de plataforma (control-plane). Todas bajo el prefijo
// ['plataforma'] para limpiarlas juntas; se vacían además con queryClient.clear()
// al terminar la sesión.
export const plataformaQueryKeys = {
  organizaciones: () => ['plataforma', 'organizaciones'] as const,
  organizacion: (id: string) => ['plataforma', 'organizaciones', id] as const,
  auditoria: () => ['plataforma', 'auditoria'] as const,
}
