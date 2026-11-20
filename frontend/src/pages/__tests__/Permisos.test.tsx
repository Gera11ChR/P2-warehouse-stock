import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setCsrfToken } from '../../services/api'
import { instalarBackend, type FakeHandler } from '../../test/fakeBackend'
import { renderAdmin, sesionOA } from '../../test/adminHarness'
import { PERMISOS_POR_ROL } from '../../test/permisosPorRol'
import Permisos from '../Permisos'

let backend: ReturnType<typeof instalarBackend>
let handler: FakeHandler
let mfaVigente: boolean

const SZ_INICIAL = ['unidades.ver', 'reportes.ver']
const MATRIZ = {
  roles: {
    SZ: { initial: SZ_INICIAL, ceiling: [...SZ_INICIAL, 'transferencias.operar', 'consumo.operar', 'auditoria_op.ver'], configurable: ['consumo.operar', 'transferencias.operar', 'auditoria_op.ver'] },
    TC: { initial: ['unidades.ver'], ceiling: ['unidades.ver', 'consumo.operar'], configurable: ['consumo.operar'] },
  },
  accounts: [
    { account_id: 'sz-1', login: 'supervisor01', display_name: 'Supervisor 01', role: 'SZ', active: true, grants: ['transferencias.operar'], permissions: [...SZ_INICIAL, 'transferencias.operar'] },
    { account_id: 'tc-1', login: 'tecnico01', display_name: 'Técnico 01', role: 'TC', active: false, grants: [], permissions: ['unidades.ver'] },
  ],
}
const llamadas = (m: string, u: string | RegExp) =>
  backend.calls.filter((c) => c.method === m && (typeof u === 'string' ? c.url === u : u.test(c.url)))

beforeEach(() => {
  setCsrfToken('csrf-P')
  mfaVigente = true
  handler = (req) => {
    if (req.method === 'get' && req.url === '/permisos') return { status: 200, data: MATRIZ }
    if (req.url === '/auth/totp/verify') {
      mfaVigente = true
      return { status: 200, data: { elevated_until: 'x', ttl_seconds: 300 } }
    }
    if (req.method === 'put') {
      if (!mfaVigente) return { status: 403, data: { error: { code: 'MFA_REQUIRED', message: 'x' } } }
      return { status: 200, data: { ...MATRIZ.accounts[0] } }
    }
    return { status: 200, data: {} }
  }
  backend = instalarBackend((r) => handler(r))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

async function montar(user = sesionOA()) {
  const r = renderAdmin(<Permisos />, user)
  await screen.findByText('supervisor01')
  return r
}

describe('Permisos — vista (REQ-RBAC-008)', () => {
  it('muestra la matriz por rol y las concesiones reales del servidor', async () => {
    await montar()
    const matriz = screen.getByRole('heading', { name: 'Matriz por rol' }).parentElement!
    expect(within(matriz).getByRole('heading', { name: 'Supervisor Zonal' })).toBeInTheDocument()
    expect(within(matriz).getByRole('heading', { name: 'Técnico Cuadrilla' })).toBeInTheDocument()
    expect(within(matriz).getAllByText('Reportes: ver')).toHaveLength(1)
    const fila = screen.getByText('supervisor01').closest('tr')!
    expect(within(fila).getByText('1 concedido(s)')).toBeInTheDocument()
    const filaTc = screen.getByText('tecnico01').closest('tr')!
    expect(within(filaTc).getByText('Inactivo')).toBeInTheDocument()
    expect(llamadas('get', '/permisos')).toHaveLength(1)
    expect(screen.getByText(/Los permisos de Administrador y de Plataforma son fijos/)).toBeInTheDocument()
  })

  it('solo lista cuentas SZ/TC (no hay edición de Administrador)', async () => {
    await montar()
    expect(screen.queryByText('admin.dms')).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Editar permisos de/ })).toHaveLength(2)
  })

  it('sin cuentas configurables: estado vacío', async () => {
    handler = () => ({ status: 200, data: { roles: MATRIZ.roles, accounts: [] } })
    renderAdmin(<Permisos />)
    expect(await screen.findByText(/No hay cuentas de Supervisor Zonal o Técnico/)).toBeInTheDocument()
  })

  it('carga, 403 sin acceso y error con Reintentar', async () => {
    handler = () => ({ status: 403, data: { error: { code: 'PERMISSION_DENIED', message: 'x' } } })
    renderAdmin(<Permisos />)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando permisos')
    expect(await screen.findByRole('alert')).toHaveTextContent('no tiene acceso a la administración de permisos')
    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument()
  })

  it('503: mensaje y reintento', async () => {
    let falla = true
    handler = () => (falla ? { status: 503, data: {} } : { status: 200, data: MATRIZ })
    renderAdmin(<Permisos />)
    expect(await screen.findByRole('alert')).toHaveTextContent('no está disponible')
    falla = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('supervisor01')).toBeInTheDocument()
  })
})

describe('Permisos — edición', () => {
  it('muestra iniciales no revocables y concesiones marcadas; envía PUT al id con el contrato', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar permisos de supervisor01' }))
    const dialogo = await screen.findByRole('dialog', { name: 'Permisos de supervisor01' })
    expect(within(dialogo).getByText('Permisos iniciales del rol (no revocables)')).toBeInTheDocument()
    expect(within(dialogo).queryByRole('checkbox', { name: 'Reportes: ver' })).not.toBeInTheDocument()
    expect(within(dialogo).getByRole('checkbox', { name: 'Transferencias: operar' })).toBeChecked()
    expect(within(dialogo).getByRole('checkbox', { name: 'Consumo: operar' })).not.toBeChecked()
    await user.click(within(dialogo).getByRole('checkbox', { name: 'Consumo: operar' }))
    await user.click(within(dialogo).getByRole('button', { name: 'Guardar permisos' }))
    await waitFor(() => expect(llamadas('put', /permisos/)).toHaveLength(1))
    const put = llamadas('put', /permisos/)[0]
    expect(put.url).toBe('/permisos/sz-1')
    expect(put.data).toEqual({ permissions: ['consumo.operar', 'transferencias.operar'] })
    expect(put.headers['X-CSRF-Token']).toBe('csrf-P')
    expect(await screen.findByText('Permisos actualizados')).toBeInTheDocument()
    await waitFor(() => expect(llamadas('get', '/permisos')).toHaveLength(2))
  })

  it('no ofrece otorgar permisos que el Administrador no posee (el servidor igual los rechaza)', async () => {
    const user = userEvent.setup()
    const sinAuditoria = sesionOA({
      permissions: PERMISOS_POR_ROL.OA.filter((p) => p !== 'auditoria_op.ver'),
    })
    await montar(sinAuditoria)
    await user.click(screen.getByRole('button', { name: 'Editar permisos de supervisor01' }))
    const dialogo = await screen.findByRole('dialog')
    const caja = within(dialogo).getByRole('checkbox', { name: /Auditoría operativa: ver/ })
    expect(caja).toBeDisabled()
    expect(dialogo).toHaveTextContent('su cuenta no lo posee')
  })

  it('sin cambios no envía solicitud', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar permisos de supervisor01' }))
    await user.click(await screen.findByRole('button', { name: 'Guardar permisos' }))
    expect(screen.getByRole('status')).toHaveTextContent('No hay cambios que guardar.')
    expect(llamadas('put', /permisos/)).toHaveLength(0)
  })

  it('exige elevación TOTP: pide el código, reintenta una vez y aplica', async () => {
    mfaVigente = false
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar permisos de tecnico01' }))
    await user.click(await screen.findByRole('checkbox', { name: 'Consumo: operar' }))
    await user.click(screen.getByRole('button', { name: 'Guardar permisos' }))
    const totp = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(totp).getByLabelText('Código TOTP'), '654321')
    await user.click(within(totp).getByRole('button', { name: 'Verificar' }))
    expect(await screen.findByText('Permisos actualizados')).toBeInTheDocument()
    expect(llamadas('put', /permisos/)).toHaveLength(2)
    expect(llamadas('post', '/auth/totp/verify')[0].data).toEqual({ code: '654321' })
  })

  it.each([
    ['PERMISSION_OUTSIDE_CEILING', 'excede el límite configurable'],
    ['PERMISSION_NOT_HELD', 'No puede otorgar permisos que su propia cuenta no posee'],
    ['FIXED_ROLE_PERMISSIONS', 'son fijos'],
    ['SELF_CHANGE_DENIED', 'propia cuenta'],
    ['ACCOUNT_NOT_FOUND', 'ya no existe'],
  ])('error %s: mensaje específico y el editor permanece abierto', async (codigo, texto) => {
    const base = handler
    handler = (req) =>
      req.method === 'put' ? { status: 403, data: { error: { code: codigo, message: 'x' } } } : base(req)
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Editar permisos de tecnico01' }))
    await user.click(await screen.findByRole('checkbox', { name: 'Consumo: operar' }))
    await user.click(screen.getByRole('button', { name: 'Guardar permisos' }))
    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent(texto)
    expect(screen.getByRole('dialog', { name: 'Permisos de tecnico01' })).toBeInTheDocument()
  })

  it('la cuenta propia nunca es editable (sin autoescalada)', async () => {
    handler = (req) =>
      req.url === '/permisos'
        ? { status: 200, data: { ...MATRIZ, accounts: [{ ...MATRIZ.accounts[0], account_id: 'oa-1', login: 'yo.mismo' }] } }
        : { status: 200, data: {} }
    renderAdmin(<Permisos />)
    await screen.findByText('yo.mismo')
    expect(screen.getByRole('button', { name: 'Editar permisos de yo.mismo' })).toBeDisabled()
  })
})
