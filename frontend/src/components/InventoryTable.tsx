import { useIsMobile } from '../hooks/useIsMobile'
import type { InventoryRow } from '../types'
import { STOCK_LEVEL_CLASS, STOCK_LEVEL_LABEL, stockLevel } from '../utils/stockLevel'
import MonedaMxn from './MonedaMxn'

interface InventoryTableProps {
  rows: InventoryRow[]
  selectedCodigo: string | null
  onSelect: (row: InventoryRow) => void
  /**
   * REQ-UI-005: join de PRESENTACIÓN material_id → nombre de categoría.
   * Resuelto desde el endpoint oficial /catalogo (la fila de stock por
   * sección no incluye categoría); el frontend solo proyecta, nunca
   * es fuente de verdad.
   */
  categoriaPorMaterial?: Record<number, string>
}

export default function InventoryTable({
  rows,
  selectedCodigo,
  onSelect,
  categoriaPorMaterial,
}: InventoryTableProps) {
  const isMobile = useIsMobile()

  // Móvil (< md): tarjetas en lugar de la tabla (nunca ambas: los tests de
  // página cuentan filas/botones). Escritorio y jsdom conservan la tabla.
  if (isMobile) {
    return (
      <ul role="list" className="space-y-2">
        {rows.map((row, index) => {
          const level = stockLevel(row.estado_stock)
          const selected = selectedCodigo === row.codigo
          return (
            <li
              key={`${row.material_id}-${row.almacen_id}`}
              className={`relative rounded-lg border p-3 shadow-sm transition-colors has-[button:focus-visible]:ring-2 has-[button:focus-visible]:ring-blue-500 ${
                selected ? 'border-blue-500 bg-blue-50' : 'border-slate-200 bg-white'
              }`}
            >
              {/* El ::after del botón cubre toda la tarjeta: tocar en
                  cualquier punto selecciona sin anidar controles. */}
              <button
                type="button"
                aria-pressed={selected}
                onClick={() => onSelect(row)}
                className="tap flex w-full min-w-0 flex-col items-start gap-0.5 text-left after:absolute after:inset-0 after:rounded-lg focus-visible:outline-none"
              >
                <span className="font-mono text-xs font-semibold text-slate-500">
                  Nº {index + 1}
                </span>
                <span className="max-w-full font-mono text-sm text-slate-700 wrap-anywhere">
                  {row.codigo ?? '—'}
                </span>
                <span className="max-w-full text-sm font-medium text-slate-800 wrap-anywhere">
                  {row.descripcion ?? '—'}
                </span>
              </button>
              <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Categoría</dt>
                  <dd className="text-slate-600 wrap-anywhere">
                    {categoriaPorMaterial?.[row.material_id] ?? '—'}
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">U.M.</dt>
                  <dd className="text-slate-500 wrap-anywhere">{row.u_m ?? '—'}</dd>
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
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Valor Unitario</dt>
                  <dd className="text-slate-700">
                    <MonedaMxn valor={row.valor_unitario} />
                  </dd>
                </div>
                <div className="min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Stock Mínimo</dt>
                  <dd className="text-slate-700">
                    {row.stock_minimo != null ? row.stock_minimo : '—'}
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
                <div className="col-span-2 min-w-0">
                  <dt className="text-xs uppercase tracking-wide text-slate-500">Almacén</dt>
                  <dd className="text-slate-700 wrap-anywhere">{row.almacen}</dd>
                </div>
              </dl>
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
            <th className="px-4 py-3">Almacén</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((row, index) => {
            const level = stockLevel(row.estado_stock)
            const selected = selectedCodigo === row.codigo
            return (
              <tr
                key={`${row.material_id}-${row.almacen_id}`}
                onClick={() => onSelect(row)}
                className={`cursor-pointer transition-colors hover:bg-blue-50 ${
                  selected ? 'bg-blue-50' : ''
                }`}
              >
                <td className="px-4 py-3 font-mono text-sm font-semibold text-slate-600">
                  {index + 1}
                </td>
                <td className="px-4 py-3 font-mono text-slate-700">{row.codigo ?? '—'}</td>
                <td className="px-4 py-3 text-slate-700">{row.descripcion ?? '—'}</td>
                <td className="px-4 py-3 text-slate-600">
                  {categoriaPorMaterial?.[row.material_id] ?? '—'}
                </td>
                <td className="px-4 py-3 text-slate-500">{row.u_m ?? '—'}</td>
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${STOCK_LEVEL_CLASS[level]}`}
                  >
                    {row.stock_actual.toLocaleString('es-MX')}
                  </span>
                </td>
                <td className="px-4 py-3 text-slate-700">
                  <MonedaMxn valor={row.valor_unitario} />
                </td>
                <td className="px-4 py-3 text-slate-700">
                  {row.stock_minimo != null ? row.stock_minimo : '—'}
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
                <td className="px-4 py-3 text-slate-700">{row.almacen}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
