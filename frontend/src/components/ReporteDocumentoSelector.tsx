import type { ReporteUnidadTipo } from '../types'

// ============================================================================
// SELECTOR «DOCUMENTO» DE REPORTES › INVENTARIO — presentacional y controlado
// (RF-7 [REQ-REPINV-017])
//
// Elige el documento del reporte de inventario: Inventario | Referencia.
// El valor por defecto (`'inventario'`) lo aporta el contenedor; este
// componente no tiene estado propio, sin fetch y sin reglas de negocio.
// Se inyecta por el slot `acciones` de `ReporteSubseccion` (mismo estilo que
// el selector de Acta). Sin opción vacía: siempre hay un documento activo.
// ============================================================================

export interface ReporteDocumentoSelectorProps {
  /** Prefijo único de ids (el select usa `${idPrefix}-documento`). */
  idPrefix: string
  /** Documento seleccionado (controlado). */
  valor: ReporteUnidadTipo
  onChange: (tipo: ReporteUnidadTipo) => void
  disabled?: boolean
}

const LABEL = 'text-xs font-semibold uppercase tracking-wide text-slate-400'

const OPCIONES: { valor: ReporteUnidadTipo; etiqueta: string }[] = [
  { valor: 'inventario', etiqueta: 'Inventario' },
  { valor: 'referencia', etiqueta: 'Referencia' },
]

export default function ReporteDocumentoSelector({
  idPrefix,
  valor,
  onChange,
  disabled,
}: ReporteDocumentoSelectorProps) {
  const id = `${idPrefix}-documento`
  return (
    <div className="min-w-48 flex-1 max-md:w-full max-md:min-w-0 max-md:flex-none">
      <label htmlFor={id} className={LABEL}>
        Documento
      </label>
      <select
        id={id}
        value={valor}
        disabled={disabled}
        onChange={(e) => {
          // Solo se emiten valores del catálogo; cualquier otro se ignora.
          const opcion = OPCIONES.find((o) => o.valor === e.target.value)
          if (opcion) onChange(opcion.valor)
        }}
        className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm max-md:max-w-full max-md:min-w-0"
      >
        {OPCIONES.map((o) => (
          <option key={o.valor} value={o.valor}>
            {o.etiqueta}
          </option>
        ))}
      </select>
    </div>
  )
}
