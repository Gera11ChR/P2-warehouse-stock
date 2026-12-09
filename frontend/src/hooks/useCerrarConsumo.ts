import { useMutation, useQueryClient } from '@tanstack/react-query'
import { cerrarConsumoDirecto } from '../services/consumo'
import type { ConsumoDirectoPayload } from '../types'
import {
  invalidarActas,
  invalidarAuditoria,
  invalidarSeguimientoEquipo,
} from './queryKeys'

/**
 * POST /equipos/{equipoId}/consumos — cierre directo de consumo (S03). El
 * backend descuenta el stock, registra el Acta de Consumo y asigna el folio en
 * UNA transacción. Tras success se invalidan: seguimientos del equipo,
 * inventario del equipo, Valor Total, actas de CONSUMO (Reportes > Consumo) y
 * auditoría; React re-renderiza estado PERSISTIDO, nunca stock local. El aviso
 * del folio lo dispara el `onSuccess` del consumidor (SeguimientoPanel).
 * Errores: el hook NO traduce (error-agnostic).
 */
export function useCerrarConsumo(equipoId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: ConsumoDirectoPayload) =>
      cerrarConsumoDirecto(equipoId, payload),
    onSuccess: () =>
      Promise.all([
        invalidarSeguimientoEquipo(queryClient, equipoId),
        invalidarActas(queryClient, 'consumo'),
        invalidarAuditoria(queryClient),
      ]),
  })
}
