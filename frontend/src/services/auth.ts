import axios from 'axios'
import api, { getSessionGeneration } from './api'

// T27 — contrato de sesión congelado en T25 (openapi.snapshot.json):
//   POST /auth/login  {login, password, persistent} -> AuthResponse
//   GET  /auth/me                                   -> MeResponse
//   POST /auth/logout                               -> 204
// Los tipos reflejan exactamente los esquemas reales; no se añaden campos.

export interface AuthAccount {
  id: string
  login: string
  display_name: string
}

export interface AuthOrganization {
  id: string
  slug: string
  display_name: string
}

export interface AuthResponse {
  account: AuthAccount
  role: string
  organization: AuthOrganization | null
  permissions: string[]
  csrf_token: string
  mfa_enrolled: boolean
}

export interface MeResponse extends AuthResponse {
  elevated_until: string | null
}

export interface LoginRequest {
  login: string
  password: string
  persistent: boolean
}

export async function loginRequest(body: LoginRequest): Promise<AuthResponse> {
  const { data } = await api.post<AuthResponse>('/auth/login', body)
  return data
}

// /auth/me rota el token CSRF en cada llamada: las llamadas concurrentes
// (p. ej. StrictMode en desarrollo) comparten una sola solicitud para no
// invalidar el token recién recibido.
let meEnVuelo: { generation: number; promise: Promise<MeResponse> } | null = null

export function getMe(): Promise<MeResponse> {
  const generation = getSessionGeneration()
  if (meEnVuelo === null || meEnVuelo.generation !== generation) {
    const promise = api
      .get<MeResponse>('/auth/me')
      .then((respuesta) => respuesta.data)
      .finally(() => {
        // Una respuesta antigua no libera el vuelo de otra sesión (T31-F3).
        if (meEnVuelo?.promise === promise) meEnVuelo = null
      })
    meEnVuelo = { generation, promise }
  }
  return meEnVuelo.promise
}

export async function logoutRequest(): Promise<void> {
  await api.post('/auth/logout')
}

function codigoError(error: unknown): string | undefined {
  if (!axios.isAxiosError(error)) return undefined
  const data: unknown = error.response?.data
  if (typeof data !== 'object' || data === null) return undefined
  const err = (data as { error?: { code?: unknown } }).error
  return typeof err?.code === 'string' ? err.code : undefined
}

/** Código de organización no operativa (403 TENANT_*), si aplica. */
export function esErrorDeOrganizacion(error: unknown): boolean {
  return (codigoError(error) ?? '').startsWith('TENANT_')
}

/** Error genérico de servicio no disponible o de red (sin respuesta 4xx). */
export function esErrorDeServicio(error: unknown): boolean {
  if (!axios.isAxiosError(error)) return true
  const status = error.response?.status
  return status === undefined || status >= 500
}

export const MSG_SESION_EXPIRADA =
  'Su sesión expiró o fue revocada. Inicie sesión nuevamente.'
export const MSG_ORGANIZACION_INACTIVA =
  'La organización de su cuenta no está activa. Contacte al administrador de la plataforma.'

/** Texto en español para un fallo de inicio de sesión (genérico por diseño). */
export function mensajeErrorLogin(error: unknown): string {
  if (!axios.isAxiosError(error) || !error.response) {
    return 'No fue posible conectar con el servidor. Verifique la conexión e intente de nuevo.'
  }
  const { status } = error.response
  if (status === 401) return 'Credenciales inválidas o cuenta inactiva.'
  if (status === 429) {
    return 'Demasiados intentos fallidos. Espere unos minutos antes de intentarlo de nuevo.'
  }
  if (status === 403 && esErrorDeOrganizacion(error)) {
    return MSG_ORGANIZACION_INACTIVA
  }
  if (status === 422) return 'Revise el usuario y la contraseña ingresados.'
  if (status >= 500) {
    return 'El servicio no está disponible en este momento. Intente más tarde.'
  }
  return 'No fue posible iniciar sesión. Intente de nuevo.'
}
