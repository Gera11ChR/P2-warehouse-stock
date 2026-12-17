import { useEffect, useState } from 'react'
import { Download, FileSpreadsheet, Loader2, X } from 'lucide-react'
import { useExportarReporte } from '../hooks/useReportes'
import { useToast } from '../hooks/useToasts'
import { FORMATO_LABEL, mensajeErrorExportacion } from '../utils/reporteExport'
import type { ConsumoDirectoResultado, FormatoXlsx } from '../types'

// ============================================================================
// AVISO DE CONSUMO CERRADO (S03, REQ-CUI-003)
//
// Se monta SOLO en el `onSuccess` del cierre directo: el servidor ya aceptó el
// cierre, descontó el stock y asignó el folio en la misma transacción. Muestra
// el folio devuelto por el backend y «Exportar acta», que pide EL acta de ese
// cierre (`acta_id`) con el helper de exportación existente
// (GET /reportes/consumo?acta_id=…&formato=normal|extenso).
//
// Un fallo de exportación muestra un toast de error, deja el botón habilitado
// para reintentar y NUNCA reenvía el cierre ni cambia stock: exportar es una
// lectura independiente del POST de cierre.
// ============================================================================

const FORMATOS: FormatoXlsx[] = ['normal', 'extenso']

export interface ConsumoCerradoAvisoProps {
  resultado: ConsumoDirectoResultado
  /** Nombre de la Unidad (contexto operativo). */
  equipoNombre?: string | null
  onDismiss: () => void
}

export default function ConsumoCerradoAviso({
  resultado,
  equipoNombre,
  onDismiss,
}: ConsumoCerradoAvisoProps) {
  const { pushToast, pushError } = useToast()
  const { status, exportar, isPending } = useExportarReporte('consumo')
  const [formato, setFormato] = useState<FormatoXlsx>('normal')

  useEffect(() => {
    if (status.estado === 'error') {
      pushError(mensajeErrorExportacion('consumo', status.httpStatus))
    } else if (status.estado === 'success') {
      pushToast('Acta exportada')
    }
  }, [status, pushError, pushToast])

  const unidad = equipoNombre ? ` de la unidad ${equipoNombre}` : ''

  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4"
    >
      <FileSpreadsheet
        className="mt-0.5 h-5 w-5 shrink-0 text-green-700"
        aria-hidden="true"
      />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-green-900">
          Consumo cerrado — Folio {resultado.folio}
        </p>
        <p className="mt-1 text-sm text-green-800">
          El consumo{unidad} fue cerrado por el servidor y su Acta de Consumo
          quedó registrada. Exportar el acta no modifica el inventario.
        </p>
        <div className="mt-2 flex flex-wrap items-end gap-2">
          <div>
            <label
              htmlFor="consumo-acta-formato"
              className="block text-xs font-semibold uppercase tracking-wide text-green-800"
            >
              Formato del acta
            </label>
            <select
              id="consumo-acta-formato"
              value={formato}
              onChange={(event) => setFormato(event.target.value as FormatoXlsx)}
              disabled={isPending}
              className="mt-1 rounded-md border border-green-300 bg-white px-2 py-1.5 text-sm"
            >
              {FORMATOS.map((f) => (
                <option key={f} value={f}>
                  {FORMATO_LABEL[f]}
                </option>
              ))}
            </select>
          </div>
          <button
            type="button"
            onClick={() => exportar(formato, { acta_id: resultado.acta_id })}
            disabled={isPending}
            aria-busy={isPending}
            className="tap flex items-center gap-1 rounded-md bg-green-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-green-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Download className="h-4 w-4" aria-hidden="true" />
            )}{' '}
            Exportar acta
          </button>
        </div>
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Cerrar aviso de consumo cerrado"
        className="tap max-md:inline-grid max-md:place-items-center rounded p-1 text-green-700 hover:bg-green-100"
      >
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </div>
  )
}
