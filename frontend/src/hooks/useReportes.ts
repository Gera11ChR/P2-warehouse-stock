import { useCallback, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  descargarActaXlsx,
  descargarReporteActividadesXlsx,
  descargarReporteUnidadXlsx,
  ErrorDescargaReporte,
  listarActas,
  listarReporteActividades,
  listarReporteUnidad,
} from '../services/reportes'
import { guardarBlob } from '../utils/descargaArchivo'
import type {
  ReporteExportStatus,
  ReporteTipo,
  ReporteUnidadExportStatus,
} from '../utils/reporteExport'
import type {
  FormatoXlsx,
  ReporteActividadesParams,
  ReporteParams,
  ReporteUnidadTipo,
} from '../types'
import { queryKeys } from './queryKeys'

// ============================================================================
// REPORTES — actas de Entrega y Consumo (REQ-P2-REP-005/008)
//
// useReporteActas  → GET /reportes/{entrega|consumo}?formato=json (tabla).
// useExportarReporte → GET .../?formato=normal|extenso (XLSX como Blob) con el
//                      estado `ReporteExportStatus` que consume la UI.
// El frontend no agrega ni recalcula nada: renderiza las actas del servidor.
// ============================================================================

/**
 * Listado de actas (json). Clave ['reportes','actas', tipo, params]: cambiar
 * filtros refetcha; invalidar ['reportes','actas', tipo] (p. ej. tras
 * confirmar TEAMS o cerrar un seguimiento) lo recarga.
 * FAIL-CLOSED: errores se exponen tal cual (isError/error).
 */
export function useReporteActas(
  tipo: ReporteTipo,
  params: ReporteParams,
  enabled = true,
) {
  return useQuery({
    queryKey: queryKeys.actas(tipo, params),
    queryFn: () => listarActas(tipo, params),
    enabled,
  })
}

/**
 * Exportación XLSX de un tipo de acta. `exportar(formato, params)` descarga
 * el Blob, lo entrega al navegador con el nombre de Content-Disposition
 * (saneado, con fallback) y libera el object URL.
 *
 * Estado (`status`): idle → loading → success | error. En error conserva
 * `httpStatus` (404 sin actas, 422 filtros inválidos, 403 equipo ajeno…) y
 * el `detalle` del backend. `reiniciar()` vuelve a idle (p. ej. al cambiar
 * filtros, para no mostrar un resultado de otros filtros).
 */
export function useExportarReporte(tipo: ReporteTipo) {
  const [status, setStatus] = useState<ReporteExportStatus>({ estado: 'idle' })

  const mutation = useMutation({
    mutationFn: ({
      formato,
      params,
    }: {
      formato: FormatoXlsx
      params: ReporteParams
    }) => descargarActaXlsx(tipo, formato, params),
    onMutate: ({ formato }) => setStatus({ estado: 'loading', formato }),
    onSuccess: ({ blob, nombreArchivo }, { formato }) => {
      guardarBlob(blob, nombreArchivo)
      setStatus({ estado: 'success', formato, nombreArchivo })
    },
    onError: (error, { formato }) => {
      setStatus({
        estado: 'error',
        formato,
        httpStatus:
          error instanceof ErrorDescargaReporte ? error.httpStatus : undefined,
        detalle:
          error instanceof ErrorDescargaReporte ? error.detalle : undefined,
      })
    },
  })

  const { mutate, isPending } = mutation
  const exportar = useCallback(
    (formato: FormatoXlsx, params: ReporteParams) => {
      mutate({ formato, params })
    },
    [mutate],
  )
  // No se reinicia mientras hay una descarga en curso (evita reactivar los
  // botones y lanzar una segunda descarga simultánea).
  const reiniciar = useCallback(() => {
    if (!isPending) setStatus({ estado: 'idle' })
  }, [isPending])

  return { status, exportar, reiniciar, isPending }
}

// ============================================================================
// REPORTE DE ACTIVIDADES (REQ-REP-002/005/009/010/013) — contrato congelado
//   GET /reportes/actividades?formato=json | xlsx
//
// useReporteActividades       → listado de folios para la tabla de la UI.
// useExportarReporteActividades → descarga del libro XLSX (consolidado o una
//                                 operación individual vía actividad_id) con
//                                 el estado `ReporteActividadesExportStatus`.
// El frontend no agrega ni recalcula nada: renderiza/descarga lo del backend.
// ============================================================================

/** Estado de la exportación XLSX del reporte de actividades. */
export type ReporteActividadesExportStatus =
  | { estado: 'idle' }
  | { estado: 'loading'; alcance: 'consolidado' | 'individual' }
  | { estado: 'success'; alcance: 'consolidado' | 'individual'; nombreArchivo: string }
  | {
      estado: 'error'
      alcance: 'consolidado' | 'individual'
      httpStatus?: number
      detalle?: string
      /** Código de negocio del backend (p. ej. `LIMITE_FILAS_EXCEDIDO`). */
      code?: string
    }

/**
 * Listado del reporte de actividades (json). Clave
 * ['reportes','actividades', params?]: cambiar filtros refetcha; invalidar
 * ['reportes','actividades'] (p. ej. tras confirmar una actividad) lo
 * recarga. FAIL-CLOSED: errores se exponen tal cual (isError/error).
 */
export function useReporteActividades(
  params: ReporteActividadesParams,
  enabled = true,
) {
  return useQuery({
    queryKey: queryKeys.reporteActividades(params),
    queryFn: () => listarReporteActividades(params),
    enabled,
  })
}

/**
 * Exportación XLSX del reporte de actividades. `exportar(alcance, params)`
 * descarga el Blob, lo entrega al navegador con el nombre de
 * Content-Disposition (saneado, con fallback) y libera el object URL.
 *
 * Estado (`status`): idle → loading → success | error, con el alcance
 * (`consolidado` | `individual`). En error conserva `httpStatus` (404 sin
 * actividades, 422 filtros inválidos o tope de 100 folios, 403 Unidad
 * ajena…) y el `detalle` del backend. `reiniciar()` vuelve a idle (p. ej. al
 * cambiar filtros) y NO actúa mientras hay una descarga en curso (evita una
 * segunda descarga simultánea).
 */
export function useExportarReporteActividades() {
  const [status, setStatus] = useState<ReporteActividadesExportStatus>({
    estado: 'idle',
  })

  const mutation = useMutation({
    mutationFn: ({
      params,
    }: {
      alcance: 'consolidado' | 'individual'
      params: ReporteActividadesParams
    }) => descargarReporteActividadesXlsx(params),
    onMutate: ({ alcance }) => setStatus({ estado: 'loading', alcance }),
    onSuccess: ({ blob, nombreArchivo }, { alcance }) => {
      guardarBlob(blob, nombreArchivo)
      setStatus({ estado: 'success', alcance, nombreArchivo })
    },
    onError: (error, { alcance }) => {
      setStatus({
        estado: 'error',
        alcance,
        httpStatus:
          error instanceof ErrorDescargaReporte ? error.httpStatus : undefined,
        detalle:
          error instanceof ErrorDescargaReporte ? error.detalle : undefined,
        code: error instanceof ErrorDescargaReporte ? error.code : undefined,
      })
    },
  })

  const { mutate, isPending } = mutation
  const exportar = useCallback(
    (alcance: 'consolidado' | 'individual', params: ReporteActividadesParams) => {
      mutate({ alcance, params })
    },
    [mutate],
  )
  const reiniciar = useCallback(() => {
    if (!isPending) setStatus({ estado: 'idle' })
  }, [isPending])

  return { status, exportar, reiniciar, isPending }
}

// ============================================================================
// REPORTES DE INVENTARIO Y REFERENCIA POR UNIDAD (RF-7, RF-15) — contrato
// congelado en T8 (GET /reportes/inventario|referencia, formato=json | xlsx)
//
// useReporteUnidad           → líneas de la Unidad para la tabla de la UI.
// useExportarReporteUnidad   → descarga del acta XLSX de UN tipo con el
//                              estado `ReporteUnidadExportStatus`. La sección
//                              instancia uno por tipo (INV y REF) y bloquea
//                              ambos botones mientras cualquiera esté en curso.
// El frontend no agrega ni recalcula nada: renderiza/descarga lo del backend.
// ============================================================================

/**
 * Líneas del reporte de una Unidad (json). Clave
 * ['reportes','unidad', tipo, equipoId]: cambiar de Unidad refetcha.
 *
 * `equipoId === null` (sin Unidad seleccionada) NO dispara la consulta: el
 * `equipo_id` es requerido por el contrato (422 sin él). `staleTime: 0`: la
 * tabla es un reflejo del stock/Referencia vigentes, así que se recarga al
 * montar la pestaña en vez de servir los 30 s de cache global (la descarga
 * XLSX siempre consulta al backend). FAIL-CLOSED: 403/404/422 se exponen tal
 * cual (isError/error); un error NUNCA se reinterpreta como reporte vacío.
 */
export function useReporteUnidad(
  tipo: ReporteUnidadTipo,
  equipoId: number | null,
) {
  return useQuery({
    queryKey: queryKeys.reporteUnidad(tipo, equipoId),
    queryFn: () => listarReporteUnidad(tipo, equipoId as number),
    enabled: equipoId !== null,
    staleTime: 0,
  })
}

/**
 * Exportación XLSX del acta de un tipo (INV | REF). `exportar(equipoId)`
 * descarga el Blob, lo entrega al navegador con el nombre de
 * Content-Disposition (saneado, con fallback) y libera el object URL.
 *
 * Estado (`status`): idle → loading → success | error. En error conserva
 * `httpStatus` (404 sin líneas o Unidad no encontrada, 422 parámetros o tope
 * de 1000 líneas, 403 Unidad ajena…), el `detalle` y el `code` del backend.
 * `reiniciar()` vuelve a idle (p. ej. al cambiar de Unidad, para no mostrar
 * el resultado de otra) y NO actúa mientras hay una descarga en curso (evita
 * reactivar los botones y lanzar una segunda descarga simultánea).
 */
export function useExportarReporteUnidad(tipo: ReporteUnidadTipo) {
  const [status, setStatus] = useState<ReporteUnidadExportStatus>({
    estado: 'idle',
  })

  const mutation = useMutation({
    mutationFn: ({ equipoId }: { equipoId: number }) =>
      descargarReporteUnidadXlsx(tipo, equipoId),
    onMutate: () => setStatus({ estado: 'loading', tipo }),
    onSuccess: ({ blob, nombreArchivo }) => {
      guardarBlob(blob, nombreArchivo)
      setStatus({ estado: 'success', tipo, nombreArchivo })
    },
    onError: (error) => {
      setStatus({
        estado: 'error',
        tipo,
        httpStatus:
          error instanceof ErrorDescargaReporte ? error.httpStatus : undefined,
        detalle:
          error instanceof ErrorDescargaReporte ? error.detalle : undefined,
        code: error instanceof ErrorDescargaReporte ? error.code : undefined,
      })
    },
  })

  const { mutate, isPending } = mutation
  const exportar = useCallback(
    (equipoId: number) => {
      mutate({ equipoId })
    },
    [mutate],
  )
  const reiniciar = useCallback(() => {
    if (!isPending) setStatus({ estado: 'idle' })
  }, [isPending])

  return { status, exportar, reiniciar, isPending }
}
