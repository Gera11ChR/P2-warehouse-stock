import api from './api'
import {
  coberturaSchema,
  estadoStockSchema,
  valorCategoriaSchema,
  type Cobertura,
  type EstadoStock,
  type MetricasScope,
  type ValorCategoria,
} from '../schemas/metricas'

// ============================================================================
// MÉTRICAS (S06) — GET /api/v1/metricas/* (contrato S06 congelado)
//
// Solo lectura, con el cliente `api` existente (sesión en cookie). La
// organización la resuelve el servidor desde la sesión y el alcance por
// Unidad lo autoriza el servidor (403/404): aquí solo se envían `scope` y,
// con `scope=unidad`, el `equipo_id` elegido. Cada respuesta se valida con
// Zod; una forma inesperada se propaga como error (nunca como dato vacío).
// ============================================================================

function paramsScope(scope: MetricasScope, equipoId?: number | null) {
  if (scope === 'unidad') return { scope, equipo_id: equipoId }
  return { scope }
}

/** GET /metricas/estado-stock — posiciones por estado (General/FO o Unidad) y alertas. */
export async function getEstadoStock(
  scope: MetricasScope,
  equipoId?: number | null,
): Promise<EstadoStock> {
  const { data } = await api.get<unknown>('/metricas/estado-stock', {
    params: paramsScope(scope, equipoId),
  })
  return estadoStockSchema.parse(data)
}

/** GET /metricas/cobertura — días de cobertura por posición. */
export async function getCobertura(
  scope: MetricasScope,
  equipoId?: number | null,
): Promise<Cobertura> {
  const { data } = await api.get<unknown>('/metricas/cobertura', {
    params: paramsScope(scope, equipoId),
  })
  return coberturaSchema.parse(data)
}

/** GET /metricas/valor-categoria — valor del inventario en MXN por categoría. */
export async function getValorCategoria(
  scope: MetricasScope,
  equipoId?: number | null,
): Promise<ValorCategoria> {
  const { data } = await api.get<unknown>('/metricas/valor-categoria', {
    params: paramsScope(scope, equipoId),
  })
  return valorCategoriaSchema.parse(data)
}
