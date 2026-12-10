import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useFolio, useFolios } from '../useFolios'
import { listarFolios, obtenerFolio } from '../../services/folios'
import { invalidarFolios, queryKeys } from '../queryKeys'

vi.mock('../../services/folios', () => ({
  listarFolios: vi.fn(),
  obtenerFolio: vi.fn(),
}))

function setup() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { queryClient, wrapper }
}

beforeEach(() => vi.clearAllMocks())

describe('useFolios / useFolio', () => {
  it('no disparan sin Unidad ni folio', () => {
    const { wrapper } = setup()
    renderHook(() => useFolios(null), { wrapper })
    renderHook(() => useFolio(4, null), { wrapper })
    renderHook(() => useFolio(null, 3), { wrapper })
    expect(listarFolios).not.toHaveBeenCalled()
    expect(obtenerFolio).not.toHaveBeenCalled()
  })

  it('leen la lista y el detalle de la Unidad', async () => {
    const { wrapper } = setup()
    vi.mocked(listarFolios).mockResolvedValue([])
    vi.mocked(obtenerFolio).mockRejectedValue(new Error('404'))
    const lista = renderHook(() => useFolios(4), { wrapper })
    await waitFor(() => expect(lista.result.current.isSuccess).toBe(true))
    expect(listarFolios).toHaveBeenCalledWith(4)
    const det = renderHook(() => useFolio(4, 88), { wrapper })
    await waitFor(() => expect(det.result.current.isError).toBe(true)) // fail-closed
    expect(obtenerFolio).toHaveBeenCalledWith(4, 88)
  })

  it('invalidar los folios de la Unidad recarga lista y detalle (clave anidada)', async () => {
    const { queryClient, wrapper } = setup()
    vi.mocked(listarFolios).mockResolvedValue([])
    vi.mocked(obtenerFolio).mockResolvedValue({} as never)
    renderHook(() => useFolios(4), { wrapper })
    renderHook(() => useFolio(4, 88), { wrapper })
    await waitFor(() => expect(obtenerFolio).toHaveBeenCalledTimes(1))
    await invalidarFolios(queryClient, 4)
    await waitFor(() => expect(listarFolios).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(obtenerFolio).toHaveBeenCalledTimes(2))
    expect(queryKeys.folio(4, 88)).toEqual(['folios', 4, 88])
  })
})
