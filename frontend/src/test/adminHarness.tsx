import type { ReactElement, ReactNode } from 'react'
import { render } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AuthContext, type AuthContextValue, type SessionUser } from '../auth/authContext'
import { ToastProvider } from '../components/ToastProvider'
import { PERMISOS_POR_ROL } from './permisosPorRol'

export function sesionOA(extra: Partial<SessionUser> = {}): SessionUser {
  return {
    account: { id: 'oa-1', login: 'admin.dms', display_name: 'Administrador DMS' },
    role: 'OA',
    organization: { id: 'org-1', slug: 'dms', display_name: 'DMS Telecom SA' },
    permissions: [...PERMISOS_POR_ROL.OA],
    mfa_enrolled: true,
    ...extra,
  }
}

/** Contexto explícito para regresiones de páginas anteriores a S01; no cambia aserciones. */
export function withAdminSession(children: ReactNode) {
  const value: AuthContextValue = {
    status: 'authenticated', user: sesionOA(), notice: null,
    login: async () => undefined, logout: async () => undefined, retry: () => undefined,
    completarMfa: async () => undefined, cancelarMfa: async () => undefined,
  }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function renderAdmin(ui: ReactElement, user: SessionUser = sesionOA()) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const valor: AuthContextValue = {
    status: 'authenticated',
    user,
    notice: null,
    login: async () => undefined,
    logout: async () => undefined,
    retry: () => undefined,
    completarMfa: async () => undefined,
    cancelarMfa: async () => undefined,
  }
  const utils = render(
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={valor}>
        <ToastProvider>{ui}</ToastProvider>
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
  return { ...utils, client }
}

export const usuarioApi = (over: Record<string, unknown> = {}) => ({
  id: 'tc-1',
  login: 'tecnico01',
  display_name: 'Técnico 01',
  role: 'TC',
  active: true,
  mfa_enrolled: false,
  units: [{ equipo_id: 3, nombre: 'Unidad Norte', is_active: true }],
  grants: [],
  permissions: ['unidades.ver'],
  ...over,
})

export function sesionPA(extra: Partial<SessionUser> = {}): SessionUser {
  return {
    account: { id: 'pa-1', login: 'plataforma', display_name: 'Administrador de Plataforma' },
    role: 'PA',
    organization: null,
    permissions: [...PERMISOS_POR_ROL.PA],
    mfa_enrolled: true,
    ...extra,
  }
}
