import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import { AuthContext, type AuthContextValue, type SessionUser } from '../../auth/authContext'
import { PERMISOS_POR_ROL } from '../../test/permisosPorRol'
import MainLayout from '../MainLayout'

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
          <button onClick={() => ir?.({ page: 'auditoria' })}>forzar-auditoria</button>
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
vi.mock('../../pages/Auditoria', () => ({ default: () => <div>Página Auditoría</div> }))
// S02 T11: la campana del encabezado consulta GET /notificaciones; aquí no se
// prueba la campana (ver NotificationBell.test.tsx), solo se evita la red.
vi.mock('../../services/notificaciones', () => ({
  listarNotificaciones: vi.fn().mockResolvedValue({ total: 0, items: [] }),
  marcarNotificacionLeida: vi.fn(),
  borrarNotificacion: vi.fn(),
}))

function conQueryClient(ui: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return <QueryClientProvider client={client}>{ui}</QueryClientProvider>
}

type Rol = keyof typeof PERMISOS_POR_ROL

function usuario(rol: Rol, extra: Partial<SessionUser> = {}): SessionUser {
  return {
    account: { id: `acc-${rol}`, login: `u.${rol}`, display_name: `Persona ${rol}` },
    role: rol,
    organization:
      rol === 'PA' ? null : { id: 'org-1', slug: 'dms', display_name: 'DMS Telecom SA' },
    permissions: [...PERMISOS_POR_ROL[rol]],
    mfa_enrolled: false,
    ...extra,
  }
}

function montar(user: SessionUser | null, logout = vi.fn().mockResolvedValue(undefined)) {
  const valor: AuthContextValue = {
    status: 'authenticated',
    user,
    notice: null,
    login: vi.fn(),
    logout,
    retry: vi.fn(),
  }
  return render(
    conQueryClient(
      <AuthContext.Provider value={valor}>
        <MainLayout />
      </AuthContext.Provider>,
    ),
  )
}

const nav = () => screen.getByRole('navigation', { name: 'Navegación principal' })
const entradas = () =>
  within(nav())
    .queryAllByRole('button')
    .map((b) => b.getAttribute('title'))

describe('MainLayout — encabezado de contexto (AC-UI-002.1)', () => {
  it('muestra organización (solo lectura), usuario y rol desde el estado del servidor', async () => {
    montar(usuario('OA'))
    const org = screen.getByRole('group', { name: 'Organización' })
    expect(org).toHaveTextContent('DMS Telecom SA')
    expect(within(org).queryByRole('button')).not.toBeInTheDocument()
    expect(within(org).queryByRole('combobox')).not.toBeInTheDocument()
    const quien = screen.getByRole('group', { name: 'Usuario' })
    expect(quien).toHaveTextContent('Persona OA')
    expect(quien).toHaveTextContent('Administrador')
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(document.querySelector('select')).toBeNull()
  })

  it('el Administrador de Plataforma no tiene organización: no se muestra indicador', () => {
    montar(usuario('PA'))
    expect(screen.queryByRole('group', { name: 'Organización' })).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent(
      'Administrador de Plataforma',
    )
  })

  it.each([
    ['SZ', 'Supervisor Zonal'],
    ['TC', 'Técnico Cuadrilla'],
  ] as const)('rol %s se muestra con su etiqueta oficial', (rol, etiqueta) => {
    montar(usuario(rol))
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent(etiqueta)
  })

  it('el cierre de sesión de T27 sigue disponible', async () => {
    const logout = vi.fn().mockResolvedValue(undefined)
    montar(usuario('OA'), logout)
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
    expect(logout).toHaveBeenCalledTimes(1)
  })
})

describe('MainLayout — navegación por rol (AC-UI-004.1)', () => {
  it('Administrador: seis pantallas operativas y «Configuración» con Usuarios y Permisos', () => {
    montar(usuario('OA'))
    expect(entradas()).toEqual([
      'Sección General',
      'Inventario FO',
      'Inventario por Unidad',
      'Transferencias',
      'Reportes',
      'Auditoría',
      'Usuarios',
      'Permisos',
    ])
    const grupo = within(nav()).getByRole('group', { name: 'Configuración' })
    expect(within(grupo).getAllByRole('button')).toHaveLength(2)
    // La gestión de catálogo NO se reubica bajo Configuración.
    expect(within(nav()).queryByText(/cat[aá]logo/i)).not.toBeInTheDocument()
    expect(within(nav()).queryByText('Panel de plataforma')).not.toBeInTheDocument()
    expect(screen.getByText('Página Sección General')).toBeInTheDocument()
  })

  it('Administrador de Plataforma: solo el panel de plataforma, sin pantallas operativas', () => {
    montar(usuario('PA'))
    expect(entradas()).toEqual(['Panel de plataforma'])
    expect(screen.queryByText('Página Sección General')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Panel de plataforma' })).toBeInTheDocument()
    expect(screen.queryByPlaceholderText(/Buscar materiales/)).not.toBeInTheDocument()
  })

  it.each(['SZ', 'TC'] as const)(
    '%s: sin Sección General, FO, Transferencias, Auditoría, Usuarios ni Permisos; aterriza en Unidad',
    (rol) => {
      montar(usuario(rol))
      expect(entradas()).toEqual(['Inventario por Unidad', 'Reportes'])
      expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
      expect(screen.queryByRole('group', { name: 'Configuración' })).not.toBeInTheDocument()
      expect(screen.queryByPlaceholderText(/Buscar materiales/)).not.toBeInTheDocument()
    },
  )

  it('Administrador: navegar a Usuarios y Permisos muestra su pantalla y migas', async () => {
    const user = userEvent.setup()
    montar(usuario('OA'))
    await user.click(within(nav()).getByRole('button', { name: 'Usuarios' }))
    expect(await screen.findByRole('heading', { name: 'Usuarios' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Ruta actual' })).toHaveTextContent(
      'Configuración / Usuarios',
    )
    expect(within(nav()).getByRole('button', { name: 'Usuarios' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    await user.click(within(nav()).getByRole('button', { name: 'Permisos' }))
    expect(await screen.findByRole('heading', { name: 'Permisos' })).toBeInTheDocument()
  })

  it('permisos configurados: una cuenta SZ con inv_fo.ver ve Inventario FO', async () => {
    montar(usuario('SZ', { permissions: [...PERMISOS_POR_ROL.SZ, 'inv_fo.ver'] }))
    expect(entradas()).toEqual(['Inventario FO', 'Inventario por Unidad', 'Reportes'])
    expect(await screen.findByText('Página Inventario FO')).toBeInTheDocument()
  })

  it('cuenta sin ningún permiso: mensaje determinista y sin entradas', () => {
    montar(usuario('TC', { permissions: [] }))
    expect(entradas()).toEqual([])
    expect(screen.getByRole('status')).toHaveTextContent('no tiene pantallas habilitadas')
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).toBeInTheDocument()
  })
})

describe('MainLayout — navegación denegada y estado de sesión', () => {
  it('un destino no permitido por contexto de navegación se ignora; uno permitido navega', async () => {
    const user = userEvent.setup()
    montar(usuario('TC'))
    await screen.findByText('Página Inventario por Unidad')
    await user.click(screen.getByRole('button', { name: 'forzar-usuarios' }))
    await user.click(screen.getByRole('button', { name: 'forzar-auditoria' }))
    // Sigue en la misma pantalla: ni Usuarios ni Auditoría se montaron.
    expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Usuarios' })).not.toBeInTheDocument()
    expect(screen.queryByText('Página Auditoría')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'ir-reportes' }))
    expect(await screen.findByText('Página Reportes')).toBeInTheDocument()
  })

  it('el cambio de cuenta reconstruye la navegación con los permisos de la nueva sesión', () => {
    const base: Omit<AuthContextValue, 'user'> = {
      status: 'authenticated',
      notice: null,
      login: vi.fn(),
      logout: vi.fn(),
      retry: vi.fn(),
    }
    const { unmount } = render(
      conQueryClient(
        <AuthContext.Provider value={{ ...base, user: usuario('OA') }}>
          <MainLayout />
        </AuthContext.Provider>,
      ),
    )
    expect(entradas()).toContain('Usuarios')
    unmount()
    render(
      conQueryClient(
        <AuthContext.Provider value={{ ...base, user: usuario('TC') }}>
          <MainLayout />
        </AuthContext.Provider>,
      ),
    )
    expect(entradas()).not.toContain('Usuarios')
    expect(screen.queryByText('DMS Telecom SA')).toBeInTheDocument() // organización del TC
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent('Persona TC')
    expect(screen.getByRole('group', { name: 'Usuario' })).not.toHaveTextContent('Persona OA')
  })
})
