/// <reference types="node" />
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { InternalAxiosRequestConfig } from 'axios'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import api, { setCsrfToken } from '../services/api'
import { getMe, loginRequest, logoutRequest } from '../services/auth'
import { actualizarPermisos, consultarPermisos, crearUsuario, editarUsuario, listUsuarios, verificarTotp } from '../services/usuarios'
import { consultarAuditoriaCentral, consultarOrganizacion, listOrganizaciones, solicitarOrganizacion } from '../services/plataforma'

// REQ-RBAC-011, REQ-UI-007/008: validate real outgoing requests against the
// independently frozen artifact, not against another handwritten DTO. No live
// transport, cookies, backend enforcement or persistence is claimed here.
interface Schema {
  $ref?: string; type?: string; properties?: Record<string, Schema>; required?: string[]
  additionalProperties?: boolean | Schema; items?: Schema; anyOf?: Schema[]
  enum?: unknown[]; minLength?: number; maxLength?: number; minimum?: number; maximum?: number
}
interface Operation {
  requestBody?: { content: Record<string, { schema: Schema }> }
  parameters?: { name: string; in: string; schema: Schema }[]
  responses: Record<string, { content?: Record<string, { schema: Schema }> }>
}
const snapshot = JSON.parse(readFileSync(resolve(process.cwd(), '../openspec/changes/2026-11-s01-identidad-tenant-rbac/openapi.snapshot.json'), 'utf8')) as { paths: Record<string, Record<string, Operation>>; components: { schemas: Record<string, Schema> } }
function matches(value: unknown, schema: Schema): boolean {
  if (schema.$ref) return matches(value, snapshot.components.schemas[schema.$ref.split('/').at(-1)!])
  if (schema.anyOf) return schema.anyOf.some(s => matches(value, s))
  if (schema.enum && !schema.enum.includes(value)) return false
  if (schema.type === 'null') return value === null
  if (schema.type === 'string') return typeof value === 'string' && value.length >= (schema.minLength ?? 0) && value.length <= (schema.maxLength ?? Infinity)
  if (schema.type === 'boolean') return typeof value === 'boolean'
  if (schema.type === 'integer' || schema.type === 'number') return typeof value === 'number' && (schema.type !== 'integer' || Number.isInteger(value)) && value >= (schema.minimum ?? -Infinity) && value <= (schema.maximum ?? Infinity)
  if (schema.type === 'array') return Array.isArray(value) && value.every(v => !schema.items || matches(v, schema.items))
  if (schema.type === 'object') {
    if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
    const obj = value as Record<string, unknown>
    return (schema.required ?? []).every(k => k in obj) && Object.entries(obj).every(([k, v]) => {
      const property = schema.properties?.[k]
      if (property) return matches(v, property)
      if (schema.additionalProperties === false) return false
      return typeof schema.additionalProperties !== 'object' || matches(v, schema.additionalProperties)
    })
  }
  return true
}
const user = { id: 'account-1', login: 'synthetic.t31', display_name: 'Persona T31', role: 'TC', active: true, mfa_enrolled: false, units: [], grants: [], permissions: [] }
const auth = { account: { id: user.id, login: user.login, display_name: user.display_name }, role: 'TC', organization: { id: 'org-1', slug: 'org-1', display_name: 'Organización T31' }, permissions: [], csrf_token: 'synthetic-csrf', mfa_enrolled: false }
const org = { id: 'org-1', slug: 'org_1', display_name: 'Organización T31', state: 'PENDING_ADMIN_ACTIVATION', failed_step: null, created_at: '2026-11-17T00:00:00Z', updated_at: '2026-11-17T00:00:00Z' }
const request = { id: 'request-1', slug: 'org_1', display_name: org.display_name, first_oa_login: 'admin.t31', first_oa_name: 'Admin T31', requested_by: 'platform.t31', status: 'PENDING', result: null, created_at: org.created_at, updated_at: org.updated_at }
const permissions = { account_id: user.id, login: user.login, display_name: user.display_name, role: 'TC', active: true, grants: [], permissions: [] }
let original: typeof api.defaults.adapter
let calls: InternalAxiosRequestConfig[]
let reply: unknown
let status: number
beforeEach(() => {
  calls = []; status = 200; reply = undefined
  original = api.defaults.adapter
  setCsrfToken('synthetic-csrf')
  api.defaults.adapter = async config => {
    calls.push(config)
    return { status, statusText: '', data: reply, headers: {}, config }
  }
})
afterEach(() => { api.defaults.adapter = original; setCsrfToken(null) })
function check(method: string, template: string, responseStatus = status) {
  const op = snapshot.paths[`/api/v1${template}`]?.[method]
  expect(op, `${method} ${template} exists in frozen contract`).toBeDefined()
  const call = calls.at(-1)!
  expect(call.method).toBe(method)
  expect(call.url).toMatch(new RegExp(`^${template.replace(/\{[^}]+\}/g, '[^/]+')}$`))
  expect(call.url).toMatch(new RegExp(`^${template.replace(/\{[^}]+\}/g, '[^/]+')}$`))
  expect(call.withCredentials).toBe(true)
  expect(call.headers.has('X-Actor')).toBe(false)
  if (op.requestBody) {
    expect(matches(JSON.parse(call.data), op.requestBody.content['application/json'].schema)).toBe(true)
    expect(call.headers.get('X-CSRF-Token')).toBe('synthetic-csrf')
  }
  const responseSchema = op.responses[String(responseStatus)]?.content?.['application/json']?.schema
  if (responseStatus !== 204) {
    expect(responseSchema).toBeDefined()
    expect(matches(reply, responseSchema!)).toBe(true)
  }
  for (const [name, value] of Object.entries(call.params ?? {})) {
    const param = op.parameters?.find(p => p.in === 'query' && p.name === name)
    expect(param, `documented query parameter ${name}`).toBeDefined()
    expect(matches(value, param!.schema)).toBe(true)
  }
}
describe('T31 frozen T25 request/response compatibility (synthetic HTTP)', () => {
  it('REQ-RBAC-011: validation rejects invented selectors and missing required fields', () => {
    const schema = snapshot.paths['/api/v1/auth/login'].post.requestBody!.content['application/json'].schema
    expect(matches({ login: 'synthetic', persistent: false }, schema)).toBe(false)
    expect(matches({ login: 'synthetic', password: 'synthetic-test-only', organization: 'invented' }, schema)).toBe(false)
  })
  it('REQ-RBAC-011: login, restore and logout use frozen shapes', async () => {
    reply = auth
    await loginRequest({ login: user.login, password: 'synthetic-test-only', persistent: true })
    expect(calls.at(-1)?.url).toBe('/auth/login'); check('post', '/auth/login')
    expect(JSON.parse(calls.at(-1)!.data)).not.toHaveProperty('organization')
    reply = { ...auth, elevated_until: null }
    await getMe(); expect(calls.at(-1)?.url).toBe('/auth/me'); check('get', '/auth/me')
    status = 204; reply = undefined
    await logoutRequest(); expect(calls.at(-1)?.url).toBe('/auth/logout'); check('post', '/auth/logout')
  })
  it('REQ-RBAC-007: list/create/edit use the frozen account contract and stable id', async () => {
    reply = [user]; await listUsuarios(); check('get', '/usuarios')
    reply = user; status = 201
    await crearUsuario({ login: user.login, display_name: user.display_name, role: 'TC', password: 'synthetic-test-only', active: true, unit_ids: [1] })
    check('post', '/usuarios')
    status = 200
    await editarUsuario(user.id, { display_name: 'Otro nombre', active: false, unit_ids: [] })
    expect(calls.at(-1)?.url).toBe(`/usuarios/${user.id}`); check('patch', '/usuarios/{account_id}')
  })
  it('REQ-RBAC-008: permissions read and replacement use frozen shapes', async () => {
    reply = { roles: { TC: { initial: [], ceiling: [], configurable: [] } }, accounts: [permissions] }
    await consultarPermisos(); check('get', '/permisos')
    reply = permissions
    await actualizarPermisos(user.id, ['inv_general.ver'])
    expect(calls.at(-1)?.url).toBe(`/permisos/${user.id}`); check('put', '/permisos/{account_id}')
    expect(JSON.parse(calls.at(-1)!.data)).toEqual({ permissions: ['inv_general.ver'] })
  })
  it('REQ-AUTHN-009: verification sends only a code and receives elevation metadata', async () => {
    reply = { elevated_until: '2026-11-17T00:05:00Z', ttl_seconds: 300 }
    await verificarTotp('123456'); check('post', '/auth/totp/verify')
    expect(JSON.parse(calls.at(-1)!.data)).toEqual({ code: '123456' })
  })
  it('REQ-UI-008: organizations list/detail/create use frozen control-plane contracts', async () => {
    reply = { organizations: [org], requests: [request] }
    await listOrganizaciones(); check('get', '/plataforma/organizaciones')
    reply = { ...org, requests: [request] }
    await consultarOrganizacion(org.id)
    expect(calls.at(-1)?.url).toBe(`/plataforma/organizaciones/${org.id}`)
    check('get', '/plataforma/organizaciones/{organizacion_id}')
    reply = request; status = 202
    await solicitarOrganizacion({ slug: org.slug, display_name: org.display_name, first_oa_login: request.first_oa_login, first_oa_name: request.first_oa_name })
    check('post', '/plataforma/organizaciones')
    expect(JSON.parse(calls.at(-1)!.data)).not.toHaveProperty('password')
  })
  it('REQ-UI-008: audit filters are serialized with exact documented names', async () => {
    reply = [{ id: 1, at: org.created_at, organization_id: null, actor: 'platform.t31', event: 'identity', result: 'success', target: null, details: {}, correlation_id: null }]
    const filters = { event: 'identity', actor: 'platform.t31', organization_id: '11111111-1111-4111-8111-111111111111', limit: 25 }
    await consultarAuditoriaCentral(filters)
    expect(calls.at(-1)?.url).toBe('/plataforma/auditoria')
    expect(calls.at(-1)?.params).toEqual(filters)
    check('get', '/plataforma/auditoria')
  })
})
