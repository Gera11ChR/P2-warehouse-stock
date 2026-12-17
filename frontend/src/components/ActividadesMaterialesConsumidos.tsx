import MonedaMxn from './MonedaMxn'
import { etiquetaFolio } from '../utils/folio'
import type { FolioMaterial, FolioResumen } from '../types'

// ============================================================================
// MATERIALES CONSUMIDOS (solo lectura) — subsección ACTIVIDADES (S03)
//
// Arriba a la derecha, el select FOLIO (REQ-CUI-005): lista SOLO los folios de
// la Unidad que entrega la API, con la etiqueta `C-0088 · 22/10/2026`. La
// tabla muestra las líneas ALMACENADAS del folio elegido (CANTIDAD | MATERIAL |
// U.M. | VALOR UNITARIO), no el stock actual. Aquí NO se capturan, NO se suman
// y NO se multiplican valores.
//
// Un `valor_unitario` null es un precio histórico NO disponible (folio
// retroactivo): se muestra «—» con su leyenda, jamás como 0.
// ============================================================================

interface Props {
  folios: FolioResumen[]
  /** folio_num seleccionado (`null` si no hay folios). */
  folioNum: number | null
  onSeleccionarFolio: (folioNum: number) => void
  materiales: FolioMaterial[]
  /** El detalle del folio se está cargando. */
  cargando?: boolean
  /** Mensaje si falló la lectura del detalle (fail-closed: no se muestran líneas). */
  error?: string | null
}

export default function ActividadesMaterialesConsumidos({
  folios,
  folioNum,
  onSeleccionarFolio,
  materiales,
  cargando = false,
  error = null,
}: Props) {
  const hayPrecioNoDisponible = materiales.some((m) => m.valor_unitario === null)

  return (
    <section
      aria-label="Materiales consumidos"
      className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-600">
            Materiales Consumidos
          </h3>
          <p className="mt-1 text-xs text-slate-500">
            Automatizado: se toma de las líneas registradas al cerrar el consumo
            del folio seleccionado y se añade al reporte.
          </p>
        </div>
        <div className="ml-auto text-right">
          <label
            htmlFor="act-folio"
            className="block text-xs font-semibold uppercase tracking-wide text-slate-500"
          >
            FOLIO
          </label>
          <select
            id="act-folio"
            value={folioNum ?? ''}
            disabled={folios.length === 0}
            onChange={(event) => onSeleccionarFolio(Number(event.target.value))}
            className="mt-1 rounded-md border border-slate-300 px-3 py-2 text-sm disabled:bg-slate-100 disabled:text-slate-400"
          >
            {folios.map((folio) => (
              <option key={folio.folio_num} value={folio.folio_num}>
                {etiquetaFolio(folio)}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error !== null ? (
        <p role="alert" className="mt-3 rounded-md bg-red-50 px-3 py-2 text-sm text-red-700">
          No se pudieron cargar las líneas del folio. {error}
        </p>
      ) : cargando ? (
        <p className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-500">
          Cargando líneas del folio...
        </p>
      ) : folioNum === null ? (
        <p className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-500">
          Sin folio seleccionado.
        </p>
      ) : materiales.length === 0 ? (
        <p className="mt-3 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-500">
          Sin materiales consumidos en este folio.
        </p>
      ) : (
        <>
          <div className="relative overflow-x-auto max-md:contain-inline-size">
            <table className="mt-3 w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-2 py-2">Cantidad</th>
                  <th className="px-2 py-2">Material</th>
                  <th className="px-2 py-2">U.M.</th>
                  <th className="px-2 py-2 text-right">Valor unitario</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {materiales.map((m) => (
                  <tr key={m.material_id}>
                    <td className="px-2 py-2 font-semibold text-slate-700">
                      {m.cantidad_consumida.toLocaleString('es-MX')}
                    </td>
                    <td className="px-2 py-2 text-slate-700">{m.descripcion}</td>
                    <td className="px-2 py-2 text-slate-600">{m.u_m ?? '—'}</td>
                    <td className="px-2 py-2 text-right text-slate-700">
                      {m.valor_unitario === null ? (
                        <span
                          title="Precio histórico no disponible"
                          aria-label="Precio histórico no disponible"
                          className="text-slate-400"
                        >
                          —
                        </span>
                      ) : (
                        <MonedaMxn valor={m.valor_unitario} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {hayPrecioNoDisponible && (
            <p className="mt-2 text-xs text-slate-500">
              — Precio histórico no disponible (folio retroactivo): al confirmar
              se usará el valor de catálogo vigente.
            </p>
          )}
        </>
      )}
    </section>
  )
}
