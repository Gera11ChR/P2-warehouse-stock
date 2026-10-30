import { beforeEach, describe, expect, it, vi } from 'vitest'
import { act, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useExportarReporteUnidad, useReporteUnidad } from '../useReportes'
import { queryKeys } from '../queryKeys'
import {
  descargarReporteUnidadXlsx,
  ErrorDescargaReporte,
  listarReporteUnidad,
} from '../../services/reportes'
import { guardarBlob } from '../../utils/descargaArchivo'
import type { ReporteUnidad } from '../../types'

vi.mock('../../services/reportes', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/reportes')>()),
  listarReporteUnidad: vi.fn(),
  descargarReporteUnidadXlsx: vi.fn(),
}))
vi.mock('../../utils/descargaArchivo', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../utils/descargaArchivo')>()),
  guardarBlob: vi.fn(),
}))

function setup() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { queryClient, wrapper }
}

const reporte = (equipoId: number): ReporteUnidad => ({
  equipo_id: equipoId,
  equipo_nombre: `Unidad ${equipoId}`,
  fecha: '2026-10-28',
  lineas: [{ material_id: 1, cantidad: 2.5, u_m: 'PZ', descripcion: 'FLEJE' }],
})

beforeEach(() => vi.clearAllMocks())

describe('queryKeys.reporteUnidad', () => {
  it('cuelga de ["reportes","unidad", tipo, equipoId] y no colisiona con otras claves', () => {
    expect(queryKeys.reporteUnidad('inventario', 3)).toEqual([
      'reportes',
      'unidad',
      'inventario',
      3,
    ])
    expect(queryKeys.reporteUnidad('referencia')).toEqual([
      'reportes',
      'unidad',
      'referencia',
    ])
    expect(queryKeys.reporteUnidad('inventario', 3)).not.toEqual(
      queryKeys.reporteUnidad('referencia', 3),
    )
    expect(queryKeys.reporteUnidad('referencia', 3)).not.toEqual(
      queryKeys.referencia(3),
    )
  })
})

describe('useReporteUnidad', () => {
  it('sin Unidad (null) NO consulta: equipo_id es requerido por el contrato', async () => {
    const { wrapper } = setup()
    const { result } = renderHook(() => useReporteUnidad('inventario', null), {
      wrapper,
    })
    expect(result.current.fetchStatus).toBe('idle')
    expect(listarReporteUnidad).not.toHaveBeenCalled()
  })

  it('lista el reporte de la Unidad; cambiar de Unidad refetcha', async () => {
    const { wrapper } = setup()
    vi.mocked(listarReporteUnidad).mockImplementation(async (_t, id) =>
      reporte(id),
    )
    const { result, rerender } = renderHook(
      ({ equipo }: { equipo: number }) => useReporteUnidad('inventario', equipo),
      { wrapper, initialProps: { equipo: 1 } },
    )
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(listarReporteUnidad).toHaveBeenLastCalledWith('inventario', 1)
    expect(result.current.data?.equipo_nombre).toBe('Unidad 1')

    rerender({ equipo: 2 })
    await waitFor(() =>
      expect(result.current.data?.equipo_nombre).toBe('Unidad 2'),
    )
    expect(listarReporteUnidad).toHaveBeenLastCalledWith('inventario', 2)
  })

  it('devuelve el DTO sin transformar (líneas en el orden del backend)', async () => {
    const { wrapper } = setup()
    const dto: ReporteUnidad = {
      ...reporte(1),
      lineas: [
        { material_id: 9, cantidad: 1, u_m: null, descripcion: 'B' },
        { material_id: 3, cantidad: 7.125, u_m: 'PZ', descripcion: 'A' },
      ],
    }
    vi.mocked(listarReporteUnidad).mockResolvedValue(dto)
    const { result } = renderHook(() => useReporteUnidad('referencia', 1), {
      wrapper,
    })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data).toBe(dto)
  })

  it('Unidad sin líneas es éxito con lista vacía (json 200)', async () => {
    const { wrapper } = setup()
    vi.mocked(listarReporteUnidad).mockResolvedValue({ ...reporte(1), lineas: [] })
    const { result } = renderHook(() => useReporteUnidad('inventario', 1), {
      wrapper,
    })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(result.current.data?.lineas).toEqual([])
  })

  it.each([403, 404, 422])(
    'FAIL-CLOSED: error %i se expone tal cual y nunca se reinterpreta como vacío',
    async (status) => {
      const { wrapper } = setup()
      const error = { response: { status, data: {} } }
      vi.mocked(listarReporteUnidad).mockRejectedValue(error)
      const { result } = renderHook(() => useReporteUnidad('inventario', 4), {
        wrapper,
      })
      await waitFor(() => expect(result.current.isError).toBe(true))
      expect(result.current.error).toBe(error)
      expect(result.current.data).toBeUndefined()
    },
  )

  it('INV y REF de la misma Unidad usan caches independientes', async () => {
    const { wrapper, queryClient } = setup()
    vi.mocked(listarReporteUnidad).mockImplementation(async (_t, id) =>
      reporte(id),
    )
    const inv = renderHook(() => useReporteUnidad('inventario', 1), { wrapper })
    const ref = renderHook(() => useReporteUnidad('referencia', 1), { wrapper })
    await waitFor(() => {
      expect(inv.result.current.isSuccess).toBe(true)
      expect(ref.result.current.isSuccess).toBe(true)
    })
    expect(listarReporteUnidad).toHaveBeenCalledTimes(2)
    await act(() =>
      queryClient.invalidateQueries({
        queryKey: queryKeys.reporteUnidad('inventario'),
      }),
    )
    expect(listarReporteUnidad).toHaveBeenCalledTimes(3)
    expect(listarReporteUnidad).toHaveBeenLastCalledWith('inventario', 1)
  })

  it('staleTime 0: al remontar con cache presente vuelve a consultar', async () => {
    const { wrapper } = setup()
    vi.mocked(listarReporteUnidad).mockResolvedValue(reporte(1))
    const primero = renderHook(() => useReporteUnidad('inventario', 1), {
      wrapper,
    })
    await waitFor(() => expect(primero.result.current.isSuccess).toBe(true))
    primero.unmount()
    renderHook(() => useReporteUnidad('inventario', 1), { wrapper })
    await waitFor(() => expect(listarReporteUnidad).toHaveBeenCalledTimes(2))
  })
})

describe('useExportarReporteUnidad', () => {
  it('éxito: idle → loading → success; guarda el blob con el nombre del servidor', async () => {
    const { wrapper } = setup()
    const blob = new Blob(['x'])
    let resolver!: (v: { blob: Blob; nombreArchivo: string }) => void
    vi.mocked(descargarReporteUnidadXlsx).mockReturnValue(
      new Promise((r) => {
        resolver = r
      }),
    )
    const { result } = renderHook(() => useExportarReporteUnidad('inventario'), {
      wrapper,
    })
    expect(result.current.status).toEqual({ estado: 'idle' })

    act(() => result.current.exportar(3))
    await waitFor(() =>
      expect(result.current.status).toEqual({
        estado: 'loading',
        tipo: 'inventario',
      }),
    )
    expect(result.current.isPending).toBe(true)
    expect(descargarReporteUnidadXlsx).toHaveBeenCalledWith('inventario', 3)
    expect(guardarBlob).not.toHaveBeenCalled()

    await act(async () =>
      resolver({ blob, nombreArchivo: 'acta-inventario-unidad-3-2026-10-28.xlsx' }),
    )
    await waitFor(() =>
      expect(result.current.status).toEqual({
        estado: 'success',
        tipo: 'inventario',
        nombreArchivo: 'acta-inventario-unidad-3-2026-10-28.xlsx',
      }),
    )
    expect(guardarBlob).toHaveBeenCalledWith(
      blob,
      'acta-inventario-unidad-3-2026-10-28.xlsx',
    )
  })

  it('REF descarga el acta de referencia', async () => {
    const { wrapper } = setup()
    vi.mocked(descargarReporteUnidadXlsx).mockResolvedValue({
      blob: new Blob(['x']),
      nombreArchivo: 'a.xlsx',
    })
    const { result } = renderHook(() => useExportarReporteUnidad('referencia'), {
      wrapper,
    })
    act(() => result.current.exportar(8))
    await waitFor(() => expect(result.current.status.estado).toBe('success'))
    expect(descargarReporteUnidadXlsx).toHaveBeenCalledWith('referencia', 8)
    expect(result.current.status).toMatchObject({ tipo: 'referencia' })
  })

  it.each([
    [404, 'No hay líneas para el reporte indicado', 'BUSINESS_RULE_VIOLATION'],
    [422, 'El reporte excede el límite de líneas permitido (1000)', 'BUSINESS_RULE_VIOLATION'],
    [403, 'El actor no tiene acceso a esta unidad', 'AUTHORIZATION_FAILED'],
  ])(
    'error %i: estado error con httpStatus, detalle y code; no guarda archivo',
    async (httpStatus, detalle, code) => {
      const { wrapper } = setup()
      vi.mocked(descargarReporteUnidadXlsx).mockRejectedValue(
        new ErrorDescargaReporte(httpStatus, detalle, code),
      )
      const { result } = renderHook(() => useExportarReporteUnidad('inventario'), {
        wrapper,
      })
      act(() => result.current.exportar(1))
      await waitFor(() => expect(result.current.status.estado).toBe('error'))
      expect(result.current.status).toEqual({
        estado: 'error',
        tipo: 'inventario',
        httpStatus,
        detalle,
        code,
      })
      expect(guardarBlob).not.toHaveBeenCalled()
    },
  )

  it('error sin respuesta (red): httpStatus indefinido', async () => {
    const { wrapper } = setup()
    vi.mocked(descargarReporteUnidadXlsx).mockRejectedValue(
      new Error('Network Error'),
    )
    const { result } = renderHook(() => useExportarReporteUnidad('referencia'), {
      wrapper,
    })
    act(() => result.current.exportar(1))
    await waitFor(() => expect(result.current.status.estado).toBe('error'))
    expect(result.current.status).toMatchObject({
      estado: 'error',
      tipo: 'referencia',
      httpStatus: undefined,
    })
  })

  it('reinicio al cambiar de Unidad: reiniciar vuelve a idle y no actúa con una descarga en curso', async () => {
    const { wrapper } = setup()
    vi.mocked(descargarReporteUnidadXlsx).mockRejectedValueOnce(
      new ErrorDescargaReporte(404),
    )
    const { result } = renderHook(() => useExportarReporteUnidad('inventario'), {
      wrapper,
    })
    act(() => result.current.exportar(1))
    await waitFor(() => expect(result.current.status.estado).toBe('error'))

    // Cambio de Unidad: el resultado de la anterior se descarta.
    act(() => result.current.reiniciar())
    expect(result.current.status).toEqual({ estado: 'idle' })

    let resolver!: (v: { blob: Blob; nombreArchivo: string }) => void
    vi.mocked(descargarReporteUnidadXlsx).mockReturnValueOnce(
      new Promise((r) => {
        resolver = r
      }),
    )
    act(() => result.current.exportar(2))
    await waitFor(() => expect(result.current.status.estado).toBe('loading'))
    act(() => result.current.reiniciar())
    expect(result.current.status.estado).toBe('loading')
    await act(async () =>
      resolver({ blob: new Blob(['x']), nombreArchivo: 'a.xlsx' }),
    )
    await waitFor(() => expect(result.current.status.estado).toBe('success'))
  })

  it('INV y REF son estados independientes (la sección combina isPending)', async () => {
    const { wrapper } = setup()
    let resolver!: (v: { blob: Blob; nombreArchivo: string }) => void
    vi.mocked(descargarReporteUnidadXlsx).mockReturnValueOnce(
      new Promise((r) => {
        resolver = r
      }),
    )
    const { result } = renderHook(
      () => ({
        inv: useExportarReporteUnidad('inventario'),
        ref: useExportarReporteUnidad('referencia'),
      }),
      { wrapper },
    )
    act(() => result.current.inv.exportar(1))
    await waitFor(() => expect(result.current.inv.isPending).toBe(true))
    expect(result.current.ref.isPending).toBe(false)
    expect(result.current.ref.status).toEqual({ estado: 'idle' })
    await act(async () =>
      resolver({ blob: new Blob(['x']), nombreArchivo: 'a.xlsx' }),
    )
    await waitFor(() => expect(result.current.inv.isPending).toBe(false))
  })
})
