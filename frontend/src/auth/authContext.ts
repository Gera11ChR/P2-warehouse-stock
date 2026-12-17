import { createContext } from 'react'
import type { AuthResponse } from '../services/auth'

/** Datos de la sesión actual; el token CSRF vive solo en `services/api`. */
export type SessionUser = Omit<AuthResponse, 'csrf_token'>

export type AuthStatus =
  | 'loading'
  | 'authenticated'
  | 'unauthenticated'
  | 'unavailable'
  /** Contraseña aceptada para PA/OA: falta el código TOTP (REQ-MFA-009). */
  | 'mfa_pendiente'

export interface AuthContextValue {
  status: AuthStatus
  user: SessionUser | null
  /** Aviso para la pantalla de acceso (sesión expirada, organización inactiva). */
  notice: string | null
  /** Rechaza con un Error cuyo mensaje ya está en español. */
  login: (login: string, password: string, persistent: boolean) => Promise<void>
  logout: () => Promise<void>
  retry: () => void
  /**
   * Segundo paso del acceso PA/OA: verifica el código TOTP y solo entonces
   * entra con el principal de `/auth/me`. Rechaza con un Error en español si
   * el paso sigue abierto (p. ej. «Código incorrecto»); si el paso terminó,
   * vuelve al formulario de contraseña con el aviso correspondiente.
   */
  completarMfa: (codigo: string) => Promise<void>
  /** Abandona el paso TOTP: cierra la sesión pendiente en el servidor. */
  cancelarMfa: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)
