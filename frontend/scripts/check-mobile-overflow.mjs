import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { join } from 'node:path'
import { isDeepStrictEqual } from 'node:util'
import { chromium } from 'playwright'

// Run against pnpm preview. All API traffic is fulfilled in the browser context.
const baseUrl = new URL(process.argv[2] ?? 'http://127.0.0.1:4174')
assert.match(baseUrl.hostname, /^(127\.0\.0\.1|localhost|\[::1\])$/, 'Use a loopback preview server')
const screenshots = process.env.MOBILE_CHECK_SCREENSHOTS ?? '/tmp/mobile-audit'
const matrix = [
  { width: 360, height: 640 },
  { width: 430, height: 932 },
  { width: 767, height: 800 },
  { width: 768, height: 800 },
  { width: 1280, height: 800 },
]
const epsilon = 0.5
const apiPrefix = '/api/v1'
const date = '2026-12-16'
const timestamp = date + 'T14:30:00Z'
const sku = 'FO-ADSS-G652D-144F-PE-EXT-1000M-2026-LOTE04'
const foSku = 'FO-ADSS-G652D-144F-PE-EXT-2000M-2026-LOTE12'
const description = 'Cable óptico monomodo ADSS para tendido aéreo ' + sku
const category = 'Fibra óptica para obra civil, tendido aéreo y redes de acceso del corredor Centro Occidente'
const unitName = 'Unidad de instalación y mantenimiento de fibra óptica del corredor Toluca y Valle de Bravo'
const organizationName = 'Operadora de Redes de Fibra Óptica del Centro y Servicios de Infraestructura Regional'
const notificationTitle = 'Transferencia a ' + unitName
const toastMessage = 'Conflicto de inventario: el lote ' + sku + ' ya está reservado para el tendido del corredor Centro Occidente.'
const comment = 'Se completó la revisión del tramo entre Toluca y Valle de Bravo con pruebas de continuidad y registro de potencia óptica.'
const amount = 123456789.45
const unitPrice = 12.345
const amountText = '123,456,789.45 MXN'
const operator = 'operador.qa'
const orgId = 'b7f720a8-bace-486f-8742-14090843c9dd'

const session = {
  account: { id: 'acct-oa', login: 'admin.qa', display_name: 'Administración de pruebas' },
  role: 'OA',
  organization: { id: orgId, slug: 'dms_audit', display_name: organizationName },
  permissions: [
    'inv_general.ver', 'inv_fo.ver', 'unidades.ver', 'transferencias.operar',
    'reportes.ver', 'auditoria_op.ver', 'usuarios.admin', 'permisos.admin',
    'catalogo.admin', 'metricas.ver', 'unidades.admin', 'unidad_config.write',
    'referencia.write', 'catalogo.ver',
  ],
  csrf_token: 'fixture-csrf',
  mfa_enrolled: true,
  elevated_until: null,
}
const platformSession = {
  ...session,
  account: { id: 'acct-pa', login: 'plataforma.qa', display_name: 'Plataforma de pruebas' },
  role: 'PA',
  organization: null,
  permissions: ['plataforma.admin'],
}
const restrictedSession = {
  ...session,
  account: { id: 'acct-tc', login: operator, display_name: 'Técnico de pruebas' },
  role: 'TC',
  permissions: ['unidades.ver'],
}
const section = { almacen_id: 1, nombre: 'Almacén General', tipo: 'GENERAL', is_active: true }
const fo = { almacen_id: 2, nombre: 'Inventario FO', tipo: 'FO', is_active: true }
const unit = {
  equipo_id: 7, nombre: unitName, descripcion: comment,
  is_active: true, integrantes: ['tecnico.coordinacion.instalaciones.centro.occidente'],
}
const stock = {
  material_id: 101, codigo: sku, descripcion: description, u_m: 'M',
  stock_minimo: 2, stock_actual: 120.375, valor_unitario: unitPrice,
  alerta_stock: false, estado_stock: 'OPTIMO',
}
const foStock = { ...stock, material_id: 102, codigo: foSku }
const unitStock = {
  ...stock, equipo_id: 7, ultimo_movimiento_id: 701, stock_minimo_local: null,
  categoria_local_id: null, um_local_id: null, stock_minimo_efectivo: 2,
  categoria_efectiva: category, um_efectivo: 'M',
}
const catalog = [stock, foStock].map((row) => ({
  id_lista: row.material_id, codigo: row.codigo, descripcion: row.descripcion,
  categoria_id: 3, categoria: category, u_m: row.u_m, stock_minimo: row.stock_minimo,
  valor_unitario: row.valor_unitario, is_active: true,
}))
const movement = {
  id: 701, tipo_movimiento: 'TEAMS', estado: 'BORRADOR', usuario: operator,
  origen_almacen_id: 1, destino_almacen_id: null, origen_equipo_id: null,
  destino_equipo_id: 7, observaciones: null,
  detalle: [{ material_id: 101, cantidad: 2, origen_almacen_id: 1 }],
}
const returned = {
  ...movement, id: 702, tipo_movimiento: 'DEVOL', estado: 'CONFIRMADO',
  origen_almacen_id: null, destino_almacen_id: 1, origen_equipo_id: 7,
  destino_equipo_id: null, detalle: [{ material_id: 101, cantidad: 1 }],
}
const consumed = {
  material_id: 101, codigo: sku, descripcion: description, u_m: 'M',
  cantidad_consumida: 6.375, valor_unitario: unitPrice,
}
const folio = {
  folio: 'C-0075', folio_num: 75, seguimiento_id: 770, acta_id: 802,
  fecha_cierre: timestamp, fecha: date, actividad: null,
}
const activity = {
  actividad_id: 76, folio: 'R0076', folio_num: 76, seguimiento_id: 771,
  equipo_id: 7, equipo_nombre: unitName, fecha: timestamp, usuario: operator,
  vehiculo: 'Camioneta DMS', clientes: 'Cliente de prueba', direcciones: 'Calle Norte 42',
  actividades: ['Tendido de fibra'], comentarios: comment, materiales: [consumed],
}
const tracking = {
  id: 772, equipo_id: 7, fecha: date, observaciones: 'Consumo de prueba',
  usuario: operator, estado: 'ABIERTA', created_at: timestamp, updated_at: timestamp,
  closed_at: null, items: [{ id: 1, material_id: 101, cantidad_tomada: 10, cantidad_consumida: null }],
}
const transferPayload = {
  tipo_movimiento: 'TEAMS', destino_equipo_id: unit.equipo_id, observaciones: null,
  detalle: [{ material_id: stock.material_id, cantidad: 1, origen_almacen_id: section.almacen_id }],
}
const transferDraft = { ...movement, ...transferPayload, id: 703 }
const activityPayload = {
  seguimiento_id: folio.seguimiento_id, vehiculo: activity.vehiculo, clientes: activity.clientes,
  direcciones: activity.direcciones, actividades: activity.actividades, comentarios: comment,
}
const confirmedActivity = { ...activity, ...activityPayload, actividad_id: 77, folio: 'R0077', folio_num: 77 }
const closedConsumption = {
  folio: 'C-0078', folio_num: 78, acta_id: 803, seguimiento_id: 773,
  equipo_id: unit.equipo_id, fecha_cierre: timestamp,
  materiales: [{ ...consumed, cantidad_consumida: 1 }],
}
const act = {
  acta_id: 801, tipo: 'ENTREGA', movimiento_id: 701, seguimiento_id: null,
  equipo_id: 7, equipo_nombre: unitName, usuario: operator, observaciones: null,
  fecha: timestamp,
  items: [{
    material_id: 101, codigo: sku, descripcion: description, categoria: category,
    u_m: 'M', cantidad: 8, cantidad_tomada: null, cantidad_consumida: null,
    origen_almacen_id: 1, origen_nombre: section.nombre,
  }],
}
const report = {
  equipo_id: 7, equipo_nombre: unitName, fecha: date,
  lineas: [{ material_id: 101, cantidad: 120.375, u_m: 'M', descripcion: description }],
}
const auditEvent = {
  id: 701, usuario: operator, tipo_accion: 'TEAMS_TRANSFERENCIA', material_id: 101,
  equipo_origen_id: null, equipo_destino_id: 7, almacen_origen_id: 1,
  almacen_destino_id: null, cantidad: 8, resultado: 'EXITO', detalles: { comentario: comment },
  created_at: timestamp, descripcion: description, codigo: sku, categoria: category, estado_activo: true,
}
const account = {
  id: 'acct-tc', login: operator,
  display_name: 'María Fernanda Guadalupe de la Cruz Hernández de los Santos, supervisora de instalaciones',
  role: 'TC', active: true, mfa_enrolled: true, grants: [], permissions: ['unidades.ver'],
  units: [{ equipo_id: 7, nombre: unitName, is_active: true }],
}
const organization = {
  id: orgId, slug: 'dms_audit', display_name: organizationName,
  state: 'ACTIVE', failed_step: null, created_at: timestamp, updated_at: timestamp,
}
const provision = {
  id: 'audit-provision', slug: organization.slug, display_name: organizationName,
  first_oa_login: session.account.login, first_oa_name: session.account.display_name,
  requested_by: platformSession.account.login, status: 'SUCCEEDED',
  result: { resumen: comment }, created_at: timestamp, updated_at: timestamp,
}
const centralAudit = {
  id: 901, at: timestamp, organization_id: orgId, actor: platformSession.account.login,
  event: 'ORGANIZATION_CREATED', result: 'EXITO', target: organization.slug,
  details: {}, correlation_id: 'qa-correlation-901',
}
const notification = {
  id: 't-701', tipo: 'TRANSFERENCIA', origen: unitName, descripcion: null,
  cancelada: false, emitida_en: timestamp, leida: false,
}

const reads = new Map([
  ['/inventario/secciones', [section, fo]],
  ['/inventario/secciones/transferibles', [section, fo].map(({ almacen_id, nombre, tipo }) => ({
    almacen_id, nombre, tipo, transferible: true,
  }))],
  ['/inventario/secciones/1', [stock]],
  ['/inventario/secciones/2', [foStock]],
  ['/inventario/resumen-general', { valor_total: amount, moneda: 'MXN' }],
  ['/catalogo', { start_index: 1, materiales: catalog }],
  ['/catalogo/101', catalog[0]],
  ['/catalogo/102', catalog[1]],
  ['/catalogo/categorias', [{ id: 3, nombre: category, is_active: true }]],
  ['/catalogo/um', [{ id: 5, nombre: 'M', is_active: true }]],
  ['/fibra', [foStock]],
  ['/equipos', [unit]],
  ['/equipos/7', unit],
  ['/equipos/7/inventario', [unitStock]],
  ['/equipos/7/referencia', { total: 1, items: [{
    material_id: 101, codigo: sku, descripcion: description, u_m: 'M', cantidad_semanal: 30,
  }] }],
  ['/equipos/7/seguimientos', { seguimientos: [tracking] }],
  ['/equipos/7/seguimientos/772', tracking],
  ['/equipos/7/folios', [folio]],
  ['/equipos/7/folios/75', { ...folio, materiales: [consumed] }],
  ['/equipos/7/actividades', { items: [activity], total: 1 }],
  ['/movimientos', { movimientos: [movement, returned] }],
  ['/reportes/entrega', { actas: [act] }],
  ['/reportes/consumo', { actas: [{
    ...act, acta_id: 802, tipo: 'CONSUMO', movimiento_id: null, seguimiento_id: 770,
    items: [{ ...act.items[0], cantidad: null, cantidad_tomada: 8, cantidad_consumida: 6.375 }],
  }] }],
  ['/reportes/actividades', { items: [activity], total: 1 }],
  ['/reportes/inventario', report],
  ['/reportes/referencia', { ...report, lineas: [{ ...report.lineas[0], cantidad: 30 }] }],
  ['/auditoria', { eventos: [auditEvent] }],
  ['/usuarios', [account]],
  ['/permisos', {
    roles: { TC: { initial: ['unidades.ver'], configurable: ['reportes.ver'], ceiling: ['unidades.ver', 'reportes.ver'] } },
    accounts: [{
      account_id: account.id, login: account.login, display_name: account.display_name,
      role: account.role, active: account.active, grants: account.grants, permissions: account.permissions,
    }],
  }],
  ['/plataforma/organizaciones', { organizations: [organization], requests: [provision] }],
  ['/plataforma/organizaciones/' + orgId, {
    ...organization,
    requests: Array.from({ length: 12 }, (_, index) => ({ ...provision, id: 'request-' + index })),
  }],
  ['/plataforma/auditoria', [centralAudit]],
  ['/notificaciones', { total: 1, items: [notification] }],
])

function metric(path, scope) {
  const isUnit = scope === 'unidad'
  const shared = { scope, generated_at: timestamp, equipo_id: isUnit ? 7 : null }
  if (path === '/metricas/estado-stock') {
    // Long unbroken descriptions stress the embedded alert list (General/FO and Unidad).
    return { ...shared, total: 3, sin_minimo: 1, estados: [
      { estado: 'CRITICO', cantidad: 1, porcentaje: 33.3 },
      { estado: 'BAJO', cantidad: 1, porcentaje: 33.3 },
      { estado: 'OPTIMO', cantidad: 1, porcentaje: 33.3 },
    ], alertas: [
      { estado: 'CRITICO', origen: isUnit ? 'UNIDAD' : 'GENERAL', almacen_id: isUnit ? null : 1, material_id: 101, descripcion: description },
      { estado: 'BAJO', origen: isUnit ? 'UNIDAD' : 'FO', almacen_id: null, material_id: 102, descripcion: foSku },
    ] }
  }
  if (path === '/metricas/valor-categoria') {
    return { ...shared, moneda: 'MXN', total: amount, categorias: [
      { categoria_id: 3, categoria: category, valor: amount, porcentaje: 100 },
    ] }
  }
  return { ...shared, window_days: isUnit ? 7 : 30, total: 1, sin_consumo_registrado: 0, items: [{
    origen: isUnit ? 'UNIDAD' : 'GENERAL', almacen_id: isUnit ? null : 1, material_id: 101,
    codigo: sku, descripcion: description, u_m: 'M', stock_actual: 120.375,
    salidas_ventana: 30, consumo_promedio_diario: 1, dias_cobertura: 120.375,
    sin_consumo_registrado: false,
  }] }
}

async function installFixtures(context) {
  const state = { session, pendingMfa: false, unavailable: new Set(), unexpected: [] }
  let transfer = null
  let activityConfirmed = false
  let consumptionClosed = false
  await context.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.slice(apiPrefix.length)
    const method = request.method()
    const respond = (json, status = 200) => route.fulfill({ status, json })
    const reject = (status, code, message) => respond({ error: { code, message } }, status)
    if (url.origin === baseUrl.origin) {
      if (method === 'GET' && state.unavailable.has(path)) {
        return reject(503, 'SERVICE_UNAVAILABLE', 'Servicio no disponible')
      }
      if (method === 'GET' && path === '/auth/me') {
        if (state.session) return respond(state.session)
        if (state.pendingMfa) return reject(401, 'MFA_LOGIN_REQUIRED', 'Verificación TOTP requerida')
        return reject(401, 'SESSION_INVALID', 'Sesión inválida')
      }
      if (method === 'POST' && path === '/auth/login' && state.session === null) {
        state.pendingMfa = true
        return respond(session)
      }
      if (method === 'POST' && path === '/auth/totp/verify') {
        if (state.pendingMfa && request.postDataJSON().code !== '246810') {
          return reject(401, 'MFA_FAILED', 'Código de verificación inválido')
        }
        if (state.pendingMfa) {
          state.pendingMfa = false
          state.session = session
        }
        return respond({ elevated_until: timestamp, ttl_seconds: 300 })
      }
      if (method === 'POST' && path === '/movimientos/procesar'
        && request.postDataJSON().movimiento_id === movement.id) {
        return reject(409, 'STOCK_INSUFICIENTE', toastMessage)
      }
      if (method === 'POST' && path === '/movimientos' && transfer === null
        && isDeepStrictEqual(request.postDataJSON(), transferPayload)) {
        transfer = transferDraft
        return respond(transfer, 201)
      }
      if (method === 'POST' && path === '/movimientos/procesar' && transfer?.estado === 'BORRADOR'
        && isDeepStrictEqual(request.postDataJSON(), { movimiento_id: transfer.id })) {
        transfer = { ...transfer, estado: 'CONFIRMADO' }
        return respond({ movimiento_id: transfer.id, estado: transfer.estado })
      }
      if (method === 'POST' && path === '/equipos/7/actividades' && !activityConfirmed
        && isDeepStrictEqual(request.postDataJSON(), activityPayload)) {
        activityConfirmed = true
        return respond(confirmedActivity, 201)
      }
      if (method === 'POST' && path === '/equipos/7/consumos' && !consumptionClosed) {
        const { clave_idempotencia: key, ...payload } = request.postDataJSON()
        if (typeof key === 'string' && key.length > 0 && key.length <= 100
          && isDeepStrictEqual(payload, { items: [{ material_id: stock.material_id, cantidad_consumida: 1 }] })) {
          consumptionClosed = true
          return respond(closedConsumption, 201)
        }
      }
      if (method === 'GET' && path === '/movimientos' && transfer) {
        return respond({ movimientos: [transfer, movement, returned] })
      }
      if (method === 'GET' && path === '/equipos/7/folios' && activityConfirmed) {
        return respond([{ ...folio, actividad: { actividad_id: confirmedActivity.actividad_id, folio: confirmedActivity.folio } }])
      }
      if (method === 'GET' && path === '/equipos/7/actividades' && activityConfirmed) {
        return respond({ items: [confirmedActivity, activity], total: 2 })
      }
      if (method === 'GET' && reads.has(path)) return respond(reads.get(path))
      if (method === 'GET' && ['/metricas/estado-stock', '/metricas/valor-categoria', '/metricas/cobertura'].includes(path)) {
        const scope = url.searchParams.get('scope')
        if (scope === 'general_fo' || scope === 'unidad') return respond(metric(path, scope))
      }
    }
    state.unexpected.push(method + ' ' + url.href)
    return reject(500, 'UNEXPECTED_FIXTURE_REQUEST', 'No matching verification fixture')
  })
  return state
}

const controls = 'button, a[href], [role="button"], [role="tab"], [role="switch"], input:not([type="hidden"]), select, textarea'
const menuLabel = 'Abrir menú de navegación'
const closeMenuLabel = 'Cerrar menú'
const navLabel = 'Navegación principal'
const searchPlaceholder = 'Buscar materiales, SKU o descripción...'
const backdropSelector = '.fixed.inset-0.z-40[aria-hidden="true"]'
const pageResults = []

const button = (scope, name) => scope.getByRole('button', { name, exact: true })
const text = (scope, value) => scope.getByText(value, { exact: true })

async function geometry(page, scope, mobile) {
  return scope.evaluate((target, { controls, mobile, epsilon }) => {
    const visible = (element) => {
      const { width, height } = element.getBoundingClientRect()
      const style = getComputedStyle(element)
      return width > 0 && height > 0 && style.visibility === 'visible'
        && !element.closest('[aria-hidden="true"], .sr-only')
    }
    const label = (element) => (element.getAttribute('aria-label') || element.labels?.[0]?.textContent
      || element.getAttribute('placeholder') || element.textContent?.trim() || element.id
      || element.tagName).trim().slice(0, 100)
    const rect = (element) => {
      const { left, right, width, height } = element.getBoundingClientRect()
      return { left, right, width, height }
    }
    const widths = (element) => element && { scroll: element.scrollWidth, client: element.clientWidth }
    const elements = document.querySelectorAll([
      'header', 'header [role="group"]', 'header nav', 'aside', '[role="dialog"]',
      'main', 'main > *', 'main form', 'main label', 'main [role="tablist"]',
      'main .overflow-x-auto', 'main .flex:has(> button)', controls,
    ].join(', '))
    const clipped = [...elements].filter(visible).filter((element) => {
      const { left, right } = rect(element)
      if (left >= -epsilon && right <= innerWidth + epsilon) return false
      // The local scroller itself still has to fit, even when its rows extend beyond it.
      const scroller = element.parentElement?.closest('.overflow-x-auto')
      if (!scroller) return true
      const scrollRect = rect(scroller)
      return scrollRect.left < -epsilon || scrollRect.right > innerWidth + epsilon
    }).map((element) => ({ element: label(element), ...rect(element) }))

    const small = []
    const fonts = []
    if (mobile) {
      for (const control of target.querySelectorAll(controls)) {
        if (!visible(control) || control.closest('[inert]')) continue
        const nativeToggle = control.matches('input[type="checkbox"], input[type="radio"]')
        const targetElement = nativeToggle && control.labels?.length ? control.labels[0] : control
        const { width, height } = rect(targetElement)
        const element = label(control)
        if (Math.min(width, height) < 44 - 0.01) small.push({ element, width, height })
        if (control.matches('input:not([type="checkbox"]):not([type="radio"]):not([type="range"]), select, textarea')) {
          const size = Number.parseFloat(getComputedStyle(control).fontSize)
          fonts.push({ element, size })
        }
      }
    }
    return {
      viewport: { width: innerWidth, height: innerHeight },
      root: widths(document.documentElement),
      main: widths(document.querySelector('main')),
      clipped,
      small,
      smallFont: fonts.filter(({ size }) => size < 16),
      fontSamples: fonts.length,
    }
  }, { controls, mobile, epsilon })
}

async function measure(page, { scope = page.locator('body'), toolbar = false } = {}) {
  await page.evaluate(async () => {
    const finite = document.getAnimations().filter((animation) =>
      Number.isFinite(animation.effect?.getComputedTiming().endTime),
    )
    await Promise.allSettled(finite.map((animation) => animation.finished))
  })
  const mobile = page.viewportSize().width < 768
  const result = await geometry(page, scope, mobile)
  const problems = []
  if (result.root.scroll > result.root.client) problems.push('document scrolls horizontally')
  if (result.main && result.main.scroll > result.main.client) problems.push('main scrolls horizontally')
  if (result.clipped.length) problems.push('elements cross a viewport edge')
  if (result.small.length) problems.push('touch targets under 44px')
  if (result.smallFont.length) problems.push('input text under 16px')
  if (toolbar) {
    const actions = button(page.locator('main'), 'Agregar').locator('..').locator('button')
    result.toolbar = await actions.evaluateAll((elements) => elements.map((element) => {
      const { x, y, width, height } = element.getBoundingClientRect()
      return { label: element.textContent.trim(), x, y, width, height }
    }))
    result.toolbarRows = new Set(result.toolbar.map(({ y }) => Math.round(y))).size
    if (result.toolbar.length !== 3) problems.push('Expected three FilterToolbar actions')
  }
  return { ...result, problems }
}

// Each published marker is element-specific, so a loading heading cannot pass.
async function published(marker) {
  await marker.waitFor({ state: 'visible' })
}

async function assertLayout(row, mobile) {
  await published(row)
  const layout = await row.evaluate((element) => ({
    card: Boolean(element.closest('li')?.querySelector('dl') && element.closest('ul')),
    table: Boolean(element.closest('table')),
  }))
  assert.deepEqual(layout, { card: mobile, table: !mobile }, 'Operator row must use the expected layout')
}

async function assertLocalTable(table, mustScroll = false) {
  const result = await table.evaluate((element) => {
    const region = element.closest('.overflow-x-auto')
    const main = document.querySelector('main')
    const last = element.tBodies[0]?.rows[0]?.cells
    const lastCell = last?.[last.length - 1]
    if (!region || !lastCell) return null
    const action = [...lastCell.querySelectorAll('button, a')].at(-1) ?? lastCell
    const mainBefore = main.scrollLeft
    const pageBefore = window.scrollX
    region.scrollLeft = region.scrollWidth
    const { left: regionLeft, right: regionRight } = region.getBoundingClientRect()
    const { left, right } = action.getBoundingClientRect()
    const data = {
      local: region.scrollLeft, overflow: getComputedStyle(region).overflowX,
      position: getComputedStyle(region).position,
      region: { left: regionLeft, right: regionRight, client: region.clientWidth, scroll: region.scrollWidth },
      lastAction: { left, right },
      lastActionReached: left < regionRight && right <= regionRight + 0.5 && right > regionLeft,
      mainBefore, mainAfter: main.scrollLeft, pageBefore, pageAfter: window.scrollX,
    }
    region.scrollLeft = 0
    return data
  })
  assert.ok(result, 'Published table needs a local scroller and a populated row')
  const overflows = result.region.scroll > result.region.client
  const expectedOffset = overflows ? result.local > 0 : !mustScroll && result.local === 0
  assert.ok(result.overflow === 'auto' && result.position === 'relative'
    && result.mainBefore === result.mainAfter && result.pageBefore === result.pageAfter
    && expectedOffset && result.lastActionReached,
  'Local table scroll ' + JSON.stringify(result))
  return result
}

async function box(locator) {
  await published(locator)
  return locator.boundingBox()
}

async function checkPanel(panel, desktopWidth) {
  const bounds = await box(panel)
  const { width, height } = panel.page().viewportSize()
  assert.ok(bounds.x >= -epsilon && bounds.x + bounds.width <= width + epsilon
    && bounds.y >= -epsilon && bounds.y + bounds.height <= height + epsilon,
  'Panel outside viewport ' + JSON.stringify(bounds))
  if (desktopWidth && width === 1280) {
    assert.ok(Math.abs(bounds.width - desktopWidth) <= epsilon, 'Desktop panel ' + JSON.stringify(bounds))
  }
  return bounds
}

async function measureTapTargets(scope, names, verify) {
  const targets = []
  for (const name of names) {
    const target = await verify(async () => {
      const control = button(scope, name)
      await control.scrollIntoViewIfNeeded()
      const result = await control.evaluate((element) => {
        const { left, top, right, bottom, width, height } = element.getBoundingClientRect()
        const { minWidth, minHeight } = getComputedStyle(element)
        return {
          left, top, right, bottom, width, height, minWidth, minHeight,
          viewport: { width: innerWidth, height: innerHeight },
        }
      })
      assert.ok(Math.min(result.width, result.height) >= 44
        && result.left >= -epsilon && result.right <= result.viewport.width + epsilon
        && result.top >= -epsilon && result.bottom <= result.viewport.height + epsilon,
      name + ' must measure at least 44px in both dimensions and fit the viewport ' + JSON.stringify(result))
      return { name, ...result }
    })
    if (target) targets.push(target)
  }
  return targets
}

async function checkConfirmationBanner(main, message, action, dismiss, sample, verify) {
  const banner = main.getByRole('status').filter({ hasText: message })
  await published(text(banner, message))
  const targets = await measureTapTargets(banner, [action, dismiss], verify)
  const measurements = await sample({ scope: banner })
  await button(banner, dismiss).click()
  await banner.waitFor({ state: 'hidden' })
  return { targets, measurements }
}

async function focusIs(locator) {
  await published(locator)
  const handle = await locator.elementHandle()
  try {
    await locator.page().waitForFunction((element) => document.activeElement === element, handle, { timeout: 1500 })
  } catch (error) {
    const focus = await handle.evaluate((expected) => {
      const describe = (element) => element && {
        tag: element.tagName,
        label: element.getAttribute('aria-label'),
        placeholder: element.getAttribute('placeholder'),
      }
      return { expected: describe(expected), actual: describe(document.activeElement) }
    })
    throw new Error('Focus did not reach the expected control ' + JSON.stringify(focus), { cause: error })
  } finally {
    await handle.dispose()
  }
}

async function openMenu(page) {
  const drawer = page.getByRole('dialog', { name: 'Menú de navegación' })
  if (!await drawer.isVisible()) await button(page, menuLabel).click()
  await published(drawer)
  return drawer
}

async function go(page, name) {
  if (page.viewportSize().width < 768) await openMenu(page)
  await button(page.getByRole('navigation', { name: navLabel }), name).click()
}

async function checkDrawer(page, sample, verify) {
  const drawer = await openMenu(page)
  const panel = await verify(() => checkPanel(drawer))
  await verify(() => focusIs(button(drawer, closeMenuLabel)))
  assert.equal(await page.locator('div[inert]').count(), 1, 'Open drawer should make the shell inert')
  const measurements = await sample({ scope: drawer })
  await page.keyboard.press('Escape')
  await drawer.waitFor({ state: 'hidden' })
  await verify(() => focusIs(button(page, menuLabel)))
  await openMenu(page)
  const x = page.viewportSize().width - 2
  await page.locator(backdropSelector).click({ position: { x, y: 20 } })
  await drawer.waitFor({ state: 'hidden' })
  await verify(() => focusIs(button(page, menuLabel)))
  assert.equal(await page.locator('div[inert]').count(), 0)
  return { panel, measurements }
}

async function checkDesktopShell(page, { parityOnly = false } = {}) {
  const result = await page.evaluate(({ menuLabel, closeMenuLabel, navLabel }) => {
    const header = document.querySelector('header')
    const main = document.querySelector('main')
    const sidebar = document.querySelector('aside')
    const headerRows = [...header.children].filter((child) => child.getBoundingClientRect().height)
    const rowCenter = (child) => child.getBoundingClientRect().y + child.getBoundingClientRect().height / 2
    return {
      sidebar: sidebar.getBoundingClientRect().width,
      position: getComputedStyle(sidebar).position,
      visibility: getComputedStyle(sidebar).visibility,
      drawerRole: sidebar.getAttribute('role'),
      header: header.getBoundingClientRect().height,
      mainPadding: getComputedStyle(main).padding,
      headerCenters: headerRows.map(rowCenter),
      navCount: document.querySelectorAll('nav[aria-label="' + navLabel + '"]').length,
      trigger: Boolean(document.querySelector('[aria-label="' + menuLabel + '"]')),
      close: Boolean(document.querySelector('[aria-label="' + closeMenuLabel + '"]')),
      inert: document.querySelectorAll('[inert]').length,
      backdrop: Boolean(document.querySelector('.fixed.inset-0.z-40[aria-hidden="true"]')),
    }
  }, { menuLabel, closeMenuLabel, navLabel })
  assert.ok(result.sidebar === 256 && result.position !== 'fixed' && result.visibility === 'visible'
    && result.drawerRole === null && result.navCount === 1 && !result.trigger
    && !result.close && !result.inert && !result.backdrop,
  'Desktop navigation parity ' + JSON.stringify(result))
  if (parityOnly) return result
  assert.ok(result.header === 64 && result.mainPadding === '24px'
    && Math.max(...result.headerCenters) - Math.min(...result.headerCenters) <= 1,
  'Desktop shell ' + JSON.stringify(result))
  const input = page.getByPlaceholder(searchPlaceholder)
  await published(input)
  await published(text(page.locator('header'), 'Ctrl + K'))
  await page.keyboard.press('Control+k')
  await focusIs(input)
  const minHeight = await button(page.locator('main'), 'Anterior').evaluate((element) => getComputedStyle(element).minHeight)
  assert.notEqual(minHeight, '44px', 'Mobile tap utility applied on desktop')
  return { ...result, pagerMinHeight: minHeight }
}

async function checkMaterialDrawer(page, row, mobile, sample, verify) {
  const item = row.locator(mobile ? 'xpath=ancestor::button' : 'xpath=ancestor::tr')
  await item.click()
  const drawer = page.getByRole('complementary', { name: 'Detalle del Material' })
  const bounds = await verify(() => checkPanel(drawer, 384))
  await published(drawer.getByText(description, { exact: true }))
  const measurements = await sample({ scope: drawer })
  await button(drawer, 'Cerrar').click()
  await drawer.waitFor({ state: 'hidden' })
  return { bounds, measurements }
}

function modalPanel(page, title) {
  return page.getByRole('heading', { name: title, exact: true }).locator('../..')
}

async function walkTenant(page, check, mobile, fixtures) {
  const main = page.locator('main')
  const generalRow = text(main, sku)
  await check('Sección General populated', async (sample, verify) => {
    await assertLayout(generalRow, mobile)
    await published(main.getByTestId('valor-total').filter({ hasText: amountText }))
    await published(page.getByRole('button', { name: 'Notificaciones (1)', exact: true }))
    const measurements = await sample({ toolbar: page.viewportSize().width === 360 })
    if (!mobile) {
      await verify(() => assertLocalTable(main.locator('table')))
      measurements.desktop = await verify(() => checkDesktopShell(page))
      await page.screenshot({ path: join(screenshots, 'T13-1280-general.png') })
    }
    return measurements
  })
  if (mobile) await check('Navigation drawer Escape, backdrop and focus', (sample, verify) => checkDrawer(page, sample, verify))

  await check('Sección General material drawer', (sample, verify) => checkMaterialDrawer(page, generalRow, mobile, sample, verify))
  await check('Sección General material form', async (sample, verify) => {
    await button(main, 'Agregar').click()
    const panel = modalPanel(page, 'Agregar Material')
    const bounds = await verify(() => checkPanel(panel, 512))
    await published(button(panel, 'Cancelar'))
    const measurements = await sample({ scope: panel })
    await button(panel, 'Cerrar').click()
    return { bounds, measurements }
  })
  await check('Notification panel with long title', async (sample, verify) => {
    await button(page, 'Notificaciones (1)').click()
    const panel = page.getByRole('dialog', { name: 'Centro de Alertas' })
    await published(text(panel, notificationTitle))
    const bounds = await verify(() => checkPanel(panel, 320))
    const measurements = await sample({ scope: panel })
    await page.keyboard.press('Escape')
    await panel.waitFor({ state: 'hidden' })
    return { bounds, measurements }
  })
  if (mobile) await check('KpiCards Valor Total unavailable and retry', async (sample, verify) => {
    const path = '/inventario/resumen-general'
    fixtures.unavailable.add(path)
    const alert = main.getByRole('alert').filter({ hasText: 'No se pudo obtener el Valor Total.' })
    let targets
    let measurements
    try {
      await page.reload()
      targets = await measureTapTargets(alert, ['Reintentar'], verify)
      measurements = await sample({ scope: alert })
    } finally {
      fixtures.unavailable.delete(path)
    }
    await button(alert, 'Reintentar').click()
    await published(main.getByTestId('valor-total').filter({ hasText: amountText }))
    await alert.waitFor({ state: 'hidden' })
    return { targets, measurements }
  })
  await check('Inventario FO populated', async (sample, verify) => {
    await go(page, 'Inventario FO')
    const row = text(main, foStock.codigo)
    await assertLayout(row, mobile)
    const measurements = await sample()
    const drawer = await checkMaterialDrawer(page, row, mobile, sample, verify)
    return { measurements, drawer }
  })
  if (mobile) await check('FibraOptica selection bar and delete dialog', async (sample, verify) => {
    const card = text(main.locator('li'), foStock.codigo).locator('xpath=ancestor::button')
    await card.click()
    const drawer = page.getByRole('complementary', { name: 'Detalle del Material' })
    await published(drawer)
    assert.equal(await card.getAttribute('aria-pressed'), 'true')
    // The drawer covers the selected bar on phones, and closing it clears selection.
    const actions = button(main, 'Ver Detalle').locator('..')
    const selected = await measureTapTargets(actions, ['Ver Detalle', 'Modificar', 'Eliminar'], verify)
    const barGeometry = await sample({ scope: actions })
    await button(drawer, 'Eliminar').click()
    const panel = modalPanel(page, 'Eliminar Material')
    const bounds = await verify(() => checkPanel(panel, 512))
    const dialog = await measureTapTargets(panel, ['Cancelar', 'Eliminar'], verify)
    const measurements = await sample({ scope: panel })
    await button(panel, 'Cancelar').click()
    await panel.waitFor({ state: 'hidden' })
    await button(drawer, 'Cerrar').click()
    await drawer.waitFor({ state: 'hidden' })
    assert.equal(await card.getAttribute('aria-pressed'), 'false')
    return { selected, barGeometry, dialog, bounds, measurements }
  })

  await check('Inventario por Unidad populated', async (sample) => {
    await go(page, 'Inventario por Unidad')
    await assertLayout(text(main, sku), mobile)
    return sample()
  })
  await check('Unidad Descripción', async (sample) => {
    await main.getByLabel('Vista de inventario').selectOption('descripcion')
    await published(main.getByTestId('unidad-descripcion').filter({ hasText: comment }))
    return sample()
  })
  await check('Unidad Integrantes', async (sample) => {
    await main.getByLabel('Vista de inventario').selectOption('integrantes')
    await published(text(main.getByTestId('unidad-integrantes'), unit.integrantes[0]))
    return sample()
  })
  await check('Unidad Referencia populated', async (sample) => {
    await button(main, 'Referencia').click()
    const reference = main.getByRole('region', { name: 'Materiales Referencia' })
    await published(text(reference, description))
    return sample()
  })
  await check('Unidad Configuración and card action', async (sample, verify) => {
    await button(main, 'Configuración').click()
    await assertLayout(text(main.locator('li:has(> dl), tr').filter({
      has: button(page, 'Configurar'),
    }), sku), mobile)
    const state = await sample()
    await button(main, 'Configurar').click()
    const panel = modalPanel(page, 'Configuración local del material')
    const bounds = await verify(() => checkPanel(panel, 512))
    await published(button(panel, 'Guardar'))
    const measurements = await sample({ scope: panel })
    await button(panel, 'Cerrar').click()
    return { state, bounds, measurements }
  })
  await check('Unidad Consumo and populated Seguimiento', async (sample, verify) => {
    await button(main, 'Consumo').click()
    const table = main.locator('table').filter({ hasText: description })
    await published(text(table, description))
    const scroller = await verify(() => assertLocalTable(table))
    await button(main, 'Agregar línea').click()
    const material = main.locator('#seguimiento-material-0')
    await material.selectOption('101')
    assert.equal(await material.inputValue(), '101')
    return { scroller, measurements: await sample() }
  })
  await check('Unidad Actividades and consumed materials', async (sample, verify) => {
    await button(main, 'Actividades').click()
    const table = main.locator('table').filter({ hasText: description })
    await published(text(table, description))
    const form = main.getByRole('form', { name: 'Registro de actividades' })
    await published(form.locator('textarea').first())
    return { scroller: await verify(() => assertLocalTable(table)), measurements: await sample() }
  })
  if (mobile) {
    await check('ActividadesPanel confirmation banner', async (sample, verify) => {
      const form = main.getByRole('form', { name: 'Registro de actividades' })
      await form.getByLabel('Vehículo').fill(activityPayload.vehiculo)
      await form.getByLabel('SOLICITANTE(S)').fill(activityPayload.clientes)
      await form.getByLabel('Dirección(es)').fill(activityPayload.direcciones)
      await form.getByLabel('Actividad realizada 1').fill(activityPayload.actividades[0])
      await form.getByLabel('Comentarios').fill(activityPayload.comentarios)
      await button(form, 'Confirmar').click()
      await button(page.getByRole('dialog', { name: 'Confirmar actividades' }), 'Confirmar').click()
      return checkConfirmationBanner(main, 'Actividad confirmada — Folio ' + confirmedActivity.folio,
        'Ir a Reportes › Actividades', 'Cerrar aviso de actividad confirmada', sample, verify)
    })
    await check('ConsumoCerradoAviso confirmation banner', async (sample, verify) => {
      await button(main, 'Consumo').click()
      await button(main, 'Agregar línea').click()
      await main.locator('#seguimiento-material-0').selectOption(String(stock.material_id))
      await main.locator('#seguimiento-cantidad-0').fill('1')
      await button(main, 'Cerrar consumo').click()
      await button(page.getByRole('dialog', { name: 'Cerrar consumo' }), 'Confirmar').click()
      return checkConfirmationBanner(main, 'Consumo cerrado — Folio ' + closedConsumption.folio,
        'Exportar acta', 'Cerrar aviso de consumo cerrado', sample, verify)
    })
  }

  const selectTransfer = (name) => text(main, name).locator('..').locator('select')
  const history = (id) => text(main, mobile ? 'ID ' + id : String(id))
  await check('Transferencias TEAMS stock and history', async (sample) => {
    await go(page, 'Transferencias')
    await selectTransfer('Sección Origen (consulta)').selectOption('1')
    await selectTransfer('Unidad Destino').selectOption('7')
    await assertLayout(text(main, sku), mobile)
    await assertLayout(history(701), mobile)
    const measurements = await sample()
    await button(main, 'Agregar').click()
    await published(main.getByLabel('Cantidad de ' + description, { exact: true }))
    return { measurements, cart: await sample() }
  })
  await check('Transferencias long error toast and dismiss action', async (sample, verify) => {
    await button(main, 'Procesar').click()
    const toast = button(page, 'Cerrar notificación').locator('..').filter({ hasText: toastMessage })
    await published(toast.getByText(toastMessage, { exact: false }))
    const bounds = await verify(() => checkPanel(toast))
    const measurements = await sample({ scope: toast })
    await button(toast, 'Cerrar notificación').click()
    await toast.waitFor({ state: 'hidden' })
    return { bounds, measurements }
  })
  if (mobile) await check('ActaGeneradaAviso transfer confirmation banner', async (sample, verify) => {
    await button(main, 'Agregar').click()
    await button(main, 'Confirmar Transferencia').click()
    return checkConfirmationBanner(main, 'Acta de Entrega generada',
      'Ir a Reportes > Entrega', 'Cerrar aviso de Acta de Entrega generada', sample, verify)
  })
  await check('Transferencias DEVOL stock and history action', async (sample, verify) => {
    await button(main, 'DEVOL').click()
    await selectTransfer('Unidad Origen').selectOption('7')
    await selectTransfer('Sección Destino').selectOption('1')
    await assertLayout(text(main, sku), mobile)
    await assertLayout(history(702), mobile)
    const measurements = await sample()
    const historyRow = history(702).locator(mobile ? 'xpath=ancestor::li' : 'xpath=ancestor::tr')
    await button(historyRow, 'Cancelar').click()
    const panel = modalPanel(page, 'Cancelar Movimiento')
    const bounds = await verify(() => checkPanel(panel, 512))
    await published(panel.getByLabel('Motivo (opcional)'))
    const dialog = await sample({ scope: panel })
    await button(panel, 'Cerrar').click()
    return { measurements, bounds, dialog }
  })

  const tab = (name) => main.getByRole('tab', { name, exact: true })
  await check('Reportes Entrega populated', async (sample, verify) => {
    await go(page, 'Reportes')
    await tab('Entrega').click()
    const row = text(main, '#801')
    await published(row)
    const scroller = await verify(() => assertLocalTable(row.locator('xpath=ancestor::table'), mobile))
    return { scroller, measurements: await sample() }
  })
  await check('Reportes Consumo populated', async (sample) => {
    await tab('Consumo').click()
    await published(text(main, '#802'))
    return sample()
  })
  await check('Reportes Actividades and expanded details', async (sample, verify) => {
    await tab('Actividades').click()
    const row = text(main.locator('td'), activity.folio)
    await published(row)
    const table = row.locator('xpath=ancestor::table')
    const scroller = await verify(() => assertLocalTable(table, mobile))
    await button(table, 'Ver detalle').click()
    await published(text(table, comment))
    assert.equal(await table.locator('table').locator('thead th').count(), 4)
    assert.equal(await table.locator('table').locator('xpath=ancestor::td').locator('.overflow-x-auto').count(), 0)
    return { scroller, measurements: await sample() }
  })
  await check('Reportes Inventario and Referencia documents', async (sample) => {
    await tab('Inventario').click()
    await main.getByLabel('Unidad', { exact: true }).selectOption('7')
    await published(text(main.locator('table'), description))
    const inventory = await sample()
    await main.getByLabel('Documento').selectOption('referencia')
    await published(text(main.locator('td'), '30'))
    return { inventory, reference: await sample() }
  })

  await check('Auditoría and oversized JSON detail', async (sample, verify) => {
    await go(page, 'Auditoría')
    const table = main.locator('table')
    await published(text(table, description))
    const scroller = await verify(() => assertLocalTable(table, mobile))
    await button(table, 'Detalles').click()
    const pre = table.locator('pre')
    await published(pre.filter({ hasText: comment }))
    const json = await pre.evaluate((element) => {
      element.scrollLeft = element.scrollWidth
      return { scroll: element.scrollWidth, client: element.clientWidth, offset: element.scrollLeft }
    })
    if (mobile) assert.ok(json.offset > 0, 'Audit JSON must scroll locally ' + JSON.stringify(json))
    return { json, scroller, measurements: await sample() }
  })
  await check('Usuarios populated', async (sample) => {
    await go(page, 'Usuarios')
    await published(text(main.locator('td'), account.display_name))
    return sample()
  })
  await check('Permisos populated', async (sample, verify) => {
    await go(page, 'Permisos')
    await published(text(main.locator('td'), account.display_name))
    const table = main.locator('table')
    const scroller = await verify(() => assertLocalTable(table, mobile))
    await button(table, 'Editar permisos de ' + operator).click()
    const panel = page.getByRole('dialog', { name: 'Permisos de ' + operator })
    const bounds = await verify(() => checkPanel(panel, 576))
    await published(text(panel, 'Permisos adicionales'))
    const measurements = await sample({ scope: panel })
    await button(panel, 'Cancelar').click()
    return { scroller, bounds, measurements }
  })
  await check('Gestión de catálogo populated', async (sample) => {
    await go(page, 'Gestión de catálogo')
    await published(text(main, category))
    await published(text(main, 'M'))
    return sample()
  })
  await check('Métricas General/FO and Unidad populated', async (sample) => {
    await go(page, 'Métricas')
    await published(text(main, category))
    await published(main.getByTestId('valor-total').filter({ hasText: amountText }))
    await published(text(main.getByTestId('cobertura-fila'), description))
    await published(main.getByTestId('alerta-fila').filter({ hasText: foSku }))
    const general = await sample()
    general.alertLayout = await alertLayout(page)
    await button(main, 'Por Unidad (7 días)').click()
    const unitSelect = main.getByRole('combobox').filter({ has: page.locator('option[value="7"]') })
    assert.equal(await unitSelect.inputValue(), '7')
    await published(main.getByTestId('valor-total').filter({ hasText: amountText }))
    await published(text(main.getByTestId('cobertura-fila'), description))
    await published(main.getByRole('region', { name: UNIT_CARD }))
    assert.equal(await main.getByRole('region', { name: GENERAL_CARD }).count(), 0, 'General/FO card on Unidad tab')
    const unit = await sample()
    unit.alertLayout = await alertLayout(page, UNIT_CARD)
    return { general, unit }
  })
}

async function walkPlatform(page, check, fixtures) {
  const main = page.locator('main')
  await check('Panel de plataforma with PA session', async (sample) => {
    fixtures.session = platformSession
    await page.goto(baseUrl.href)
    await published(text(main.locator('table').first(), organizationName))
    assert.equal(await page.getByPlaceholder(searchPlaceholder).count(), 0, 'PA session unexpectedly has inventory search')
    const measurements = await sample()
    await button(main, 'Consultar auditoría').click()
    await published(text(main.locator('table').last(), centralAudit.correlation_id))
    return { measurements, audit: await sample() }
  })
  await check('Platform organization dialog scrolls to its final action', async (sample, verify) => {
    await button(main, 'Ver detalle de ' + organizationName).click()
    const panel = page.getByRole('dialog', { name: organizationName })
    await published(text(panel, 'Solicitudes de aprovisionamiento'))
    const bounds = await verify(() => checkPanel(panel, 576))
    const close = button(panel, 'Cerrar').last()
    const scroll = await close.evaluate((element) => {
      const body = element.closest('.overflow-y-auto')
      if (!body) return null
      body.scrollTop = body.scrollHeight
      const { left, top, width, height } = element.getBoundingClientRect()
      return {
        height: body.clientHeight, content: body.scrollHeight, offset: body.scrollTop,
        reachable: element.contains(document.elementFromPoint(left + width / 2, top + height / 2)),
      }
    })
    assert.ok(scroll?.content > scroll?.height && scroll?.offset > 0 && scroll?.reachable,
      'Tall dialog action is not reachable by internal scroll ' + JSON.stringify(scroll))
    const measurements = await sample({ scope: panel })
    await close.click()
    await panel.waitFor({ state: 'hidden' })
    return { bounds, scroll, measurements }
  })
}

async function checkRestricted(page, check, fixtures) {
  await check('Restricted TC inventory with no search or admin navigation', async (sample) => {
    fixtures.session = restrictedSession
    await page.goto(baseUrl.href)
    const mobile = page.viewportSize().width < 768
    await assertLayout(text(page.locator('main'), sku), mobile)
    assert.equal(await page.getByPlaceholder(searchPlaceholder).count(), 0)
    const nav = page.locator('nav[aria-label="' + navLabel + '"]')
    const names = await nav.locator('button').allTextContents()
    assert.deepEqual(names.map((name) => name.trim()), ['Inventario por Unidad'])
    return sample()
  })
}

async function checkSessionRetry(page, check, fixtures) {
  await check('App session unavailable and retry', async (sample, verify) => {
    const path = '/auth/me'
    const alert = page.getByRole('alert').filter({ hasText: 'No fue posible verificar la sesión.' })
    fixtures.session = session
    fixtures.unavailable.add(path)
    let targets
    let measurements
    try {
      await page.goto(baseUrl.href)
      await published(alert)
      assert.equal(await page.locator('main').count(), 0, 'Protected shell mounted before session verification')
      targets = await measureTapTargets(alert, ['Reintentar'], verify)
      measurements = await sample({ scope: alert })
    } finally {
      fixtures.unavailable.delete(path)
    }
    await button(alert, 'Reintentar').click()
    await published(page.locator('main').getByTestId('valor-total').filter({ hasText: amountText }))
    await alert.waitFor({ state: 'hidden' })
    return { targets, measurements }
  })
}

async function walkLogin(page, check, fixtures) {
  const form = page.getByRole('form', { name: 'Inicio de sesión' })
  await check('Login password and validation', async (sample) => {
    fixtures.session = null
    await page.goto(baseUrl.href)
    await published(form.getByLabel('Usuario o correo'))
    const initial = await sample()
    if (page.viewportSize().width === 1280) {
      const brand = await box(page.getByRole('region', { name: 'Presentación institucional' }))
      const main = await box(page.locator('main'))
      assert.ok(Math.abs(brand.width - 1280 * 0.43) <= epsilon && Math.abs(main.width - 1280 * 0.57) <= epsilon,
        'Desktop login split ' + JSON.stringify({ brand, main }))
      initial.loginSplit = [brand.width, main.width]
      await page.screenshot({ path: join(screenshots, 'T13-1280-login.png') })
    }
    await button(form, 'Ingresar al sistema →').click()
    await published(text(form, 'Ingrese su usuario o correo.'))
    await form.getByLabel('Usuario o correo').fill(session.account.login)
    const password = form.getByLabel('Contraseña', { exact: true })
    await password.fill('fixture-password')
    await button(form, 'Mostrar contraseña').click()
    assert.equal(await password.getAttribute('type'), 'text')
    return { initial, validation: await sample() }
  })
  await check('Login MFA and rejected TOTP', async (sample) => {
    await button(form, 'Ingresar al sistema →').click()
    const mfa = page.getByRole('form', { name: 'Verificación de acceso' })
    const code = mfa.getByLabel('Código de verificación (6 dígitos)')
    await published(code)
    const initial = await sample()
    await code.fill('135790')
    await button(mfa, 'Verificar').click()
    await published(mfa.getByRole('alert'))
    return { initial, error: await sample() }
  })
}

const GENERAL_CARD = 'Estado de stock (General / FO)'
const UNIT_CARD = 'Estado de stock (Unidad)'

// D6-B (+ live-check amendment): inside both Estado de stock cards the alert
// list sits beside the donut from 768px up and below it under 768px, never
// outside the card.
async function alertLayout(page, card = GENERAL_CARD) {
  const main = page.locator('main')
  const estado = main.getByRole('region', { name: card })
  const list = estado.getByRole('list', { name: 'Materiales en alerta' })
  await published(list.getByTestId('alerta-fila').filter({ hasText: foSku }))
  const donutBox = await estado.getByRole('img', { name: /estado de stock/ }).boundingBox()
  const listBox = await list.boundingBox()
  const cardBox = await estado.boundingBox()
  const round = (box) => Object.fromEntries(Object.entries(box).map(([k, v]) => [k, Math.round(v * 10) / 10]))
  const width = page.viewportSize().width
  const layout = { card: card === UNIT_CARD ? 'unidad' : 'general_fo', width, donut: round(donutBox), list: round(listBox), cardBox: round(cardBox) }
  const detail = JSON.stringify(layout)
  // The Estado card must never be what widens the page. At 768 the shared grid
  // track is already widened by the untouched Valor card (its out-of-scope
  // right-edge clipping, present at fbcda24); any other overflow fails.
  const intrinsic = await main.evaluate((element, cards) => {
    const style = getComputedStyle(element)
    const content = element.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
    const minContent = (name) => {
      const card = element.querySelector('section[aria-label="' + name + '"]')
      if (!card) return null
      const previous = card.style.width
      card.style.width = 'min-content'
      const width = card.getBoundingClientRect().width
      card.style.width = previous
      return Math.round(width * 10) / 10
    }
    return { mainContent: content, estado: minContent(cards.estado), valor: minContent(cards.valor) }
  }, { estado: card, valor: 'Valor por categoría (MXN)' })
  layout.intrinsic = intrinsic
  const { main: mainBox } = await geometry(page, page.locator('body'), false)
  layout.mainOverflow = mainBox
  assert.ok(intrinsic.estado <= intrinsic.mainContent + epsilon, 'Estado card widens the page: ' + JSON.stringify(layout))
  // Valor explains at most its own excess over main's content box (+ its 24px
  // page padding is already outside that box, so no more than that excess).
  const valorExcess = intrinsic.valor === null ? 0 : intrinsic.valor - intrinsic.mainContent
  const valorExplains = valorExcess > epsilon && mainBox.scroll - mainBox.client <= valorExcess + epsilon
  assert.ok(mainBox.scroll <= mainBox.client + epsilon || valorExplains, 'Horizontal overflow: ' + JSON.stringify(layout))
  layout.preexistingValorOverflow = mainBox.scroll > mainBox.client + epsilon
  assert.ok(listBox.x >= cardBox.x - epsilon, 'Alert list starts outside its card: ' + detail)
  assert.ok(listBox.x + listBox.width <= cardBox.x + cardBox.width + epsilon, 'Alert list overflows its card: ' + detail)
  if (width >= 768) {
    assert.ok(listBox.x >= donutBox.x + donutBox.width - epsilon, 'Alert list is not beside the donut: ' + detail)
    assert.ok(Math.abs(listBox.y - donutBox.y) <= 24, 'Alert list is not on the donut row: ' + detail)
  } else {
    assert.ok(listBox.y >= donutBox.y + donutBox.height - epsilon, 'Alert list is not below the donut: ' + detail)
  }
  return layout
}

async function boundary(page, check) {
  const row = text(page.locator('main'), sku)
  if (page.viewportSize().width === 768) {
    await check('768 independent desktop context parity', async () => {
      await assertLayout(row, false)
      const shell = await checkDesktopShell(page, { parityOnly: true })
      const { root, main, clipped } = await geometry(page, page.locator('body'), false)
      return { shell, informationalGeometry: { root, main, clipped } }
    })
    await check('Métricas alert list beside donut at 768 and 1024 (both tabs)', async () => {
      await go(page, 'Métricas')
      const at768 = await alertLayout(page)
      await page.setViewportSize({ width: 1024, height: 800 })
      const at1024 = await alertLayout(page)
      await button(page.locator('main'), 'Por Unidad (7 días)').click()
      const unitAt1024 = await alertLayout(page, UNIT_CARD)
      await page.setViewportSize({ width: 768, height: 800 })
      const unitAt768 = await alertLayout(page, UNIT_CARD)
      return { at768, at1024, unitAt768, unitAt1024 }
    })
    return
  }
  await check('767 → 768 → 767 drawer state and CSS parity', async (sample, verify) => {
    await assertLayout(row, true)
    const drawer = await openMenu(page)
    const mobileStart = await verify(() => checkPanel(drawer))
    await verify(() => focusIs(button(drawer, closeMenuLabel)))
    const matchesMd = () => page.evaluate(() => matchMedia('(min-width: 48rem)').matches)
    assert.equal(await matchesMd(), false)
    await page.setViewportSize({ width: 768, height: 800 })
    await page.locator('[aria-label="' + menuLabel + '"]').waitFor({ state: 'detached' })
    await published(page.locator('main table').getByText(sku, { exact: true }))
    await assertLayout(row, false)
    const desktop = await verify(() => checkDesktopShell(page, { parityOnly: true }))
    assert.equal(await matchesMd(), true)
    await page.setViewportSize({ width: 767, height: 800 })
    const trigger = button(page, menuLabel)
    await published(trigger)
    await published(page.locator('main li').getByText(sku, { exact: true }))
    await assertLayout(row, true)
    await page.waitForFunction(() => {
      const sidebar = document.querySelector('aside')
      return sidebar && getComputedStyle(sidebar).visibility === 'hidden'
    }, undefined, { timeout: 1500 })
    assert.equal(await matchesMd(), false)
    assert.equal(await trigger.getAttribute('aria-expanded'), 'false')
    assert.equal(await drawer.count(), 0)
    assert.equal(await page.locator(backdropSelector + ', [inert]').count(), 0)
    assert.equal(await page.locator('nav[aria-label="' + navLabel + '"]').count(), 1)
    const visibility = await page.locator('aside').evaluate((element) => getComputedStyle(element).visibility)
    assert.equal(visibility, 'hidden')
    return { mobileStart, desktop, visibility, mobileReturn: await sample() }
  })
  await check('Métricas alert list below donut at 767 (both tabs)', async (sample) => {
    await go(page, 'Métricas')
    const layout = await alertLayout(page)
    await button(page.locator('main'), 'Por Unidad (7 días)').click()
    const unitLayout = await alertLayout(page, UNIT_CARD)
    return { layout, unitLayout, measurements: await sample() }
  })
}

async function runViewport(browser, viewport) {
  const dimensions = viewport.width + 'x' + viewport.height
  const context = await browser.newContext({ viewport, reducedMotion: 'reduce', serviceWorkers: 'block' })
  const checks = []
  try {
    const fixtures = await installFixtures(context)
    const page = await context.newPage()
    page.setDefaultTimeout(8000)
    const exceptions = []
    page.on('pageerror', (error) => exceptions.push(error.message))
    const check = async (name, action) => {
      const failures = []
      const record = async (message, details) => {
        const failure = { message, viewport: page.viewportSize(), ...details }
        const number = String(checks.length + 1).padStart(2, '0')
        const path = join(screenshots, 'T13-follow-up-' + dimensions + '-' + number + '-' + (failures.length + 1) + '.png')
        failures.push(failure)
        try {
          await page.screenshot({ path, timeout: 5000 })
          failure.screenshot = path
        } catch (error) {
          failure.screenshotError = error.message
        }
        console.error('FINDING [' + dimensions + '] ' + name, JSON.stringify(failure))
      }
      const sample = async (options) => {
        const result = await measure(page, options)
        if (result.problems.length) await record(result.problems.join('; '), { measurements: result })
        return result
      }
      const verify = async (action) => {
        try {
          return await action()
        } catch (error) {
          await record(error.message)
          return undefined
        }
      }
      let measurements
      try {
        measurements = await action(sample, verify)
      } catch (error) {
        await record(error.message)
        // Recover from interrupted dialog interactions before the next state.
        try {
          await page.keyboard.press('Escape')
          const close = page.locator('[role="dialog"], aside[aria-label="Detalle del Material"], .fixed.inset-0.z-50')
            .getByRole('button', { name: /^(Cerrar|Cerrar menú)$/, exact: true }).first()
          if (await close.isVisible()) await close.click({ timeout: 1500 })
        } catch (recoveryError) {
          console.error('RECOVERY [' + dimensions + '] ' + name, recoveryError.message)
        }
      }
      if (fixtures.unexpected.length) await record('Unexpected API calls', { requests: fixtures.unexpected.splice(0) })
      if (exceptions.length) await record('Uncaught browser errors', { errors: exceptions.splice(0) })
      const status = failures.length ? 'FAIL' : 'PASS'
      checks.push({ name, status, findings: failures.map(({ message, screenshot }) => ({ message, screenshot })) })
      console.log(status + ' [' + dimensions + '] ' + name, JSON.stringify({
        ...(measurements === undefined ? {} : { measurements }),
        findings: failures.length,
      }))
    }
    await check('Load preview', async () => {
      const response = await page.goto(baseUrl.href)
      assert.ok(response?.ok(), 'Preview navigation failed')
      return { status: response.status() }
    })
    if (viewport.width === 767 || viewport.width === 768) {
      await boundary(page, check)
    } else {
      await walkTenant(page, check, viewport.width < 768, fixtures)
      await checkRestricted(page, check, fixtures)
      await walkPlatform(page, check, fixtures)
      if (viewport.width < 768) await checkSessionRetry(page, check, fixtures)
      await walkLogin(page, check, fixtures)
    }
    if (fixtures.unexpected.length || exceptions.length) await check('Trailing browser and API events', async () => {})
  } finally {
    await context.close()
    const passed = checks.filter(({ status }) => status === 'PASS').length
    const failed = checks.length - passed
    pageResults.push({ dimensions, status: failed ? 'FAIL' : 'PASS', passed, failed, checks })
  }
}

try {
  await mkdir(screenshots, { recursive: true })
  const browser = await chromium.launch()
  try {
    for (const viewport of matrix) {
      try {
        await runViewport(browser, viewport)
      } catch (error) {
        const dimensions = viewport.width + 'x' + viewport.height
        console.error('ERROR [' + dimensions + '] browser harness', error)
        const result = pageResults.find((entry) => entry.dimensions === dimensions)
        if (result) {
          result.status = 'ERROR'
          result.error = error.message
        } else {
          pageResults.push({ dimensions, status: 'ERROR', error: error.message })
        }
        process.exitCode = 1
      }
    }
    if (pageResults.some(({ status }) => status === 'FAIL')) process.exitCode = 1
  } finally {
    await browser.close()
  }
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
} finally {
  for (const { width, height } of matrix) {
    const dimensions = width + 'x' + height
    const result = pageResults.find((entry) => entry.dimensions === dimensions)
    console.log('SUMMARY', JSON.stringify(result ?? { dimensions, status: 'NOT RUN' }))
  }
}
