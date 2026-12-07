import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Header from '../Header'

// S02 T11: con organización el encabezado monta la campana (GET
// /notificaciones); aquí no se prueba la campana, solo se evita la red.
vi.mock('../../services/notificaciones', () => ({
  listarNotificaciones: vi.fn().mockResolvedValue({ total: 0, items: [] }),
  marcarNotificacionLeida: vi.fn(),
  borrarNotificacion: vi.fn(),
}))

describe('Header — cierre de sesión (T27)', () => {
  it('sin onLogout no muestra el botón (compatibilidad con usos existentes)', () => {
    render(<Header breadcrumb="Sección General" onSearch={vi.fn()} />)
    expect(screen.queryByRole('button', { name: 'Cerrar sesión' })).not.toBeInTheDocument()
  })

  it('con onLogout muestra el nombre de la cuenta y dispara el cierre', async () => {
    const onLogout = vi.fn().mockResolvedValue(undefined)
    render(
      <Header
        breadcrumb="Sección General"
        onSearch={vi.fn()}
        userLabel="Operador Uno"
        onLogout={onLogout}
      />,
    )
    expect(screen.getByText('Operador Uno')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
    expect(onLogout).toHaveBeenCalledTimes(1)
  })
})

describe('Header — contexto de sesión (T28, AC-UI-002.1)', () => {
  it('muestra organización no interactiva, usuario y rol; sin selectores', () => {
    const { container } = render(
      <QueryClientProvider client={new QueryClient()}>
        <Header
          breadcrumb="Reportes"
          onSearch={vi.fn()}
          organizationName="DMS Telecom SA"
          userLabel="Operador Uno"
          roleLabel="Técnico Cuadrilla"
          onLogout={vi.fn()}
        />
      </QueryClientProvider>,
    )
    const org = screen.getByRole('group', { name: 'Organización' })
    expect(org).toHaveTextContent('DMS Telecom SA')
    expect(org.querySelector('button, select, input, a')).toBeNull()
    expect(container.querySelector('select')).toBeNull()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent('Técnico Cuadrilla')
    // Orden visual: organización (izquierda) antes del usuario (derecha).
    expect(
      org.compareDocumentPosition(screen.getByRole('group', { name: 'Usuario' })) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('sin organización no se renderiza indicador; showSearch=false oculta la búsqueda', () => {
    render(
      <Header
        breadcrumb="Panel"
        onSearch={vi.fn()}
        organizationName={null}
        userLabel="Admin Plataforma"
        showSearch={false}
      />,
    )
    expect(screen.queryByRole('group', { name: 'Organización' })).not.toBeInTheDocument()
    expect(screen.queryByPlaceholderText(/Buscar materiales/)).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Usuario' })).toBeInTheDocument()
  })
})
