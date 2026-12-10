import { z } from 'zod'

// ============================================================================
// FOLIOS DE CONSUMO — forma de las RESPUESTAS (S03, T04 / REQ-CUI-005)
//   GET /api/v1/equipos/{equipo_id}/folios
//   GET /api/v1/equipos/{equipo_id}/folios/{folio_num}
//
// Validación SOLO de forma: falla cerrado (error de consulta) si el cuerpo no
// cumple el contrato, en vez de renderizar datos a medias. Un
// `valor_unitario: null` (folio retroactivo sin precio histórico) es VÁLIDO y
// se conserva como null: nunca se convierte en 0.
// ============================================================================

const folioActividadSchema = z.object({
  actividad_id: z.number().int(),
  folio: z.string().min(1),
})

export const folioResumenSchema = z.object({
  folio: z.string().min(1),
  folio_num: z.number().int().positive(),
  seguimiento_id: z.number().int().positive(),
  acta_id: z.number().int().nullable(),
  fecha_cierre: z.string(),
  fecha: z.string().regex(/^\d{4}-\d{2}-\d{2}/),
  actividad: folioActividadSchema.nullable(),
})

export const folioMaterialSchema = z.object({
  material_id: z.number().int(),
  codigo: z.string().nullable(),
  descripcion: z.string(),
  u_m: z.string().nullable(),
  cantidad_consumida: z.number(),
  valor_unitario: z.number().nullable(),
})

export const folioDetalleSchema = folioResumenSchema.extend({
  materiales: z.array(folioMaterialSchema),
})

export const folioListaSchema = z.array(folioResumenSchema)
