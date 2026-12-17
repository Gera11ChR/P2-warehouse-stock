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
          <button onClick={() => ir?.({ page: 'catalogo' })}>forzar-catalogo</button>
          <button onClick={() => ir?.({ page: 'reportes' })}>ir-reportes</button>
          <button onClick={() => ir?.({ page: 'metricas' })}>ir-metricas</button>
        </div>
      )
    },
  }
})
vi.mock('../../pages/Transferencias', () => ({ default: () => <div>Página Transferencias</div> }))
vi.mock('../../pages/Reportes', () => ({ default: () => <div>Página Reportes</div> }))
vi.mock('../../pages/Plataforma', async () => {
  const { useAppNavigation } = await import('../../hooks/useAppNavigation')
  return {
    default: function PaginaPlataforma() {
      const ir = useAppNavigation()
      return (
        <div>
          <h1>Panel de plataforma</h1>
          <button onClick={() => ir?.({ page: 'catalogo' })}>forzar-catalogo-pa</button>
          <button onClick={() => ir?.({ page: 'metricas' })}>forzar-metricas-pa</button>
        </div>
      )
    },
  }
})
vi.mock('../../pages/Usuarios', () => ({ default: () => <h1>Usuarios</h1> }))
vi.mock('../../pages/Permisos', () => ({ default: () => <h1>Permisos</h1> }))
vi.mock('../../pages/GestionCatalogo', () => ({ default: () => <h1>Gestión de catálogo</h1> }))
vi.mock('../../pages/Auditoria', () => ({ default: () => <div>Página Auditoría</div> }))
vi.mock('../../pages/Metricas', () => ({ default: () => <h1>Página Métricas</h1> }))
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
  it('Administrador: seis pantallas operativas y «Configuración» con Usuarios, Permisos y Gestión de catálogo', () => {
    montar(usuario('OA'))
    expect(entradas()).toEqual([
      'Métricas',
      'Sección General',
      'Inventario FO',
      'Inventario por Unidad',
      'Transferencias',
      'Reportes',
      'Auditoría',
      'Usuarios',
      'Permisos',
      'Gestión de catálogo',
    ])
    // S05 (AC-NAV-001.1): la gestión de catálogo se reubica bajo Configuración,
    // después de Usuarios y Permisos.
    const grupo = within(nav()).getByRole('group', { name: 'Configuración' })
    expect(within(grupo).getAllByRole('button').map((b) => b.getAttribute('title'))).toEqual([
      'Usuarios',
      'Permisos',
      'Gestión de catálogo',
    ])
    expect(within(nav()).queryByText('Panel de plataforma')).not.toBeInTheDocument()
    expect(screen.getByText('Página Sección General')).toBeInTheDocument()
  })

  it('Administrador de Plataforma: solo el panel de plataforma, sin pantallas operativas', () => {
    montar(usuario('PA'))
    expect(entradas()).toEqual(['Panel de plataforma'])
    expect(within(nav()).queryByText(/cat[aá]logo/i)).not.toBeInTheDocument()
    expect(screen.queryByText('Página Sección General')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Panel de plataforma' })).toBeInTheDocument()
    expect(screen.queryByPlaceholderText(/Buscar materiales/)).not.toBeInTheDocument()
  })

  it.each(['SZ', 'TC'] as const)(
    '%s: sin Sección General, FO, Transferencias, Auditoría, Usuarios ni Permisos; aterriza en Unidad',
    (rol) => {
      montar(usuario(rol))
      expect(entradas()).toEqual(['Métricas', 'Inventario por Unidad', 'Reportes'])
      expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
      expect(screen.queryByRole('group', { name: 'Configuración' })).not.toBeInTheDocument()
      // S05 (AC-NAV-002.1): catalogo.ver solo alimenta selectores; sin entrada.
      expect(within(nav()).queryByText(/cat[aá]logo/i)).not.toBeInTheDocument()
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

  it('Administrador: navegar a Gestión de catálogo muestra su pantalla y migas (AC-NAV-001.1)', async () => {
    const user = userEvent.setup()
    montar(usuario('OA'))
    await user.click(within(nav()).getByRole('button', { name: 'Gestión de catálogo' }))
    expect(await screen.findByRole('heading', { name: 'Gestión de catálogo' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Ruta actual' })).toHaveTextContent(
      'Configuración / Gestión de catálogo',
    )
    expect(within(nav()).getByRole('button', { name: 'Gestión de catálogo' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('permisos configurados: una cuenta SZ con inv_fo.ver ve Inventario FO', async () => {
    montar(usuario('SZ', { permissions: [...PERMISOS_POR_ROL.SZ, 'inv_fo.ver'] }))
    expect(entradas()).toEqual(['Métricas', 'Inventario FO', 'Inventario por Unidad', 'Reportes'])
    expect(await screen.findByText('Página Inventario FO')).toBeInTheDocument()
  })

  it.each(['OA', 'SZ', 'TC'] as const)(
    '%s: «Métricas» primero; abre la página con migas y no cambia el aterrizaje (AC-UI-001.1)',
    async (rol) => {
      const user = userEvent.setup()
      montar(usuario(rol))
      expect(entradas()[0]).toBe('Métricas')
      // D6: el aterrizaje sigue siendo la primera pantalla de ORDEN_PAGINAS.
      expect(
        await screen.findByText(rol === 'OA' ? 'Página Sección General' : 'Página Inventario por Unidad'),
      ).toBeInTheDocument()
      await user.click(within(nav()).getByRole('button', { name: 'Métricas' }))
      expect(await screen.findByRole('heading', { name: 'Página Métricas' })).toBeInTheDocument()
      expect(screen.getByRole('navigation', { name: 'Ruta actual' })).toHaveTextContent('Métricas')
      expect(within(nav()).getByRole('button', { name: 'Métricas' })).toHaveAttribute(
        'aria-current',
        'page',
      )
    },
  )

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
    await user.click(screen.getByRole('button', { name: 'forzar-catalogo' }))
    // Sigue en la misma pantalla: ni Usuarios, ni Auditoría, ni Gestión de
    // catálogo (AC-NAV-002.1) se montaron.
    expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Usuarios' })).not.toBeInTheDocument()
    expect(screen.queryByText('Página Auditoría')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Gestión de catálogo' }),
    ).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'ir-reportes' }))
    expect(await screen.findByText('Página Reportes')).toBeInTheDocument()
  })

  it.each(['SZ', 'TC'] as const)(
    '%s: navegar a «catalogo» se ignora aunque tenga catalogo.ver (AC-NAV-002.1)',
    async (rol) => {
      const user = userEvent.setup()
      montar(usuario(rol))
      await screen.findByText('Página Inventario por Unidad')
      await user.click(screen.getByRole('button', { name: 'forzar-catalogo' }))
      expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
      expect(
        screen.queryByRole('heading', { name: 'Gestión de catálogo' }),
      ).not.toBeInTheDocument()
      expect(screen.getByRole('navigation', { name: 'Ruta actual' })).not.toHaveTextContent(
        /cat[aá]logo/i,
      )
    },
  )

  it('PA: navegar a «catalogo» se ignora y sigue en el Panel de plataforma (AC-NAV-002.1)', async () => {
    const user = userEvent.setup()
    montar(usuario('PA'))
    expect(await screen.findByRole('heading', { name: 'Panel de plataforma' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'forzar-catalogo-pa' }))
    expect(screen.getByRole('heading', { name: 'Panel de plataforma' })).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Gestión de catálogo' }),
    ).not.toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Ruta actual' })).toHaveTextContent(
      'Panel de plataforma',
    )
    expect(screen.getByRole('navigation', { name: 'Ruta actual' })).not.toHaveTextContent(
      /cat[aá]logo/i,
    )
    expect(within(nav()).getByRole('button', { name: 'Panel de plataforma' })).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('PA: sin «Métricas»; navegar a «metricas» se ignora (AC-UI-001.1)', async () => {
    const user = userEvent.setup()
    montar(usuario('PA'))
    expect(await screen.findByRole('heading', { name: 'Panel de plataforma' })).toBeInTheDocument()
    expect(within(nav()).queryByRole('button', { name: 'Métricas' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'forzar-metricas-pa' }))
    expect(screen.queryByRole('heading', { name: 'Página Métricas' })).not.toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Ruta actual' })).toHaveTextContent(
      'Panel de plataforma',
    )
  })

  it('sin metricas.ver: navegar a «metricas» se ignora; con él, navega', async () => {
    const user = userEvent.setup()
    montar(usuario('TC', { permissions: PERMISOS_POR_ROL.TC.filter((p) => p !== 'metricas.ver') }))
    await screen.findByText('Página Inventario por Unidad')
    expect(entradas()).not.toContain('Métricas')
    await user.click(screen.getByRole('button', { name: 'ir-metricas' }))
    expect(screen.getByText('Página Inventario por Unidad')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Página Métricas' })).not.toBeInTheDocument()
  })

  it('el cambio de cuenta reconstruye la navegación con los permisos de la nueva sesión', () => {
    const base: Omit<AuthContextValue, 'user'> = {
      status: 'authenticated',
      notice: null,
      login: vi.fn(),
      logout: vi.fn(),
      retry: vi.fn(),
      completarMfa: vi.fn(),
      cancelarMfa: vi.fn(),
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
