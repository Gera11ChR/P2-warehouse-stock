import { useEffect, type ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import App from '../App'
import { AuthProvider } from '../auth/AuthProvider'
import { useAuth } from '../auth/useAuth'
import type { AuthContextValue } from '../auth/authContext'
import api, { getCsrfToken, setCsrfToken, setSessionEventHandlers } from '../services/api'
import type { MeResponse } from '../services/auth'
import { useAuditoriaCentral, useOrganizaciones } from '../hooks/usePlataforma'
import { PERMISOS_POR_ROL } from '../test/permisosPorRol'

// S01/T31: real components/providers/interceptors, synthetic HTTP only.
// These are ordinary assertions of the approved requirements, not expected
// failures. Reproduced production defects intentionally keep the suite red.
type Reply = { status: number; data?: unknown }
type Call = { method: string; url: string; data: Record<string, unknown>; csrf: unknown }
type Handler = (call: Call) => Reply | Promise<Reply>
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(r => { resolve = r })
  return { promise, resolve }
}
function session(id = 'A', role: keyof typeof PERMISOS_POR_ROL = 'PA'): MeResponse {
  return {
    account: { id: `account-${id}`, login: `account.${id}`, display_name: `Cuenta ${id}` },
    role,
    organization: role === 'PA' ? null : { id: `org-${id}`, slug: `org-${id}`, display_name: `Organización ${id}` },
    permissions: [...PERMISOS_POR_ROL[role]],
    csrf_token: `csrf-${id}`, mfa_enrolled: role === 'OA' || role === 'PA', elevated_until: null,
  }
}
const error = (status: number, code: string): Reply => ({ status, data: { error: { code, message: code } } })
const units = [{ equipo_id: 1, nombre: 'Unidad asignada', descripcion: null, is_active: true, integrantes: [] }]
const account = { id: 'target-account', login: 'tecnico.t31', display_name: 'Técnico T31', role: 'TC', active: true,
  mfa_enrolled: false, units: [], grants: [], permissions: ['unidades.ver'] }
let calls: Call[]
let handle: Handler
let originalAdapter: typeof api.defaults.adapter
let client: QueryClient
const access = {} as { auth: AuthContextValue; audit: ReturnType<typeof useAuditoriaCentral> }

beforeEach(() => {
  calls = []
  setCsrfToken(null)
  setSessionEventHandlers({})
  originalAdapter = api.defaults.adapter
  handle = c => {
    if (c.url === '/auth/me' || c.url === '/auth/login') return { status: 200, data: session() }
    if (c.url === '/auth/logout') return { status: 204 }
    if (c.url === '/plataforma/organizaciones') return { status: 200, data: { organizations: [], requests: [] } }
    if (c.url === '/usuarios') return { status: 200, data: [account] }
    if (c.url === '/equipos') return { status: 200, data: units }
    if (/^\/equipos\/1\/inventario$/.test(c.url) || c.url === '/catalogo/categorias' || c.url === '/catalogo/um') {
      return { status: 200, data: [] }
    }
    throw new Error(`Unexpected synthetic request: ${c.method} ${c.url}`)
  }
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const call: Call = { method: config.method ?? 'get', url: config.url ?? '',
      data: typeof config.data === 'string' ? JSON.parse(config.data) : config.data,
      csrf: config.headers.get('X-CSRF-Token') }
    calls.push(call)
    const reply = await handle(call)
    const response = { status: reply.status, statusText: '', data: reply.data, headers: {}, config }
    if (reply.status >= 200 && reply.status < 300) return response
    throw new AxiosError(`Synthetic HTTP ${reply.status}`, 'ERR_BAD_RESPONSE', config, undefined, response)
  }
  client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
})
afterEach(() => {
  cleanup()
  client.clear()
  api.defaults.adapter = originalAdapter
  setSessionEventHandlers({})
  setCsrfToken(null)
})
function mountApp() {
  return render(<QueryClientProvider client={client}><App /></QueryClientProvider>)
}
function SessionProbe({ children }: { children: ReactNode }) {
  const auth = useAuth()
  useEffect(() => { access.auth = auth })
  return auth.status === 'authenticated' ? children : <p>Sesión terminada</p>
}
function AuditProbe() {
  const audit = useAuditoriaCentral()
  useEffect(() => { access.audit = audit })
  return <p>Auditoría montada</p>
}
function OrganizationsProbe() {
  const list = useOrganizaciones()
  return <p>{list.isSuccess ? 'Organizaciones cargadas' : 'Organizaciones pendientes'}</p>
}
async function mountSession(child: ReactNode = <p>Sesión preparada</p>) {
  render(<QueryClientProvider client={client}><AuthProvider><SessionProbe>{child}</SessionProbe></AuthProvider></QueryClientProvider>)
  await waitFor(() => expect(access.auth.status).toBe('authenticated'))
}
async function newAccount() {
  await act(() => access.auth.login('cuenta.B', 'synthetic-test-only', false))
}
async function fillUserForm() {
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: 'Nuevo usuario' }))
  const form = within(await screen.findByRole('dialog', { name: 'Nuevo usuario' }))
  await user.type(form.getByLabelText('Usuario'), 'nuevo.t31')
  await user.type(form.getByLabelText('Nombre'), 'Persona T31')
  await user.type(form.getByLabelText('Contraseña inicial'), 'synthetic-test-only')
  await user.click(form.getByRole('button', { name: 'Crear usuario' }))
  return user
}
function usersSession() {
  const me = session('A', 'OA')
  // Focused contract-shaped session, not proof of the backend's fixed OA set.
  return { ...me, permissions: ['usuarios.admin'] }
}

describe('T31 — REQ-UI-007 / plan §5: real Unit page action visibility', () => {
  it.each(['SZ', 'TC'] as const)('REQ-UI-004: %s cannot see Unit management actions', async role => {
    const base = handle
    handle = c => c.url === '/auth/me' ? { status: 200, data: session('A', role) } : base(c)
    // The page is code-split (React.lazy). Wait for its module graph to be loaded
    // before mounting so the first default-timeout wait only covers rendering, not
    // a cold import under parallel suite load (T32-F3).
    await import('../pages/InventarioPorEquipos')
    mountApp()
    await screen.findByRole('heading', { name: 'Inventario por Unidad' })
    await screen.findByRole('option', { name: /Unidad asignada/ })
    const exposed = screen.queryAllByRole('button', { name: /^(Crear Unidad|Modificar|Eliminar|Configuración)$/ })
      .map(b => b.textContent?.trim())
    expect(exposed).toEqual([])
  })
})

describe('T31 — REQ-UI-003 / AC-UI-003.1: deferred responses at session boundaries', () => {
  it('REQ-UI-003: organization A to B with overlapping Unit ids clears old views and data', async () => {
    const base = handle
    let current = usersSession()
    handle = c => {
      if (c.url === '/auth/me') return { status: 200, data: current }
      if (c.url === '/auth/login') { current = session('B', 'TC'); return { status: 200, data: current } }
      if (c.url === '/equipos') return { status: 200, data: [{ ...units[0], nombre: `Unidad de ${current.organization?.slug}` }] }
      return base(c)
    }
    mountApp()
    const user = userEvent.setup()
    await screen.findByText(account.login)
    client.setQueryData(['equipo', 1], [{ descripcion: 'private-org-A-material' }])
    await user.click(screen.getByRole('button', { name: 'Cerrar sesión' }))
    await user.type(await screen.findByLabelText('Usuario o correo'), 'cuenta.B')
    await user.type(screen.getByLabelText('Contraseña'), 'synthetic-test-only')
    await user.click(screen.getByRole('button', { name: /Ingresar al sistema/ }))
    await screen.findByRole('option', { name: /Unidad de org-B/ })
    expect(screen.getByRole('group', { name: 'Organización' })).toHaveTextContent('Organización B')
    expect(screen.queryByText(account.login)).not.toBeInTheDocument()
    expect(screen.queryByText('private-org-A-material')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Usuarios' })).not.toBeInTheDocument()
    expect(JSON.stringify(client.getQueryCache().getAll().map(q => q.state.data))).not.toContain('private-org-A-material')
  })
  it.each(['logout', 'account-change'])('query response after %s cannot repopulate the old cache', async boundary => {
    const pending = deferred<Reply>()
    const started = deferred<void>()
    const base = handle
    let first = true
    handle = c => {
      if (c.url === '/auth/login') return { status: 200, data: session('B', 'SZ') }
      if (c.url === '/plataforma/organizaciones' && first) {
        first = false
        started.resolve()
        return pending.promise
      }
      return base(c)
    }
    await mountSession(<OrganizationsProbe />)
    await started.promise
    await act(() => access.auth.logout())
    if (boundary === 'account-change') await newAccount()
    await act(async () => {
      pending.resolve({ status: 200, data: { organizations: [{ id: 'old-A', slug: 'old_a', display_name: 'Anterior A', state: 'ACTIVE', failed_step: null, created_at: '2026-11-17T00:00:00Z', updated_at: '2026-11-17T00:00:00Z' }], requests: [] } })
      await pending.promise
    })
    expect(JSON.stringify(client.getQueryCache().getAll().map(q => q.state.data))).not.toContain('old-A')
  })

  it.each(['logout', 'account-change'])('audit mutation after %s cannot recreate old protected data', async boundary => {
    const pending = deferred<Reply>()
    const started = deferred<void>()
    const base = handle
    handle = c => {
      if (c.url === '/auth/login') return { status: 200, data: session('B', 'SZ') }
      if (c.url === '/plataforma/auditoria') { started.resolve(); return pending.promise }
      return base(c)
    }
    await mountSession(<AuditProbe />)
    await waitFor(() => expect(access.audit).toBeDefined())
    let result!: Promise<unknown>
    act(() => { result = access.audit.consultar.mutateAsync({ limit: 1 }) })
    await started.promise
    await act(() => access.auth.logout())
    if (boundary === 'account-change') await newAccount()
    expect(client.getQueryData(['plataforma', 'auditoria'])).toBeUndefined()
    await act(async () => {
      pending.resolve({ status: 200, data: [{ id: 1, at: '2026-11-17T00:00:00Z', organization_id: null, actor: 'old-A-only', event: 'identity', result: 'success', target: null, details: {}, correlation_id: null }] })
      await result
    })
    expect(client.getQueryData(['plataforma', 'auditoria'])).toBeUndefined()
  })

  it('REQ-AUTHN-012: an old CSRF resync must not overwrite a new account token', async () => {
    const pending = deferred<Reply>()
    const started = deferred<void>()
    const base = handle
    let restoring = true
    handle = c => {
      // SZ: a PA/OA login now stops at the TOTP step (T06, REQ-MFA-009).
      if (c.url === '/auth/login') return { status: 200, data: session('B', 'SZ') }
      if (c.url === '/auth/me' && !restoring) { started.resolve(); return pending.promise }
      if (c.method === 'post' && c.url === '/usuarios') return error(403, 'CSRF_FAILED')
      return base(c)
    }
    await mountSession()
    restoring = false
    await act(async () => { await api.post('/usuarios', {}).catch(() => undefined) })
    await started.promise
    await act(() => access.auth.logout())
    await newAccount()
    expect(getCsrfToken()).toBe('csrf-B')
    await act(async () => { pending.resolve({ status: 200, data: session('A') }); await pending.promise })
    expect(access.auth.user?.account.id).toBe('account-B')
    expect(getCsrfToken()).toBe('csrf-B')
    expect(calls.filter(c => c.method === 'post' && c.url === '/usuarios')).toHaveLength(1)
  })

  it('REQ-AUTHN-012: logout refreshes stale CSRF and retries exactly once', async () => {
    const base = handle
    let logoutCount = 0
    let meCount = 0
    handle = c => {
      if (c.url === '/auth/me') return { status: 200, data: { ...session(), csrf_token: ++meCount === 1 ? 'csrf-A' : 'csrf-rotated' } }
      if (c.url === '/auth/logout' && ++logoutCount === 1) return error(403, 'CSRF_FAILED')
      return base(c)
    }
    await mountSession()
    await act(() => access.auth.logout())
    expect(calls.filter(c => c.url === '/auth/logout').map(c => c.csrf)).toEqual(['csrf-A', 'csrf-rotated'])
    expect(access.auth.status).toBe('unauthenticated')
    expect(getCsrfToken()).toBeNull()
    expect(client.getQueryCache().getAll()).toHaveLength(0)
  })
})

describe('T31 — REQ-UI-007 / AUTHN-009: privileged failures and session expiry', () => {
  it.each([
    ['MFA_CHALLENGE_CLOSED', 429, 'Se agotaron los intentos'],
    ['MFA_THROTTLED', 429, 'Demasiados intentos de verificación'],
  ] as const)('AC-UI-007.1: %s gives accessible feedback without replay', async (code, status, text) => {
    const base = handle
    handle = c => {
      if (c.url === '/auth/me') return { status: 200, data: usersSession() }
      if (c.url === '/usuarios' && c.method === 'post') return error(403, 'MFA_REQUIRED')
      if (c.url === '/auth/totp/verify') return error(status, code)
      return base(c)
    }
    mountApp()
    const user = await fillUserForm()
    const dialog = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(dialog).getByLabelText('Código TOTP'), '123456')
    await user.click(within(dialog).getByRole('button', { name: 'Verificar' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent(text)
    expect(within(dialog).getByLabelText('Código TOTP')).toHaveFocus()
    expect(calls.filter(c => c.url === '/usuarios' && c.method === 'post')).toHaveLength(1)
    expect(screen.queryByLabelText('Usuario o correo')).not.toBeInTheDocument()
  })

  it('REQ-AUTHN-009: repeated MFA_REQUIRED after verification is not a retry loop', async () => {
    const base = handle
    handle = c => {
      if (c.url === '/auth/me') return { status: 200, data: usersSession() }
      if (c.url === '/usuarios' && c.method === 'post') return error(403, 'MFA_REQUIRED')
      if (c.url === '/auth/totp/verify') return { status: 200, data: { elevated_until: '2026-11-17T12:05:00Z', ttl_seconds: 300 } }
      return base(c)
    }
    mountApp()
    const user = await fillUserForm()
    const dialog = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(dialog).getByLabelText('Código TOTP'), '123456')
    await user.click(within(dialog).getByRole('button', { name: 'Verificar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('requiere verificar su código TOTP')
    expect(screen.queryByRole('dialog', { name: 'Verificación de seguridad' })).not.toBeInTheDocument()
    expect(calls.filter(c => c.url === '/usuarios' && c.method === 'post')).toHaveLength(2)
    expect(calls.filter(c => c.url === '/auth/totp/verify')).toHaveLength(1)
  })

  it.each(['write', 'totp'])('REQ-UI-003: SESSION_INVALID during %s removes the administrative view and cache', async phase => {
    const base = handle
    handle = c => {
      if (c.url === '/auth/me') return { status: 200, data: usersSession() }
      if (c.url === '/usuarios' && c.method === 'post') return phase === 'write' ? error(401, 'SESSION_INVALID') : error(403, 'MFA_REQUIRED')
      if (c.url === '/auth/totp/verify') return error(401, 'SESSION_INVALID')
      return base(c)
    }
    mountApp()
    const user = await fillUserForm()
    if (phase === 'totp') {
      const dialog = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
      await user.type(within(dialog).getByLabelText('Código TOTP'), '123456')
      await user.click(within(dialog).getByRole('button', { name: 'Verificar' }))
    }
    await screen.findByLabelText('Usuario o correo')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.queryByText(account.login)).not.toBeInTheDocument()
    expect(client.getQueryCache().getAll()).toHaveLength(0)
    expect(client.getMutationCache().getAll()).toHaveLength(0)
    expect(getCsrfToken()).toBeNull()
    expect(calls.filter(c => c.url === '/usuarios' && c.method === 'post')).toHaveLength(1)
  })
})
