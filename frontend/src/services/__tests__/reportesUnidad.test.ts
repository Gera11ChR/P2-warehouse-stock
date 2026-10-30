import { beforeEach, describe, expect, it, vi } from 'vitest'
import api from '../api'
import {
  descargarReporteUnidadXlsx,
  ErrorDescargaReporte,
  listarReporteUnidad,
  nombreArchivoFallbackUnidad,
} from '../reportes'

vi.mock('../api', () => ({
  default: { get: vi.fn() },
}))

const get = vi.mocked(api.get)

beforeEach(() => vi.clearAllMocks())

function blobJson(cuerpo: unknown): Blob {
  return new Blob([JSON.stringify(cuerpo)], { type: 'application/json' })
}

const REPORTE = {
  equipo_id: 5,
  equipo_nombre: 'CONSTRUCCIÓN',
  fecha: '2026-10-28',
  lineas: [
    { material_id: 2, cantidad: 1.5, u_m: 'PZ', descripcion: 'FLEJE' },
    { material_id: 1, cantidad: 33, u_m: null, descripcion: 'HEBILLAS 5/8' },
  ],
}

describe('services/reportes — listarReporteUnidad (formato=json)', () => {
  it.each(['inventario', 'referencia'] as const)(
    'GET /reportes/%s con equipo_id y formato=json; devuelve el DTO completo',
    async (tipo) => {
      get.mockResolvedValue({ data: REPORTE })
      const r = await listarReporteUnidad(tipo, 5)
      expect(r).toEqual(REPORTE)
      expect(get).toHaveBeenCalledWith(`/reportes/${tipo}`, {
        params: { equipo_id: 5, formato: 'json' },
      })
    },
  )

  it('no reordena ni recalcula las líneas (RF-12)', async () => {
    get.mockResolvedValue({ data: REPORTE })
    const r = await listarReporteUnidad('inventario', 5)
    expect(r.lineas.map((l) => l.material_id)).toEqual([2, 1])
    expect(r.lineas[0].cantidad).toBe(1.5)
  })

  it.each([403, 404, 422])('propaga el error HTTP %i (fail-closed)', async (status) => {
    const error = { response: { status, data: {} } }
    get.mockRejectedValue(error)
    await expect(listarReporteUnidad('inventario', 9)).rejects.toBe(error)
  })
})

describe('services/reportes — descargarReporteUnidadXlsx', () => {
  it('pide responseType blob con equipo_id y formato=xlsx; usa el nombre de Content-Disposition', async () => {
    const blob = new Blob(['xlsx'])
    get.mockResolvedValue({
      data: blob,
      headers: {
        'content-disposition':
          'attachment; filename="acta-inventario-unidad-5-2026-10-28.xlsx"',
      },
    })
    const r = await descargarReporteUnidadXlsx('inventario', 5)
    expect(get).toHaveBeenCalledWith('/reportes/inventario', {
      params: { equipo_id: 5, formato: 'xlsx' },
      responseType: 'blob',
    })
    expect(r.blob).toBe(blob)
    expect(r.nombreArchivo).toBe('acta-inventario-unidad-5-2026-10-28.xlsx')
  })

  it('REF usa la ruta /reportes/referencia', async () => {
    get.mockResolvedValue({ data: new Blob(['x']), headers: {} })
    await descargarReporteUnidadXlsx('referencia', 7)
    expect(get).toHaveBeenCalledWith('/reportes/referencia', {
      params: { equipo_id: 7, formato: 'xlsx' },
      responseType: 'blob',
    })
  })

  it('sin Content-Disposition usa el fallback seguro', async () => {
    get.mockResolvedValue({ data: new Blob(['x']), headers: {} })
    const r = await descargarReporteUnidadXlsx('referencia', 7)
    expect(r.nombreArchivo).toBe(nombreArchivoFallbackUnidad('referencia', 7))
    expect(r.nombreArchivo).toMatch(
      /^acta-referencia-unidad-7-\d{4}-\d{2}-\d{2}\.xlsx$/,
    )
  })

  it('Content-Disposition hostil → fallback', async () => {
    get.mockResolvedValue({
      data: new Blob(['x']),
      headers: { 'content-disposition': 'attachment; filename="../x.sh"' },
    })
    const r = await descargarReporteUnidadXlsx('inventario', 5)
    expect(r.nombreArchivo).toMatch(/^acta-inventario-unidad-5-/)
  })

  it('404: ErrorDescargaReporte con httpStatus, detalle y code leídos del Blob JSON', async () => {
    get.mockRejectedValue({
      response: {
        status: 404,
        data: blobJson({
          error: {
            code: 'BUSINESS_RULE_VIOLATION',
            message: 'No hay líneas para el reporte indicado',
          },
        }),
      },
    })
    const error = await descargarReporteUnidadXlsx('inventario', 5).catch((e) => e)
    expect(error).toBeInstanceOf(ErrorDescargaReporte)
    expect(error.httpStatus).toBe(404)
    expect(error.detalle).toBe('No hay líneas para el reporte indicado')
    expect(error.code).toBe('BUSINESS_RULE_VIOLATION')
  })

  it('422: tope de líneas, con el mensaje del backend', async () => {
    get.mockRejectedValue({
      response: {
        status: 422,
        data: blobJson({
          error: { code: 'BUSINESS_RULE_VIOLATION', message: 'El reporte excede el límite' },
        }),
      },
    })
    const error = await descargarReporteUnidadXlsx('inventario', 5).catch((e) => e)
    expect(error.httpStatus).toBe(422)
    expect(error.detalle).toBe('El reporte excede el límite')
  })

  it('403: Unidad ajena, con el código de autorización', async () => {
    get.mockRejectedValue({
      response: {
        status: 403,
        data: blobJson({
          error: {
            code: 'AUTHORIZATION_FAILED',
            message: 'El actor no tiene acceso a esta unidad',
          },
        }),
      },
    })
    const error = await descargarReporteUnidadXlsx('referencia', 5).catch((e) => e)
    expect(error.httpStatus).toBe(403)
    expect(error.code).toBe('AUTHORIZATION_FAILED')
  })

  it('error sin respuesta (red): httpStatus indefinido', async () => {
    get.mockRejectedValue(new Error('Network Error'))
    const error = await descargarReporteUnidadXlsx('inventario', 5).catch((e) => e)
    expect(error).toBeInstanceOf(ErrorDescargaReporte)
    expect(error.httpStatus).toBeUndefined()
  })

  it('cuerpo de error ilegible: conserva solo el status', async () => {
    get.mockRejectedValue({
      response: { status: 500, data: new Blob(['<html>no json</html>']) },
    })
    const error = await descargarReporteUnidadXlsx('inventario', 5).catch((e) => e)
    expect(error.httpStatus).toBe(500)
    expect(error.detalle).toBeUndefined()
  })
})
