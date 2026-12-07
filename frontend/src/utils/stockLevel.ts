import type { EstadoStock } from '../types'

/**
 * Nivel de presentación del stock (REQ-HEALTH-004/005, S02).
 *
 * Mapeo PURO del estado calculado por el servidor (`estado_stock`, autoridad
 * única: `fn_estado_stock` en PostgreSQL). El frontend no aplica umbrales
 * propios: ni el 1.5× del mínimo ni la regla de stock ≤ 0.
 */
export type StockLevel = 'critical' | 'low' | 'normal' | 'none'

const NIVEL_POR_ESTADO: Record<EstadoStock, StockLevel> = {
  CRITICO: 'critical',
  BAJO: 'low',
  OPTIMO: 'normal',
  SIN_MINIMO: 'none',
}

/** Un valor ausente o desconocido no se interpreta: se muestra como sin mínimo ("—"). */
export function stockLevel(estado: EstadoStock): StockLevel {
  return NIVEL_POR_ESTADO[estado] ?? 'none'
}

/** Etiqueta del badge de la celda ALERTA STOCK; `null` → se muestra "—". */
export const STOCK_LEVEL_LABEL: Record<StockLevel, string | null> = {
  critical: 'Crítico',
  low: 'Bajo',
  normal: 'Óptimo',
  none: null,
}

/** Colores del badge: Crítico rojo, Bajo ámbar, Óptimo verde, sin mínimo neutro. */
export const STOCK_LEVEL_CLASS: Record<StockLevel, string> = {
  critical: 'bg-red-100 text-red-700',
  low: 'bg-amber-100 text-amber-700',
  normal: 'bg-green-100 text-green-700',
  none: 'bg-slate-100 text-slate-600',
}
