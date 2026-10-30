import { Download, Loader2 } from 'lucide-react'
import type { ReporteUnidadTipo } from '../types'

// ============================================================================
// BOTONES `Exportar XLSX (INV)` / `Exportar XLSX (REF)` — presentacional
// (RF-15)
//
// Sin lógica de red: recibe los handlers por props. Un botón sin handler
// queda deshabilitado. `loadingTipo` indica cuál exportación está en curso;
// mientras tanto AMBOS botones se bloquean (evita dobles descargas) y solo el
// activo lleva `aria-busy`. Cada botón puede apuntar con `aria-describedby`
// al texto que explica por qué está deshabilitado (evita botones mudos).
// ============================================================================

export interface ReporteUnidadExportButtonsProps {
  onExportInv?: () => void
  onExportRef?: () => void
  /** Deshabilita solo el botón INV (p. ej. inventario sin stock). */
  disabledInv?: boolean
  /** Deshabilita solo el botón REF (p. ej. Referencia vacía). */
  disabledRef?: boolean
  /** Exportación en curso (spinner en su botón; bloquea ambos). */
  loadingTipo?: ReporteUnidadTipo | null
  /** id del texto que explica por qué INV está deshabilitado. */
  describedByInv?: string
  /** id del texto que explica por qué REF está deshabilitado. */
  describedByRef?: string
}

const BOTON =
  'flex items-center gap-1 rounded-md px-3 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50'

export default function ReporteUnidadExportButtons({
  onExportInv,
  onExportRef,
  disabledInv = false,
  disabledRef = false,
  loadingTipo = null,
  describedByInv,
  describedByRef,
}: ReporteUnidadExportButtonsProps) {
  const ocupado = loadingTipo !== null
  const icono = (tipo: ReporteUnidadTipo) =>
    loadingTipo === tipo ? (
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
    ) : (
      <Download className="h-4 w-4" aria-hidden="true" />
    )

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={onExportInv}
        disabled={disabledInv || ocupado || !onExportInv}
        aria-busy={loadingTipo === 'inventario'}
        aria-describedby={describedByInv}
        className={`${BOTON} bg-blue-600 hover:bg-blue-700`}
      >
        {icono('inventario')} Exportar XLSX (INV)
      </button>
      <button
        type="button"
        onClick={onExportRef}
        disabled={disabledRef || ocupado || !onExportRef}
        aria-busy={loadingTipo === 'referencia'}
        aria-describedby={describedByRef}
        className={`${BOTON} bg-slate-700 hover:bg-slate-800`}
      >
        {icono('referencia')} Exportar XLSX (REF)
      </button>
    </div>
  )
}
