import api from './api'
import {
  notificacionSchema,
  notificacionesSchema,
  type Notificacion,
  type Notificaciones,
} from '../schemas/notificacion'

// ============================================================================
// NOTIFICACIONES (S02 T11) — /api/v1/notificaciones (contrato S02 congelado)
//
// Usa el cliente `api` existente: la sesión viaja en la cookie y las
// escrituras (POST/DELETE) llevan `X-CSRF-Token` mediante su interceptor.
// La identidad, la organización y la visibilidad de cada aviso las resuelve
// el servidor a partir de la sesión; aquí no se envía nada que las seleccione.
// ============================================================================

/** GET /notificaciones — avisos visibles para la sesión (`total` exacto). */
export async function listarNotificaciones(): Promise<Notificaciones> {
  const { data } = await api.get<unknown>('/notificaciones')
  return notificacionesSchema.parse(data)
}

/** POST /notificaciones/{id}/leida — idempotente; devuelve el aviso. */
export async function marcarNotificacionLeida(
  id: string,
): Promise<Notificacion> {
  const { data } = await api.post<unknown>(
    `/notificaciones/${encodeURIComponent(id)}/leida`,
  )
  return notificacionSchema.parse(data)
}

/** DELETE /notificaciones/{id} — solo avisos leídos (409 si no lo está). */
export async function borrarNotificacion(id: string): Promise<void> {
  await api.delete(`/notificaciones/${encodeURIComponent(id)}`)
}
