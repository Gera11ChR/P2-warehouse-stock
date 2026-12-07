import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import Header from '../Header'
import NotificationBell from '../NotificationBell'
import {
  borrarNotificacion,
  listarNotificaciones,
  marcarNotificacionLeida,
} from '../../services/notificaciones'
import type { Notificacion, Notificaciones } from '../../schemas/notificacion'

// S02 T11 — campana de notificaciones (AC-NOTIF-011.1, REQ-NOTIF-011).
// El servicio se sustituye: la campana pinta exactamente lo que devuelve el
// servidor y sus acciones solo envían la petición y recargan.

vi.mock('../../services/notificaciones', () => ({
  listarNotificaciones: vi.fn(),
  marcarNotificacionLeida: vi.fn(),
  borrarNotificacion: vi.fn(),
}))

const hace = (minutos: number) =>
  new Date(Date.now() - minutos * 60_000).toISOString()

function aviso(extra: Partial<Notificacion> & Pick<Notificacion, 'id'>): Notificacion {
  return {
    tipo: 'STOCK_CRITICO',
    origen: 'Sección A',
    descripcion: 'Cable 12 hilos',
    cancelada: false,
    emitida_en: hace(5),
    leida: false,
    ...extra,
  }
}

/** AC-NOTIF-011.1: dos avisos de stock crítico y uno de transferencia, uno leído. */
const ESCENARIO: Notificaciones = {
  total: 3,
  items: [
    aviso({ id: 's-1', origen: 'Sección A', descripcion: 'Cable 12 hilos' }),
    aviso({ id: 's-2', origen: 'Inventario FO', descripcion: 'Conector SC', leida: true }),
    aviso({
      id: 't-7',
      tipo: 'TRANSFERENCIA',
      origen: 'Unidad 05',
      descripcion: null,
      cancelada: true,
    }),
  ],
}

function montar(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return {
    client,
    ...render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>),
  }
}

const campana = () => screen.getByRole('button', { name: /^Notificaciones/ })

async function abrir() {
  const user = userEvent.setup()
  await user.click(campana())
  return { user, panel: await screen.findByRole('dialog', { name: 'Centro de Alertas' }) }
}

beforeEach(() => {
  vi.mocked(listarNotificaciones).mockResolvedValue(ESCENARIO)
  vi.mocked(marcarNotificacionLeida).mockResolvedValue(
    aviso({ id: 's-1', leida: true }),
  )
  vi.mocked(borrarNotificacion).mockResolvedValue(undefined)
})
afterEach(() => vi.clearAllMocks())

describe('Header — visibilidad de la campana (REQ-NOTIF-011)', () => {
  it('con organización: la campana aparece a la izquierda del menú de usuario', async () => {
    montar(
      <Header
        breadcrumb="Sección General"
        onSearch={vi.fn()}
        organizationName="DMS Telecom SA"
        userLabel="Operador Uno"
        onLogout={vi.fn()}
      />,
    )
    const boton = campana()
    const usuario = screen.getByRole('group', { name: 'Usuario' })
    expect(
      boton.compareDocumentPosition(usuario) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    await waitFor(() => expect(listarNotificaciones).toHaveBeenCalled())
  })

  it('sin organización (Administrador de Plataforma): no hay campana ni consulta', () => {
    montar(
      <Header
        breadcrumb="Panel"
        onSearch={vi.fn()}
        organizationName={null}
        userLabel="Admin Plataforma"
        onLogout={vi.fn()}
      />,
    )
    expect(screen.queryByRole('button', { name: /^Notificaciones/ })).not.toBeInTheDocument()
    expect(listarNotificaciones).not.toHaveBeenCalled()
  })
})

describe('NotificationBell — contador y Centro de Alertas (AC-NOTIF-011.1)', () => {
  it('el contador muestra `total` y el popover lista los tres avisos; borrar solo en el leído', async () => {
    montar(<NotificationBell />)
    expect(await screen.findByTestId('contador-notificaciones')).toHaveTextContent('3')
    expect(campana()).toHaveAccessibleName('Notificaciones (3)')

    const { panel } = await abrir()
    expect(within(panel).getByRole('heading', { name: 'Centro de Alertas' })).toBeInTheDocument()
    const items = within(panel).getAllByTestId('notificacion-item')
    expect(items).toHaveLength(3)

    // Avisos de stock: «<origen>: <descripción>».
    expect(items[0]).toHaveTextContent('Sección A: Cable 12 hilos')
    expect(items[1]).toHaveTextContent('Inventario FO: Conector SC')
    // Aviso de transferencia cancelada: «Transferencia a <Unidad>» + chip.
    expect(items[2]).toHaveTextContent('Transferencia a Unidad 05')
    expect(within(items[2]).getByText('Cancelada')).toBeInTheDocument()
    expect(within(items[0]).queryByText('Cancelada')).not.toBeInTheDocument()

    // Tiempo relativo de emisión y marcador de no leída.
    expect(items[0].querySelector('time')).toHaveTextContent(/hace 5 minutos/)
    expect(within(items[0]).getByTestId('marcador-no-leida')).toBeInTheDocument()
    expect(within(items[1]).queryByTestId('marcador-no-leida')).not.toBeInTheDocument()

    // «Borrar notificación» deshabilitado hasta que el aviso esté leído.
    const borrar = (i: number) =>
      within(items[i]).getByRole('button', { name: 'Borrar notificación' })
    expect(borrar(0)).toBeDisabled()
    expect(borrar(1)).toBeEnabled()
    expect(borrar(2)).toBeDisabled()
    expect(borrar(1)).toHaveAttribute('title', 'Borrar notificación')

    // «Leída» solo en los avisos no leídos.
    expect(within(items[0]).getByRole('button', { name: 'Leída' })).toBeInTheDocument()
    expect(within(items[1]).queryByRole('button', { name: 'Leída' })).not.toBeInTheDocument()
  })

  it('un aviso de transferencia confirmada no lleva el chip «Cancelada»', async () => {
    vi.mocked(listarNotificaciones).mockResolvedValue({
      total: 1,
      items: [aviso({ id: 't-3', tipo: 'TRANSFERENCIA', origen: 'Unidad 09', descripcion: null })],
    })
    montar(<NotificationBell />)
    await screen.findByTestId('contador-notificaciones')
    const { panel } = await abrir()
    expect(panel).toHaveTextContent('Transferencia a Unidad 09')
    expect(within(panel).queryByText('Cancelada')).not.toBeInTheDocument()
  })

  it('el contador es `total` aunque la lista llegue recortada', async () => {
    vi.mocked(listarNotificaciones).mockResolvedValue({
      total: 57,
      items: [aviso({ id: 's-1' })],
    })
    montar(<NotificationBell />)
    expect(await screen.findByTestId('contador-notificaciones')).toHaveTextContent('57')
    const { panel } = await abrir()
    expect(within(panel).getAllByTestId('notificacion-item')).toHaveLength(1)
    expect(panel).toHaveTextContent('Mostrando 1 de 57')
  })

  it('estado vacío: «Sin notificaciones pendientes» y sin contador', async () => {
    vi.mocked(listarNotificaciones).mockResolvedValue({ total: 0, items: [] })
    montar(<NotificationBell />)
    await waitFor(() => expect(campana()).toHaveAccessibleName('Notificaciones (0)'))
    expect(screen.queryByTestId('contador-notificaciones')).not.toBeInTheDocument()
    const { panel } = await abrir()
    expect(panel).toHaveTextContent('Sin notificaciones pendientes')
    expect(within(panel).queryAllByTestId('notificacion-item')).toHaveLength(0)
  })

  it('«Leída» envía la acción del aviso y recarga la lista desde el servidor', async () => {
    montar(<NotificationBell />)
    await screen.findByTestId('contador-notificaciones')
    const { user, panel } = await abrir()
    const llamadasAntes = vi.mocked(listarNotificaciones).mock.calls.length
    const [primero] = within(panel).getAllByTestId('notificacion-item')
    await user.click(within(primero).getByRole('button', { name: 'Leída' }))
    await waitFor(() =>
      expect(vi.mocked(marcarNotificacionLeida).mock.calls[0]?.[0]).toBe('s-1'),
    )
    await waitFor(() =>
      expect(vi.mocked(listarNotificaciones).mock.calls.length).toBeGreaterThan(llamadasAntes),
    )
  })

  it('«Borrar notificación» sobre un aviso leído envía el borrado y recarga', async () => {
    montar(<NotificationBell />)
    await screen.findByTestId('contador-notificaciones')
    const { user, panel } = await abrir()
    const llamadasAntes = vi.mocked(listarNotificaciones).mock.calls.length
    const leido = within(panel).getAllByTestId('notificacion-item')[1]
    await user.click(within(leido).getByRole('button', { name: 'Borrar notificación' }))
    await waitFor(() =>
      expect(vi.mocked(borrarNotificacion).mock.calls[0]?.[0]).toBe('s-2'),
    )
    await waitFor(() =>
      expect(vi.mocked(listarNotificaciones).mock.calls.length).toBeGreaterThan(llamadasAntes),
    )
  })

  it('un botón de borrar deshabilitado no envía nada', async () => {
    montar(<NotificationBell />)
    await screen.findByTestId('contador-notificaciones')
    const { user, panel } = await abrir()
    const noLeido = within(panel).getAllByTestId('notificacion-item')[0]
    await user.click(within(noLeido).getByRole('button', { name: 'Borrar notificación' }))
    expect(borrarNotificacion).not.toHaveBeenCalled()
  })

  it('Escape cierra el Centro de Alertas', async () => {
    montar(<NotificationBell />)
    await screen.findByTestId('contador-notificaciones')
    const { user } = await abrir()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog', { name: 'Centro de Alertas' })).not.toBeInTheDocument()
  })
})
