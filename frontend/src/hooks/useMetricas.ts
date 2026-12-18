import { useQuery } from '@tanstack/react-query'
import {
  getCobertura,
  getEstadoStock,
  getValorCategoria,
} from '../services/metricas'
import type { MetricasScope } from '../schemas/metricas'
import { queryKeys } from './queryKeys'

// S06 (Q11): las métricas se calculan en cada solicitud; el cliente solo usa
// la caché de TanStack Query con el `staleTime` global (sin sondeo).
// `scope=unidad` espera a que haya una Unidad elegida; con `general_fo` la
// Unidad se normaliza a `null`, de modo que una Unidad elegida antes nunca
// entra en la clave (ni en la solicitud) de General/FO.

function unidadDeScope(scope: MetricasScope, equipoId: number | null) {
  return scope === 'general_fo' ? null : equipoId
}

export function useEstadoStock(
  scope: MetricasScope,
  equipoId: number | null,
  enabled = true,
) {
  const unidad = unidadDeScope(scope, equipoId)
  return useQuery({
    queryKey: queryKeys.metricasEstadoStock(scope, unidad),
    queryFn: () => getEstadoStock(scope, unidad),
    enabled: enabled && (scope === 'general_fo' || unidad !== null),
  })
}

export function useCobertura(scope: MetricasScope, equipoId: number | null) {
  const unidad = unidadDeScope(scope, equipoId)
  return useQuery({
    queryKey: queryKeys.metricasCobertura(scope, unidad),
    queryFn: () => getCobertura(scope, unidad),
    enabled: scope === 'general_fo' || unidad !== null,
  })
}

export function useValorCategoria(
  scope: MetricasScope,
  equipoId: number | null,
) {
  const unidad = unidadDeScope(scope, equipoId)
  return useQuery({
    queryKey: queryKeys.metricasValorCategoria(scope, unidad),
    queryFn: () => getValorCategoria(scope, unidad),
    enabled: scope === 'general_fo' || unidad !== null,
  })
}
