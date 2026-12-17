import type { ReactNode } from 'react'
import { ArrowRightLeft, Pencil, Trash2, X } from 'lucide-react'
import MonedaMxn from './MonedaMxn'

interface MaterialDetailDrawerProps {
  open: boolean
  onClose: () => void
  descripcion: string | null
  stockActual: number
  /** Valor Unitario en MXN (RF-3, solo lectura). Si se omite no se muestra. */
  valorUnitario?: number
  stockMinimo: number | null
  alertaStock: boolean
  um: string | null
  codigo: string
  onModificar: () => void
  onEliminar: () => void
  /** «+ Cantidad» (REQ-P2-INV-001/005). Sin handler no se muestra la acción. */
  onSumarCantidad?: () => void
  /** «Mover» (REQ-P2-INV-003/005). Sin handler no se muestra la acción. */
  onMover?: () => void
}

function Field({
  label,
  children,
}: {
  label: string
  children: ReactNode
}) {
  return (
    <div className="border-b border-slate-100 py-3">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
        {label}
      </p>
      <div className="mt-1 text-sm text-slate-800 max-md:wrap-anywhere">{children}</div>
    </div>
  )
}

export default function MaterialDetailDrawer({
  open,
  onClose,
  descripcion,
  stockActual,
  valorUnitario,
  stockMinimo,
  alertaStock,
  um,
  codigo,
  onModificar,
  onEliminar,
  onSumarCantidad,
  onMover,
}: MaterialDetailDrawerProps) {
  if (!open) {
    return null
  }
  return (
    <aside
      aria-label="Detalle del Material"
      className="fixed inset-y-0 right-0 z-40 flex w-96 flex-col border-l border-slate-200 bg-white shadow-2xl max-md:w-full max-md:border-l-0"
    >
      <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
        <h2 className="text-lg font-semibold text-slate-800">Detalle del Material</h2>
        <button
          type="button"
          onClick={onClose}
          className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 tap max-md:grid max-md:place-items-center"
          aria-label="Cerrar"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-5 py-2 max-md:min-h-0">
        <Field label="Descripción">
          {descripcion ?? <span className="text-slate-400">—</span>}
        </Field>
        <Field label="Stock Actual">{stockActual.toLocaleString('es-MX')}</Field>
        {valorUnitario !== undefined && (
          <Field label="Valor Unitario">
            <MonedaMxn valor={valorUnitario} />
          </Field>
        )}
        <Field label="Stock Mínimo">
          {stockMinimo != null ? stockMinimo : <span className="text-slate-400">—</span>}
        </Field>
        <Field label="Alerta Stock">
          {alertaStock ? (
            <span className="inline-flex rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-700">
              Alerta Stock
            </span>
          ) : (
            <span className="text-slate-400">Sin alerta</span>
          )}
        </Field>
        <Field label="U.M.">{um ?? <span className="text-slate-400">—</span>}</Field>
        <Field label="Código (SKU)">
          <span className="font-mono">{codigo}</span>
        </Field>
      </div>

      <div className="space-y-2 border-t border-slate-200 px-5 py-4">
        {/* Operaciones de inventario (mueven stock): fila superior, acción
            principal «+ Cantidad» y secundaria «Mover». */}
        {(onSumarCantidad || onMover) && (
          <div
            role="group"
            aria-label="Operaciones de inventario"
            className="flex gap-2 max-md:flex-wrap"
          >
            {onSumarCantidad && (
              <button
                type="button"
                onClick={onSumarCantidad}
                className="tap flex flex-1 items-center justify-center gap-1 rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700"
              >
                + Cantidad
              </button>
            )}
            {onMover && (
              <button
                type="button"
                onClick={onMover}
                disabled={stockActual <= 0}
                title={
                  stockActual <= 0
                    ? 'Sin stock disponible para mover'
                    : undefined
                }
                className="tap flex flex-1 items-center justify-center gap-1 rounded-md border border-blue-600 bg-white px-3 py-2 text-sm font-medium text-blue-700 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <ArrowRightLeft className="h-4 w-4" aria-hidden="true" /> Mover
              </button>
            )}
          </div>
        )}
        {/* Gestión del material (catálogo): fila inferior. */}
        <div role="group" aria-label="Gestión del material" className="flex gap-2 max-md:flex-wrap">
          <button
            type="button"
            onClick={onModificar}
            className="tap flex flex-1 items-center justify-center gap-1 rounded-md bg-yellow-500 px-3 py-2 text-sm font-medium text-white hover:bg-yellow-600"
          >
            <Pencil className="h-4 w-4" /> Modificar
          </button>
          <button
            type="button"
            onClick={onEliminar}
            className="tap flex flex-1 items-center justify-center gap-1 rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700"
          >
            <Trash2 className="h-4 w-4" /> Eliminar
          </button>
        </div>
      </div>
    </aside>
  )
}
