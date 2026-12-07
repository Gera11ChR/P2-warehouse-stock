import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { renderHook, waitFor } from '@testing-library/react'
import {
  QueryClient,
  QueryClientProvider,
  focusManager,
} from '@tanstack/react-query'
import type { ReactNode } from 'react'
import {
  NOTIFICACIONES_REFETCH_MS,
  notificacionesQueryOptions,
  useNotificaciones,
} from '../useNotificaciones'
import { invalidarTrasConfirmarMovimiento, queryKeys } from '../queryKeys'
import { listarNotificaciones } from '../../services/notificaciones'

// S02 T11 — refresco de la campana (REQ-NOTIF-012, AC-NOTIF-012.1):
// al cargar, cada 60 s, al recuperar el foco y tras la confirmación propia.

vi.mock('../../services/notificaciones', () => ({
  listarNotificaciones: vi.fn(),
  marcarNotificacionLeida: vi.fn(),
  borrarNotificacion: vi.fn(),
}))

/** Mismos valores globales que `main.tsx` (foco desactivado, staleTime 30 s). */
function clienteComoApp() {
  return new QueryClient({
    defaultOptions: {
      queries: { refetchOnWindowFocus: false, retry: false, staleTime: 30000 },
    },
  })
}

function envoltorio(client: QueryClient) {
  return function Envoltorio({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>
  }
}

const llamadas = () => vi.mocked(listarNotificaciones).mock.calls.length

beforeEach(() => {
  vi.mocked(listarNotificaciones).mockResolvedValue({ total: 0, items: [] })
})
afterEach(() => {
  vi.useRealTimers()
  focusManager.setFocused(undefined)
  vi.clearAllMocks()
})

describe('useNotificaciones — configuración de refresco', () => {
  it('clave ["notificaciones"], intervalo 60 000 ms y foco activado', () => {
    expect(NOTIFICACIONES_REFETCH_MS).toBe(60_000)
    expect(notificacionesQueryOptions.queryKey).toEqual(['notificaciones'])
    expect(notificacionesQueryOptions.queryKey).toEqual(queryKeys.notificaciones())
    expect(notificacionesQueryOptions.refetchInterval).toBe(60_000)
    expect(notificacionesQueryOptions.refetchOnWindowFocus).toBe(true)
    expect(notificacionesQueryOptions.staleTime).toBe(0)
  })

  it('carga al montar y vuelve a consultar cada 60 s sin recargar la página', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const client = clienteComoApp()
    renderHook(() => useNotificaciones(), { wrapper: envoltorio(client) })
    await waitFor(() => expect(llamadas()).toBe(1))

    await vi.advanceTimersByTimeAsync(59_000)
    expect(llamadas()).toBe(1)
    await vi.advanceTimersByTimeAsync(1_500)
    await waitFor(() => expect(llamadas()).toBe(2))
  })

  it('vuelve a consultar al recuperar el foco aunque la app lo desactive por defecto', async () => {
    const client = clienteComoApp()
    const { result } = renderHook(() => useNotificaciones(), {
      wrapper: envoltorio(client),
    })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(llamadas()).toBe(1)

    focusManager.setFocused(false)
    focusManager.setFocused(true)
    await waitFor(() => expect(llamadas()).toBe(2))
  })
})

describe('invalidación tras la confirmación propia de un movimiento', () => {
  it.each(['TEAMS', 'DEVOL', null] as const)(
    'confirmar (%s) invalida la clave de la campana',
    async (tipo) => {
      const client = new QueryClient()
      const spy = vi.spyOn(client, 'invalidateQueries')
      await invalidarTrasConfirmarMovimiento(client, tipo)
      expect(spy.mock.calls.map(([f]) => f?.queryKey)).toContainEqual([
        'notificaciones',
      ])
    },
  )

  it('una campana montada se recarga tras confirmar una transferencia propia', async () => {
    const client = clienteComoApp()
    const { result } = renderHook(() => useNotificaciones(), {
      wrapper: envoltorio(client),
    })
    await waitFor(() => expect(result.current.isSuccess).toBe(true))
    expect(llamadas()).toBe(1)

    await invalidarTrasConfirmarMovimiento(client, 'TEAMS')
    await waitFor(() => expect(llamadas()).toBe(2))
  })
})
