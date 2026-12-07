import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import api, { getCsrfToken, setCsrfToken } from '../services/api'
import {
  ERR_401,
  authFixture,
  instalarBackend,
  meFixture,
  type FakeHandler,
} from '../test/fakeBackend'
import App from '../App'

// Las páginas de inventario no son objeto de T27: se sustituyen por marcadores
// para ejercitar la compuerta de sesión con el shell real (Sidebar + Header).
vi.mock('../pages/Plataforma', () => ({ default: () => <h1>Panel de plataforma</h1> }))
vi.mock('../pages/SeccionGeneral', () => ({
  default: () => <div>Página Sección General</div>,
}))
for (const p of ['FibraOptica', 'InventarioPorEquipos', 'Transferencias', 'Reportes', 'Auditoria']) {
  vi.doMock(`../pages/${p}`, () => ({ default: () => <div>{p}</div> }))
}

let backend: ReturnType<typeof instalarBackend>
let handler: FakeHandler
let client: QueryClient

function montar() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  setCsrfToken(null)
  handler = () => ({ status: 200, data: {} })
  backend = instalarBackend((r) => handler(r))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

describe('App — compuerta de sesión (T27)', () => {
  it('mientras restaura la sesión no muestra login ni shell (sin parpadeo)', async () => {
    handler = (req) =>
      req.url === '/auth/me'
        ? { status: 200, data: meFixture(), delayMs: 40 }
        : { status: 200, data: {} }
    montar()
    expect(screen.getByRole('status')).toHaveTextContent('Verificando sesión')
    expect(screen.queryByLabelText('Usuario o correo')).not.toBeInTheDocument()
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument()
    expect(await screen.findByText('Página Sección General')).toBeInTheDocument()
    expect(screen.queryByLabelText('Usuario o correo')).not.toBeInTheDocument()
  })

  it('usuario sin sesión ve el login y no se monta ninguna página protegida', async () => {
    handler = (req) => (req.url === '/auth/me' ? ERR_401 : { status: 200, data: {} })
    montar()
    expect(await screen.findByLabelText('Usuario o correo')).toBeInTheDocument()
    expect(screen.queryByText('Página Sección General')).not.toBeInTheDocument()
    expect(backend.calls.map((c) => c.url)).toEqual(['/auth/me'])
  })

  it('login exitoso muestra el shell existente y recarga restaura la sesión', async () => {
    const user = userEvent.setup()
    handler = (req) => {
      if (req.url === '/auth/me') return ERR_401
      if (req.url === '/auth/login') return { status: 200, data: authFixture() }
      return { status: 200, data: {} }
    }
    const primera = montar()
    await user.type(await screen.findByLabelText('Usuario o correo'), 'operador')
    await user.type(screen.getByLabelText('Contraseña'), 'clave-de-prueba')
    await user.click(screen.getByRole('button', { name: /Ingresar al sistema/ }))
    expect(await screen.findByText('Página Sección General')).toBeInTheDocument()
    expect(screen.getByText('Operador Uno')).toBeInTheDocument()
    expect(getCsrfToken()).toBe('csrf-A')
    primera.unmount()

    // Recarga: el navegador conserva la cookie; /auth/me restaura la sesión.
    handler = (req) =>
      req.url === '/auth/me' ? { status: 200, data: meFixture() } : { status: 200, data: {} }
    montar()
    expect(await screen.findByText('Página Sección General')).toBeInTheDocument()
  })

  it('«Cerrar sesión» vuelve al login y limpia la caché protegida', async () => {
    const user = userEvent.setup()
    handler = (req) =>
      req.url === '/auth/me'
        ? { status: 200, data: meFixture() }
        : req.url === '/auth/logout'
          ? { status: 204 }
          : { status: 200, data: {} }
    montar()
    await screen.findByText('Página Sección General')
    client.setQueryData(['equipos'], [{ id: 1 }])
    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
    expect(await screen.findByLabelText('Usuario o correo')).toBeInTheDocument()
    expect(client.getQueryData(['equipos'])).toBeUndefined()
    expect(backend.calls.find((c) => c.url === '/auth/logout')?.headers['X-CSRF-Token']).toBe(
      'csrf-A',
    )
  })

  it('un 401 durante el uso devuelve al login con aviso y limpia la caché', async () => {
    handler = (req) =>
      req.url === '/auth/me' ? { status: 200, data: meFixture() } : { status: 200, data: {} }
    montar()
    await screen.findByText('Página Sección General')
    client.setQueryData(['equipos'], [{ id: 1 }])
    handler = () => ERR_401
    await api.get('/equipos').catch(() => undefined)
    expect(await screen.findByRole('status')).toHaveTextContent('Su sesión expiró')
    expect(client.getQueryData(['equipos'])).toBeUndefined()
    expect(screen.queryByText('Página Sección General')).not.toBeInTheDocument()
  })

  it('servicio caído al restaurar: mensaje y botón Reintentar', async () => {
    handler = () => ({ status: 503 })
    montar()
    expect(await screen.findByRole('alert')).toHaveTextContent('No fue posible verificar la sesión')
    handler = (req) =>
      req.url === '/auth/me' ? { status: 200, data: meFixture() } : { status: 200, data: {} }
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    await waitFor(() => expect(screen.getByText('Página Sección General')).toBeInTheDocument())
  })

  it('tras cambiar de usuario no aparece ningún dato de la sesión anterior', async () => {
    const user = userEvent.setup()
    // S02 T11: el encabezado de la nueva sesión monta la campana, que consulta
    // GET /notificaciones; cada sesión recibe avisos distintos para comprobar
    // que solo sobreviven los de la nueva.
    const aviso = (id: string, origen: string) => ({
      total: 1,
      items: [{ id, tipo: 'TRANSFERENCIA', origen, descripcion: null, cancelada: false, emitida_en: '2026-12-04T10:00:00Z', leida: false }],
    })
    let sesionBeta = false
    handler = (req) => {
      if (req.url === '/notificaciones') {
        return { status: 200, data: sesionBeta ? aviso('t-2', 'Unidad Beta') : aviso('t-1', 'Unidad Alfa') }
      }
      if (req.url === '/auth/login') sesionBeta = true
      return req.url === '/auth/me'
        ? { status: 200, data: meFixture('acc-1', 'csrf-A', 'Cuenta Alfa') }
        : req.url === '/auth/logout'
          ? { status: 204 }
          : req.url === '/auth/login'
            ? { status: 200, data: authFixture('acc-2', 'csrf-B', 'Cuenta Beta') }
            : { status: 200, data: {} }
    }
    montar()
    await screen.findByText('Cuenta Alfa')
    client.setQueryData(['equipos'], [{ nombre: 'dato-de-alfa' }])
    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
    await user.type(await screen.findByLabelText('Usuario o correo'), 'beta')
    await user.type(screen.getByLabelText('Contraseña'), 'x')
    await user.click(screen.getByRole('button', { name: /Ingresar al sistema/ }))
    expect(await screen.findByText('Cuenta Beta')).toBeInTheDocument()
    expect(screen.queryByText('Cuenta Alfa')).not.toBeInTheDocument()
    // Nada de la sesión anterior sobrevive: la única consulta en caché es la
    // campana de la NUEVA sesión (S02 T11), con los avisos de Beta.
    expect(client.getQueryData(['equipos'])).toBeUndefined()
    await waitFor(() =>
      expect(client.getQueryData(['notificaciones'])).toEqual(aviso('t-2', 'Unidad Beta')),
    )
    expect(client.getQueryCache().getAll().map((q) => q.queryKey)).toEqual([['notificaciones']])
  })

  it('T28: al cambiar de cuenta la navegación y el encabezado reflejan solo la nueva sesión', async () => {
    const user = userEvent.setup()
    const oa = { ...meFixture('acc-oa', 'csrf-A', 'Cuenta Admin'), role: 'OA', permissions: ['inv_general.ver', 'usuarios.admin', 'permisos.admin'] }
    const tc = { ...authFixture('acc-tc', 'csrf-B', 'Cuenta Técnica'), role: 'TC', permissions: ['unidades.ver', 'reportes.ver'] }
    handler = (req) =>
      req.url === '/auth/me'
        ? { status: 200, data: oa }
        : req.url === '/auth/logout'
          ? { status: 204 }
          : req.url === '/auth/login'
            ? { status: 200, data: tc }
            : { status: 200, data: {} }
    montar()
    await screen.findByText('Cuenta Admin')
    expect(screen.getByRole('button', { name: 'Usuarios' })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent('Administrador')
    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
    await user.type(await screen.findByLabelText('Usuario o correo'), 'tec')
    await user.type(screen.getByLabelText('Contraseña'), 'x')
    await user.click(screen.getByRole('button', { name: /Ingresar al sistema/ }))
    await screen.findByText('Cuenta Técnica')
    expect(screen.queryByRole('button', { name: 'Usuarios' })).not.toBeInTheDocument()
    expect(screen.queryByText('Cuenta Admin')).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent('Técnico Cuadrilla')
  })

  it('T29: Administrador abre Usuarios desde «Configuración» y un 401 devuelve al login con la caché limpia', async () => {
    const user = userEvent.setup()
    const oa = { ...meFixture('acc-oa', 'csrf-A', 'Cuenta Admin'), role: 'OA', permissions: ['inv_general.ver', 'usuarios.admin', 'permisos.admin'] }
    let expirada = false
    handler = (req) => {
      if (req.url === '/auth/me') return { status: 200, data: oa }
      if (req.url === '/usuarios') {
        return expirada
          ? ERR_401
          : { status: 200, data: [{ id: 'tc-1', login: 'tecnico01', display_name: 'Técnico 01', role: 'TC', active: true, mfa_enrolled: false, units: [], grants: [], permissions: [] }] }
      }
      if (req.url === '/equipos') return { status: 200, data: [] }
      return { status: 200, data: {} }
    }
    montar()
    await screen.findByText('Cuenta Admin')
    await user.click(screen.getByRole('button', { name: 'Usuarios' }))
    expect(await screen.findByText('tecnico01')).toBeInTheDocument()
    expect(client.getQueryData(['usuarios'])).toBeTruthy()
    expirada = true
    await user.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
    await client.invalidateQueries({ queryKey: ['usuarios'] })
    expect(await screen.findByRole('status')).toHaveTextContent('Su sesión expiró')
    expect(client.getQueryData(['usuarios'])).toBeUndefined()
    expect(screen.queryByText('tecnico01')).not.toBeInTheDocument()
  })

  it('T30: la cuenta de plataforma ve solo el panel, sin organización ni pantallas operativas', async () => {
    const pa = { ...meFixture('pa-1', 'csrf-PA', 'Admin Plataforma'), role: 'PA', organization: null, permissions: ['plataforma.admin', 'auditoria_central.ver'] }
    handler = (req) => (req.url === '/auth/me' ? { status: 200, data: pa } : { status: 200, data: {} })
    montar()
    expect(await screen.findByRole('heading', { name: 'Panel de plataforma' })).toBeInTheDocument()
    const nav = screen.getByRole('navigation', { name: 'Navegación principal' })
    expect(within(nav).getAllByRole('button').map((b) => b.getAttribute('title'))).toEqual(['Panel de plataforma'])
    expect(screen.queryByRole('group', { name: 'Organización' })).not.toBeInTheDocument()
    expect(screen.queryByText('Página Sección General')).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Usuario' })).toHaveTextContent('Administrador de Plataforma')
  })
})
