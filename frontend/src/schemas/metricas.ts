import { z } from 'zod'

// ============================================================================
// MÉTRICAS ANALÍTICAS (S06, REQ-API-001 / REQ-UI-002)
//
// Espejo de los esquemas del contrato congelado
// (hashrelation/s06/t01/openapi.snapshot.json, ampliado por
// metrics-unit-stock-donut): `EstadoStockOut`, `EstadoStockItemOut`,
// `EstadoStockAlertaOut`, `CoberturaOut`, `CoberturaItemOut`,
// `ValorCategoriaOut` y `ValorCategoriaItemOut` (`additionalProperties:
// false` → objetos estrictos). Los importes y cantidades exactos (`NUMERIC`)
// llegan como NÚMEROS JSON: se leen como `number` y solo se formatean. Todo
// cálculo (clasificación, salidas, días, valores, porcentajes, redondeo) vive
// en PostgreSQL; aquí solo se valida la forma antes de pintar.
// ============================================================================

// spec §4.6: `generated_at` es ISO-8601 CON desplazamiento (p. ej.
// `2026-12-14T10:00:00-06:00`); una fecha sin hora o sin desplazamiento se
// rechaza.
const fechaHora = z.iso.datetime({ offset: true })

export const metricasScopeSchema = z.enum(['general_fo', 'unidad'])

export const estadoStockItemSchema = z.strictObject({
  estado: z.enum(['CRITICO', 'BAJO', 'OPTIMO']),
  cantidad: z.number().int(),
  porcentaje: z.number().nullable(),
})

// Una fila por posición CRITICO/BAJO, en el orden que fija PostgreSQL
// (CRITICO → BAJO → descripción). El cliente nunca reordena ni reclasifica.
export const estadoStockAlertaSchema = z.strictObject({
  estado: z.enum(['CRITICO', 'BAJO']),
  origen: z.enum(['GENERAL', 'FO', 'UNIDAD']),
  almacen_id: z.number().int().nullable(),
  material_id: z.number().int(),
  descripcion: z.string(),
})

export const estadoStockSchema = z.strictObject({
  scope: metricasScopeSchema,
  generated_at: fechaHora,
  equipo_id: z.number().int().nullable(),
  total: z.number().int(),
  sin_minimo: z.number().int(),
  estados: z.array(estadoStockItemSchema),
  alertas: z.array(estadoStockAlertaSchema),
})

export const coberturaItemSchema = z.strictObject({
  origen: z.enum(['GENERAL', 'FO', 'UNIDAD']),
  almacen_id: z.number().int().nullable(),
  material_id: z.number().int(),
  codigo: z.string().nullable(),
  descripcion: z.string(),
  u_m: z.string().nullable(),
  stock_actual: z.number(),
  salidas_ventana: z.number(),
  consumo_promedio_diario: z.number(),
  dias_cobertura: z.number().nullable(),
  sin_consumo_registrado: z.boolean(),
})

export const coberturaSchema = z.strictObject({
  scope: metricasScopeSchema,
  generated_at: fechaHora,
  equipo_id: z.number().int().nullable(),
  window_days: z.union([z.literal(30), z.literal(7)]),
  total: z.number().int(),
  sin_consumo_registrado: z.number().int(),
  items: z.array(coberturaItemSchema),
})

export const valorCategoriaItemSchema = z.strictObject({
  categoria_id: z.number().int().nullable(),
  categoria: z.string(),
  valor: z.number(),
  porcentaje: z.number(),
})

export const valorCategoriaSchema = z.strictObject({
  scope: metricasScopeSchema,
  generated_at: fechaHora,
  equipo_id: z.number().int().nullable(),
  moneda: z.literal('MXN'),
  total: z.number(),
  categorias: z.array(valorCategoriaItemSchema),
})

export type MetricasScope = z.infer<typeof metricasScopeSchema>
export type EstadoStock = z.infer<typeof estadoStockSchema>
export type EstadoStockItem = z.infer<typeof estadoStockItemSchema>
export type EstadoStockAlerta = z.infer<typeof estadoStockAlertaSchema>
export type Cobertura = z.infer<typeof coberturaSchema>
export type CoberturaItem = z.infer<typeof coberturaItemSchema>
export type ValorCategoria = z.infer<typeof valorCategoriaSchema>
export type ValorCategoriaItem = z.infer<typeof valorCategoriaItemSchema>
