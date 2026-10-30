import type { FormatoExportacion } from '../components/ReporteExportButtons'
import type { ReporteUnidadTipo } from '../types'

export type ReporteTipo = 'entrega' | 'consumo'

export type ReporteExportStatus =
  | { estado: 'idle' }
  | { estado: 'loading'; formato: FormatoExportacion }
  | { estado: 'success'; formato: FormatoExportacion; nombreArchivo?: string }
  | {
      estado: 'error'
      formato: FormatoExportacion
      /** Código HTTP de la respuesta (si lo hubo; undefined = sin respuesta). */
      httpStatus?: number
      /** Mensaje del backend (`error.message`), se conserva como detalle. */
      detalle?: string
    }

export const TIPO_LABEL: Record<ReporteTipo, string> = {
  entrega: 'Entrega',
  consumo: 'Consumo',
}

export const FORMATO_LABEL: Record<FormatoExportacion, string> = {
  normal: 'Normal',
  extenso: 'Extenso',
}

/** Traduce el fallo a contexto operativo (sin ocultar el detalle técnico). */
export function mensajeErrorExportacion(
  tipo: ReporteTipo,
  httpStatus?: number,
): string {
  const acta = `Acta de ${TIPO_LABEL[tipo]}`
  if (httpStatus === 404) {
    return `No hay actas de ${TIPO_LABEL[tipo]} para los filtros seleccionados, así que no se generó el archivo. Ajusta la unidad o el rango de fechas e inténtalo de nuevo.`
  }
  if (httpStatus === 422) {
    return `Los filtros no son válidos y no se generó el ${acta}. Revisa las fechas e inténtalo de nuevo.`
  }
  if (httpStatus === 401 || httpStatus === 403) {
    return `No tienes permiso para exportar el ${acta}.`
  }
  return `No se pudo generar el archivo del ${acta}. Inténtalo nuevamente; si el problema continúa, avisa a soporte.`
}


/** Estado de la exportación XLSX de Inventario / Referencia por Unidad
 *  (RF-15). En error conserva el `httpStatus` (404 sin líneas o Unidad no
 *  encontrada, 422 parámetros inválidos o tope de 1000 líneas, 403 Unidad
 *  ajena…), el `detalle` y el `code` de negocio del backend. */
export type ReporteUnidadExportStatus =
  | { estado: 'idle' }
  | { estado: 'loading'; tipo: ReporteUnidadTipo }
  | { estado: 'success'; tipo: ReporteUnidadTipo; nombreArchivo: string }
  | {
      estado: 'error'
      tipo: ReporteUnidadTipo
      httpStatus?: number
      detalle?: string
      code?: string
    }

export const TIPO_UNIDAD_LABEL: Record<ReporteUnidadTipo, string> = {
  inventario: 'Inventario',
  referencia: 'Referencia',
}

/** Traduce el fallo de la exportación INV/REF a contexto operativo (sin
 *  ocultar el detalle técnico, que el feedback muestra aparte). */
export function mensajeErrorExportacionUnidad(
  tipo: ReporteUnidadTipo,
  httpStatus?: number,
): string {
  const acta = `Acta de ${TIPO_UNIDAD_LABEL[tipo]}`
  if (httpStatus === 404) {
    return `No hay materiales para exportar en el ${acta} de esta Unidad (o la Unidad ya no está disponible), así que no se generó el archivo. Revisa la Unidad e inténtalo de nuevo.`
  }
  if (httpStatus === 422) {
    return `No se generó el ${acta}: los parámetros no son válidos o el reporte excede el límite de 1000 líneas. Revisa la Unidad e inténtalo de nuevo.`
  }
  if (httpStatus === 401 || httpStatus === 403) {
    return `No tienes permiso para exportar el ${acta} de esta Unidad.`
  }
  return `No se pudo generar el archivo del ${acta}. Inténtalo nuevamente; si el problema continúa, avisa a soporte.`
}
