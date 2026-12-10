import api from './api'
import type { ConsumoDirectoPayload, ConsumoDirectoResultado } from '../types'

// ============================================================================
// CIERRE DIRECTO DE CONSUMO — contrato congelado hashrelation/s03/t05
//   POST /api/v1/equipos/{equipo_id}/consumos
//
// Una sola transacción PostgreSQL descuenta el stock de la Unidad, registra el
// Acta de Consumo y asigna el folio (C-NNNN). 201 al crear; 200 si la misma
// `clave_idempotencia` ya cerró este consumo (se devuelve el cierre original).
// El frontend NUNCA calcula stock, folio ni valuación.
//
// FAIL-CLOSED: un error de API (403/404/409/422) se propaga tal cual.
// ============================================================================

/** POST /equipos/{equipo_id}/consumos — cierre directo (201 | 200 idempotente). */
export async function cerrarConsumoDirecto(
  equipoId: number,
  payload: ConsumoDirectoPayload,
): Promise<ConsumoDirectoResultado> {
  const { data } = await api.post<ConsumoDirectoResultado>(
    `/equipos/${equipoId}/consumos`,
    payload,
  )
  return data
}
