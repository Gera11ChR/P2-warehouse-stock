import { beforeEach, describe, expect, it, vi } from 'vitest'
import { renderHook } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { useCerrarConsumo } from '../useCerrarConsumo'
import { cerrarConsumoDirecto } from '../../services/consumo'
import type { ConsumoDirectoPayload } from '../../types'

vi.mock('../../services/consumo', () => ({ cerrarConsumoDirecto: vi.fn() }))

const payload: ConsumoDirectoPayload = {
  items: [{ material_id: 1, cantidad_consumida: 2 }],
  clave_idempotencia: 'consumo-k',
}

function setup() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  )
  return { wrapper, claves: () => invalidate.mock.calls.map((c) => c[0]?.queryKey) }
}

beforeEach(() => vi.clearAllMocks())

describe('useCerrarConsumo', () => {
  it('éxito: envía el payload e invalida seguimientos, inventario del equipo, folios, actas de CONSUMO y auditoría', async () => {
    const { wrapper, claves } = setup()
    vi.mocked(cerrarConsumoDirecto).mockResolvedValue({
      folio: 'C-0001',
      folio_num: 1,
      acta_id: 5,
      seguimiento_id: 2,
      equipo_id: 4,
      fecha_cierre: '2026-12-09T10:00:00',
      materiales: [],
    })
    const { result } = renderHook(() => useCerrarConsumo(4), { wrapper })
    const r = await result.current.mutateAsync(payload)
    expect(r.acta_id).toBe(5)
    expect(cerrarConsumoDirecto).toHaveBeenCalledWith(4, payload)
    expect(claves()).toEqual(
      expect.arrayContaining([
        ['seguimientos', 4],
        ['equipo', 4],
        ['folios', 4],
        ['reportes', 'actas', 'consumo'],
        ['auditoria'],
      ]),
    )
  })

  it('error: se propaga sin invalidar nada (el estado persistido no cambió)', async () => {
    const { wrapper, claves } = setup()
    vi.mocked(cerrarConsumoDirecto).mockRejectedValue(new Error('409'))
    const { result } = renderHook(() => useCerrarConsumo(4), { wrapper })
    await expect(result.current.mutateAsync(payload)).rejects.toThrow('409')
    expect(claves()).toEqual([])
  })
})
