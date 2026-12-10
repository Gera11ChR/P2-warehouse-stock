import { z } from 'zod'
import { cantidadMovimientoSchema } from './cantidadDecimal'

// ============================================================================
// VALIDACIÓN DE FORMULARIOS — CIERRE DIRECTO DE CONSUMO
// (contrato real POST /api/v1/equipos/{equipo_id}/consumos, S03)
//
// Validación SOLO de forma (feedback UX inmediato). La autoridad del
// contrato sigue siendo el backend (Pydantic + PostgreSQL): este esquema
// replica sus reglas, NUNCA las reemplaza.
// ============================================================================

/** Línea del cierre: decimal > 0, hasta 3 decimales (RF-6). */
const consumoDirectoItemSchema = z.object({
  material_id: z.number().int().positive(),
  cantidad_consumida: cantidadMovimientoSchema,
})

/**
 * Payload de cierre directo:
 * - `items` con al menos una línea y `material_id` SIN duplicados;
 * - `observaciones` opcional, máx. 2000 caracteres;
 * - `clave_idempotencia` obligatoria (1..100, con algún carácter no blanco).
 */
export const consumoDirectoSchema = z
  .object({
    items: z.array(consumoDirectoItemSchema).min(1),
    observaciones: z.string().max(2000).optional(),
    clave_idempotencia: z.string().min(1).max(100).regex(/\S/),
  })
  .superRefine((valor, ctx) => {
    const ids = valor.items.map((i) => i.material_id)
    const duplicados = ids.filter((id, idx) => ids.indexOf(id) !== idx)
    if (duplicados.length > 0) {
      ctx.addIssue({
        code: 'custom',
        message: `material_id duplicado: ${[...new Set(duplicados)].join(', ')}`,
        path: ['items'],
      })
    }
  })

/** Payload validado de cierre directo (tipo inferido del schema). */
export type ConsumoDirectoInput = z.infer<typeof consumoDirectoSchema>
