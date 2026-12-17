import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import {
  advanceSessionGeneration,
  getSessionGeneration,
  setCsrfToken,
  setSessionEventHandlers,
} from '../services/api'
import {
  MSG_ORGANIZACION_INACTIVA,
  MSG_SESION_EXPIRADA,
  esErrorDeOrganizacion,
  esErrorDeServicio,
  getMe,
  loginRequest,
  logoutRequest,
  mensajeErrorLogin,
} from '../services/auth'
import { verificarTotp } from '../services/usuarios'
import { codigoError } from '../utils/errorAdmin'
import { AuthContext } from './authContext'
import type { AuthContextValue, AuthStatus, SessionUser } from './authContext'

interface AuthState {
  status: AuthStatus
  user: SessionUser | null
  notice: string | null
}

const INICIAL: AuthState = { status: 'loading', user: null, notice: null }

// REQ-MFA-009 (D2): PA y OA completan el acceso con un código TOTP.
const ROLES_CON_TOTP = new Set(['PA', 'OA'])
const MSG_MFA_INTENTOS = 'Demasiados intentos; espere e inicie sesión de nuevo'
const MSG_MFA_INSCRIPCION =
  'La cuenta requiere configurar TOTP; contacte al administrador del servidor'

/**
 * Capa de sesión (T27, REQ-UI-003 / REQ-AUTHN-004). Todo el estado vive en
 * memoria de React: nada se guarda en localStorage, sessionStorage ni
 * IndexedDB. El servidor es la única autoridad de identidad y permisos; este
 * proveedor solo refleja `/auth/me`.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [state, setState] = useState<AuthState>(INICIAL)
  const stateRef = useRef<AuthState>(INICIAL)
  const cerrandoRef = useRef(false)

  const apply = useCallback((next: AuthState) => {
    stateRef.current = next
    setState(next)
  }, [])

  // Cierra la sesión local: token CSRF, caché y datos protegidos de React Query.
  const terminarSesion = useCallback(
    (notice: string | null) => {
      advanceSessionGeneration()
      setCsrfToken(null)
      void queryClient.cancelQueries()
      queryClient.clear()
      apply({ status: 'unauthenticated', user: null, notice })
    },
    [apply, queryClient],
  )

  const iniciarSesion = useCallback(
    (data: Awaited<ReturnType<typeof getMe>>) => {
      const { csrf_token: token, ...usuario } = data
      const sesion: SessionUser = {
        account: usuario.account,
        role: usuario.role,
        organization: usuario.organization,
        permissions: usuario.permissions,
        mfa_enrolled: usuario.mfa_enrolled,
      }
      const previo = stateRef.current.user
      if (previo !== null && previo.account.id !== sesion.account.id) {
        advanceSessionGeneration()
        // Cambio de cuenta: ningún dato de la cuenta anterior debe sobrevivir.
        void queryClient.cancelQueries()
        queryClient.clear()
      }
      setCsrfToken(token)
      apply({ status: 'authenticated', user: sesion, notice: null })
    },
    [apply, queryClient],
  )

  const restaurar = useCallback(() => {
    let vigente = true
    const generation = getSessionGeneration()
    getMe()
      .then((me) => {
        if (vigente && generation === getSessionGeneration()) iniciarSesion(me)
      })
      .catch((error: unknown) => {
        if (!vigente || generation !== getSessionGeneration()) return
        if (esErrorDeServicio(error)) {
          apply({ status: 'unavailable', user: null, notice: null })
        } else {
          terminarSesion(
            esErrorDeOrganizacion(error) ? MSG_ORGANIZACION_INACTIVA : null,
          )
        }
      })
    return () => {
      vigente = false
    }
  }, [apply, iniciarSesion, terminarSesion])

  // Restauración de sesión al cargar la aplicación (recarga incluida).
  useEffect(() => restaurar(), [restaurar])

  // 401 fuera del login / 403 CSRF_FAILED procedentes del cliente HTTP.
  useEffect(() => {
    setSessionEventHandlers({
      onUnauthorized: () => {
        if (stateRef.current.status === 'authenticated') {
          terminarSesion(MSG_SESION_EXPIRADA)
        }
      },
      onCsrfFailed: () => {
        if (stateRef.current.status !== 'authenticated' || cerrandoRef.current) {
          return
        }
        // Token obsoleto (p. ej. otra pestaña rotó el token): re-sincroniza
        // sin reintentar automáticamente la escritura.
        const generation = getSessionGeneration()
        const accountId = stateRef.current.user?.account.id
        getMe()
          .then((me) => {
            if (
              generation === getSessionGeneration() &&
              stateRef.current.status === 'authenticated' &&
              stateRef.current.user?.account.id === accountId &&
              me.account.id === accountId
            ) {
              setCsrfToken(me.csrf_token)
            }
          })
          .catch(() => undefined)
      },
    })
    return () => setSessionEventHandlers({})
  }, [terminarSesion])

  const login = useCallback(
    async (login: string, password: string, persistent: boolean) => {
      const generation = advanceSessionGeneration()
      let data
      try {
        data = await loginRequest({ login, password, persistent })
      } catch (error) {
        // Administrador sin TOTP inscrito: el servidor explica qué hacer.
        if (codigoError(error) === 'MFA_ENROLLMENT_REQUIRED') {
          const servidor = axios.isAxiosError(error)
            ? (error.response?.data as { error?: { message?: unknown } } | undefined)
                ?.error?.message
            : undefined
          throw new Error(
            typeof servidor === 'string' && servidor !== '' ? servidor : MSG_MFA_INSCRIPCION,
            { cause: error },
          )
        }
        throw new Error(mensajeErrorLogin(error), { cause: error })
      }
      if (generation !== getSessionGeneration()) return
      // Antes de mostrar la nueva sesión no debe quedar nada de la anterior.
      advanceSessionGeneration()
      void queryClient.cancelQueries()
      queryClient.clear()
      if (ROLES_CON_TOTP.has(data.role)) {
        // Sesión pendiente: el CSRF del login solo sirve para verificar el
        // código o cerrar; no hay principal hasta que `/auth/me` lo entregue.
        setCsrfToken(data.csrf_token)
        apply({ status: 'mfa_pendiente', user: null, notice: null })
        return
      }
      iniciarSesion({ ...data, elevated_until: null })
    },
    [apply, iniciarSesion, queryClient],
  )

  const completarMfa = useCallback(
    async (codigo: string) => {
      if (stateRef.current.status !== 'mfa_pendiente') return
      const generation = getSessionGeneration()
      try {
        await verificarTotp(codigo)
      } catch (error) {
        if (generation !== getSessionGeneration()) return
        const codigoServidor = codigoError(error)
        if (codigoServidor === 'MFA_FAILED') {
          throw new Error('Código incorrecto', { cause: error })
        }
        if (codigoServidor === 'MFA_CHALLENGE_CLOSED' || codigoServidor === 'MFA_THROTTLED') {
          terminarSesion(MSG_MFA_INTENTOS)
          return
        }
        if (axios.isAxiosError(error) && error.response?.status === 401) {
          // MFA_LOGIN_REQUIRED / SESSION_INVALID: la sesión pendiente expiró.
          terminarSesion(MSG_SESION_EXPIRADA)
          return
        }
        throw new Error(mensajeErrorLogin(error), { cause: error })
      }
      if (generation !== getSessionGeneration()) return
      // El servidor rotó la sesión: el CSRF del login murió con la pendiente.
      // El nuevo token y el principal llegan solo de `/auth/me`.
      const sesionNueva = advanceSessionGeneration()
      setCsrfToken(null)
      try {
        const me = await getMe()
        if (sesionNueva === getSessionGeneration()) iniciarSesion(me)
      } catch (error) {
        if (sesionNueva !== getSessionGeneration()) return
        if (esErrorDeServicio(error)) {
          apply({ status: 'unavailable', user: null, notice: null })
        } else {
          terminarSesion(
            esErrorDeOrganizacion(error) ? MSG_ORGANIZACION_INACTIVA : MSG_SESION_EXPIRADA,
          )
        }
      }
    },
    [apply, iniciarSesion, terminarSesion],
  )

  const logout = useCallback(async () => {
    const generation = advanceSessionGeneration()
    cerrandoRef.current = true
    try {
      try {
        await logoutRequest()
      } catch (error) {
        const csrf =
          axios.isAxiosError(error) &&
          error.response?.status === 403 &&
          (error.response.data as { error?: { code?: string } } | undefined)
            ?.error?.code === 'CSRF_FAILED'
        if (csrf && generation === getSessionGeneration()) {
          try {
            const me = await getMe()
            if (generation !== getSessionGeneration()) return
            setCsrfToken(me.csrf_token)
            await logoutRequest()
          } catch {
            // El cierre local continúa aunque el servidor no responda.
          }
        }
      }
    } finally {
      if (generation === getSessionGeneration()) terminarSesion(null)
      cerrandoRef.current = false
    }
  }, [terminarSesion])

  const retry = useCallback(() => {
    apply({ status: 'loading', user: null, notice: null })
    restaurar()
  }, [apply, restaurar])

  const value = useMemo<AuthContextValue>(
    () => ({ ...state, login, logout, retry, completarMfa, cancelarMfa: logout }),
    [state, login, logout, retry, completarMfa],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
