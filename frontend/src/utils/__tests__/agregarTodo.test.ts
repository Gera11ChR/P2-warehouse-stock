import { describe, expect, it } from 'vitest'
import { calcularAgregarTodo, mensajeAgregarTodo } from '../agregarTodo'
import type { InventarioEquipoRow } from '../../types'

const fila = (material_id: number, stock_actual: number) =>
  ({ material_id, stock_actual }) as InventarioEquipoRow

describe('calcularAgregarTodo (REQ-CUI-002)', () => {
  const inventario = [fila(10, 5), fila(20, 3), fila(30, 0)]

  it('AC-CUI-002.1: agrega cada material con stock faltante con cantidad EN BLANCO, nunca el stock', () => {
    const r = calcularAgregarTodo([], inventario)
    expect(r.lineas).toEqual([
      { materialId: 10, cantidad: '' },
      { materialId: 20, cantidad: '' },
    ])
    expect(r.agregadas).toBe(2)
  })

  it('conserva las líneas existentes (y su cantidad) y no duplica', () => {
    const r = calcularAgregarTodo([{ materialId: 10, cantidad: '2' }], inventario)
    expect(r.lineas).toEqual([
      { materialId: 10, cantidad: '2' },
      { materialId: 20, cantidad: '' },
    ])
    expect(r.yaPresentes).toBe(1)
  })

  it('es idempotente y descarta filas sin material', () => {
    const una = calcularAgregarTodo([{ materialId: null, cantidad: '1' }], inventario)
    expect(una.vaciasDescartadas).toBe(1)
    const dos = calcularAgregarTodo(una.lineas, inventario)
    expect(dos.lineas).toEqual(una.lineas)
    expect(dos.agregadas).toBe(0)
  })

  it('el mensaje habla de cantidad en blanco, no de stock completo', () => {
    const msg = mensajeAgregarTodo(calcularAgregarTodo([], inventario))
    expect(msg).toContain('con la cantidad en blanco')
    expect(msg).not.toMatch(/stock completo|crear el seguimiento/i)
  })
})
