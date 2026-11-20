import { createContext } from 'react'
import type { AuthResponse } from '../services/auth'

/** Datos de la sesión actual; el token CSRF vive solo en `services/api`. */
export type SessionUser = Omit<AuthResponse, 'csrf_token'>

export type AuthStatus =
  | 'loading'
  | 'authenticated'
  | 'unauthenticated'
  | 'unavailable'

export interface AuthContextValue {
  status: AuthStatus
  user: SessionUser | null
  /** Aviso para la pantalla de acceso (sesión expirada, organización inactiva). */
  notice: string | null
  /** Rechaza con un Error cuyo mensaje ya está en español. */
  login: (login: string, password: string, persistent: boolean) => Promise<void>
  logout: () => Promise<void>
  retry: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)
