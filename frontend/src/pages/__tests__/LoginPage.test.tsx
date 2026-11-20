import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { setCsrfToken } from '../../services/api'
import {
  ERR_401,
  authFixture,
  instalarBackend,
  type FakeHandler,
} from '../../test/fakeBackend'
import { AuthProvider } from '../../auth/AuthProvider'
import { AuthContext, type AuthContextValue } from '../../auth/authContext'
import LoginPage from '../LoginPage'

let backend: ReturnType<typeof instalarBackend>
let handler: FakeHandler

async function montar() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const utils = render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <LoginPage />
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
    }
    render(
      <AuthContext.Provider value={valor}>
        <LoginPage />
      </AuthContext.Provider>,
    )
    expect(screen.getByRole('status')).toHaveTextContent('Su sesión expiró')
  })
})
