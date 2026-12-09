import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api'
import {
  cerrarSeguimiento,
  getSeguimiento,
  listSeguimientos,
} from '../seguimientos'
import type { Seguimiento } from '../../types'

vi.mock('../api', () => ({
  default: { get: vi.fn(), post: vi.fn() },
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)

const seguimiento: Seguimiento = {
  id: 3,
  equipo_id: 1,
  fecha: '2026-10-01',
  observaciones: null,
  usuario: 'demo-operador',
  estado: 'ABIERTA',
  created_at: '2026-10-01T10:00:00',
  updated_at: '2026-10-01T10:00:00',
  closed_at: null,
  items: [],
}

beforeEach(() => {
  vi.clearAllMocks()
})

describe('services/seguimientos — contrato /equipos/{id}/seguimientos', () => {
  it('listSeguimientos: GET y extrae la clave `seguimientos`', async () => {
    get.mockResolvedValue({ data: { seguimientos: [seguimiento] } })
    await expect(listSeguimientos(1)).resolves.toEqual([seguimiento])
    expect(get).toHaveBeenCalledWith('/equipos/1/seguimientos')
  })

  it('getSeguimiento: GET del detalle', async () => {
    get.mockResolvedValue({ data: seguimiento })
    await expect(getSeguimiento(1, 3)).resolves.toEqual(seguimiento)
    expect(get).toHaveBeenCalledWith('/equipos/1/seguimientos/3')
  })

  it('cerrarSeguimiento: POST .../{id}/cerrar con consumidos', async () => {
    post.mockResolvedValue({ data: { ...seguimiento, estado: 'CERRADA' } })
    const payload = {
      consumidos: [{ material_id: 10, cantidad_consumida: 1 }],
      observaciones_cierre: 'ok',
    }
    await cerrarSeguimiento(1, 3, payload)
    expect(post).toHaveBeenCalledWith('/equipos/1/seguimientos/3/cerrar', payload)
  })

  it('no usa ninguna ruta legacy /despliegues', async () => {
    get.mockResolvedValue({ data: { seguimientos: [] } })
    post.mockResolvedValue({ data: seguimiento })
    await listSeguimientos(1)
    await cerrarSeguimiento(1, 3, { consumidos: [{ material_id: 10, cantidad_consumida: 1 }] })
    const urls = [...get.mock.calls, ...post.mock.calls].map((c) => String(c[0]))
    expect(urls.every((u) => !u.includes('despliegue'))).toBe(true)
  })

  it('propaga el error HTTP sin reinterpretarlo (fail-closed)', async () => {
    const error = { response: { status: 409, data: { error: { message: 'x' } } } }
    post.mockRejectedValue(error)
    await expect(
      cerrarSeguimiento(1, 3, { consumidos: [] }),
    ).rejects.toBe(error)
  })
})
