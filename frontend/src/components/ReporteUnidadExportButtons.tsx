import { Download, Loader2 } from 'lucide-react'
import type { ReporteUnidadTipo } from '../types'

// ============================================================================
// BOTÓN ÚNICO `Exportar XLSX (INV)` / `Exportar XLSX (REF)` — presentacional
// (RF-9, RF-10)
//
// Sin lógica de red ni estado: recibe el handler por props y exporta el
// documento elegido (`tipo`). Un botón sin handler queda deshabilitado.
// Mientras `loading` está activo se deshabilita y muestra el spinner con
// `aria-busy`; `describedBy` apunta al texto visible que explica por qué está
// deshabilitado (RF-10: nunca un botón mudo).
// ============================================================================

export interface ReporteUnidadExportButtonsProps {
  /** Documento a exportar: inventario → INV, referencia → REF. */
  tipo: ReporteUnidadTipo
  /** Exportación del documento elegido. Sin handler el botón queda deshabilitado. */
  onExport?: () => void
  /** Deshabilita el botón (p. ej. sin Unidad o sin líneas que exportar). */
  disabled?: boolean
  /** Exportación en curso (spinner + `aria-busy` + bloqueo). */
  loading?: boolean
  /** id del texto visible que explica por qué está deshabilitado. */
  describedBy?: string
}

const BOTON =
  'tap flex items-center gap-1 rounded-md px-3 py-2 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-50'

const ETIQUETA: Record<ReporteUnidadTipo, string> = {
  inventario: 'Exportar XLSX (INV)',
  referencia: 'Exportar XLSX (REF)',
}

export default function ReporteUnidadExportButtons({
  tipo,
  onExport,
  disabled = false,
  loading = false,
  describedBy,
}: ReporteUnidadExportButtonsProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={onExport}
        disabled={disabled || loading || !onExport}
        aria-busy={loading}
        aria-describedby={describedBy}
        className={`${BOTON} bg-blue-600 hover:bg-blue-700`}
      >
        {loading ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : (
          <Download className="h-4 w-4" aria-hidden="true" />
        )}{' '}
        {ETIQUETA[tipo]}
      </button>
    </div>
  )
}
