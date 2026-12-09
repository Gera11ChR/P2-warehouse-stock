import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api'
import { cerrarConsumoDirecto } from '../consumo'
import type { ConsumoDirectoPayload, ConsumoDirectoResultado } from '../../types'

vi.mock('../api', () => ({ default: { post: vi.fn() } }))
const post = vi.mocked(api.post)

const payload: ConsumoDirectoPayload = {
  items: [{ material_id: 10, cantidad_consumida: 2 }],
  observaciones: 'obra',
  clave_idempotencia: 'consumo-abc',
}
const resultado: ConsumoDirectoResultado = {
  folio: 'C-0088',
  folio_num: 88,
  acta_id: 41,
  seguimiento_id: 9,
  equipo_id: 1,
  fecha_cierre: '2026-12-09T10:00:00',
  materiales: [],
}

beforeEach(() => vi.clearAllMocks())

describe('services/consumo — POST /equipos/{id}/consumos', () => {
  it('envía el payload (con clave_idempotencia) a la ruta del contrato y devuelve el cierre', async () => {
    post.mockResolvedValue({ data: resultado, status: 201 })
    await expect(cerrarConsumoDirecto(1, payload)).resolves.toEqual(resultado)
    expect(post).toHaveBeenCalledTimes(1)
    expect(post).toHaveBeenCalledWith('/equipos/1/consumos', payload)
  })

  it('un reenvío idempotente (200) devuelve el mismo cierre', async () => {
    post.mockResolvedValue({ data: resultado, status: 200 })
    await expect(cerrarConsumoDirecto(1, payload)).resolves.toEqual(resultado)
  })

  it('propaga el error HTTP sin reinterpretarlo (fail-closed)', async () => {
    const error = { response: { status: 409, data: { error: { message: 'x' } } } }
    post.mockRejectedValue(error)
    await expect(cerrarConsumoDirecto(1, payload)).rejects.toBe(error)
  })
})
