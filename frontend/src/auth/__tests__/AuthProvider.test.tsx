import { useEffect } from 'react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import api, { getCsrfToken, setCsrfToken } from '../../services/api'
import { getMe } from '../../services/auth'
import {
  ERR_401,
  authFixture,
  instalarBackend,
  meFixture,
  type FakeHandler,
  type RecordedRequest,
} from '../../test/fakeBackend'
import { AuthProvider } from '../AuthProvider'
import { useAuth } from '../useAuth'
import type { AuthContextValue } from '../authContext'

let backend: ReturnType<typeof instalarBackend>
const holder = {} as { ctx: AuthContextValue }
let queryClient: QueryClient
let handler: FakeHandler

function Probe() {
  const auth = useAuth()
  useEffect(() => {
    holder.ctx = auth
  })
  return (
    <p data-testid="estado">
      {auth.status}|{auth.user?.account.id ?? '-'}|{auth.notice ?? '-'}
    </p>
  )
}

function montar() {
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <Probe />
      </AuthProvider>
    </QueryClientProvider>,
  )
}

const estado = () => screen.getByTestId('estado').textContent
const llamadas = (m: string, u: string) =>
  backend.calls.filter((c: RecordedRequest) => c.method === m && c.url === u)

beforeEach(() => {
  setCsrfToken(null)
  handler = (req) => {
    if (req.url === '/auth/me') return { status: 200, data: meFixture() }
    if (req.url === '/auth/logout') return { status: 204 }
    return { status: 200, data: {} }
  }
  backend = instalarBackend((req) => handler(req))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

describe('AuthProvider — restauración de sesión', () => {
  it('muestra loading y luego authenticated con /auth/me real; guarda CSRF en memoria', async () => {
    // Respuesta diferida: hace determinista la observación del estado «loading».
    handler = (req) =>
      req.url === '/auth/me'
        ? { status: 200, data: meFixture(), delayMs: 40 }
        : { status: 200, data: {} }
    montar()
    expect(estado()).toBe('loading|-|-')
    await waitFor(() => expect(estado()).toBe('authenticated|acc-1|-'))
    expect(getCsrfToken()).toBe('csrf-A')
    // holder.ctx se actualiza en un efecto: se espera su sincronización.
    await waitFor(() => expect(holder.ctx.user?.role).toBe('TC'))
    expect(holder.ctx.user).not.toHaveProperty('csrf_token')
  })

  it('en StrictMode solo se emite una solicitud /auth/me (el token se rota por llamada)', async () => {
    const { StrictMode } = await import('react')
    queryClient = new QueryClient()
    render(
      <StrictMode>
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <Probe />
          </AuthProvider>
        </QueryClientProvider>
      </StrictMode>,
    )
    await waitFor(() => expect(estado()).toBe('authenticated|acc-1|-'))
    expect(llamadas('get', '/auth/me')).toHaveLength(1)
  })

  it('401 al restaurar deja unauthenticated sin aviso', async () => {
    handler = () => ERR_401
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    expect(getCsrfToken()).toBeNull()
  })

  it('403 TENANT_NOT_ACTIVE al restaurar informa organización inactiva', async () => {
    handler = () => ({
      status: 403,
      data: { error: { code: 'TENANT_NOT_ACTIVE', message: 'x' } },
    })
    montar()
    await waitFor(() => expect(estado()).toContain('unauthenticated|-|La organización'))
  })

  it('fallo de servicio al restaurar: unavailable y reintento posible', async () => {
    let falla = true
    handler = (req) => {
      if (req.url === '/auth/me') {
        return falla ? { status: 503 } : { status: 200, data: meFixture() }
      }
      return { status: 200, data: {} }
    }
    montar()
    await waitFor(() => expect(estado()).toBe('unavailable|-|-'))
    falla = false
    act(() => holder.ctx.retry())
    await waitFor(() => expect(estado()).toBe('authenticated|acc-1|-'))
  })

  it('error de red al restaurar: unavailable', async () => {
    handler = () => ({ status: 0, network: true })
    montar()
    await waitFor(() => expect(estado()).toBe('unavailable|-|-'))
  })
})

describe('AuthProvider — inicio de sesión', () => {
  beforeEach(() => {
    handler = (req) => {
      if (req.url === '/auth/me') return ERR_401
      if (req.url === '/auth/login') return { status: 200, data: authFixture('acc-1', 'csrf-L') }
      if (req.url === '/auth/logout') return { status: 204 }
      return { status: 200, data: {} }
    }
  })

  it('login correcto con el contrato real: cuerpo, CSRF y usuario', async () => {
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    await act(() => holder.ctx.login('operador', 'clave-de-prueba', false))
    expect(llamadas('post', '/auth/login')[0].data).toEqual({
      login: 'operador',
      password: 'clave-de-prueba',
      persistent: false,
    })
    expect(estado()).toBe('authenticated|acc-1|-')
    expect(getCsrfToken()).toBe('csrf-L')
  })

  it('«Mantener sesión iniciada» se envía como persistent: true', async () => {
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    await act(() => holder.ctx.login('operador', 'x', true))
    expect(llamadas('post', '/auth/login')[0].data).toMatchObject({ persistent: true })
  })

  it.each([
    [401, 'Credenciales inválidas o cuenta inactiva.'],
    [429, 'Demasiados intentos fallidos'],
    [503, 'El servicio no está disponible'],
    [422, 'Revise el usuario'],
  ])('fallo HTTP %i: mensaje en español y sesión sin iniciar', async (status, texto) => {
    handler = (req) =>
      req.url === '/auth/me' ? ERR_401 : { status, data: { error: { code: 'X' } } }
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    let mensaje = ''
    await act(async () => {
      await holder.ctx.login('u', 'p', false).catch((e: Error) => {
        mensaje = e.message
      })
    })
    expect(mensaje).toContain(texto)
    expect(estado()).toBe('unauthenticated|-|-')
    expect(getCsrfToken()).toBeNull()
  })

  it('403 TENANT_NOT_ACTIVE en login informa organización inactiva', async () => {
    handler = (req) =>
      req.url === '/auth/me'
        ? ERR_401
        : { status: 403, data: { error: { code: 'TENANT_NOT_ACTIVE' } } }
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    let mensaje = ''
    await act(async () => {
      await holder.ctx.login('u', 'p', false).catch((e: Error) => {
        mensaje = e.message
      })
    })
    expect(mensaje).toContain('organización')
  })

  it('error de red en login', async () => {
    handler = (req) => (req.url === '/auth/me' ? ERR_401 : { status: 0, network: true })
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    let mensaje = ''
    await act(async () => {
      await holder.ctx.login('u', 'p', false).catch((e: Error) => {
        mensaje = e.message
      })
    })
    expect(mensaje).toContain('No fue posible conectar')
  })
})

describe('AuthProvider — logout, expiración y limpieza de caché', () => {
  async function autenticado() {
    montar()
    await waitFor(() => expect(estado()).toBe('authenticated|acc-1|-'))
    queryClient.setQueryData(['equipos'], [{ id: 1, org: 'A' }])
  }

  it('logout: envía CSRF, limpia caché y token, vuelve a unauthenticated', async () => {
    await autenticado()
    await act(() => holder.ctx.logout())
    const logout = llamadas('post', '/auth/logout')[0]
    expect(logout.headers['X-CSRF-Token']).toBe('csrf-A')
    expect(queryClient.getQueryData(['equipos'])).toBeUndefined()
    expect(getCsrfToken()).toBeNull()
    expect(estado()).toBe('unauthenticated|-|-')
  })

  it('logout limpia el estado local aunque el servidor no responda', async () => {
    await autenticado()
    handler = (req) =>
      req.url === '/auth/logout' ? { status: 0, network: true } : { status: 200, data: {} }
    await act(() => holder.ctx.logout())
    expect(estado()).toBe('unauthenticated|-|-')
    expect(queryClient.getQueryData(['equipos'])).toBeUndefined()
  })

  it('401 en cualquier solicitud: aviso de expiración y caché limpia', async () => {
    await autenticado()
    handler = () => ERR_401
    await act(async () => {
      await api.get('/equipos').catch(() => undefined)
    })
    expect(estado()).toContain('unauthenticated|-|Su sesión expiró')
    expect(queryClient.getQueryData(['equipos'])).toBeUndefined()
    expect(getCsrfToken()).toBeNull()
  })

  it('cuenta A cierra sesión y cuenta B inicia: no queda ningún dato de A', async () => {
    await autenticado()
    await act(() => holder.ctx.logout())
    handler = (req) => {
      if (req.url === '/auth/login') return { status: 200, data: authFixture('acc-2', 'csrf-B', 'Otra Persona') }
      return { status: 200, data: {} }
    }
    queryClient.setQueryData(['stock', 1], 'datos-de-A') // residuo hipotético
    await act(() => holder.ctx.login('otra', 'x', false))
    expect(estado()).toBe('authenticated|acc-2|-')
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
    expect(getCsrfToken()).toBe('csrf-B')
  })

  it('403 CSRF_FAILED re-sincroniza el token con /auth/me y el siguiente envío lo usa', async () => {
    await autenticado()
    let rotado = false
    handler = (req) => {
      if (req.url === '/auth/me') {
        rotado = true
        return { status: 200, data: meFixture('acc-1', 'csrf-NUEVO') }
      }
      if (req.method === 'post' && !rotado) {
        return { status: 403, data: { error: { code: 'CSRF_FAILED', message: 'Solicitud no válida' } } }
      }
      return { status: 200, data: {} }
    }
    await act(async () => {
      await api.post('/movimientos', {}).catch(() => undefined)
    })
    await waitFor(() => expect(getCsrfToken()).toBe('csrf-NUEVO'))
    await act(async () => {
      await api.post('/movimientos', {})
    })
    const posts = llamadas('post', '/movimientos')
    expect(posts[1].headers['X-CSRF-Token']).toBe('csrf-NUEVO')
    expect(estado()).toBe('authenticated|acc-1|-')
  })

  it('getMe concurrente comparte una única solicitud', async () => {
    await Promise.all([getMe(), getMe()]).catch(() => undefined)
    const n = llamadas('get', '/auth/me').length
    // una por restauración inicial no existe aquí (sin provider): exactamente 1
    expect(n).toBe(1)
  })
})

describe('AuthProvider — almacenamiento del navegador', () => {
  it('ningún dato de sesión, token, rol u organización se guarda en el navegador', async () => {
    montar()
    await waitFor(() => expect(estado()).toBe('authenticated|acc-1|-'))
    await act(() => holder.ctx.logout())
    handler = (req) =>
      req.url === '/auth/login'
        ? { status: 200, data: authFixture('acc-1', 'csrf-SECRETO') }
        : { status: 200, data: {} }
    await act(() => holder.ctx.login('operador', 'clave-secreta-123', true))
    const volcado = JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage })
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
    for (const secreto of ['csrf-SECRETO', 'clave-secreta-123', 'TC', 'demo', 'inv_general.ver', 'p2_session']) {
      expect(volcado).not.toContain(secreto)
    }
    if (typeof indexedDB !== 'undefined') {
      const bases = await indexedDB.databases?.()
      expect(bases ?? []).toHaveLength(0)
    }
  })
})

describe('AuthProvider — paso TOTP de acceso PA/OA (REQ-MFA-009)', () => {
  const admin = (role: string, csrf: string) => ({
    ...authFixture('acc-oa', csrf, 'Administrador'),
    role,
    permissions: [],
  })
  let verify: { status: number; data?: unknown }

  beforeEach(() => {
    verify = { status: 200, data: { elevated_until: '2026-12-16T12:05:00Z' } }
    let verificado = false
    handler = (req) => {
      if (req.url === '/auth/login') return { status: 200, data: admin('OA', 'csrf-L') }
      if (req.url === '/auth/totp/verify') {
        if (verify.status === 200) verificado = true
        return verify
      }
      if (req.url === '/auth/me') {
        return verificado
          ? { status: 200, data: { ...meFixture('acc-oa', 'csrf-ME'), role: 'OA' } }
          : { status: 401, data: { error: { code: 'MFA_LOGIN_REQUIRED', message: 'x' } } }
      }
      if (req.url === '/auth/logout') return { status: 204 }
      return { status: 200, data: {} }
    }
  })

  async function pendiente() {
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    await act(() => holder.ctx.login('admin.dms', 'x', false))
    expect(estado()).toBe('mfa_pendiente|-|-')
  }

  it.each(['PA', 'OA'])('%s: login deja mfa_pendiente sin principal y con el CSRF del login', async (role) => {
    handler = (req) =>
      req.url === '/auth/login'
        ? { status: 200, data: admin(role, 'csrf-L') }
        : { status: 401, data: { error: { code: 'MFA_LOGIN_REQUIRED' } } }
    await pendiente()
    expect(holder.ctx.user).toBeNull()
    expect(getCsrfToken()).toBe('csrf-L')
  })

  it('completarMfa: verify con el CSRF del login, luego /auth/me; entra con el token de /auth/me', async () => {
    await pendiente()
    await act(() => holder.ctx.completarMfa('123456'))
    expect(estado()).toBe('authenticated|acc-oa|-')
    expect(holder.ctx.user?.role).toBe('OA')
    expect(getCsrfToken()).toBe('csrf-ME')
    const verifyReq = llamadas('post', '/auth/totp/verify')[0]
    expect(verifyReq.data).toEqual({ code: '123456' })
    expect(verifyReq.headers['X-CSRF-Token']).toBe('csrf-L')
    const urls = backend.calls.map((c) => c.url)
    expect(urls.lastIndexOf('/auth/me')).toBeGreaterThan(urls.indexOf('/auth/totp/verify'))
  })

  it('MFA_FAILED: rechaza «Código incorrecto» y el paso sigue pendiente', async () => {
    verify = { status: 401, data: { error: { code: 'MFA_FAILED', message: 'x' } } }
    await pendiente()
    let mensaje = ''
    await act(async () => {
      await holder.ctx.completarMfa('000000').catch((e: Error) => {
        mensaje = e.message
      })
    })
    expect(mensaje).toBe('Código incorrecto')
    expect(estado()).toBe('mfa_pendiente|-|-')
    expect(getCsrfToken()).toBe('csrf-L')
  })

  it.each([
    [429, 'MFA_CHALLENGE_CLOSED', 'Demasiados intentos; espere e inicie sesión de nuevo'],
    [429, 'MFA_THROTTLED', 'Demasiados intentos; espere e inicie sesión de nuevo'],
    [401, 'MFA_LOGIN_REQUIRED', 'Su sesión expiró'],
    [401, 'SESSION_INVALID', 'Su sesión expiró'],
  ])('%i %s termina el paso y vuelve a unauthenticated con aviso', async (status, code, aviso) => {
    verify = { status, data: { error: { code, message: 'x' } } }
    await pendiente()
    await act(() => holder.ctx.completarMfa('123456'))
    expect(estado()).toContain(`unauthenticated|-|${aviso}`)
    expect(getCsrfToken()).toBeNull()
  })

  it('cancelarMfa: POST /auth/logout con el CSRF del login y vuelve a unauthenticated', async () => {
    await pendiente()
    await act(() => holder.ctx.cancelarMfa())
    const logout = llamadas('post', '/auth/logout')
    expect(logout).toHaveLength(1)
    expect(logout[0].headers['X-CSRF-Token']).toBe('csrf-L')
    expect(estado()).toBe('unauthenticated|-|-')
    expect(getCsrfToken()).toBeNull()
  })

  it('403 MFA_ENROLLMENT_REQUIRED en login: mensaje del servidor y sin sesión', async () => {
    handler = (req) =>
      req.url === '/auth/login'
        ? {
            status: 403,
            data: {
              error: {
                code: 'MFA_ENROLLMENT_REQUIRED',
                message: 'La cuenta requiere configurar TOTP; contacte al administrador del servidor',
              },
            },
          }
        : ERR_401
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    let mensaje = ''
    await act(async () => {
      await holder.ctx.login('admin.nuevo', 'x', false).catch((e: Error) => {
        mensaje = e.message
      })
    })
    expect(mensaje).toBe('La cuenta requiere configurar TOTP; contacte al administrador del servidor')
    expect(estado()).toBe('unauthenticated|-|-')
    expect(getCsrfToken()).toBeNull()
  })

  it('recarga con sesión pendiente: /auth/me 401 MFA_LOGIN_REQUIRED deja unauthenticated', async () => {
    montar()
    await waitFor(() => expect(estado()).toBe('unauthenticated|-|-'))
    expect(llamadas('post', '/auth/totp/verify')).toHaveLength(0)
  })
})
