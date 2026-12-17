import type { LineaReporteUnidad } from '../types'

// ============================================================================
// TABLA DE INVENTARIO DE LA UNIDAD — presentacional (RF-14)
//
// Columnas EXACTAS y en este orden: CANTIDAD, U.M., DESCRIPCIÓN (RF-5: no
// existe columna de categoría ni variante). Las líneas llegan ya filtradas
// (stock > 0, materiales activos) y ordenadas por el backend (descripcion,
// material_id); la UI las representa tal cual, sin agregar, ordenar ni
// recalcular cantidades (RF-12).
// ============================================================================

const num = (valor: number) => valor.toLocaleString('es-MX')

export default function ReporteInventarioTable({
  lineas,
}: {
  lineas: LineaReporteUnidad[]
}) {
  return (
    <div className="relative overflow-x-auto rounded-lg border border-slate-200 bg-white shadow-sm">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr>
            <th scope="col" className="px-4 py-2">
              Cantidad
            </th>
            <th scope="col" className="px-4 py-2">
              U.M.
            </th>
            <th scope="col" className="px-4 py-2">
              Descripción
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {lineas.map((linea) => (
            <tr key={linea.material_id} className="hover:bg-slate-50">
              <td className="px-4 py-2 font-semibold text-slate-700">
                {num(linea.cantidad)}
              </td>
              <td className="px-4 py-2 text-slate-500">{linea.u_m ?? '—'}</td>
              <td className="px-4 py-2 text-slate-700">{linea.descripcion}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {lineas.length === 0 && (
        <p className="p-6 text-center text-sm text-slate-500">
          Sin materiales en el inventario de la Unidad
        </p>
      )}
    </div>
  )
}
