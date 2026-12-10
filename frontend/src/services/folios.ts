import api from './api'
import { folioDetalleSchema, folioListaSchema } from '../schemas/folio'
import type { FolioDetalle, FolioResumen } from '../types'

// ============================================================================
// FOLIOS DE CONSUMO — contrato congelado hashrelation/s03/t05
//   GET /api/v1/equipos/{equipo_id}/folios              (más reciente primero)
//   GET /api/v1/equipos/{equipo_id}/folios/{folio_num}  (líneas almacenadas)
//
// Solo lectura. El backend ya limita a la Unidad autorizada (404/403 se
// propagan). FAIL-CLOSED: un error de API o un cuerpo fuera de contrato es un
// error de consulta, nunca "sin folios".
// ============================================================================

/** GET /equipos/{equipo_id}/folios — folios de la Unidad. */
export async function listarFolios(equipoId: number): Promise<FolioResumen[]> {
  const { data } = await api.get<unknown>(`/equipos/${equipoId}/folios`)
  return folioListaSchema.parse(data)
}

/** GET /equipos/{equipo_id}/folios/{folio_num} — detalle con líneas almacenadas. */
export async function obtenerFolio(
  equipoId: number,
  folioNum: number,
): Promise<FolioDetalle> {
  const { data } = await api.get<unknown>(
    `/equipos/${equipoId}/folios/${folioNum}`,
  )
  return folioDetalleSchema.parse(data)
}
