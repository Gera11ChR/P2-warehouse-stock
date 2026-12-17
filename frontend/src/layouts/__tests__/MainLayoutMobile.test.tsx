import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import { AuthContext, type AuthContextValue, type SessionUser } from '../../auth/authContext'
import { PERMISOS_POR_ROL } from '../../test/permisosPorRol'
import { installMatchMedia } from '../../test/matchMedia'
import MainLayout from '../MainLayout'

// mobile-responsive T05 (REQ-NAV-001, REQ-HDR-001, REQ-DTP-001): cajón de
// navegación móvil y encabezado de dos filas. Mismos dobles que
// MainLayout.test.tsx; el viewport se controla con `installMatchMedia`.

vi.mock('../../pages/SeccionGeneral', () => ({ default: () => <div>Página Sección General</div> }))
vi.mock('../../pages/FibraOptica', () => ({ default: () => <div>Página Inventario FO</div> }))
vi.mock('../../pages/InventarioPorEquipos', async () => {
  const { useAppNavigation } = await import('../../hooks/useAppNavigation')
  return {
    default: function PaginaUnidad() {
      const ir = useAppNavigation()
      return (
        <div>
          Página Inventario por Unidad
          <button onClick={() => ir?.({ page: 'usuarios' })}>forzar-usuarios</button>
          <button onClick={() => ir?.({ page: 'reportes' })}>ir-reportes</button>
        </div>
      )
    },
  }
})
vi.mock('../../pages/Transferencias', () => ({ default: () => <div>Página Transferencias</div> }))
vi.mock('../../pages/Reportes', () => ({ default: () => <div>Página Reportes</div> }))
vi.mock('../../pages/Plataforma', () => ({ default: () => <h1>Panel de plataforma</h1> }))
vi.mock('../../pages/Usuarios', () => ({ default: () => <h1>Usuarios</h1> }))
vi.mock('../../pages/Permisos', () => ({ default: () => <h1>Permisos</h1> }))
vi.mock('../../pages/GestionCatalogo', () => ({ default: () => <h1>Gestión de catálogo</h1> }))
vi.mock('../../pages/Auditoria', () => ({ default: () => <div>Página Auditoría</div> }))
vi.mock('../../pages/Metricas', () => ({ default: () => <h1>Página Métricas</h1> }))
vi.mock('../../services/notificaciones', () => ({
  listarNotificaciones: vi.fn().mockResolvedValue({ total: 0, items: [] }),
  marcarNotificacionLeida: vi.fn(),
  borrarNotificacion: vi.fn(),
}))

type Rol = keyof typeof PERMISOS_POR_ROL

function usuario(rol: Rol): SessionUser {
  return {
    account: { id: `acc-${rol}`, login: `u.${rol}`, display_name: `Persona ${rol}` },
    role: rol,
    organization:
      rol === 'PA' ? null : { id: 'org-1', slug: 'dms', display_name: 'DMS Telecom SA' },
    permissions: [...PERMISOS_POR_ROL[rol]],
    mfa_enrolled: false,
  }
}

function conQueryClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return <QueryClientProvider client={client}>{ui}</QueryClientProvider>
}

function montar(user: SessionUser) {
  const valor: AuthContextValue = {
    status: 'authenticated',
    user,
    notice: null,
    login: vi.fn(),
    logout: vi.fn().mockResolvedValue(undefined),
    retry: vi.fn(),
    completarMfa: vi.fn(),
    cancelarMfa: vi.fn(),
  }
  return render(
    conQueryClient(
      <AuthContext.Provider value={valor}>
        <MainLayout />
      </AuthContext.Provider>,
    ),
  )
}

let viewport: ReturnType<typeof installMatchMedia> | null = null
function viewportMovil(esMovil: boolean) {
  viewport = installMatchMedia(esMovil)
  return viewport
}

afterEach(() => {
  viewport?.restore()
  viewport = null
})

const disparador = () => screen.getByRole('button', { name: 'Abrir menú de navegación' })
const consultarDisparador = () =>
  screen.queryByRole('button', { name: 'Abrir menú de navegación' })
const navPrincipal = () => screen.getByRole('navigation', { name: 'Navegación principal' })
const cajon = () => screen.queryByRole('dialog', { name: 'Menú de navegación' })
const fondo = (container: HTMLElement) => container.querySelector('div.fixed.inset-0')

describe('MainLayout móvil — abrir, navegar y cerrar (NAV-001.1)', () => {
  it('el disparador abre el cajón y navegar a un destino lo cierra', async () => {
    viewportMovil(true)
    const user = userEvent.setup()
    const { container } = montar(usuario('OA'))

    const boton = disparador()
    expect(boton).toHaveAttribute('aria-expanded', 'false')
    expect(boton).toHaveAttribute('aria-controls', 'menu-principal')
    expect(cajon()).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()

    await user.click(boton)
    expect(boton).toHaveAttribute('aria-expanded', 'true')
    const dialogo = cajon()
    expect(dialogo).toHaveAttribute('id', 'menu-principal')
    expect(dialogo).toHaveAttribute('aria-modal', 'true')
    // El cajón reutiliza la única <nav> «Navegación principal».
    expect(screen.getAllByRole('navigation', { name: 'Navegación principal' })).toHaveLength(1)
    expect(dialogo).toContainElement(navPrincipal())
    // Foco inicial en «Cerrar menú», fuera de la <nav>.
    const cerrar = screen.getByRole('button', { name: 'Cerrar menú' })
    expect(cerrar).toHaveFocus()
    expect(navPrincipal()).not.toContainElement(cerrar)
    expect(fondo(container)).not.toBeNull()

    await user.click(within(navPrincipal()).getByRole('button', { name: 'Transferencias' }))
    expect(await screen.findByText('Página Transferencias')).toBeInTheDocument()
    expect(boton).toHaveAttribute('aria-expanded', 'false')
    expect(cajon()).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()
    expect(within(navPrincipal()).getByRole('button', { name: 'Transferencias' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('la navegación por contexto también cierra el cajón; un destino denegado no', async () => {
    viewportMovil(true)
    const user = userEvent.setup()
    montar(usuario('TC'))
    await screen.findByText('Página Inventario por Unidad')

    await user.click(disparador())
    expect(disparador()).toHaveAttribute('aria-expanded', 'true')
    // Destino no permitido: se ignora y el cajón sigue abierto.
    await user.click(screen.getByRole('button', { name: 'forzar-usuarios' }))
    expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
    expect(disparador()).toHaveAttribute('aria-expanded', 'true')

    await user.click(screen.getByRole('button', { name: 'ir-reportes' }))
    expect(await screen.findByText('Página Reportes')).toBeInTheDocument()
    expect(disparador()).toHaveAttribute('aria-expanded', 'false')
    expect(cajon()).not.toBeInTheDocument()
  })
})

describe('MainLayout móvil — Escape, fondo y foco (NAV-001.2)', () => {
  it('Escape cierra el cajón y el foco vuelve al disparador', async () => {
    viewportMovil(true)
    const user = userEvent.setup()
    const { container } = montar(usuario('OA'))

    await user.click(disparador())
    expect(cajon()).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(cajon()).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()
    expect(disparador()).toHaveAttribute('aria-expanded', 'false')
    expect(disparador()).toHaveFocus()
  })

  it('pulsar el fondo cierra el cajón y el foco vuelve al disparador', async () => {
    viewportMovil(true)
    const user = userEvent.setup()
    const { container } = montar(usuario('OA'))

    await user.click(disparador())
    const capa = fondo(container)
    expect(capa).toHaveAttribute('aria-hidden', 'true')
    await user.click(capa as HTMLElement)
    expect(cajon()).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()
    expect(disparador()).toHaveFocus()
  })

  it('«Cerrar menú» cierra el cajón y Tab queda atrapado dentro', async () => {
    viewportMovil(true)
    const user = userEvent.setup()
    montar(usuario('OA'))

    await user.click(disparador())
    const cerrar = screen.getByRole('button', { name: 'Cerrar menú' })
    expect(cerrar).toHaveFocus()
    // Shift+Tab desde el primer control salta al último del cajón.
    await user.tab({ shift: true })
    const ultimo = within(navPrincipal()).getAllByRole('button').at(-1)
    expect(ultimo).toHaveFocus()
    await user.tab()
    expect(cerrar).toHaveFocus()

    await user.click(cerrar)
    expect(cajon()).not.toBeInTheDocument()
    expect(disparador()).toHaveFocus()
  })
})

describe('MainLayout escritorio y cruce de breakpoint (NAV-001.3, DTP-001.1)', () => {
  it('en escritorio no hay disparador, botón de cierre ni fondo; una sola nav principal', () => {
    viewportMovil(false)
    const { container } = montar(usuario('OA'))

    expect(consultarDisparador()).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cerrar menú' })).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()
    expect(cajon()).not.toBeInTheDocument()
    expect(screen.getAllByRole('navigation', { name: 'Navegación principal' })).toHaveLength(1)
    const aside = container.querySelector('aside')
    expect(aside).not.toHaveAttribute('id')
    expect(aside).not.toHaveAttribute('role')
    expect(container.querySelector('[inert]')).toBeNull()
    // Encabezado de escritorio: búsqueda con atajo y cierre de sesión.
    expect(screen.getByPlaceholderText('Buscar materiales, SKU o descripción...')).toBeInTheDocument()
    expect(screen.getByText('Ctrl + K')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).toBeInTheDocument()
  })

  it('sin matchMedia (jsdom) se comporta como escritorio', () => {
    montar(usuario('OA'))
    expect(consultarDisparador()).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cerrar menú' })).not.toBeInTheDocument()
  })

  it('pasar a escritorio con el cajón abierto lo retira; al volver a móvil empieza cerrado', async () => {
    const vp = viewportMovil(true)
    const user = userEvent.setup()
    const { container } = montar(usuario('OA'))

    await user.click(disparador())
    expect(cajon()).toBeInTheDocument()

    act(() => vp.setIsMobile(false))
    expect(consultarDisparador()).not.toBeInTheDocument()
    expect(cajon()).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()
    expect(screen.queryByRole('button', { name: 'Cerrar menú' })).not.toBeInTheDocument()
    expect(container.querySelector('[inert]')).toBeNull()

    act(() => vp.setIsMobile(true))
    expect(disparador()).toHaveAttribute('aria-expanded', 'false')
    expect(cajon()).not.toBeInTheDocument()
    expect(fondo(container)).toBeNull()
  })
})

describe('MainLayout móvil — encabezado (HDR-001.1)', () => {
  it('muestra disparador, organización, migas, búsqueda y cierre de sesión', () => {
    viewportMovil(true)
    montar(usuario('OA'))

    const encabezado = screen.getByRole('banner')
    expect(encabezado.firstElementChild).toBe(disparador())
    expect(within(encabezado).getByRole('group', { name: 'Organización' })).toHaveTextContent(
      'DMS Telecom SA',
    )
    expect(screen.getByRole('navigation', { name: 'Ruta actual' })).toHaveTextContent(
      'Sección General',
    )
    expect(
      within(encabezado).getByPlaceholderText('Buscar materiales, SKU o descripción...'),
    ).toBeInTheDocument()
    expect(within(encabezado).getByRole('button', { name: 'Cerrar sesión' })).toBeInTheDocument()
    expect(within(encabezado).getByRole('group', { name: 'Usuario' })).toHaveTextContent(
      'Persona OA',
    )
  })

  it('sin permiso de búsqueda no hay campo de búsqueda; el menú sigue disponible', () => {
    viewportMovil(true)
    montar(usuario('PA'))

    expect(disparador()).toBeInTheDocument()
    expect(
      screen.queryByPlaceholderText('Buscar materiales, SKU o descripción...'),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Organización' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).toBeInTheDocument()
  })
})
