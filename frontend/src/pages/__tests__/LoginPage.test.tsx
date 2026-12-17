import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { getCsrfToken, setCsrfToken } from '../../services/api'
import {
  ERR_401,
  authFixture,
  instalarBackend,
  meFixture,
  type FakeHandler,
  type FakeReply,
} from '../../test/fakeBackend'
import { AuthProvider } from '../../auth/AuthProvider'
import { useAuth } from '../../auth/useAuth'
import { AuthContext, type AuthContextValue } from '../../auth/authContext'
import LoginPage from '../LoginPage'

let backend: ReturnType<typeof instalarBackend>
let handler: FakeHandler

/** Compuerta mínima (como App): la aplicación solo se abre autenticado. */
function Puerta() {
  const { status } = useAuth()
  return status === 'authenticated' ? <p>Aplicación abierta</p> : <LoginPage />
}

async function montar() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const utils = render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <Puerta />
      </AuthProvider>
    </QueryClientProvider>,
  )
  await waitFor(() => expect(backend.calls.length).toBeGreaterThan(0))
  await screen.findByRole('form', { name: 'Inicio de sesión' })
  return utils
}

beforeEach(() => {
  setCsrfToken(null)
  handler = (req) => {
    if (req.url === '/auth/me') return ERR_401
    if (req.url === '/auth/login') return { status: 200, data: authFixture() }
    return { status: 200, data: {} }
  }
  backend = instalarBackend((r) => handler(r))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

const usuario = () => screen.getByLabelText('Usuario o correo')
const clave = () => screen.getByLabelText('Contraseña')
const entrar = () => screen.getByRole('button', { name: /Ingresar al sistema/ })

describe('LoginPage — contenido (AC-UI-001.1)', () => {
  it('muestra credenciales, preferencia de sesión, Cancelar e Ingresar al sistema', async () => {
    await montar()
    expect(usuario()).toHaveAttribute('autocomplete', 'username')
    expect(clave()).toHaveAttribute('type', 'password')
    expect(clave()).toHaveAttribute('autocomplete', 'current-password')
    expect(screen.getByLabelText('Mantener sesión iniciada')).not.toBeChecked()
    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeInTheDocument()
    expect(entrar()).toBeInTheDocument()
  })

  it('no hay selector de organización, tarjetas de demostración ni credenciales de prueba', async () => {
    const { container } = await montar()
    expect(screen.queryByRole('combobox')).not.toBeInTheDocument()
    expect(container.querySelector('select')).toBeNull()
    expect(screen.queryByLabelText(/organización/i)).not.toBeInTheDocument()
    const texto = container.textContent ?? ''
    for (const prohibido of [
      'Demo123',
      'Contraseña:',
      'perfil de prueba',
      'simulación',
      'Diseño de demostración',
      'MFA habilitado',
    ]) {
      expect(texto).not.toContain(prohibido)
    }
    expect(usuario()).toHaveValue('')
    expect(clave()).toHaveValue('')
  })

  it('muestra/oculta la contraseña con estado accesible', async () => {
    const user = userEvent.setup()
    await montar()
    const boton = screen.getByRole('button', { name: 'Mostrar contraseña' })
    expect(boton).toHaveAttribute('aria-pressed', 'false')
    await user.click(boton)
    expect(clave()).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: 'Ocultar contraseña' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    await user.click(screen.getByRole('button', { name: 'Ocultar contraseña' }))
    expect(clave()).toHaveAttribute('type', 'password')
  })
})

describe('LoginPage — validación, errores y foco (AC-UI-007.1)', () => {
  it('campos vacíos: mensajes accesibles, foco en el primero inválido y sin solicitud', async () => {
    const user = userEvent.setup()
    await montar()
    const antes = backend.calls.filter((c) => c.url === '/auth/login').length
    await user.click(entrar())
    expect(screen.getByText('Ingrese su usuario o correo.')).toBeInTheDocument()
    expect(usuario()).toHaveAttribute('aria-invalid', 'true')
    expect(usuario()).toHaveFocus()
    await user.type(usuario(), 'operador')
    await user.click(entrar())
    expect(clave()).toHaveFocus()
    expect(screen.getByText('Ingrese su contraseña.')).toBeInTheDocument()
    expect(backend.calls.filter((c) => c.url === '/auth/login').length).toBe(antes)
  })

  it('credenciales incorrectas: alerta específica, contraseña vaciada y foco en contraseña', async () => {
    const user = userEvent.setup()
    handler = (req) =>
      req.url === '/auth/login'
        ? { status: 401, data: { error: { code: 'AUTHENTICATION_FAILED' } } }
        : ERR_401
    await montar()
    await user.type(usuario(), 'operador')
    await user.type(clave(), 'mala')
    await user.click(entrar())
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Credenciales inválidas o cuenta inactiva.',
    )
    expect(clave()).toHaveValue('')
    expect(clave()).toHaveFocus()
    expect(usuario()).toHaveValue('operador')
  })

  it('bloqueo por intentos (429) muestra un mensaje distinto', async () => {
    const user = userEvent.setup()
    handler = (req) =>
      req.url === '/auth/login' ? { status: 429, data: {} } : ERR_401
    await montar()
    await user.type(usuario(), 'operador')
    await user.type(clave(), 'x')
    await user.click(entrar())
    expect(await screen.findByRole('alert')).toHaveTextContent('Demasiados intentos')
  })

  it('envía persistent=true al marcar «Mantener sesión iniciada» y Enter envía el formulario', async () => {
    const user = userEvent.setup()
    await montar()
    await user.type(usuario(), 'operador')
    await user.click(screen.getByLabelText('Mantener sesión iniciada'))
    await user.type(clave(), 'clave-de-prueba{Enter}')
    await waitFor(() =>
      expect(backend.calls.find((c) => c.url === '/auth/login')?.data).toEqual({
        login: 'operador',
        password: 'clave-de-prueba',
        persistent: true,
      }),
    )
  })

  it('deshabilita los controles y evita doble envío mientras se procesa', async () => {
    const user = userEvent.setup()
    handler = (req) =>
      req.url === '/auth/login'
        ? { status: 200, data: authFixture(), delayMs: 50 }
        : ERR_401
    await montar()
    await user.type(usuario(), 'operador')
    await user.type(clave(), 'x')
    await user.click(entrar())
    const boton = await screen.findByRole('button', { name: /Ingresando/ })
    expect(boton).toBeDisabled()
    expect(usuario()).toBeDisabled()
    await waitFor(() =>
      expect(backend.calls.filter((c) => c.url === '/auth/login')).toHaveLength(1),
    )
  })

  it('Cancelar limpia el formulario, oculta la contraseña y devuelve el foco al usuario', async () => {
    const user = userEvent.setup()
    await montar()
    await user.type(usuario(), 'operador')
    await user.type(clave(), 'secreta')
    await user.click(screen.getByRole('button', { name: 'Mostrar contraseña' }))
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(usuario()).toHaveValue('')
    expect(clave()).toHaveValue('')
    expect(clave()).toHaveAttribute('type', 'password')
    expect(usuario()).toHaveFocus()
  })

  it('muestra el aviso de sesión expirada que entrega el proveedor', () => {
    const valor: AuthContextValue = {
      status: 'unauthenticated',
      user: null,
      notice: 'Su sesión expiró o fue revocada. Inicie sesión nuevamente.',
      login: async () => undefined,
      logout: async () => undefined,
      retry: () => undefined,
      completarMfa: async () => undefined,
      cancelarMfa: async () => undefined,
    }
    render(
      <AuthContext.Provider value={valor}>
        <LoginPage />
      </AuthContext.Provider>,
    )
    expect(screen.getByRole('status')).toHaveTextContent('Su sesión expiró')
  })
})

// ============================================================================
// REQ-MFA-009 — paso TOTP del acceso PA/OA (MFA-009.1–4)
// ============================================================================

const ROL = (role: string, csrf: string) => ({
  ...authFixture('acc-oa', csrf, 'Administrador'),
  role,
  permissions: [],
})
const error = (status: number, code: string, message = 'x'): FakeReply => ({
  status,
  data: { error: { code, message } },
})
const MFA_LOGIN_REQUIRED = error(401, 'MFA_LOGIN_REQUIRED', 'Verificación TOTP requerida')
const codigo = () => screen.getByLabelText('Código de verificación (6 dígitos)')
const llamadas = (url: string) => backend.calls.filter((c) => c.url === url)

describe('LoginPage — paso TOTP de acceso (REQ-MFA-009)', () => {
  let verificado: boolean
  let respuestaVerify: FakeReply

  beforeEach(() => {
    verificado = false
    respuestaVerify = { status: 200, data: { elevated_until: '2026-12-16T12:05:00Z' } }
    handler = (req) => {
      if (req.url === '/auth/login') return { status: 200, data: ROL('OA', 'csrf-LOGIN') }
      if (req.url === '/auth/totp/verify') {
        if (respuestaVerify.status === 200) verificado = true
        return respuestaVerify
      }
      if (req.url === '/auth/me') {
        return verificado
          ? { status: 200, data: { ...meFixture('acc-oa', 'csrf-ME'), role: 'OA' } }
          : MFA_LOGIN_REQUIRED
      }
      if (req.url === '/auth/logout') return { status: 204 }
      return { status: 200, data: {} }
    }
  })

  async function pasoCodigo(user: ReturnType<typeof userEvent.setup>) {
    await montar()
    await user.type(usuario(), 'admin.dms')
    await user.type(clave(), 'clave-admin')
    await user.click(entrar())
    return screen.findByRole('form', { name: 'Verificación de acceso' })
  }

  it('MFA-009.1: OA ve el código tras la contraseña, entra solo tras verificar y usa el CSRF de /auth/me', async () => {
    const user = userEvent.setup()
    await pasoCodigo(user)
    expect(screen.queryByRole('form', { name: 'Inicio de sesión' })).not.toBeInTheDocument()
    expect(screen.queryByText('Aplicación abierta')).not.toBeInTheDocument()
    expect(codigo()).toHaveAttribute('inputmode', 'numeric')
    expect(codigo()).toHaveAttribute('autocomplete', 'one-time-code')
    expect(codigo()).toHaveAttribute('maxlength', '6')
    expect(codigo()).toHaveFocus()
    const mePrevias = llamadas('/auth/me').length

    await user.type(codigo(), '123456')
    await user.click(screen.getByRole('button', { name: 'Verificar' }))

    expect(await screen.findByText('Aplicación abierta')).toBeInTheDocument()
    const verify = llamadas('/auth/totp/verify')
    expect(verify).toHaveLength(1)
    expect(verify[0].data).toEqual({ code: '123456' })
    expect(verify[0].headers['X-CSRF-Token']).toBe('csrf-LOGIN')
    // El principal y el token llegan de /auth/me DESPUÉS de verificar.
    expect(llamadas('/auth/me').length).toBe(mePrevias + 1)
    expect(backend.calls.findIndex((c) => c.url === '/auth/totp/verify')).toBeLessThan(
      backend.calls.map((c) => c.url).lastIndexOf('/auth/me'),
    )
    expect(getCsrfToken()).toBe('csrf-ME')
  })

  it('MFA-009.2: SZ entra con la contraseña, sin paso de código', async () => {
    const user = userEvent.setup()
    handler = (req) =>
      req.url === '/auth/login' ? { status: 200, data: ROL('SZ', 'csrf-SZ') } : ERR_401
    await montar()
    await user.type(usuario(), 'supervisor')
    await user.type(clave(), 'x')
    await user.click(entrar())
    expect(await screen.findByText('Aplicación abierta')).toBeInTheDocument()
    expect(screen.queryByLabelText('Código de verificación (6 dígitos)')).not.toBeInTheDocument()
    expect(llamadas('/auth/totp/verify')).toHaveLength(0)
    expect(getCsrfToken()).toBe('csrf-SZ')
  })

  it('MFA-009.3: código rechazado → «Código incorrecto» y el paso sigue abierto', async () => {
    const user = userEvent.setup()
    respuestaVerify = error(401, 'MFA_FAILED', 'Código de verificación inválido')
    await pasoCodigo(user)
    await user.type(codigo(), '000000')
    await user.click(screen.getByRole('button', { name: 'Verificar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Código incorrecto')
    expect(screen.getByRole('form', { name: 'Verificación de acceso' })).toBeInTheDocument()
    expect(codigo()).toHaveValue('')
    await waitFor(() => expect(codigo()).toHaveFocus())
    expect(screen.queryByText('Aplicación abierta')).not.toBeInTheDocument()
  })

  it('MFA-009.3: un código que no tiene 6 dígitos no se envía', async () => {
    const user = userEvent.setup()
    await pasoCodigo(user)
    await user.type(codigo(), '12a')
    await user.click(screen.getByRole('button', { name: 'Verificar' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Ingrese el código de 6 dígitos')
    expect(llamadas('/auth/totp/verify')).toHaveLength(0)
  })

  it('MFA-009.3: 403 MFA_ENROLLMENT_REQUIRED en el login muestra el mensaje del servidor', async () => {
    const user = userEvent.setup()
    handler = (req) =>
      req.url === '/auth/login'
        ? error(
            403,
            'MFA_ENROLLMENT_REQUIRED',
            'La cuenta requiere configurar TOTP; contacte al administrador del servidor',
          )
        : ERR_401
    await montar()
    await user.type(usuario(), 'admin.nuevo')
    await user.type(clave(), 'x')
    await user.click(entrar())
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'La cuenta requiere configurar TOTP; contacte al administrador del servidor',
    )
    expect(screen.getByRole('form', { name: 'Inicio de sesión' })).toBeInTheDocument()
  })

  it('MFA-009.4: Cancelar envía POST /auth/logout y vuelve al formulario de contraseña', async () => {
    const user = userEvent.setup()
    await pasoCodigo(user)
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(await screen.findByRole('form', { name: 'Inicio de sesión' })).toBeInTheDocument()
    const logout = llamadas('/auth/logout')
    expect(logout).toHaveLength(1)
    expect(logout[0].method).toBe('post')
    expect(logout[0].headers['X-CSRF-Token']).toBe('csrf-LOGIN')
    expect(llamadas('/auth/totp/verify')).toHaveLength(0)
    expect(clave()).toHaveValue('')
    expect(getCsrfToken()).toBeNull()
  })

  it.each(['MFA_CHALLENGE_CLOSED', 'MFA_THROTTLED'])(
    '429 %s vuelve a la contraseña con «Demasiados intentos»',
    async (code) => {
      const user = userEvent.setup()
      respuestaVerify = error(429, code)
      await pasoCodigo(user)
      await user.type(codigo(), '123456')
      await user.click(screen.getByRole('button', { name: 'Verificar' }))
      expect(await screen.findByRole('form', { name: 'Inicio de sesión' })).toBeInTheDocument()
      expect(screen.getByRole('status')).toHaveTextContent(
        'Demasiados intentos; espere e inicie sesión de nuevo',
      )
      expect(getCsrfToken()).toBeNull()
    },
  )

  it.each(['MFA_LOGIN_REQUIRED', 'SESSION_INVALID'])(
    '401 %s (sesión pendiente expirada) vuelve al formulario de contraseña',
    async (code) => {
      const user = userEvent.setup()
      respuestaVerify = error(401, code)
      await pasoCodigo(user)
      await user.type(codigo(), '123456')
      await user.click(screen.getByRole('button', { name: 'Verificar' }))
      expect(await screen.findByRole('form', { name: 'Inicio de sesión' })).toBeInTheDocument()
      expect(screen.getByRole('status')).toHaveTextContent('Su sesión expiró')
      expect(screen.queryByText('Aplicación abierta')).not.toBeInTheDocument()
    },
  )

  it('recarga con sesión pendiente: /auth/me 401 MFA_LOGIN_REQUIRED muestra la contraseña', async () => {
    await montar()
    expect(llamadas('/auth/me')).toHaveLength(1)
    expect(screen.getByRole('form', { name: 'Inicio de sesión' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Código de verificación (6 dígitos)')).not.toBeInTheDocument()
  })
})
