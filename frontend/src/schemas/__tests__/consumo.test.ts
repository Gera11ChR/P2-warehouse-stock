import { describe, expect, it } from 'vitest'
import { consumoDirectoSchema } from '../consumo'

const valido = {
  items: [{ material_id: 10, cantidad_consumida: 2.5 }],
  clave_idempotencia: 'consumo-abc',
}

describe('consumoDirectoSchema (POST /equipos/{id}/consumos)', () => {
  it('acepta items, observaciones opcionales y clave', () => {
    expect(consumoDirectoSchema.safeParse(valido).success).toBe(true)
    expect(
      consumoDirectoSchema.safeParse({ ...valido, observaciones: 'obra' }).success,
    ).toBe(true)
  })

  it.each([
    ['sin líneas', { ...valido, items: [] }],
    ['cantidad 0', { ...valido, items: [{ material_id: 1, cantidad_consumida: 0 }] }],
    ['cantidad negativa', { ...valido, items: [{ material_id: 1, cantidad_consumida: -1 }] }],
    ['más de 3 decimales', { ...valido, items: [{ material_id: 1, cantidad_consumida: 1.2345 }] }],
    ['material_id inválido', { ...valido, items: [{ material_id: 0, cantidad_consumida: 1 }] }],
    ['observaciones > 2000', { ...valido, observaciones: 'x'.repeat(2001) }],
    ['sin clave', { items: valido.items }],
    ['clave vacía', { ...valido, clave_idempotencia: '' }],
    ['clave en blanco', { ...valido, clave_idempotencia: '   ' }],
    ['clave > 100', { ...valido, clave_idempotencia: 'k'.repeat(101) }],
  ])('rechaza %s', (_nombre, payload) => {
    expect(consumoDirectoSchema.safeParse(payload).success).toBe(false)
  })

  it('rechaza material_id duplicado', () => {
    const r = consumoDirectoSchema.safeParse({
      ...valido,
      items: [
        { material_id: 10, cantidad_consumida: 1 },
        { material_id: 10, cantidad_consumida: 2 },
      ],
    })
    expect(r.success).toBe(false)
    expect(r.error?.issues[0].message).toMatch(/duplicado/)
  })
})
