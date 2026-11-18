import { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import api from '../services/api'

// Backend simulado para pruebas de sesión (T27). Sustituye el adaptador de la
// instancia real de axios, de modo que los interceptores reales (credenciales,
// CSRF, 401) se ejercitan sin red ni credenciales reales.

export interface FakeReply {
  status: number
  data?: unknown
  /** Rechaza como error de red (sin respuesta). */
  network?: boolean
  delayMs?: number
}

export interface RecordedRequest {
  method: string
  url: string
  headers: Record<string, unknown>
  data: unknown
  withCredentials: boolean | undefined
}

export type FakeHandler = (req: RecordedRequest) => FakeReply

export function instalarBackend(handler: FakeHandler) {
  const calls: RecordedRequest[] = []
  const original = api.defaults.adapter
  api.defaults.adapter = async (config: InternalAxiosRequestConfig) => {
    const headers = (config.headers?.toJSON?.() ?? {}) as Record<string, unknown>
    let data: unknown = config.data
    if (typeof data === 'string') {
      try {
        data = JSON.parse(data)
      } catch {
        // cuerpo no JSON
      }
    }
    const req: RecordedRequest = {
      method: (config.method ?? 'get').toLowerCase(),
      url: config.url ?? '',
      headers,
      data,
      withCredentials: config.withCredentials,
    }
    calls.push(req)
    const reply = handler(req)
    if (reply.delayMs) await new Promise((r) => setTimeout(r, reply.delayMs))
    if (reply.network) {
      throw new AxiosError('Network Error', 'ERR_NETWORK', config)
    }
    const response = {
      status: reply.status,
      statusText: '',
      data: reply.data,
      headers: {},
      config,
      request: {},
    }
    if (reply.status >= 200 && reply.status < 300) return response
    throw new AxiosError(
      `HTTP ${reply.status}`,
      'ERR_BAD_REQUEST',
      config,
      {},
      response,
    )
  }
  return {
    calls,
    restaurar: () => {
      api.defaults.adapter = original
    },
  }
}

export function usuarioFixture(id = 'acc-1', nombre = 'Operador Uno') {
  return {
    account: { id, login: `user.${id}`, display_name: nombre },
    role: 'TC',
    organization: { id: 'org-1', slug: 'demo', display_name: 'Organización Demo' },
    permissions: ['inv_general.ver'],
    mfa_enrolled: false,
  }
}

export function authFixture(id = 'acc-1', csrf = 'csrf-A', nombre?: string) {
  return { ...usuarioFixture(id, nombre), csrf_token: csrf }
}

export function meFixture(id = 'acc-1', csrf = 'csrf-A', nombre?: string) {
  return { ...authFixture(id, csrf, nombre), elevated_until: null }
}

export const ERR_401 = {
  status: 401,
  data: { error: { code: 'SESSION_INVALID', message: 'Sesión inválida o expirada' } },
}
