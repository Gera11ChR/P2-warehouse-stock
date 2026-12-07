import { describe, expect, it } from 'vitest'
import { STOCK_LEVEL_CLASS, STOCK_LEVEL_LABEL, stockLevel } from '../stockLevel'
import type { EstadoStock } from '../../types'

// S02 REQ-HEALTH-004 / AC-HEALTH-004.2: el nivel de presentación es un mapeo
// PURO de `estado_stock` (calculado por el servidor); no hay umbrales locales.

describe('stockLevel — mapeo puro de estado_stock', () => {
  it.each<[EstadoStock, string, string | null, RegExp]>([
    ['CRITICO', 'critical', 'Crítico', /\bbg-red-100\b/],
    ['BAJO', 'low', 'Bajo', /\bbg-amber-100\b/],
    ['OPTIMO', 'normal', 'Óptimo', /\bbg-green-100\b/],
    ['SIN_MINIMO', 'none', null, /\bbg-slate-100\b/],
  ])('%s → %s (%s)', (estado, nivel, etiqueta, color) => {
    const level = stockLevel(estado)
    expect(level).toBe(nivel)
    expect(STOCK_LEVEL_LABEL[level]).toBe(etiqueta)
    expect(STOCK_LEVEL_CLASS[level]).toMatch(color)
  })

  it('recibe solo el estado del servidor: no hay entrada de stock ni de mínimo', () => {
    expect(stockLevel.length).toBe(1)
  })

  it('un valor desconocido no se interpreta y se muestra como "—"', () => {
    const level = stockLevel('DESCONOCIDO' as EstadoStock)
    expect(level).toBe('none')
    expect(STOCK_LEVEL_LABEL[level]).toBeNull()
  })
})
