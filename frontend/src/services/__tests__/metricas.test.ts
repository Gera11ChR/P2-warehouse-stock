import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api'
import { getCobertura, getEstadoStock, getValorCategoria } from '../metricas'

// S06 T02 — servicio de métricas: rutas y parámetros del contrato S06
// congelado, respuesta validada con Zod (números JSON) y forma inesperada
// propagada como error, nunca como dato vacío.

vi.mock('../api', () => ({
  default: { get: vi.fn() },
}))

const get = vi.mocked(api.get)

beforeEach(() => vi.clearAllMocks())

const GENERADO = '2026-12-14T10:00:00-06:00'

const ESTADO = {
  scope: 'general_fo',
  generated_at: GENERADO,
  equipo_id: null,
  total: 8,
  sin_minimo: 1,
  estados: [
    { estado: 'CRITICO', cantidad: 4, porcentaje: 50.0 },
    { estado: 'BAJO', cantidad: 2, porcentaje: 25.0 },
    { estado: 'OPTIMO', cantidad: 2, porcentaje: 25.0 },
  ],
  alertas: [
    { estado: 'CRITICO', origen: 'GENERAL', almacen_id: 1, material_id: 4, descripcion: 'Splitter' },
    { estado: 'BAJO', origen: 'FO', almacen_id: null, material_id: 2, descripcion: 'Módem ONT' },
  ],
}

const COBERTURA = {
  scope: 'unidad',
  generated_at: GENERADO,
  equipo_id: 5,
  window_days: 7,
  total: 1,
  sin_consumo_registrado: 0,
  items: [
    {
      origen: 'UNIDAD',
      almacen_id: null,
      material_id: 3,
      codigo: 'C-3',
      descripcion: 'Conector',
      u_m: 'PZA',
      stock_actual: 14,
      salidas_ventana: 21,
      consumo_promedio_diario: 3.0,
      dias_cobertura: 4.7,
      sin_consumo_registrado: false,
    },
  ],
}

const VALOR = {
  scope: 'general_fo',
  generated_at: GENERADO,
  equipo_id: null,
  moneda: 'MXN',
  total: 1651.999,
  categorias: [
    { categoria_id: 1, categoria: 'Cable', valor: 1500.0, porcentaje: 90.8 },
    { categoria_id: null, categoria: 'Sin categoría', valor: 151.999, porcentaje: 9.2 },
  ],
}

describe('services/metricas', () => {
  it('GET /metricas/estado-stock general_fo envía solo scope; valida y devuelve números y alertas', async () => {
    get.mockResolvedValue({ data: ESTADO })
    await expect(getEstadoStock('general_fo')).resolves.toEqual(ESTADO)
    expect(get).toHaveBeenCalledWith('/metricas/estado-stock', {
      params: { scope: 'general_fo' },
    })
  })

  it('estado-stock por Unidad envía scope=unidad&equipo_id', async () => {
    const unidad = {
      ...ESTADO,
      scope: 'unidad',
      equipo_id: 7,
      alertas: [
        { estado: 'CRITICO', origen: 'UNIDAD', almacen_id: null, material_id: 3, descripcion: 'Conector' },
      ],
    }
    get.mockResolvedValue({ data: unidad })
    await expect(getEstadoStock('unidad', 7)).resolves.toEqual(unidad)
    expect(get).toHaveBeenCalledWith('/metricas/estado-stock', {
      params: { scope: 'unidad', equipo_id: 7 },
    })
  })

  it('estado-stock: alertas fuera del contrato se rechazan (OPTIMO, campo extra, sin alertas)', async () => {
    const alerta = ESTADO.alertas[0]
    for (const data of [
      { ...ESTADO, alertas: [{ ...alerta, estado: 'OPTIMO' }] },
      { ...ESTADO, alertas: [{ ...alerta, codigo: 'X' }] },
      { ...ESTADO, alertas: [{ ...alerta, origen: 'OTRO' }] },
      { ...ESTADO, alertas: undefined },
      { ...ESTADO, equipo_id: undefined },
    ]) {
      get.mockResolvedValue({ data })
      await expect(getEstadoStock('general_fo')).rejects.toThrow()
    }
  })

  it('cobertura general_fo envía solo scope (sin equipo_id)', async () => {
    get.mockResolvedValue({
      data: { ...COBERTURA, scope: 'general_fo', equipo_id: null, window_days: 30 },
    })
    await getCobertura('general_fo')
    expect(get).toHaveBeenCalledWith('/metricas/cobertura', {
      params: { scope: 'general_fo' },
    })
  })

  it('cobertura por Unidad envía scope=unidad&equipo_id', async () => {
    get.mockResolvedValue({ data: COBERTURA })
    await expect(getCobertura('unidad', 5)).resolves.toEqual(COBERTURA)
    expect(get).toHaveBeenCalledWith('/metricas/cobertura', {
      params: { scope: 'unidad', equipo_id: 5 },
    })
  })

  it('valor-categoria con cada alcance usa los mismos parámetros', async () => {
    get.mockResolvedValue({ data: VALOR })
    await expect(getValorCategoria('general_fo')).resolves.toEqual(VALOR)
    expect(get).toHaveBeenLastCalledWith('/metricas/valor-categoria', {
      params: { scope: 'general_fo' },
    })
    get.mockResolvedValue({ data: { ...VALOR, scope: 'unidad', equipo_id: 9 } })
    await getValorCategoria('unidad', 9)
    expect(get).toHaveBeenLastCalledWith('/metricas/valor-categoria', {
      params: { scope: 'unidad', equipo_id: 9 },
    })
  })

  it('una forma fuera del contrato se rechaza (importe como texto, campo extra, null)', async () => {
    get.mockResolvedValue({ data: { ...VALOR, total: '1651.999' } })
    await expect(getValorCategoria('general_fo')).rejects.toThrow()
    get.mockResolvedValue({ data: { ...ESTADO, extra: 1 } })
    await expect(getEstadoStock('general_fo')).rejects.toThrow()
    get.mockResolvedValue({
      data: { ...COBERTURA, items: [{ ...COBERTURA.items[0], stock_actual: null }] },
    })
    await expect(getCobertura('unidad', 5)).rejects.toThrow()
  })

  it('generated_at: exige ISO-8601 con desplazamiento (spec §4.6)', async () => {
    for (const generado of ['2026-12-15', '2026-12-15T12:30:00', 0]) {
      get.mockResolvedValue({ data: { ...ESTADO, generated_at: generado } })
      await expect(getEstadoStock('general_fo')).rejects.toThrow()
      get.mockResolvedValue({ data: { ...COBERTURA, generated_at: generado } })
      await expect(getCobertura('unidad', 5)).rejects.toThrow()
      get.mockResolvedValue({ data: { ...VALOR, generated_at: generado } })
      await expect(getValorCategoria('general_fo')).rejects.toThrow()
    }
    // Con desplazamiento (y fracción de segundo) se acepta.
    const conFraccion = { ...ESTADO, generated_at: '2026-12-15T12:30:00.123456-06:00' }
    get.mockResolvedValue({ data: conFraccion })
    await expect(getEstadoStock('general_fo')).resolves.toEqual(conFraccion)
  })

  it('acepta dias_cobertura null para filas sin consumo registrado', async () => {
    const sinConsumo = {
      ...COBERTURA,
      sin_consumo_registrado: 1,
      items: [
        {
          ...COBERTURA.items[0],
          salidas_ventana: 0,
          consumo_promedio_diario: 0,
          dias_cobertura: null,
          sin_consumo_registrado: true,
        },
      ],
    }
    get.mockResolvedValue({ data: sinConsumo })
    await expect(getCobertura('unidad', 5)).resolves.toEqual(sinConsumo)
  })
})
