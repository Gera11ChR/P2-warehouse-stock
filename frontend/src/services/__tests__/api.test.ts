import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import api, {
  getCsrfToken,
  setCsrfToken,
  setSessionEventHandlers,
} from '../api'
import { instalarBackend } from '../../test/fakeBackend'

// T27 — cliente HTTP: cookies, CSRF en memoria, sin X-Actor, eventos de sesión.

function fuentesProduccion(): Record<string, string> {
  const crudo = import.meta.glob(
    [
      '/src/**/*.{ts,tsx}',
      '!/src/**/__tests__/**',
      '!/src/test/**',
      '!/src/**/*.test.*',
    ],
    { query: '?raw', import: 'default', eager: true },
  ) as Record<string, string>
  // Solo código: los comentarios pueden mencionar los términos buscados.
  return Object.fromEntries(
    Object.entries(crudo).map(([ruta, texto]) => [
      ruta,
      texto.replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, ''),
    ]),
  )
}

let backend: ReturnType<typeof instalarBackend>
let respuesta = { status: 200, data: {} as unknown }

beforeEach(() => {
  respuesta = { status: 200, data: {} }
  backend = instalarBackend(() => respuesta)
  setCsrfToken(null)
  setSessionEventHandlers({})
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
  setSessionEventHandlers({})
})

describe('api — credenciales y sin X-Actor', () => {
  it('envía credenciales (cookies) y nunca X-Actor', async () => {
    await api.get('/equipos')
    await api.post('/equipos', {})
    for (const call of backend.calls) {
      expect(call.withCredentials).toBe(true)
      const nombres = Object.keys(call.headers).map((h) => h.toLowerCase())
      expect(nombres).not.toContain('x-actor')
    }
  })

  it('ningún archivo fuente de producción usa el encabezado X-Actor', () => {
    const archivos = fuentesProduccion()
    expect(Object.keys(archivos).length).toBeGreaterThan(20)
    const infractores = Object.entries(archivos)
      .filter(([, texto]) => /['"`]x-actor['"`]/i.test(texto))
      .map(([ruta]) => ruta)
    expect(infractores).toEqual([])
  })

  it('ningún fuente de producción usa localStorage, sessionStorage ni IndexedDB', () => {
    const infractores = Object.entries(fuentesProduccion())
      .filter(([, texto]) => /\b(localStorage|sessionStorage|indexedDB)\b/.test(texto))
      .map(([ruta]) => ruta)
    expect(infractores).toEqual([])
  })
})

describe('api — token CSRF en memoria', () => {
  it('añade X-CSRF-Token en escrituras y no en lecturas', async () => {
    setCsrfToken('tok-1')
    await api.get('/x')
    await api.post('/x', {})
    await api.patch('/x', {})
    await api.put('/x', {})
    await api.delete('/x')
    const por = Object.fromEntries(
      backend.calls.map((c) => [c.method, c.headers['X-CSRF-Token']]),
    )
    expect(por.get).toBeUndefined()
    expect(por.post).toBe('tok-1')
    expect(por.patch).toBe('tok-1')
    expect(por.put).toBe('tok-1')
    expect(por.delete).toBe('tok-1')
  })

  it('no envía el encabezado si no hay token y lo olvida al limpiarlo', async () => {
    await api.post('/x', {})
    setCsrfToken('tok-2')
    setCsrfToken(null)
    await api.post('/x', {})
    expect(getCsrfToken()).toBeNull()
    expect(backend.calls.every((c) => c.headers['X-CSRF-Token'] === undefined)).toBe(true)
  })

  it('no persiste el token en el almacenamiento del navegador', () => {
    setCsrfToken('tok-secreto')
    expect(JSON.stringify({ ...localStorage })).not.toContain('tok-secreto')
    expect(JSON.stringify({ ...sessionStorage })).not.toContain('tok-secreto')
  })
})

describe('api — eventos de sesión', () => {
  it('401 en una solicitud normal invoca onUnauthorized', async () => {
    const onUnauthorized = vi.fn()
    setSessionEventHandlers({ onUnauthorized })
    respuesta = { status: 401, data: {} }
    await expect(api.get('/equipos')).rejects.toBeTruthy()
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it('401 del inicio de sesión (credenciales inválidas) no cuenta como expiración', async () => {
    const onUnauthorized = vi.fn()
    setSessionEventHandlers({ onUnauthorized })
    respuesta = { status: 401, data: {} }
    await expect(api.post('/auth/login', {})).rejects.toBeTruthy()
    expect(onUnauthorized).not.toHaveBeenCalled()
  })

  it('403 CSRF_FAILED en escritura invoca onCsrfFailed; otros 403 y lecturas no', async () => {
    const onCsrfFailed = vi.fn()
    setSessionEventHandlers({ onCsrfFailed })
    respuesta = { status: 403, data: { error: { code: 'CSRF_FAILED' } } }
    await expect(api.post('/x', {})).rejects.toBeTruthy()
    expect(onCsrfFailed).toHaveBeenCalledTimes(1)
    await expect(api.get('/x')).rejects.toBeTruthy()
    respuesta = { status: 403, data: { error: { code: 'PERMISSION_DENIED' } } }
    await expect(api.post('/x', {})).rejects.toBeTruthy()
    expect(onCsrfFailed).toHaveBeenCalledTimes(1)
  })

  it('propaga el error original al llamador', async () => {
    respuesta = { status: 409, data: { error: { code: 'X', message: 'm' } } }
    await expect(api.post('/x', {})).rejects.toMatchObject({
      response: { status: 409 },
    })
  })

  it('401 MFA_FAILED (código TOTP incorrecto) no cuenta como sesión expirada', async () => {
    const onUnauthorized = vi.fn()
    setSessionEventHandlers({ onUnauthorized })
    respuesta = { status: 401, data: { error: { code: 'MFA_FAILED' } } }
    await expect(api.post('/auth/totp/verify', { code: '000000' })).rejects.toBeTruthy()
    expect(onUnauthorized).not.toHaveBeenCalled()
    respuesta = { status: 401, data: { error: { code: 'SESSION_INVALID' } } }
    await expect(api.post('/auth/totp/verify', { code: '000000' })).rejects.toBeTruthy()
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })
})
