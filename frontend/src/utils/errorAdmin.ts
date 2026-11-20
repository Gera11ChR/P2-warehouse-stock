import axios from 'axios'

// Mensajes en español para los errores de administración de cuentas y
// permisos (T29, AC-UI-007.1). El servidor decide; aquí solo se redacta lo que
// ya resolvió, con el código canónico `{error:{code,message}}` del contrato.

export function codigoError(error: unknown): string | undefined {
  if (!axios.isAxiosError(error)) return undefined
  const data: unknown = error.response?.data
  if (typeof data !== 'object' || data === null) return undefined
  const err = (data as { error?: { code?: unknown } }).error
  return typeof err?.code === 'string' ? err.code : undefined
}

export function estadoHttp(error: unknown): number | undefined {
  return axios.isAxiosError(error) ? error.response?.status : undefined
}

export function esMfaRequerido(error: unknown): boolean {
  return estadoHttp(error) === 403 && codigoError(error) === 'MFA_REQUIRED'
}

const POR_CODIGO: Record<string, string> = {
  MFA_REQUIRED: 'Esta operación requiere verificar su código TOTP.',
  MFA_FAILED: 'El código TOTP es incorrecto o ya fue utilizado. Verifique e intente de nuevo.',
  MFA_CHALLENGE_CLOSED:
    'Se agotaron los intentos de verificación de esta sesión. Cierre sesión e ingrese de nuevo.',
  MFA_THROTTLED:
    'Demasiados intentos de verificación. Espere unos minutos antes de intentarlo otra vez.',
  PERMISSION_DENIED: 'Su cuenta no tiene permiso para realizar esta operación.',
  AUTHORIZATION_FAILED: 'Su cuenta no tiene permiso para realizar esta operación.',
  ROUTE_NOT_ALLOWED: 'Su cuenta no tiene permiso para realizar esta operación.',
  CSRF_FAILED: 'La solicitud no pudo validarse. Intente de nuevo.',
  ACCOUNT_NOT_FOUND:
    'La cuenta ya no existe en su organización. Actualice la lista e intente de nuevo.',
  PLATFORM_IDENTITY_PROTECTED:
    'Las identidades de plataforma no se administran desde esta pantalla.',
  SELF_CHANGE_DENIED: 'No puede modificar su propia cuenta ni sus propios permisos.',
  LAST_OA_PROTECTED:
    'No se puede desactivar ni cambiar de rol al último Administrador activo de la organización.',
  INVALID_LOGIN: 'El usuario no es válido. Revise los caracteres permitidos.',
  INVALID_DISPLAY_NAME: 'El nombre no es válido.',
  INVALID_ROLE: 'El rol seleccionado no es válido.',
  INVALID_PASSWORD: 'La contraseña no cumple la política (de 12 a 128 caracteres).',
  LOGIN_ALREADY_EXISTS: 'Ya existe una cuenta con ese usuario.',
  UNIT_NOT_FOUND: 'Alguna de las Unidades seleccionadas no existe o está inactiva.',
  UNIT_ASSIGNMENT_CONFLICT: 'Una de las Unidades ya está asignada a otra cuenta.',
  FIXED_ROLE_PERMISSIONS:
    'Los permisos de Administrador y de Plataforma son fijos y no se editan.',
  PERMISSION_OUTSIDE_CEILING: 'Alguno de los permisos excede el límite configurable del rol.',
  PERMISSION_NOT_HELD: 'No puede otorgar permisos que su propia cuenta no posee.',
  INVALID_PROVISIONING_REQUEST:
    'La solicitud no es válida. Revise el identificador (slug), el nombre y los datos del primer Administrador.',
  ORGANIZATION_ALREADY_EXISTS: 'Ya existe una organización registrada con ese identificador.',
  PROVISIONING_REQUEST_PENDING:
    'Ya existe una solicitud de aprovisionamiento en curso para ese identificador.',
  ORGANIZATION_NOT_FOUND: 'La organización ya no existe. Actualice la lista e intente de nuevo.',
  TENANT_NOT_ACTIVE: 'La organización no está activa.',
  TENANT_CONTEXT_REQUIRED: 'Su cuenta no tiene una organización asociada para esta operación.',
  SERVICE_UNAVAILABLE: 'El servicio no está disponible en este momento. Intente más tarde.',
  CONTROL_UNAVAILABLE: 'El servicio no está disponible en este momento. Intente más tarde.',
  TENANT_UNAVAILABLE: 'El servicio no está disponible en este momento. Intente más tarde.',
}

/** Texto operativo para un fallo de administración; `fallback` si no se reconoce. */
export function mensajeErrorAdmin(
  error: unknown,
  fallback = 'No fue posible completar la operación. Intente de nuevo.',
): string {
  if (!axios.isAxiosError(error) || !error.response) {
    return 'No fue posible conectar con el servidor. Verifique la conexión e intente de nuevo.'
  }
  const codigo = codigoError(error)
  if (codigo && POR_CODIGO[codigo]) return POR_CODIGO[codigo]
  const { status } = error.response
  if (status === 401) return 'Su sesión expiró. Inicie sesión nuevamente.'
  if (status === 403) return POR_CODIGO.PERMISSION_DENIED
  if (status === 422) return 'Revise los datos ingresados.'
  if (status === 429) return 'Demasiados intentos. Espere unos minutos e intente de nuevo.'
  if (status >= 500) return POR_CODIGO.SERVICE_UNAVAILABLE
  return fallback
}

/** 403 por falta de permiso (no MFA): la pantalla muestra estado «sin acceso». */
export function esAccesoDenegado(error: unknown): boolean {
  return estadoHttp(error) === 403 && !esMfaRequerido(error)
}
