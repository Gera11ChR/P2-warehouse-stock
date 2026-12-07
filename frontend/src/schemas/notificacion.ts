import { z } from 'zod'

// ============================================================================
// NOTIFICACIONES DE LA CAMPANA (S02 T11, REQ-NOTIF-011 / REQ-NAPI-002..004)
//
// Espejo de `NotificacionOut` / `NotificacionesOut` del contrato congelado
// (hashrelation/s02/t09/openapi.snapshot.json). El servidor decide qué avisos
// ve la sesión, su estado de lectura y el `total`; aquí solo se valida la
// forma de la respuesta antes de pintarla. Nunca se calcula stock ni
// visibilidad en el cliente.
// ============================================================================

/** Identificadores `s-<episodio>` (stock) y `t-<movimiento>` (transferencia). */
export const NOTIFICACION_ID_REGEX = /^[st]-\d+$/

export const notificacionSchema = z.object({
  id: z.string().regex(NOTIFICACION_ID_REGEX),
  tipo: z.enum(['STOCK_CRITICO', 'TRANSFERENCIA']),
  origen: z.string(),
  descripcion: z.string().nullable(),
  cancelada: z.boolean(),
  emitida_en: z
    .string()
    .refine((valor) => !Number.isNaN(Date.parse(valor)), 'Fecha inválida.'),
  leida: z.boolean(),
})

export const notificacionesSchema = z.object({
  total: z.number().int().nonnegative(),
  items: z.array(notificacionSchema),
})

export type Notificacion = z.infer<typeof notificacionSchema>
export type Notificaciones = z.infer<typeof notificacionesSchema>
