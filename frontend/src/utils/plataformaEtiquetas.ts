// Etiquetas en español de estados y eventos del plano de control (solo
// presentación; el servidor decide los valores). Un valor desconocido se
// muestra tal cual.
const ESTADOS_ORG: Record<string, { texto: string; clase: string }> = {
  PROVISIONING: { texto: 'Aprovisionando', clase: 'bg-[#e9f0ff] text-[#164da4]' },
  PENDING_ADMIN_ACTIVATION: {
    texto: 'Pendiente de activación del Administrador',
    clase: 'bg-[#fff7e6] text-[#8a5a00]',
  },
  ACTIVE: { texto: 'Activa', clase: 'bg-[#dff8eb] text-[#047857]' },
  FAILED: { texto: 'Fallida', clase: 'bg-[#fdecec] text-[#992f39]' },
  SUSPENDED: { texto: 'Suspendida', clase: 'bg-[#f1f5f9] text-[#6b7b90]' },
}

export function estadoOrganizacion(estado: string) {
  return ESTADOS_ORG[estado] ?? { texto: estado, clase: 'bg-[#f1f5f9] text-[#43546b]' }
}

const ESTADOS_SOLICITUD: Record<string, string> = {
  PENDING: 'Pendiente',
  RUNNING: 'En ejecución',
  SUCCEEDED: 'Completada',
  COMPLETED: 'Completada',
  FAILED: 'Fallida',
}

export function estadoSolicitud(estado: string): string {
  return ESTADOS_SOLICITUD[estado] ?? estado
}

const SENSIBLE = /pass|secret|token|credential|totp|key|cookie|dsn|url|hash/i

/** Pares clave/valor legibles de un objeto del servidor, sin claves sensibles. */
export function resumenSeguro(obj: Record<string, unknown> | null | undefined): [string, string][] {
  if (!obj) return []
  return Object.entries(obj)
    .filter(([k]) => !SENSIBLE.test(k))
    .map(([k, v]) => [
      k,
      typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean'
        ? String(v)
        : v === null
          ? '—'
          : JSON.stringify(v, (key, val) => (SENSIBLE.test(key) ? undefined : val)),
    ])
}

export function formatoFecha(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleString('es-MX')
}
