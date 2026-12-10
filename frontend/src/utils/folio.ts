import type { FolioResumen } from '../types'

/** `2026-10-22` → `22/10/2026` sin pasar por Date (evita desfases de zona). */
export function fechaFolio(fecha: string): string {
  const [anio, mes, dia] = fecha.slice(0, 10).split('-')
  return `${dia}/${mes}/${anio}`
}

/** Etiqueta de una opción del select FOLIO: `C-0088 · 22/10/2026`. */
export function etiquetaFolio(folio: FolioResumen): string {
  return `${folio.folio} · ${fechaFolio(folio.fecha)}`
}
