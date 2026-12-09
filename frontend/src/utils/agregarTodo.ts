import type { InventarioEquipoRow } from '../types'

// ============================================================================
// "AGREGAR TODO" — proyección LOCAL del borrador de Consumo (REQ-CUI-002)
//
// Helper puro de PRESENTACIÓN: agrega al borrador una línea por cada material
// con stock del inventario de la Unidad que aún no está en la lista, con la
// cantidad EN BLANCO (`cantidad: ''`): el operador captura lo realmente
// consumido; nunca se precarga el stock. NO es autoridad transaccional: el
// borrador solo captura intención; el cierre directo (POST /equipos/{id}/consumos)
// y su validación de stock siguen siendo del backend.
//
//  - Se agregan SOLO los materiales con stock > 0 que aún no están en la lista.
//  - Las líneas ya presentes se conservan tal cual (material y cantidad
//    editada por el operador): nunca se duplican ni se pisan.
//  - Las filas vacías (sin material elegido) no llevan intención y se
//    descartan para no bloquear el envío.
//  - Idempotente: ejecutarlo dos veces seguidas no cambia la lista.
// ============================================================================

export interface SeguimientoLinea {
  materialId: number | null
  cantidad: string
}

export interface AgregarTodoResultado {
  lineas: SeguimientoLinea[]
  /** Materiales con stock que no estaban en la lista y se agregaron. */
  agregadas: number
  /** Materiales con stock que ya estaban en la lista (se conservan). */
  yaPresentes: number
  /** Filas sin material seleccionado que se descartaron. */
  vaciasDescartadas: number
}

export function calcularAgregarTodo(
  lineas: SeguimientoLinea[],
  materiales: InventarioEquipoRow[],
): AgregarTodoResultado {
  const conStock = materiales.filter((m) => m.stock_actual > 0)
  const conMaterial = lineas.filter((l) => l.materialId !== null)
  const idsPresentes = new Set(conMaterial.map((l) => l.materialId))

  const faltantes = conStock.filter((m) => !idsPresentes.has(m.material_id))

  return {
    lineas: [
      ...conMaterial,
      ...faltantes.map((m) => ({
        materialId: m.material_id,
        cantidad: '',
      })),
    ],
    agregadas: faltantes.length,
    yaPresentes: conStock.length - faltantes.length,
    vaciasDescartadas: lineas.length - conMaterial.length,
  }
}

/** Copy del feedback (aria-live) según el resultado. */
export function mensajeAgregarTodo(resultado: AgregarTodoResultado): string {
  const { agregadas, yaPresentes } = resultado
  if (agregadas === 0) {
    return `La lista ya incluye todos los materiales con stock de la unidad (${yaPresentes}). No se agregó ninguna línea.`
  }
  const nuevas =
    agregadas === 1
      ? 'Se agregó 1 material con la cantidad en blanco'
      : `Se agregaron ${agregadas} materiales con la cantidad en blanco`
  if (yaPresentes === 0) {
    return `${nuevas}. Captura la cantidad consumida de cada línea antes de cerrar el consumo.`
  }
  const previas =
    yaPresentes === 1
      ? '1 material ya estaba en la lista y conserva su cantidad'
      : `${yaPresentes} materiales ya estaban en la lista y conservan su cantidad`
  return `${nuevas}; ${previas}. Captura la cantidad consumida de cada línea antes de cerrar el consumo.`
}
