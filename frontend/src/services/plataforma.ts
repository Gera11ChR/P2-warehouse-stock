import api from './api'

// T30 — contrato congelado en T25 (openapi.snapshot.json), solo plano de
// control:
//   GET  /plataforma/organizaciones        -> PlatformOrganizationsOut
//   POST /plataforma/organizaciones        ProvisioningRequestCreate -> ProvisioningRequestOut (202)
//   GET  /plataforma/organizaciones/{id}   -> OrganizationDetailOut
//   GET  /plataforma/auditoria?event&actor&organization_id&limit -> AuditEventOut[]
// El cambio de estado (PATCH .../estado) y toda ruta operativa quedan fuera
// del alcance del panel (REQ-UI-008). POST y la auditoría exigen elevación TOTP.

export interface OrganizationSummary {
  id: string
  slug: string
  display_name: string
  state: string
  failed_step: string | null
  created_at: string
  updated_at: string
}

export interface ProvisioningRequest {
  id: string
  slug: string
  display_name: string
  first_oa_login: string
  first_oa_name: string
  requested_by: string
  status: string
  result: Record<string, unknown> | null
  created_at: string
  updated_at: string
}

export interface PlatformOrganizations {
  organizations: OrganizationSummary[]
  requests: ProvisioningRequest[]
}

export interface OrganizationDetail extends OrganizationSummary {
  requests: ProvisioningRequest[]
}

export interface ProvisioningRequestCreate {
  slug: string
  display_name: string
  first_oa_login: string
  first_oa_name: string
}

export interface AuditEvent {
  id: number
  at: string
  organization_id: string | null
  actor: string
  event: string
  result: string
  target: string | null
  details: Record<string, unknown>
  correlation_id: string | null
}

export interface AuditFilters {
  event?: string
  actor?: string
  organization_id?: string
  limit?: number
}

export async function listOrganizaciones(): Promise<PlatformOrganizations> {
  const { data } = await api.get<PlatformOrganizations>('/plataforma/organizaciones')
  return data
}

export async function consultarOrganizacion(id: string): Promise<OrganizationDetail> {
  const { data } = await api.get<OrganizationDetail>(
    `/plataforma/organizaciones/${encodeURIComponent(id)}`,
  )
  return data
}

export async function solicitarOrganizacion(
  payload: ProvisioningRequestCreate,
): Promise<ProvisioningRequest> {
  const { data } = await api.post<ProvisioningRequest>('/plataforma/organizaciones', payload)
  return data
}

export async function consultarAuditoriaCentral(filters: AuditFilters): Promise<AuditEvent[]> {
  const params: Record<string, string | number> = {}
  if (filters.event) params.event = filters.event
  if (filters.actor) params.actor = filters.actor
  if (filters.organization_id) params.organization_id = filters.organization_id
  if (filters.limit) params.limit = filters.limit
  const { data } = await api.get<AuditEvent[]>('/plataforma/auditoria', { params })
  return data
}
