import { useEffect, type ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { act, cleanup, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AxiosError } from 'axios'
import api, { getCsrfToken, setCsrfToken, setSessionEventHandlers } from '../services/api'
import { getMe, type MeResponse } from '../services/auth'
import { AuthProvider } from '../auth/AuthProvider'
import { useAuth } from '../auth/useAuth'
import type { AuthContextValue } from '../auth/authContext'
import { useAuditoriaCentral } from '../hooks/usePlataforma'
import InventarioPorEquipos from '../pages/InventarioPorEquipos'
import { renderAdmin, sesionOA } from '../test/adminHarness'

// Targeted complements to T31-F1/F2/F3. The original reproducing file is
// intentionally left byte-for-byte unchanged. HTTP is synthetic throughout.
type Reply = { status: number; data?: unknown }
type Call = { method: string; url: string }
function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(r => { resolve = r })
  return { promise, resolve }
}
const session = (id = 'A', token = 'csrf-A'): MeResponse => ({
  account: { id, login: `account.${id}`, display_name: `Persona ${id}` },
  role: 'PA', organization: null, permissions: ['plataforma.admin', 'auditoria_central.ver'],
  csrf_token: token, mfa_enrolled: true, elevated_until: null,
})
// Re-login answers as SZ: since T06 a PA/OA login stops at the TOTP step
// (REQ-MFA-009), and these cases test session boundaries, not admin MFA.
const relogged = (): MeResponse => ({ ...session('A', 'csrf-B'), role: 'SZ',
  organization: { id: 'org-A', slug: 'org-a', display_name: 'Organización A' } })
const audit = [{ id: 1, at: '2026-11-17T00:00:00Z', organization_id: null, actor: 'old-session',
  event: 'identity', result: 'success', target: null, details: {}, correlation_id: null }]
const failure = (status: number, code: string): Reply => ({ status, data: { error: { code, message: code } } })
let originalAdapter: typeof api.defaults.adapter
let handle: (call: Call) => Reply | Promise<Reply>
let calls: Call[]
let client: QueryClient
const current = {} as { auth: AuthContextValue; audit: ReturnType<typeof useAuditoriaCentral> }

beforeEach(() => {
  calls = []
  setCsrfToken(null)
  setSessionEventHandlers({})
  originalAdapter = api.defaults.adapter
  handle = call => {
    if (call.url === '/auth/me') return { status: 200, data: session() }
    if (call.url === '/auth/login') return { status: 200, data: relogged() }
    if (call.url === '/auth/logout') return { status: 204 }
    if (call.url === '/equipos') return { status: 200, data: [{ equipo_id: 1, nombre: 'Unidad T31', descripcion: null, is_active: true, integrantes: [] }] }
    if (['/equipos/1/inventario', '/catalogo/categorias', '/catalogo/um'].includes(call.url)) return { status: 200, data: [] }
    throw new Error(`Unexpected synthetic request: ${call.method} ${call.url}`)
  }
  api.defaults.adapter = async config => {
    const call = { method: config.method ?? 'get', url: config.url ?? '' }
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
function Probe({ children }: { children: ReactNode }) {
  const auth = useAuth()
  useEffect(() => { current.auth = auth })
  return auth.status === 'authenticated' ? children : <p>Sin sesión</p>
}
function AuditProbe() {
  const result = useAuditoriaCentral()
  useEffect(() => { current.audit = result })
  return <p>Auditoría</p>
}
async function mount(child: ReactNode = <p>Autenticado</p>) {
  render(<QueryClientProvider client={client}><AuthProvider><Probe>{child}</Probe></AuthProvider></QueryClientProvider>)
  await waitFor(() => expect(current.auth.status).toBe('authenticated'))
}
async function relogin() {
  await act(() => current.auth.login('account.A', 'synthetic-test-only', false))
}

describe('T31-F1 — REQ-UI-007: effective permissions, not role names', () => {
  it.each([
    { permissions: [], manage: false, configure: false },
    { permissions: ['unidades.admin'], manage: true, configure: false },
    { permissions: ['unidad_config.write'], manage: false, configure: true },
    { permissions: ['referencia.write'], manage: false, configure: true },
  ])('only the supplied permissions enable Unit/configuration actions: $permissions', async ({ permissions, manage, configure }) => {
    renderAdmin(<InventarioPorEquipos />, sesionOA({ permissions }))
    await screen.findByRole('option', { name: /Unidad T31/ })
    const actions = screen.queryAllByRole('button', { name: /^(Crear Unidad|Modificar|Eliminar)$/ })
    expect(actions).toHaveLength(manage ? 3 : 0)
    expect(screen.queryByRole('button', { name: 'Configuración' }) !== null).toBe(configure)
    expect(screen.getByRole('button', { name: 'Inventario' })).toBeInTheDocument()
    expect(calls.every(c => c.method === 'get')).toBe(true)
  })
})

describe('T31-F2 — REQ-UI-003: stale mutation completions', () => {
  it('same-account login starts a new session and rejects the previous audit callback', async () => {
    const pending = deferred<Reply>()
    const started = deferred<void>()
    const base = handle
    handle = c => c.url === '/plataforma/auditoria' ? (started.resolve(), pending.promise) : base(c)
    await mount(<AuditProbe />)
    let result!: Promise<unknown>
    act(() => { result = current.audit.consultar.mutateAsync({ limit: 1 }) })
    await started.promise
    await relogin()
    await act(async () => { pending.resolve({ status: 200, data: audit }); await result })
    expect(current.auth.user?.account.id).toBe('A')
    expect(getCsrfToken()).toBe('csrf-B')
    expect(client.getQueryData(['plataforma', 'auditoria'])).toBeUndefined()
  })

  it('logout invalidates old audit callbacks before the logout response arrives', async () => {
    const pending = deferred<Reply>()
    const loggingOut = deferred<Reply>()
    const started = deferred<void>()
    const base = handle
    handle = c => {
      if (c.url === '/plataforma/auditoria') { started.resolve(); return pending.promise }
      if (c.url === '/auth/logout') return loggingOut.promise
      return base(c)
    }
    await mount(<AuditProbe />)
    let result!: Promise<unknown>
    act(() => { result = current.audit.consultar.mutateAsync({ limit: 1 }) })
    await started.promise
    let logout!: Promise<void>
    act(() => { logout = current.auth.logout() })
    await act(async () => { pending.resolve({ status: 200, data: audit }); await result })
    expect(client.getQueryData(['plataforma', 'auditoria'])).toBeUndefined()
    await act(async () => { loggingOut.resolve({ status: 204 }); await logout })
    expect(current.auth.status).toBe('unauthenticated')
  })
})

describe('T31-F3 — REQ-AUTHN-012 / UI-003: session-bound resynchronization', () => {
  it('same-account resync uses a new flight; finishing the old flight cannot clear the new one', async () => {
    const old = deferred<Reply>()
    const next = deferred<Reply>()
    const started = deferred<void>()
    let meCount = 0
    const base = handle
    handle = c => {
      if (c.url === '/auth/me') {
        if (++meCount === 1) return { status: 200, data: session() }
        if (meCount === 2) { started.resolve(); return old.promise }
        return next.promise
      }
      if (c.url === '/protected-write') return failure(403, 'CSRF_FAILED')
      return base(c)
    }
    await mount()
    await act(async () => { await api.post('/protected-write', {}).catch(() => undefined) })
    await started.promise
    await relogin()
    const newFlight = getMe()
    await waitFor(() => expect(meCount).toBe(3))
    await act(async () => { old.resolve({ status: 200, data: session('A', 'old-csrf') }); await old.promise })
    expect(getCsrfToken()).toBe('csrf-B')
    expect(getMe()).toBe(newFlight)
    expect(meCount).toBe(3)
    await act(async () => { next.resolve({ status: 200, data: session('A', 'csrf-B') }); await newFlight })
  })

  it('401 from an old resync must not log out the newly authenticated account', async () => {
    const old = deferred<Reply>()
    const started = deferred<void>()
    let first = true
    const base = handle
    handle = c => {
      if (c.url === '/auth/me' && !first) { started.resolve(); return old.promise }
      if (c.url === '/auth/me') first = false
      if (c.url === '/protected-write') return failure(403, 'CSRF_FAILED')
      return base(c)
    }
    await mount()
    await act(async () => { await api.post('/protected-write', {}).catch(() => undefined) })
    await started.promise
    await act(() => current.auth.logout())
    await relogin()
    await act(async () => { old.resolve(failure(401, 'SESSION_INVALID')); await old.promise })
    expect(current.auth.status).toBe('authenticated')
    expect(getCsrfToken()).toBe('csrf-B')
  })

  it('a late CSRF_FAILED from an old write cannot start a new-session resync', async () => {
    const old = deferred<Reply>()
    const started = deferred<void>()
    const base = handle
    handle = c => c.url === '/protected-write' ? (started.resolve(), old.promise) : base(c)
    await mount()
    let write!: Promise<unknown>
    act(() => { write = api.post('/protected-write', {}).catch(() => undefined) })
    await started.promise
    await act(() => current.auth.logout())
    await relogin()
    await act(async () => { old.resolve(failure(403, 'CSRF_FAILED')); await write })
    expect(calls.filter(c => c.url === '/auth/me')).toHaveLength(1)
    expect(current.auth.status).toBe('authenticated')
    expect(getCsrfToken()).toBe('csrf-B')
  })
})
