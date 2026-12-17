import { useIsMobile } from '../hooks/useIsMobile'
import type { InventarioEquipoRow } from '../types'
import { STOCK_LEVEL_CLASS, STOCK_LEVEL_LABEL, stockLevel } from '../utils/stockLevel'
import MonedaMxn from './MonedaMxn'

interface EquipoInventoryTableProps {
  rows: InventarioEquipoRow[]
  /**
   * Solo en la pestaña Configuración: habilita la columna de acciones que
   * abre el formulario de configuración local (FASE 7). En Consulta la
   * tabla permanece de solo lectura (sin acciones).
   */
  onConfigurar?: (row: InventarioEquipoRow) => void
}

/** ¿La fila tiene configuración LOCAL definida para esta unidad? */
function tieneConfigLocal(row: InventarioEquipoRow): boolean {
  return (
    row.stock_minimo_local != null ||
    row.categoria_local_id != null ||
    row.um_local_id != null
  )
}

export default function EquipoInventoryTable({
  rows,
  onConfigurar,
}: EquipoInventoryTableProps) {
  const isMobile = useIsMobile()

  // Móvil (< md): tarjetas en lugar de la tabla (nunca ambas), mismo patrón
  // que InventoryTable pero SIN selección: la tarjeta no es un botón y solo
  // la pestaña Configuración (onConfigurar) muestra la acción «Configurar».
  if (isMobile) {
    if (rows.length === 0) {
      return (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center text-sm text-slate-500 shadow-sm">
          No hay registros de inventario para esta unidad.
        </div>
      )
    }
    return (
      <ul role="list" className="space-y-2">
        {rows.map((row, index) => {
          const level = stockLevel(row.estado_stock)
          return (
            <li
              key={row.material_id}
              className="relative rounded-lg border border-slate-200 bg-white p-3 shadow-sm"
            >
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="font-mono text-xs font-semibold text-slate-500">
                  Nº {index + 1}
                </span>
                <span className="max-w-full font-mono text-sm text-slate-700 wrap-anywhere">
                  {row.codigo ?? '—'}
                </span>
                <span className="max-w-full text-sm font-medium text-slate-800 wrap-anywhere">
                  {row.descripcion}
                </span>
              </div>
              <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Categoría</dt>
                  <dd className="text-slate-600 wrap-anywhere">
                    {row.categoria_efectiva ?? '—'}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">U.M.</dt>
                  <dd className="text-slate-500 wrap-anywhere">{row.um_efectivo ?? '—'}</dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Stock Actual</dt>
                  <dd>
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${STOCK_LEVEL_CLASS[level]}`}
                    >
                      {row.stock_actual.toLocaleString('es-MX')}
                    </span>
                  </dd>
                </div>
                {/* Solo lectura (RF-3): el valor pertenece al catálogo. */}
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Valor Unitario</dt>
                  <dd className="text-slate-700">
                    <MonedaMxn valor={row.valor_unitario} />
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Stock Mínimo</dt>
                  <dd className="text-slate-700">
                    {row.stock_minimo_efectivo != null
                      ? row.stock_minimo_efectivo
                      : '—'}
                    {tieneConfigLocal(row) && (
                      <span className="ml-1 inline-flex rounded bg-blue-100 px-1 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-700">
                        local
                      </span>
                    )}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Alerta Stock</dt>
                  <dd>
                    {STOCK_LEVEL_LABEL[level] ? (
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${STOCK_LEVEL_CLASS[level]}`}
                      >
                        {STOCK_LEVEL_LABEL[level]}
                      </span>
                    ) : (
                      <span className="text-slate-400">—</span>
                    )}
                  </dd>
                </div>
              </dl>
              {onConfigurar && (
                <button
                  type="button"
                  onClick={() => onConfigurar(row)}
                  className="tap mt-3 w-full rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700"
                >
                  Configurar
                </button>
              )}
            </li>
          )
        })}
      </ul>
    )
  }

  return (
    <div className="relative overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th className="px-4 py-3">Nº</th>
            <th className="px-4 py-3">Código</th>
            <th className="px-4 py-3">Descripción</th>
            <th className="px-4 py-3">Categoría</th>
            <th className="px-4 py-3">U.M.</th>
            <th className="px-4 py-3">Stock Actual</th>
            <th className="px-4 py-3">Valor Unitario</th>
            <th className="px-4 py-3">Stock Mínimo</th>
            <th className="px-4 py-3">Alerta Stock</th>
            {onConfigurar && <th className="px-4 py-3" />}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, index) => {
            const level = stockLevel(row.estado_stock)
            return (
              <tr key={row.material_id} className="hover:bg-slate-50">
                <td className="px-4 py-3 font-mono text-sm font-semibold text-slate-600">
                  {index + 1}
                </td>
                <td className="px-4 py-3 font-mono text-slate-700">
                  {row.codigo ?? '—'}
                </td>
                <td className="px-4 py-3 text-slate-700">{row.descripcion}</td>
                <td className="px-4 py-3 text-slate-600">
                  {row.categoria_efectiva ?? '—'}
                </td>
                <td className="px-4 py-3 text-slate-500">
                  {row.um_efectivo ?? '—'}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${STOCK_LEVEL_CLASS[level]}`}
                  >
                    {row.stock_actual.toLocaleString('es-MX')}
                  </span>
                </td>
                {/* Solo lectura (RF-3): el valor pertenece al catálogo. */}
                <td className="px-4 py-3 text-slate-700">
                  <MonedaMxn valor={row.valor_unitario} />
                </td>
                <td className="px-4 py-3 text-slate-700">
                  {row.stock_minimo_efectivo != null
                    ? row.stock_minimo_efectivo
                    : '—'}
                  {tieneConfigLocal(row) && (
                    <span className="ml-1 inline-flex rounded bg-blue-100 px-1 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-700">
                      local
                    </span>
                  )}
                </td>
                <td className="px-4 py-3">
                  {STOCK_LEVEL_LABEL[level] ? (
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${STOCK_LEVEL_CLASS[level]}`}
                    >
                      {STOCK_LEVEL_LABEL[level]}
                    </span>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                {onConfigurar && (
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => onConfigurar(row)}
                      className="rounded-md bg-blue-600 px-2 py-1 text-xs font-medium text-white hover:bg-blue-700"
                    >
                      Configurar
                    </button>
                  </td>
                )}
              </tr>
            )
          })}
        </tbody>
      </table>
      {rows.length === 0 && (
        <div className="p-6 text-center text-sm text-slate-500">
          No hay registros de inventario para esta unidad.
        </div>
      )}
    </div>
  )
}
