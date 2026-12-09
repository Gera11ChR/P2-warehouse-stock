import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ZodError } from 'zod'
import api from '../api'
import { listarFolios, obtenerFolio } from '../folios'

vi.mock('../api', () => ({ default: { get: vi.fn() } }))
const get = vi.mocked(api.get)

const resumen = {
  folio: 'C-0088',
  folio_num: 88,
  seguimiento_id: 880,
  acta_id: null,
  fecha_cierre: '2026-10-22T09:00:00Z',
  fecha: '2026-10-22',
  actividad: null,
}
const detalle = {
  ...resumen,
  actividad: { actividad_id: 12, folio: 'R0012' },
  materiales: [
    {
      material_id: 5,
      codigo: null,
      descripcion: 'Conector RJ45',
      u_m: 'PZ',
      cantidad_consumida: 12,
      valor_unitario: null,
    },
  ],
}

beforeEach(() => vi.clearAllMocks())

describe('services/folios — contrato /equipos/{id}/folios', () => {
  it('listarFolios: GET de la lista de la Unidad (acta_id y actividad nulos válidos)', async () => {
    get.mockResolvedValue({ data: [resumen] })
    await expect(listarFolios(4)).resolves.toEqual([resumen])
    expect(get).toHaveBeenCalledWith('/equipos/4/folios')
  })

  it('obtenerFolio: GET del detalle; un valor_unitario null se conserva como null (no 0)', async () => {
    get.mockResolvedValue({ data: detalle })
    const r = await obtenerFolio(4, 88)
    expect(get).toHaveBeenCalledWith('/equipos/4/folios/88')
    expect(r.materiales[0].valor_unitario).toBeNull()
    expect(r.actividad?.folio).toBe('R0012')
  })

  it('un cuerpo fuera de contrato falla cerrado (no se renderiza a medias)', async () => {
    get.mockResolvedValue({ data: [{ ...resumen, folio_num: 'x' }] })
    await expect(listarFolios(4)).rejects.toBeInstanceOf(ZodError)
    get.mockResolvedValue({ data: { ...detalle, materiales: 'no' } })
    await expect(obtenerFolio(4, 88)).rejects.toBeInstanceOf(ZodError)
  })

  it('propaga el error HTTP sin reinterpretarlo (fail-closed)', async () => {
    const error = { response: { status: 404, data: {} } }
    get.mockRejectedValue(error)
    await expect(listarFolios(4)).rejects.toBe(error)
    await expect(obtenerFolio(4, 1)).rejects.toBe(error)
  })
})
