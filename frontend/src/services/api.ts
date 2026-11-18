import axios, { type InternalAxiosRequestConfig } from 'axios'

const configuredBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim()
const baseURL =
  (configuredBaseUrl || '/api/v1').replace(/\/+$/, '') || '/api/v1'

// T27 (REQ-AUTHN-004, REQ-UI-007): la sesión viaja únicamente en la cookie
// HttpOnly `p2_session` (el navegador la envía con `withCredentials`). El
// frontend NO envía identidad declarada (encabezado de actor retirado): la identidad y
// la autorización las resuelve el servidor a partir de la sesión.
const api = axios.create({ baseURL, withCredentials: true })

// Token CSRF: solo en memoria del módulo. Nunca en localStorage,
// sessionStorage, IndexedDB ni en el bundle. El servidor lo entrega en el
// cuerpo de /auth/login y /auth/me (cada /auth/me lo rota).
let csrfToken: string | null = null

// T31-F2/F3: identifica únicamente la vida del estado cliente en memoria.
// No es una credencial ni sustituye la sesión que valida el servidor.
let sessionGeneration = 0
const requestGenerations = new WeakMap<InternalAxiosRequestConfig, number>()

export function getSessionGeneration(): number {
  return sessionGeneration
}

export function advanceSessionGeneration(): number {
  return ++sessionGeneration
}

export function setCsrfToken(token: string | null): void {
  csrfToken = token
}

export function getCsrfToken(): string | null {
  return csrfToken
}

const METODOS_SEGUROS = new Set(['get', 'head', 'options'])

export interface SessionEventHandlers {
  /** Respuesta 401 en una solicitud distinta del inicio de sesión. */
  onUnauthorized?: () => void
  /** 403 CSRF_FAILED en una escritura: el token en memoria quedó obsoleto. */
  onCsrfFailed?: () => void
}

let handlers: SessionEventHandlers = {}

/** Registra (o limpia con `{}`) los manejadores de eventos de sesión. */
export function setSessionEventHandlers(next: SessionEventHandlers): void {
  handlers = next
}

function esLogin(config: InternalAxiosRequestConfig | undefined): boolean {
  return (config?.url ?? '').replace(/\/+$/, '').endsWith('/auth/login')
}

api.interceptors.request.use((config) => {
  requestGenerations.set(config, sessionGeneration)
  const metodo = (config.method ?? 'get').toLowerCase()
  if (!METODOS_SEGUROS.has(metodo) && csrfToken !== null) {
    config.headers.set('X-CSRF-Token', csrfToken)
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error: unknown) => {
    if (axios.isAxiosError(error) && error.response) {
      const generation = error.config && requestGenerations.get(error.config)
      // Un rechazo de la sesión anterior no debe cerrar ni resincronizar la nueva.
      if (generation !== undefined && generation !== sessionGeneration) {
        return Promise.reject(error)
      }
      const { status, data } = error.response
      const codigo =
        typeof data === 'object' && data !== null
          ? (data as { error?: { code?: unknown } }).error?.code
          : undefined
      // Un código TOTP incorrecto (401 MFA_FAILED) no significa que la sesión
      // haya terminado: la sesión sigue vigente y solo falló la elevación.
      if (status === 401 && !esLogin(error.config) && codigo !== 'MFA_FAILED') {
        handlers.onUnauthorized?.()
      } else if (status === 403) {
        const metodo = (error.config?.method ?? 'get').toLowerCase()
        if (codigo === 'CSRF_FAILED' && !METODOS_SEGUROS.has(metodo)) {
          handlers.onCsrfFailed?.()
        }
      }
    }
    return Promise.reject(error)
  },
)

export default api
