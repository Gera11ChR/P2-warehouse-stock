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
import { AuthContext } from './authContext'
import type { AuthContextValue, AuthStatus, SessionUser } from './authContext'

interface AuthState {
  status: AuthStatus
  user: SessionUser | null
  notice: string | null
}

const INICIAL: AuthState = { status: 'loading', user: null, notice: null }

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
        throw new Error(mensajeErrorLogin(error), { cause: error })
      }
      if (generation !== getSessionGeneration()) return
      // Antes de mostrar la nueva sesión no debe quedar nada de la anterior.
      advanceSessionGeneration()
      void queryClient.cancelQueries()
      queryClient.clear()
      iniciarSesion({ ...data, elevated_until: null })
    },
    [iniciarSesion, queryClient],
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
    () => ({ ...state, login, logout, retry }),
    [state, login, logout, retry],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
