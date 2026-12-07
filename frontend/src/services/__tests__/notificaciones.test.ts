import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { setCsrfToken } from '../api'
import { instalarBackend, type FakeHandler } from '../../test/fakeBackend'
import {
  borrarNotificacion,
  listarNotificaciones,
  marcarNotificacionLeida,
} from '../notificaciones'

// S02 T11 — servicio de notificaciones sobre el cliente `api` real: las
// escrituras llevan X-CSRF-Token por su interceptor, la sesión viaja en la
// cookie y ninguna petición selecciona usuario ni organización.

const AVISO = {
  id: 's-1',
  tipo: 'STOCK_CRITICO',
  origen: 'Sección A',
  descripcion: 'Cable 12 hilos',
  cancelada: false,
  emitida_en: '2026-12-04T10:00:00Z',
  leida: false,
}

let backend: ReturnType<typeof instalarBackend>
let handler: FakeHandler

beforeEach(() => {
  setCsrfToken('csrf-T11')
  handler = () => ({ status: 200, data: {} })
  backend = instalarBackend((r) => handler(r))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

describe('services/notificaciones', () => {
  it('GET /notificaciones: sin CSRF (lectura), con credenciales y validado con Zod', async () => {
    handler = () => ({ status: 200, data: { total: 4, items: [AVISO] } })
    await expect(listarNotificaciones()).resolves.toEqual({ total: 4, items: [AVISO] })
    const [llamada] = backend.calls
    expect(llamada.method).toBe('get')
    expect(llamada.url).toBe('/notificaciones')
    expect(llamada.withCredentials).toBe(true)
    expect(llamada.headers['X-CSRF-Token']).toBeUndefined()
  })

  it('POST /notificaciones/{id}/leida lleva X-CSRF-Token', async () => {
    handler = () => ({ status: 200, data: { ...AVISO, leida: true } })
    await expect(marcarNotificacionLeida('s-1')).resolves.toMatchObject({ leida: true })
    const [llamada] = backend.calls
    expect(llamada.method).toBe('post')
    expect(llamada.url).toBe('/notificaciones/s-1/leida')
    expect(llamada.headers['X-CSRF-Token']).toBe('csrf-T11')
    expect(llamada.withCredentials).toBe(true)
  })

  it('DELETE /notificaciones/{id} lleva X-CSRF-Token', async () => {
    handler = () => ({ status: 204 })
    await expect(borrarNotificacion('t-9')).resolves.toBeUndefined()
    const [llamada] = backend.calls
    expect(llamada.method).toBe('delete')
    expect(llamada.url).toBe('/notificaciones/t-9')
    expect(llamada.headers['X-CSRF-Token']).toBe('csrf-T11')
  })

  it('ninguna petición selecciona usuario u organización desde el cliente', async () => {
    handler = (req) =>
      req.method === 'get'
        ? { status: 200, data: { total: 0, items: [] } }
        : req.method === 'post'
          ? { status: 200, data: AVISO }
          : { status: 204 }
    await listarNotificaciones()
    await marcarNotificacionLeida('s-1')
    await borrarNotificacion('s-1')
    for (const llamada of backend.calls) {
      expect(llamada.url).not.toMatch(/organization|org|account|usuario/i)
      expect(llamada.data).toBeUndefined()
      expect(Object.keys(llamada.headers).map((h) => h.toLowerCase())).not.toContain(
        'x-actor',
      )
    }
  })

  it('una respuesta fuera del contrato se rechaza (no se pinta)', async () => {
    handler = () => ({ status: 200, data: { total: 1, items: [{ ...AVISO, tipo: 'OTRO' }] } })
    await expect(listarNotificaciones()).rejects.toThrow()
    handler = () => ({ status: 200, data: { items: [] } })
    await expect(listarNotificaciones()).rejects.toThrow()
  })

  it('un 409 NOTIFICACION_NO_LEIDA se propaga como error', async () => {
    handler = () => ({
      status: 409,
      data: { error: { code: 'NOTIFICACION_NO_LEIDA', message: 'No leída', coordinates: null } },
    })
    await expect(borrarNotificacion('s-1')).rejects.toMatchObject({
      response: { status: 409 },
    })
  })
})
