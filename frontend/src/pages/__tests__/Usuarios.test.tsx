import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setCsrfToken } from '../../services/api'
import { instalarBackend, type FakeHandler, type FakeReply } from '../../test/fakeBackend'
import { renderAdmin, sesionOA, usuarioApi } from '../../test/adminHarness'
import Usuarios from '../Usuarios'

let backend: ReturnType<typeof instalarBackend>
let usuarios: ReturnType<typeof usuarioApi>[]
let handler: FakeHandler
let mfaVigente: boolean

const EQUIPOS = [
  { equipo_id: 3, nombre: 'Unidad Norte', descripcion: null, is_active: true, integrantes: [] },
  { equipo_id: 5, nombre: 'Unidad Sur', descripcion: null, is_active: true, integrantes: [] },
  { equipo_id: 9, nombre: 'Unidad Vieja', descripcion: null, is_active: false, integrantes: [] },
]
const MFA_REQ: FakeReply = {
  status: 403,
  data: { error: { code: 'MFA_REQUIRED', message: 'Se requiere verificación MFA' } },
}
const rolDelDialogo = () =>
  within(screen.getByRole('dialog', { name: 'Nuevo usuario' })).getByLabelText('Rol')
const llamadas = (m: string, u: string | RegExp) =>
  backend.calls.filter((c) => c.method === m && (typeof u === 'string' ? c.url === u : u.test(c.url)))

beforeEach(() => {
  setCsrfToken('csrf-T29')
  mfaVigente = true
  usuarios = [
    usuarioApi(),
    usuarioApi({ id: 'sz-1', login: 'supervisor01', display_name: 'Supervisor 01', role: 'SZ', active: false, units: [], mfa_enrolled: true }),
    usuarioApi({ id: 'oa-1', login: 'admin.dms', display_name: 'Administrador DMS', role: 'OA', units: [], mfa_enrolled: true }),
  ]
  handler = (req) => {
    if (req.method === 'get' && req.url === '/usuarios') return { status: 200, data: usuarios }
    if (req.method === 'get' && req.url === '/equipos') return { status: 200, data: EQUIPOS }
    if (req.url === '/auth/totp/verify') {
      mfaVigente = true
      return { status: 200, data: { elevated_until: '2026-11-17T10:00:00Z', ttl_seconds: 300 } }
    }
    if (req.method === 'post' && req.url === '/usuarios') {
      if (!mfaVigente) return MFA_REQ
      return { status: 201, data: usuarioApi({ id: 'nuevo-1' }) }
    }
    if (req.method === 'patch') {
      if (!mfaVigente) return MFA_REQ
      return { status: 200, data: usuarioApi() }
    }
    return { status: 200, data: {} }
  }
  backend = instalarBackend((r) => handler(r))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

async function montar() {
  const r = renderAdmin(<Usuarios />)
  await screen.findByText('tecnico01')
  return r
}

describe('Usuarios — listado (REQ-RBAC-007)', () => {
  it('muestra identidad, rol, estado, Unidades y TOTP del servidor', async () => {
    await montar()
    const fila = screen.getByText('tecnico01').closest('tr')!
    expect(within(fila).getByText('Técnico 01')).toBeInTheDocument()
    expect(within(fila).getByText('Técnico Cuadrilla')).toBeInTheDocument()
    expect(within(fila).getByText('Activo')).toBeInTheDocument()
    expect(within(fila).getByText('Unidad Norte')).toBeInTheDocument()
    expect(within(fila).getByText('Sin inscribir')).toBeInTheDocument()
    const filaSz = screen.getByText('supervisor01').closest('tr')!
    expect(within(filaSz).getByText('Inactivo')).toBeInTheDocument()
    expect(within(filaSz).getByText('Supervisor Zonal')).toBeInTheDocument()
    expect(llamadas('get', '/usuarios')).toHaveLength(1)
  })

  it('estado de carga, vacío y sin resultados de filtro', async () => {
    usuarios = []
    renderAdmin(<Usuarios />)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando usuarios')
    expect(await screen.findByText('No hay usuarios registrados.')).toBeInTheDocument()
  })

  it('los filtros solo acotan la lista cargada', async () => {
    const user = userEvent.setup()
    await montar()
    await user.type(screen.getByLabelText('Buscar'), 'zzz')
    expect(screen.getByText('Ningún usuario coincide con los filtros.')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Buscar'))
    await user.selectOptions(screen.getByLabelText('Estado'), 'inactivos')
    expect(screen.queryByText('tecnico01')).not.toBeInTheDocument()
    expect(screen.getByText('supervisor01')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Estado'), 'todos')
    await user.selectOptions(screen.getByLabelText('Rol'), 'OA')
    expect(screen.getByText('admin.dms')).toBeInTheDocument()
    expect(screen.queryByText('tecnico01')).not.toBeInTheDocument()
  })

  it('403 PERMISSION_DENIED: mensaje de acceso denegado sin reintento', async () => {
    handler = () => ({ status: 403, data: { error: { code: 'PERMISSION_DENIED', message: 'x' } } })
    renderAdmin(<Usuarios />)
    expect(await screen.findByRole('alert')).toHaveTextContent('no tiene acceso a la administración de usuarios')
    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument()
  })

  it('fallo del servicio: mensaje y Reintentar vuelve a consultar', async () => {
    let falla = true
    handler = (req) =>
      req.url === '/usuarios'
        ? falla ? { status: 503, data: { error: { code: 'SERVICE_UNAVAILABLE' } } } : { status: 200, data: usuarios }
        : { status: 200, data: [] }
    const user = userEvent.setup()
    renderAdmin(<Usuarios />)
    expect(await screen.findByRole('alert')).toHaveTextContent('no está disponible')
    falla = false
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('tecnico01')).toBeInTheDocument()
  })

  it('la cuenta propia no puede editarse ni desactivarse desde la lista', async () => {
    await montar()
    expect(screen.getByRole('button', { name: 'Editar admin.dms' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Desactivar admin.dms' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Editar tecnico01' })).toBeEnabled()
  })
})

describe('Usuarios — alta (REQ-RBAC-007, REQ-UI-007)', () => {
  async function abrirAlta() {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
    await screen.findByRole('dialog', { name: 'Nuevo usuario' })
    return user
  }

  it('valida campos con mensajes accesibles y foco en el primero inválido', async () => {
    const user = await abrirAlta()
    expect(screen.getByLabelText('Usuario')).toHaveFocus()
    await user.click(screen.getByRole('button', { name: 'Crear usuario' }))
    expect(screen.getByText('Ingrese el usuario.')).toBeInTheDocument()
    expect(screen.getByLabelText('Usuario')).toHaveAttribute('aria-invalid', 'true')
    await user.type(screen.getByLabelText('Usuario'), 'nuevo01')
    await user.type(screen.getByLabelText('Nombre'), 'Nuevo Uno')
    await user.type(screen.getByLabelText('Contraseña inicial'), 'corta')
    await user.click(screen.getByRole('button', { name: 'Crear usuario' }))
    expect(screen.getByLabelText('Contraseña inicial')).toHaveFocus()
    expect(screen.getByText('La contraseña debe tener entre 12 y 128 caracteres.')).toBeInTheDocument()
    expect(llamadas('post', '/usuarios')).toHaveLength(0)
  })

  it('envía el contrato exacto (CSRF, rol, Unidades) y refresca la lista', async () => {
    const user = await abrirAlta()
    await user.type(screen.getByLabelText('Usuario'), 'nuevo01')
    await user.type(screen.getByLabelText('Nombre'), 'Nuevo Uno')
    await user.type(screen.getByLabelText('Contraseña inicial'), 'clave-larga-123')
    await user.click(await screen.findByLabelText('Unidad Sur'))
    await user.click(screen.getByRole('button', { name: 'Crear usuario' }))
    await waitFor(() => expect(llamadas('post', '/usuarios')).toHaveLength(1))
    const post = llamadas('post', '/usuarios')[0]
    expect(post.data).toEqual({
      login: 'nuevo01',
      display_name: 'Nuevo Uno',
      role: 'TC',
      password: 'clave-larga-123',
      active: true,
      unit_ids: [5],
    })
    expect(post.headers['X-CSRF-Token']).toBe('csrf-T29')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.getByText('Usuario creado')).toBeInTheDocument()
    await waitFor(() => expect(llamadas('get', '/usuarios')).toHaveLength(2))
  })

  it('Administrador no asigna Unidades: unit_ids vacío y sin selector de Unidades', async () => {
    const user = await abrirAlta()
    await user.selectOptions(rolDelDialogo(), 'OA')
    expect(screen.queryByText('Unidades asignadas')).not.toBeInTheDocument()
    await user.type(screen.getByLabelText('Usuario'), 'admin02')
    await user.type(screen.getByLabelText('Nombre'), 'Admin Dos')
    await user.type(screen.getByLabelText('Contraseña inicial'), 'clave-larga-123')
    await user.click(screen.getByRole('button', { name: 'Crear usuario' }))
    await waitFor(() => expect(llamadas('post', '/usuarios')).toHaveLength(1))
    expect(llamadas('post', '/usuarios')[0].data).toMatchObject({ role: 'OA', unit_ids: [] })
  })

  it('no ofrece rol de plataforma ni selector de organización; muestra/oculta la contraseña', async () => {
    const user = await abrirAlta()
    const roles = within(rolDelDialogo()).getAllByRole('option').map((o) => o.textContent)
    expect(roles).toEqual(['Administrador', 'Supervisor Zonal', 'Técnico Cuadrilla'])
    expect(screen.queryByLabelText(/organizaci/i)).not.toBeInTheDocument()
    const clave = screen.getByLabelText('Contraseña inicial')
    expect(clave).toHaveAttribute('type', 'password')
    await user.click(screen.getByRole('button', { name: 'Mostrar contraseña' }))
    expect(clave).toHaveAttribute('type', 'text')
  })

  it('error del servidor (usuario duplicado): alerta en español y el diálogo sigue abierto', async () => {
    const base = handler
    handler = (req) =>
      req.method === 'post' && req.url === '/usuarios'
        ? { status: 409, data: { error: { code: 'LOGIN_ALREADY_EXISTS', message: 'x' } } }
        : base(req)
    const user = await abrirAlta()
    await user.type(screen.getByLabelText('Usuario'), 'tecnico01')
    await user.type(screen.getByLabelText('Nombre'), 'Duplicado')
    await user.type(screen.getByLabelText('Contraseña inicial'), 'clave-larga-123')
    await user.click(screen.getByRole('button', { name: 'Crear usuario' }))
    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent('Ya existe una cuenta con ese usuario.')
    expect(alerta).toHaveFocus()
    expect(screen.getByRole('dialog', { name: 'Nuevo usuario' })).toBeInTheDocument()
  })

  it('Escape cierra el diálogo y devuelve el foco al botón que lo abrió', async () => {
    const user = await abrirAlta()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(screen.getByRole('button', { name: 'Nuevo usuario' })).toHaveFocus()
  })
})

describe('Usuarios — elevación TOTP (REQ-AUTHN-009)', () => {
  async function crearSinElevacion() {
    mfaVigente = false
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
    await user.type(await screen.findByLabelText('Usuario'), 'nuevo01')
    await user.type(screen.getByLabelText('Nombre'), 'Nuevo Uno')
    await user.type(screen.getByLabelText('Contraseña inicial'), 'clave-larga-123')
    await user.click(screen.getByRole('button', { name: 'Crear usuario' }))
    return user
  }

  it('MFA_REQUIRED abre la verificación; con código válido reintenta una vez y aplica', async () => {
    const user = await crearSinElevacion()
    const dialogo = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    expect(within(dialogo).getByLabelText('Código TOTP')).toHaveFocus()
    await user.type(within(dialogo).getByLabelText('Código TOTP'), '123456')
    await user.click(within(dialogo).getByRole('button', { name: 'Verificar' }))
    await waitFor(() => expect(screen.getByText('Usuario creado')).toBeInTheDocument())
    expect(llamadas('post', '/auth/totp/verify')[0].data).toEqual({ code: '123456' })
    expect(llamadas('post', '/auth/totp/verify')[0].headers['X-CSRF-Token']).toBe('csrf-T29')
    expect(llamadas('post', '/usuarios')).toHaveLength(2)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('código incorrecto (401 MFA_FAILED): mensaje en el diálogo, sin reintentar la operación', async () => {
    const base = handler
    handler = (req) =>
      req.url === '/auth/totp/verify'
        ? { status: 401, data: { error: { code: 'MFA_FAILED', message: 'x' } } }
        : base(req)
    const user = await crearSinElevacion()
    const dialogo = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(dialogo).getByLabelText('Código TOTP'), '000000')
    await user.click(within(dialogo).getByRole('button', { name: 'Verificar' }))
    expect(await within(dialogo).findByRole('alert')).toHaveTextContent('código TOTP es incorrecto')
    expect(within(dialogo).getByLabelText('Código TOTP')).toHaveFocus()
    expect(llamadas('post', '/usuarios')).toHaveLength(1)
  })

  it('formato inválido no llama al servidor', async () => {
    const user = await crearSinElevacion()
    const dialogo = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(dialogo).getByLabelText('Código TOTP'), '12')
    await user.click(within(dialogo).getByRole('button', { name: 'Verificar' }))
    expect(within(dialogo).getByRole('alert')).toHaveTextContent('6 dígitos')
    expect(llamadas('post', '/auth/totp/verify')).toHaveLength(0)
  })

  it('cancelar la verificación conserva el formulario y no aplica el cambio', async () => {
    const user = await crearSinElevacion()
    const dialogo = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.click(within(dialogo).getByRole('button', { name: 'Cancelar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Operación cancelada')
    expect(screen.getByRole('dialog', { name: 'Nuevo usuario' })).toBeInTheDocument()
    expect(llamadas('post', '/usuarios')).toHaveLength(1)
  })

  it('cuenta sin TOTP inscrito: el diálogo lo indica', async () => {
    mfaVigente = false
    const user = userEvent.setup()
    renderAdmin(<Usuarios />, sesionOA({ mfa_enrolled: false }))
    await screen.findByText('tecnico01')
    await user.click(screen.getByRole('button', { name: 'Desactivar tecnico01' }))
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Desactivar' }))
    const dialogo = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    expect(within(dialogo).getByRole('note')).toHaveTextContent('no tiene TOTP inscrito')
  })
})

describe('Usuarios — edición y estado con identificador estable', () => {
  it('edita solo lo cambiado y usa el id de la cuenta en la URL', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar tecnico01' }))
    const dialogo = await screen.findByRole('dialog', { name: 'Editar usuario' })
    expect(within(dialogo).getByLabelText('Usuario')).toHaveAttribute('readonly')
    expect(within(dialogo).queryByLabelText('Contraseña inicial')).not.toBeInTheDocument()
    expect(within(dialogo).getByLabelText('Unidad Norte')).toBeChecked()
    await user.clear(within(dialogo).getByLabelText('Nombre'))
    await user.type(within(dialogo).getByLabelText('Nombre'), 'Técnico Renombrado')
    await user.click(within(dialogo).getByLabelText('Unidad Sur'))
    await user.click(within(dialogo).getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => expect(llamadas('patch', /usuarios/)).toHaveLength(1))
    const patch = llamadas('patch', /usuarios/)[0]
    expect(patch.url).toBe('/usuarios/tc-1')
    expect(patch.data).toEqual({ display_name: 'Técnico Renombrado', unit_ids: [3, 5] })
    expect(patch.headers['X-CSRF-Token']).toBe('csrf-T29')
    expect(await screen.findByText('Usuario actualizado')).toBeInTheDocument()
  })

  it('sin cambios no envía solicitud', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar tecnico01' }))
    await user.click(await screen.findByRole('button', { name: 'Guardar cambios' }))
    expect(screen.getByRole('status')).toHaveTextContent('No hay cambios que guardar.')
    expect(llamadas('patch', /usuarios/)).toHaveLength(0)
  })

  it('cambiar a Administrador vacía las Unidades asignadas', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar tecnico01' }))
    await user.selectOptions(within(await screen.findByRole('dialog', { name: 'Editar usuario' })).getByLabelText('Rol'), 'OA')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => expect(llamadas('patch', /usuarios/)).toHaveLength(1))
    expect(llamadas('patch', /usuarios/)[0].data).toEqual({ role: 'OA', unit_ids: [] })
  })

  it('desactivar pide confirmación contextual y envía {active:false} al id', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Desactivar tecnico01' }))
    const confirmacion = await screen.findByRole('dialog')
    expect(confirmacion).toHaveTextContent('«tecnico01»')
    expect(llamadas('patch', /usuarios/)).toHaveLength(0)
    await user.click(within(confirmacion).getByRole('button', { name: 'Desactivar' }))
    await waitFor(() => expect(llamadas('patch', /usuarios/)).toHaveLength(1))
    expect(llamadas('patch', /usuarios/)[0]).toMatchObject({ url: '/usuarios/tc-1', data: { active: false } })
    expect(await screen.findByText('Usuario desactivado')).toBeInTheDocument()
  })

  it('cancelar la confirmación no modifica nada; activar usa {active:true}', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Desactivar tecnico01' }))
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancelar' }))
    expect(llamadas('patch', /usuarios/)).toHaveLength(0)
    await user.click(screen.getByRole('button', { name: 'Activar supervisor01' }))
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Activar' }))
    await waitFor(() => expect(llamadas('patch', /usuarios/)).toHaveLength(1))
    expect(llamadas('patch', /usuarios/)[0]).toMatchObject({ url: '/usuarios/sz-1', data: { active: true } })
  })

  it('último Administrador protegido: el servidor rechaza y se informa', async () => {
    const base = handler
    handler = (req) =>
      req.method === 'patch'
        ? { status: 403, data: { error: { code: 'LAST_OA_PROTECTED', message: 'x' } } }
        : base(req)
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Desactivar tecnico01' }))
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Desactivar' }))
    expect(await screen.findByText(/último Administrador activo/)).toBeInTheDocument()
  })

  it('403 PERMISSION_DENIED en edición: mensaje de permiso, no de MFA', async () => {
    const base = handler
    handler = (req) =>
      req.method === 'patch'
        ? { status: 403, data: { error: { code: 'PERMISSION_DENIED', message: 'x' } } }
        : base(req)
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar tecnico01' }))
    await user.clear(await screen.findByLabelText('Nombre'))
    await user.type(screen.getByLabelText('Nombre'), 'Otro')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('no tiene permiso')
    expect(screen.queryByRole('dialog', { name: 'Verificación de seguridad' })).not.toBeInTheDocument()
  })
})
