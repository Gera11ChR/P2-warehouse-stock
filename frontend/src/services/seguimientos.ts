import api from './api'
import type {
  CerrarSeguimientoPayload,
  Seguimiento,
  SeguimientoList,
} from '../types'

// ============================================================================
// SEGUIMIENTOS DE CONSUMO DE EQUIPO — contrato certificado
// /api/v1/equipos/{equipo_id}/seguimientos   (openspec.yaml, sin alias legacy)
//
// Ciclo de vida: ABIERTA (solo seguimientos heredados) → CERRADA (cierre con
// consumidos). Desde S03 el consumo nuevo se cierra directo: services/consumo.ts.
// El backend descuenta lo consumido del inventario de la unidad y registra el Acta de Consumo en la misma
// transacción PostgreSQL; el frontend NUNCA calcula ni escribe stock.
//
// FAIL-CLOSED: un error de API (404/409/422) se propaga como error —
// NUNCA se reinterpreta como "sin seguimientos" ni como stock = 0.
// ============================================================================

/** GET /equipos/{equipo_id}/seguimientos — lista de seguimientos del equipo. */
export async function listSeguimientos(
  equipoId: number,
): Promise<Seguimiento[]> {
  const { data } = await api.get<SeguimientoList>(
    `/equipos/${equipoId}/seguimientos`,
  )
  return data.seguimientos
}

/** GET /equipos/{equipo_id}/seguimientos/{seguimiento_id} — detalle. */
export async function getSeguimiento(
  equipoId: number,
  seguimientoId: number,
): Promise<Seguimiento> {
  const { data } = await api.get<Seguimiento>(
    `/equipos/${equipoId}/seguimientos/${seguimientoId}`,
  )
  return data
}

/** POST /equipos/{equipo_id}/seguimientos/{seguimiento_id}/cerrar — cierre.
 *  `consumidos` exige UNA línea por material del seguimiento; el backend
 *  responde 422 si falta alguna, sin tocar el inventario. */
export async function cerrarSeguimiento(
  equipoId: number,
  seguimientoId: number,
  payload: CerrarSeguimientoPayload,
): Promise<Seguimiento> {
  const { data } = await api.post<Seguimiento>(
    `/equipos/${equipoId}/seguimientos/${seguimientoId}/cerrar`,
    payload,
  )
  return data
}
