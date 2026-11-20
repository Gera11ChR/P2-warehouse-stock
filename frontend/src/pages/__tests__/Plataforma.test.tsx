import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { setCsrfToken } from '../../services/api'
import { instalarBackend, type FakeHandler, type FakeReply } from '../../test/fakeBackend'
import { renderAdmin, sesionPA } from '../../test/adminHarness'
import Plataforma from '../Plataforma'

let backend: ReturnType<typeof instalarBackend>
let handler: FakeHandler
let mfaVigente: boolean

const ORG = {
  id: '11111111-1111-4111-8111-111111111111',
  slug: 'dms_telecom',
  display_name: 'DMS Telecom',
  state: 'ACTIVE',
  failed_step: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-02T10:00:00Z',
}
const ORG_PENDIENTE = { ...ORG, id: '22222222-2222-4222-8222-222222222222', slug: 'norte', display_name: 'Telecom Norte', state: 'PENDING_ADMIN_ACTIVATION' }
const ORG_FALLIDA = { ...ORG, id: '33333333-3333-4333-8333-333333333333', slug: 'sur', display_name: 'Telecom Sur', state: 'FAILED', failed_step: 'migrations' }
const SOLICITUD = {
  id: 'req-1', slug: 'norte', display_name: 'Telecom Norte', first_oa_login: 'admin.norte', first_oa_name: 'Admin Norte',
  requested_by: 'plataforma', status: 'SUCCEEDED',
  result: { organization_state: 'PENDING_ADMIN_ACTIVATION', db_password: 'NO-DEBE-VERSE', connection_url: 'postgresql://x' },
  created_at: '2026-11-03T10:00:00Z', updated_at: '2026-11-03T10:05:00Z',
}
const EVENTOS = [
  { id: 7, at: '2026-11-03T10:00:00Z', organization_id: ORG.id, actor: 'plataforma', event: 'provisioning', result: 'requested', target: 'norte', details: { token: 'NO-DEBE-VERSE' }, correlation_id: 'corr-123' },
]
const MFA_REQ: FakeReply = { status: 403, data: { error: { code: 'MFA_REQUIRED', message: 'x' } } }
const filaOrg = (nombre: string) =>
  within(screen.getByRole('table', { name: 'Organizaciones registradas' })).getByText(nombre).closest('tr')!
const llamadas = (m: string, u: string | RegExp) =>
  backend.calls.filter((c) => c.method === m && (typeof u === 'string' ? c.url === u : u.test(c.url)))

beforeEach(() => {
  setCsrfToken('csrf-PL')
  mfaVigente = true
  handler = (req) => {
    if (req.method === 'get' && req.url === '/plataforma/organizaciones')
      return { status: 200, data: { organizations: [ORG, ORG_PENDIENTE, ORG_FALLIDA], requests: [SOLICITUD] } }
    if (req.method === 'get' && req.url === `/plataforma/organizaciones/${ORG_PENDIENTE.id}`)
      return { status: 200, data: { ...ORG_PENDIENTE, requests: [SOLICITUD] } }
    if (req.method === 'get' && req.url === '/plataforma/auditoria')
      return mfaVigente ? { status: 200, data: EVENTOS } : MFA_REQ
    if (req.url === '/auth/totp/verify') {
      mfaVigente = true
      return { status: 200, data: { elevated_until: 'x', ttl_seconds: 300 } }
    }
    if (req.method === 'post' && req.url === '/plataforma/organizaciones')
      return mfaVigente ? { status: 202, data: { ...SOLICITUD, status: 'PENDING', result: null } } : MFA_REQ
    return { status: 200, data: {} }
  }
  backend = instalarBackend((r) => handler(r))
})
afterEach(() => {
  backend.restaurar()
  setCsrfToken(null)
})

async function montar() {
  const r = renderAdmin(<Plataforma />, sesionPA())
  await screen.findByRole('table', { name: 'Organizaciones registradas' })
  return r
}

describe('Plataforma — listado de organizaciones (AC-UI-008.1)', () => {
  it('lista organizaciones con estado en español y paso fallido', async () => {
    await montar()
    const fila = filaOrg('Telecom Norte')
    expect(within(fila).getByText('Pendiente de activación del Administrador')).toBeInTheDocument()
    expect(within(filaOrg('DMS Telecom')).getByText('Activa')).toBeInTheDocument()
    const fallida = filaOrg('Telecom Sur')
    expect(within(fallida).getByText('Fallida')).toBeInTheDocument()
    expect(within(fallida).getByText('migrations')).toBeInTheDocument()
    expect(llamadas('get', '/plataforma/organizaciones')).toHaveLength(1)
    expect(screen.getByRole('heading', { name: 'Solicitudes de aprovisionamiento' })).toBeInTheDocument()
  })

  it('carga, vacío, 403 sin reintento y 503 con reintento', async () => {
    handler = () => ({ status: 200, data: { organizations: [], requests: [] } })
    const r = renderAdmin(<Plataforma />, sesionPA())
    expect(screen.getByRole('status')).toHaveTextContent('Cargando organizaciones')
    expect(await screen.findByText('No hay organizaciones registradas.')).toBeInTheDocument()
    r.unmount()

    handler = () => ({ status: 403, data: { error: { code: 'PERMISSION_DENIED', message: 'x' } } })
    renderAdmin(<Plataforma />, sesionPA())
    expect(await screen.findByRole('alert')).toHaveTextContent('no tiene acceso al panel de plataforma')
    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument()
  })

  it('503: mensaje y Reintentar', async () => {
    let falla = true
    handler = () => (falla ? { status: 503, data: {} } : { status: 200, data: { organizations: [ORG], requests: [] } })
    renderAdmin(<Plataforma />, sesionPA())
    expect(await screen.findByRole('alert')).toHaveTextContent('no está disponible')
    falla = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(await screen.findByText('DMS Telecom')).toBeInTheDocument()
  })
})

describe('Plataforma — detalle y resultado de aprovisionamiento (AC-UI-008.2)', () => {
  it('PENDING_ADMIN_ACTIVATION muestra solo el estado, sin controles de activación ni credenciales', async () => {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Ver detalle de Telecom Norte' }))
    const d = await screen.findByRole('dialog', { name: 'Telecom Norte' })
    expect(await within(d).findByRole('note')).toHaveTextContent('Esta pantalla solo muestra el estado')
    expect(within(d).getByText('organization_state')).toBeInTheDocument()
    // Secretos del resultado nunca se muestran.
    expect(d.textContent).not.toContain('NO-DEBE-VERSE')
    expect(d.textContent).not.toContain('postgresql://')
    expect(within(d).queryByText('db_password')).not.toBeInTheDocument()
    for (const prohibido of [/activar/i, /contraseña/i, /credencial/i, /recuper/i, /temporal/i]) {
      expect(within(d).queryByRole('button', { name: prohibido })).not.toBeInTheDocument()
    }
    expect(llamadas('get', `/plataforma/organizaciones/${ORG_PENDIENTE.id}`)).toHaveLength(1)
    await user.click(within(d).getAllByRole('button', { name: 'Cerrar' })[1])
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('error al cargar el detalle muestra alerta', async () => {
    const base = handler
    handler = (req) => (req.url.endsWith(ORG_PENDIENTE.id) ? { status: 404, data: { error: { code: 'ORGANIZATION_NOT_FOUND', message: 'x' } } } : base(req))
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Ver detalle de Telecom Norte' }))
    expect(await screen.findByText(/ya no existe/)).toBeInTheDocument()
  })
})

describe('Plataforma — alcance mínimo y separación PA/OA (REQ-UI-008)', () => {
  it('no ofrece cambio de estado, datos operativos, usuarios de tenant, métricas ni facturación', async () => {
    const { container } = await montar()
    const texto = container.textContent ?? ''
    for (const prohibido of [/suspender/i, /reactivar/i, /inventario/i, /facturaci/i, /métricas/i, /unidades/i, /usuarios/i]) {
      expect(texto).not.toMatch(prohibido)
    }
    expect(screen.queryByRole('button', { name: /suspender|reactivar|activar|recuperar/i })).not.toBeInTheDocument()
    expect(llamadas('patch', /.*/)).toHaveLength(0)
    expect(backend.calls.every((c) => c.url.startsWith('/plataforma') || c.url.startsWith('/auth'))).toBe(true)
  })
})

describe('Plataforma — solicitud de organización (MFA, CSRF)', () => {
  async function abrir() {
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Nueva organización' }))
    await screen.findByRole('dialog', { name: 'Nueva organización' })
    return user
  }
  async function llenar(user: ReturnType<typeof userEvent.setup>) {
    await user.type(screen.getByLabelText('Identificador (slug)'), 'centro')
    await user.type(screen.getByLabelText('Nombre de la organización'), 'Telecom Centro')
    await user.type(screen.getByLabelText('Usuario del primer Administrador'), 'admin.centro')
    await user.type(screen.getByLabelText('Nombre del primer Administrador'), 'Admin Centro')
  }

  it('valida campos con foco en el primero inválido y sin solicitud', async () => {
    const user = await abrir()
    expect(screen.getByLabelText('Identificador (slug)')).toHaveFocus()
    await user.type(screen.getByLabelText('Identificador (slug)'), 'Mal Slug')
    await user.click(screen.getByRole('button', { name: 'Solicitar organización' }))
    expect(screen.getByText(/Use minúsculas, números y guion bajo/)).toBeInTheDocument()
    expect(screen.getByLabelText('Identificador (slug)')).toHaveAttribute('aria-invalid', 'true')
    expect(llamadas('post', '/plataforma/organizaciones')).toHaveLength(0)
  })

  it('no incluye campos de contraseña ni credenciales; envía el contrato exacto con CSRF', async () => {
    const user = await abrir()
    const d = screen.getByRole('dialog', { name: 'Nueva organización' })
    expect(d.querySelector('input[type="password"]')).toBeNull()
    expect(within(d).queryByLabelText(/contraseña/i)).not.toBeInTheDocument()
    await llenar(user)
    await user.click(screen.getByRole('button', { name: 'Solicitar organización' }))
    await waitFor(() => expect(llamadas('post', '/plataforma/organizaciones')).toHaveLength(1))
    const post = llamadas('post', '/plataforma/organizaciones')[0]
    expect(post.data).toEqual({ slug: 'centro', display_name: 'Telecom Centro', first_oa_login: 'admin.centro', first_oa_name: 'Admin Centro' })
    expect(post.headers['X-CSRF-Token']).toBe('csrf-PL')
    expect(await screen.findByText('Solicitud de organización registrada')).toBeInTheDocument()
    await waitFor(() => expect(llamadas('get', '/plataforma/organizaciones')).toHaveLength(2))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('MFA_REQUIRED: pide TOTP, reintenta una vez y registra', async () => {
    mfaVigente = false
    const user = await abrir()
    await llenar(user)
    await user.click(screen.getByRole('button', { name: 'Solicitar organización' }))
    const totp = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(totp).getByLabelText('Código TOTP'), '123456')
    await user.click(within(totp).getByRole('button', { name: 'Verificar' }))
    expect(await screen.findByText('Solicitud de organización registrada')).toBeInTheDocument()
    expect(llamadas('post', '/plataforma/organizaciones')).toHaveLength(2)
    expect(llamadas('post', '/auth/totp/verify')[0].data).toEqual({ code: '123456' })
  })

  it('cancelar la verificación conserva el formulario y no registra', async () => {
    mfaVigente = false
    const user = await abrir()
    await llenar(user)
    await user.click(screen.getByRole('button', { name: 'Solicitar organización' }))
    const totp = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.click(within(totp).getByRole('button', { name: 'Cancelar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Operación cancelada')
    expect(screen.getByRole('dialog', { name: 'Nueva organización' })).toBeInTheDocument()
  })

  it.each([
    ['ORGANIZATION_ALREADY_EXISTS', 409, 'Ya existe una organización registrada'],
    ['PROVISIONING_REQUEST_PENDING', 409, 'solicitud de aprovisionamiento en curso'],
    ['INVALID_PROVISIONING_REQUEST', 422, 'no es válida'],
    ['PERMISSION_DENIED', 403, 'no tiene permiso'],
  ])('error %s: mensaje específico y el diálogo permanece', async (codigo, status, texto) => {
    const base = handler
    handler = (req) =>
      req.method === 'post' && req.url === '/plataforma/organizaciones'
        ? { status, data: { error: { code: codigo, message: 'x' } } }
        : base(req)
    const user = await abrir()
    await llenar(user)
    await user.click(screen.getByRole('button', { name: 'Solicitar organización' }))
    const alerta = await screen.findByRole('alert')
    expect(alerta).toHaveTextContent(texto)
    expect(alerta).toHaveFocus()
    expect(screen.getByRole('dialog', { name: 'Nueva organización' })).toBeInTheDocument()
  })
})

describe('Plataforma — auditoría central', () => {
  it('no consulta al montar; con TOTP vigente lista eventos sin mostrar details', async () => {
    const user = userEvent.setup()
    await montar()
    expect(llamadas('get', '/plataforma/auditoria')).toHaveLength(0)
    expect(screen.getByText(/Use «Consultar auditoría»/)).toBeInTheDocument()
    await user.type(screen.getByLabelText('Actor'), 'plataforma')
    await user.click(screen.getByRole('button', { name: 'Consultar auditoría' }))
    expect(await screen.findByText('corr-123')).toBeInTheDocument()
    expect(llamadas('get', '/plataforma/auditoria')[0].url).toBe('/plataforma/auditoria')
    expect(document.body.textContent).not.toContain('NO-DEBE-VERSE')
  })

  it('MFA_REQUIRED en la consulta: TOTP y reintento', async () => {
    mfaVigente = false
    const user = userEvent.setup()
    await montar()
    await user.click(screen.getByRole('button', { name: 'Consultar auditoría' }))
    const totp = await screen.findByRole('dialog', { name: 'Verificación de seguridad' })
    await user.type(within(totp).getByLabelText('Código TOTP'), '111222')
    await user.click(within(totp).getByRole('button', { name: 'Verificar' }))
    expect(await screen.findByText('corr-123')).toBeInTheDocument()
    expect(llamadas('get', '/plataforma/auditoria')).toHaveLength(2)
  })

  it('valida límite y UUID sin llamar al servidor', async () => {
    const user = userEvent.setup()
    await montar()
    await user.clear(screen.getByLabelText('Límite'))
    await user.type(screen.getByLabelText('Límite'), '900')
    await user.click(screen.getByRole('button', { name: 'Consultar auditoría' }))
    expect(screen.getByRole('alert')).toHaveTextContent('entre 1 y 500')
    await user.clear(screen.getByLabelText('Límite'))
    await user.type(screen.getByLabelText('Límite'), '50')
    await user.type(screen.getByLabelText('Organización (UUID)'), 'no-uuid')
    await user.click(screen.getByRole('button', { name: 'Consultar auditoría' }))
    expect(screen.getByRole('alert')).toHaveTextContent('UUID válido')
    expect(llamadas('get', '/plataforma/auditoria')).toHaveLength(0)
  })

  it('sin eventos: estado vacío; 403: mensaje específico', async () => {
    const user = userEvent.setup()
    const base = handler
    handler = (req) => (req.url === '/plataforma/auditoria' ? { status: 200, data: [] } : base(req))
    await montar()
    await user.click(screen.getByRole('button', { name: 'Consultar auditoría' }))
    expect(await screen.findByText('No hay eventos que coincidan con la consulta.')).toBeInTheDocument()
    handler = (req) =>
      req.url === '/plataforma/auditoria' ? { status: 403, data: { error: { code: 'PERMISSION_DENIED', message: 'x' } } } : base(req)
    await user.click(screen.getByRole('button', { name: 'Consultar auditoría' }))
    expect((await screen.findAllByRole('alert'))[0]).toHaveTextContent('no tiene permiso')
  })
})
