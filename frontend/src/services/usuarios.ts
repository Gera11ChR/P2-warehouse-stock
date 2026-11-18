import api from './api'

// T29 — contrato congelado en T25 (openapi.snapshot.json):
//   GET   /usuarios                 -> UserOut[]
//   POST  /usuarios   UserCreate    -> UserOut (201)
//   PATCH /usuarios/{account_id}    UserUpdate -> UserOut
//   GET   /permisos                 -> PermissionsOut
//   PUT   /permisos/{account_id}    PermissionsUpdate -> AccountPermissionsOut
//   POST  /auth/totp/verify {code}  -> TotpVerifyResponse
// Las escrituras exigen elevación TOTP vigente (403 MFA_REQUIRED), CSRF y
// Origin. Las mutaciones usan siempre el `id` estable de la cuenta.

export interface UnitAssignment {
  equipo_id: number
  nombre: string
  is_active: boolean
}

export interface UserOut {
  id: string
  login: string
  display_name: string
  role: string
  active: boolean
  mfa_enrolled: boolean
  units: UnitAssignment[]
  grants: string[]
  permissions: string[]
}

export interface UserCreatePayload {
  login: string
  display_name: string
  role: string
  password: string
  active?: boolean
  unit_ids?: number[]
}

export interface UserUpdatePayload {
  display_name?: string | null
  role?: string | null
  active?: boolean | null
  unit_ids?: number[] | null
}

export interface RolePermissions {
  initial: string[]
  ceiling: string[]
  configurable: string[]
}

export interface AccountPermissions {
  account_id: string
  login: string
  display_name: string
  role: string
  active: boolean
  grants: string[]
  permissions: string[]
}

export interface PermissionsOut {
  roles: Record<string, RolePermissions>
  accounts: AccountPermissions[]
}

export interface TotpVerifyResponse {
  elevated_until: string
  ttl_seconds: number
}

export async function listUsuarios(): Promise<UserOut[]> {
  const { data } = await api.get<UserOut[]>('/usuarios')
  return data
}

export async function crearUsuario(payload: UserCreatePayload): Promise<UserOut> {
  const { data } = await api.post<UserOut>('/usuarios', payload)
  return data
}

export async function editarUsuario(
  accountId: string,
  payload: UserUpdatePayload,
): Promise<UserOut> {
  const { data } = await api.patch<UserOut>(
    `/usuarios/${encodeURIComponent(accountId)}`,
    payload,
  )
  return data
}

export async function consultarPermisos(): Promise<PermissionsOut> {
  const { data } = await api.get<PermissionsOut>('/permisos')
  return data
}

export async function actualizarPermisos(
  accountId: string,
  permissions: string[],
): Promise<AccountPermissions> {
  const { data } = await api.put<AccountPermissions>(
    `/permisos/${encodeURIComponent(accountId)}`,
    { permissions },
  )
  return data
}

export async function verificarTotp(code: string): Promise<TotpVerifyResponse> {
  const { data } = await api.post<TotpVerifyResponse>('/auth/totp/verify', { code })
  return data
}
