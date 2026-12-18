import { useState, type ReactNode } from 'react'
import { useQuery, type UseQueryResult } from '@tanstack/react-query'
import { useAuth } from '../auth/useAuth'
import { listEquipos } from '../services/equipos'
import {
  useCobertura,
  useEstadoStock,
  useValorCategoria,
} from '../hooks/useMetricas'
import type {
  Cobertura,
  EstadoStock,
  EstadoStockAlerta,
  MetricasScope,
  ValorCategoria,
} from '../schemas/metricas'
import { formatearCantidad } from '../utils/cantidad'
import { mensajeErrorApi } from '../utils/errorMensaje'

// ============================================================================
// MÉTRICAS (S06, REQ-UI-002) — tres tarjetas SOLO con datos de la API.
//
// Todo valor (clasificación, días, importes, porcentajes y su redondeo) llega
// calculado por PostgreSQL. Aquí solo se formatea y se dibuja: la longitud de
// cada barra (`dias / máx(dias)`) y los arcos de las donas (porcentajes
// devueltos) son geometría de presentación. Sin umbrales de color para la
// cobertura (Q10). El alcance real lo autoriza el servidor (403/404).
//
// metrics-unit-stock-donut: el estado de stock sigue al alcance elegido
// (General/FO o la Unidad seleccionada). Solo en General/FO la misma tarjeta
// lista las posiciones CRITICO/BAJO (`alertas`) en el orden de la API (D6-B).
// ============================================================================

const ERROR_METRICAS = 'No se pudieron cargar las métricas.'

// Formato de presentación (spec §4.4): MXN con exactamente 2 decimales
// (`formatMxn` admite 3 y no cumple AC-VAL-003.2); días y porcentajes con el
// decimal que devuelve la API.
const MXN = new Intl.NumberFormat('es-MX', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const UN_DECIMAL = new Intl.NumberFormat('es-MX', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

const porcentaje = (valor: number) => `${UN_DECIMAL.format(valor)} %`

const ESTADOS = {
  CRITICO: { etiqueta: 'Crítico', color: '#EF4444' },
  BAJO: { etiqueta: 'Bajo', color: '#F59E0B' },
  OPTIMO: { etiqueta: 'Óptimo', color: '#10B981' },
} as const

const ORIGENES = {
  GENERAL: 'Sección General',
  FO: 'Inventario FO',
  UNIDAD: 'Unidad',
} as const

// Paleta categórica en orden fijo (nunca cíclica); a partir de la novena
// categoría el arco es gris neutro y la leyenda conserva nombre y valor.
const PALETA_CATEGORIAS = [
  '#257de0',
  '#f47230',
  '#00b894',
  '#f2a600',
  '#ee7fac',
  '#008a17',
  '#6a4ce2',
  '#ec4647',
]
const COLOR_RESTO = '#94a3b8'

interface Segmento {
  clave: string
  titulo: string
  porcentaje: number
  /** La API reporta una cantidad o un valor > 0 para este segmento. */
  positivo: boolean
  color: string
}

/** Arco mínimo (sobre 100) de un segmento positivo: un 0.1 % o un 0.0 %
 *  redondeado de un valor > 0 sigue siendo visible (geometría, no dato). */
const ARCO_MINIMO = 0.5

/** Dona SVG (`stroke-dasharray` sobre `pathLength=100`) con los porcentajes devueltos. */
function Dona({ segmentos, etiqueta }: { segmentos: Segmento[]; etiqueta: string }) {
  const inicios = segmentos.map((_, i) =>
    segmentos.slice(0, i).reduce((acc, s) => acc + s.porcentaje, 0),
  )
  const separacion = segmentos.length > 1 ? 0.6 : 0
  return (
    <svg viewBox="0 0 42 42" role="img" aria-label={etiqueta} className="h-36 w-36 shrink-0">
      <circle cx="21" cy="21" r="15.9155" fill="none" stroke="#e2e8f0" strokeWidth="6" />
      {segmentos.map((s, i) => {
        const largo = s.positivo
          ? Math.max(s.porcentaje - separacion, ARCO_MINIMO)
          : 0
        return (
          <circle
            key={s.clave}
            cx="21"
            cy="21"
            r="15.9155"
            fill="none"
            stroke={s.color}
            strokeWidth="6"
            pathLength={100}
            strokeDasharray={`${largo} ${100 - largo}`}
            strokeDashoffset={25 - inicios[i]}
          >
            <title>{s.titulo}</title>
          </circle>
        )
      })}
    </svg>
  )
}

function Muestra({ color }: { color: string }) {
  return (
    <span
      aria-hidden="true"
      className="inline-block h-3 w-3 shrink-0 rounded-sm"
      style={{ backgroundColor: color }}
    />
  )
}

function Tarjeta({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section
      aria-label={titulo}
      className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
    >
      <h2 className="mb-3 text-sm font-semibold text-slate-700">{titulo}</h2>
      {children}
    </section>
  )
}

function SinDatos() {
  return <p className="text-sm text-slate-500">Sin datos</p>
}

function Consulta<T>({
  consulta,
  children,
}: {
  consulta: UseQueryResult<T>
  children: (data: T) => ReactNode
}) {
  if (consulta.isError) {
    return (
      <p role="alert" className="text-sm text-red-700">
        {mensajeErrorApi(consulta.error, ERROR_METRICAS)}
      </p>
    )
  }
  if (consulta.data === undefined) {
    return (
      <p role="status" className="text-sm text-slate-500">
        Cargando…
      </p>
    )
  }
  return <>{children(consulta.data)}</>
}

/** Posiciones CRITICO/BAJO tal como las ordena la API: muestra de color y
 *  descripción (más la etiqueta del estado para lectores de pantalla). */
function AlertasStock({ alertas }: { alertas: EstadoStockAlerta[] }) {
  return (
    <div className="min-w-0 md:flex-1">
      {alertas.length === 0 ? (
        <p className="text-sm text-slate-500">Sin materiales en alerta</p>
      ) : (
        <ul
          aria-label="Materiales en alerta"
          className="max-h-[22rem] min-w-0 space-y-1 overflow-y-auto pr-1"
        >
          {alertas.map((a) => (
            <li
              key={`${a.origen}-${a.almacen_id ?? ''}-${a.material_id}`}
              data-testid="alerta-fila"
              className="flex items-start gap-2"
            >
              <span className="mt-1 flex">
                <Muestra color={ESTADOS[a.estado].color} />
              </span>
              <span className="sr-only">{ESTADOS[a.estado].etiqueta}</span>
              <span className="min-w-0 text-sm text-slate-800 wrap-anywhere">{a.descripcion}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function EstadoStockContenido({
  data,
  mostrarAlertas = false,
}: {
  data: EstadoStock
  mostrarAlertas?: boolean
}) {
  const resumen =
    data.total === 0 ? (
      <SinDatos />
    ) : (
      // Con alertas (General/FO) la dona va sobre su leyenda para dejar a la
      // lista el ancho restante de la tarjeta.
      <div
        className={
          mostrarAlertas
            ? 'flex flex-col items-center gap-4'
            : 'flex flex-col items-center gap-4 sm:flex-row'
        }
      >
        <Dona
          etiqueta="Distribución de posiciones por estado de stock"
          segmentos={data.estados.map((e) => ({
            clave: e.estado,
            titulo: `${ESTADOS[e.estado].etiqueta}: ${e.cantidad}`,
            porcentaje: e.porcentaje ?? 0,
            positivo: e.cantidad > 0,
            color: ESTADOS[e.estado].color,
          }))}
        />
        <ul className="space-y-1 text-sm">
          {data.estados.map((e) => (
            <li key={e.estado} className="flex items-center gap-2">
              <Muestra color={ESTADOS[e.estado].color} />
              <span className="text-slate-700">{ESTADOS[e.estado].etiqueta}</span>
              <span className="tabular-nums text-slate-900">{e.cantidad}</span>
              {e.porcentaje !== null && (
                <span className="tabular-nums text-slate-500">
                  ({porcentaje(e.porcentaje)})
                </span>
              )}
            </li>
          ))}
          <li className="pt-1 text-slate-500">
            Posiciones clasificadas: <span className="tabular-nums">{data.total}</span>
          </li>
        </ul>
      </div>
    )
  const nota = data.sin_minimo > 0 && (
    <p className="mt-3 text-xs text-slate-500">
      <span className="tabular-nums">{data.sin_minimo}</span> posiciones sin stock
      mínimo definido no se clasifican.
    </p>
  )
  if (!mostrarAlertas) {
    return (
      <>
        {resumen}
        {nota}
      </>
    )
  }
  // Desde md (>=768px) el resumen y la lista van lado a lado; debajo, apilados.
  return (
    <>
      <div className="flex flex-col gap-4 md:flex-row md:items-start">
        <div className="min-w-0 md:flex-none">{resumen}</div>
        <AlertasStock alertas={data.alertas} />
      </div>
      {nota}
    </>
  )
}

function CoberturaContenido({ data }: { data: Cobertura }) {
  if (data.items.length === 0) return <SinDatos />
  const maximo = Math.max(
    0,
    ...data.items.map((i) => i.dias_cobertura ?? 0),
  )
  return (
    <>
      <p className="mb-3 text-xs text-slate-500">
        Ventana: <span className="tabular-nums">{data.window_days}</span> días ·{' '}
        <span className="tabular-nums">{data.sin_consumo_registrado}</span> sin consumo
        registrado
      </p>
      <ul className="max-h-[28rem] space-y-3 overflow-y-auto pr-1">
        {data.items.map((item) => {
          const sinConsumo = item.sin_consumo_registrado || item.dias_cobertura === null
          const dias = item.dias_cobertura ?? 0
          const unidad = item.u_m ? ` ${item.u_m}` : ''
          return (
            <li
              key={`${item.origen}-${item.almacen_id ?? ''}-${item.material_id}`}
              data-testid="cobertura-fila"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-x-2 text-sm">
                <span className="font-medium text-slate-800 max-md:wrap-anywhere">{item.descripcion}</span>
                <span className="text-xs text-slate-500 max-md:wrap-anywhere">
                  {item.codigo ? `${item.codigo} · ` : ''}
                  {ORIGENES[item.origen]}
                </span>
              </div>
              {sinConsumo ? (
                <p className="mt-1 text-xs font-medium text-slate-500">
                  Sin consumo registrado
                </p>
              ) : (
                <div className="mt-1 flex items-center gap-2">
                  <div className="h-2 flex-1 rounded bg-slate-100">
                    <div
                      data-testid="cobertura-barra"
                      className="h-2 rounded bg-blue-600"
                      style={{ width: `${maximo > 0 ? (dias / maximo) * 100 : 0}%` }}
                    />
                  </div>
                  <span className="w-20 text-right text-xs tabular-nums text-slate-900">
                    {UN_DECIMAL.format(dias)} d
                  </span>
                </div>
              )}
              <p className="mt-0.5 text-xs text-slate-500 max-md:wrap-anywhere">
                Stock: <span className="tabular-nums">{formatearCantidad(item.stock_actual)}</span>
                {unidad} · Consumo diario:{' '}
                <span className="tabular-nums">
                  {formatearCantidad(item.consumo_promedio_diario)}
                </span>
              </p>
            </li>
          )
        })}
      </ul>
    </>
  )
}

function ValorCategoriaContenido({ data }: { data: ValorCategoria }) {
  if (data.categorias.length === 0) return <SinDatos />
  const color = (i: number) => PALETA_CATEGORIAS[i] ?? COLOR_RESTO
  return (
    <>
      <div className="flex flex-col items-center gap-4 sm:flex-row sm:items-start">
        <Dona
          etiqueta="Distribución del valor del inventario por categoría"
          segmentos={data.categorias.map((c, i) => ({
            clave: `${c.categoria_id ?? 'sin'}`,
            titulo: `${c.categoria}: ${MXN.format(c.valor)} MXN`,
            porcentaje: c.porcentaje,
            positivo: c.valor > 0,
            color: color(i),
          }))}
        />
        <ul className="w-full space-y-1 text-sm">
          {data.categorias.map((c, i) => (
            <li key={`${c.categoria_id ?? 'sin'}`} className="flex items-center gap-2 max-md:grid max-md:grid-cols-[auto_minmax(0,1fr)_auto] max-md:gap-y-1">
              <Muestra color={color(i)} />
              <span className="flex-1 text-slate-700 max-md:col-span-2 max-md:wrap-anywhere">{c.categoria}</span>
              <span className="whitespace-nowrap tabular-nums text-slate-900 max-md:col-start-2 max-md:row-start-2 max-md:whitespace-normal max-md:wrap-anywhere">
                {MXN.format(c.valor)} MXN
              </span>
              <span className="w-16 text-right tabular-nums text-slate-500 max-md:col-start-3 max-md:row-start-2">
                {porcentaje(c.porcentaje)}
              </span>
            </li>
          ))}
          <li className="flex items-center gap-2 border-t border-slate-200 pt-1 font-semibold max-md:grid max-md:grid-cols-[minmax(0,1fr)] max-md:gap-y-1">
            <span className="flex-1 text-slate-700">Total</span>
            <span data-testid="valor-total" className="whitespace-nowrap tabular-nums text-slate-900 max-md:text-right max-md:whitespace-normal max-md:wrap-anywhere">
              {MXN.format(data.total)} MXN
            </span>
          </li>
        </ul>
      </div>
      <p className="mt-3 text-xs text-slate-500">
        Importes redondeados al centavo por separado: la suma de las categorías
        mostradas puede diferir ligeramente del total. Los porcentajes se calculan
        sobre los valores exactos.
      </p>
    </>
  )
}

export default function Metricas() {
  const { user } = useAuth()
  const permisos = user?.permissions ?? []
  // Sin ambos permisos de lectura el servidor respondería 403 a General/FO:
  // se omite la opción y la tarjeta de estado (AC-UI-002.2).
  const puedeGeneralFo =
    permisos.includes('inv_general.ver') && permisos.includes('inv_fo.ver')
  const [scopeElegido, setScopeElegido] = useState<MetricasScope>('general_fo')
  const [equipoElegido, setEquipoElegido] = useState<number | null>(null)
  const scope: MetricasScope = puedeGeneralFo ? scopeElegido : 'unidad'

  // Unidades visibles para la sesión (GET /equipos ya filtra por asignación).
  const equipos = useQuery({
    queryKey: ['equipos'],
    queryFn: listEquipos,
    enabled: scope === 'unidad',
  })
  const activos = (equipos.data ?? []).filter((e) => e.is_active)
  const equipoId =
    activos.find((e) => e.equipo_id === equipoElegido)?.equipo_id ??
    activos[0]?.equipo_id ??
    null

  const estadoStock = useEstadoStock(scope, equipoId)
  const cobertura = useCobertura(scope, equipoId)
  const valor = useValorCategoria(scope, equipoId)
  const listo = scope === 'general_fo' || equipoId !== null

  const opciones: { scope: MetricasScope; etiqueta: string }[] = [
    ...(puedeGeneralFo
      ? [{ scope: 'general_fo' as const, etiqueta: 'General / FO (30 días)' }]
      : []),
    { scope: 'unidad', etiqueta: 'Por Unidad (7 días)' },
  ]

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div role="group" aria-label="Alcance" className="inline-flex rounded-md border border-slate-300 bg-white p-0.5">
          {opciones.map((o) => (
            <button
              key={o.scope}
              type="button"
              aria-pressed={scope === o.scope}
              onClick={() => setScopeElegido(o.scope)}
              className={`tap rounded px-3 py-1.5 text-sm font-medium ${
                scope === o.scope ? 'bg-blue-600 text-white' : 'text-slate-700 hover:bg-slate-100'
              }`}
            >
              {o.etiqueta}
            </button>
          ))}
        </div>
        {scope === 'unidad' && (
          <>
            {equipos.isPending && (
              <p role="status" className="text-sm text-slate-500">
                Cargando Unidades…
              </p>
            )}
            {equipos.isError && (
              <p role="alert" className="text-sm text-red-700">
                {mensajeErrorApi(equipos.error, 'No se pudieron cargar las Unidades.')}
              </p>
            )}
            {equipos.isSuccess && activos.length === 0 && (
              <p className="text-sm text-slate-600">Sin Unidades asignadas</p>
            )}
            {activos.length > 0 && (
              <label className="flex items-center gap-2 text-sm text-slate-700 max-md:w-full max-md:min-w-0">
                Unidad
                <select
                  value={equipoId ?? ''}
                  onChange={(e) => setEquipoElegido(Number(e.target.value))}
                  className="tap rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm max-md:max-w-full max-md:min-w-0 max-md:flex-1"
                >
                  {activos.map((e) => (
                    <option key={e.equipo_id} value={e.equipo_id}>
                      {e.nombre}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </>
        )}
      </div>

      <div className="grid gap-4 xl:grid-cols-2 max-md:grid-cols-[minmax(0,1fr)]">
        {scope === 'general_fo' && (
          <Tarjeta titulo="Estado de stock (General / FO)">
            <Consulta consulta={estadoStock}>
              {(data) => <EstadoStockContenido data={data} mostrarAlertas />}
            </Consulta>
          </Tarjeta>
        )}
        {scope === 'unidad' && listo && (
          <Tarjeta titulo="Estado de stock (Unidad)">
            <Consulta consulta={estadoStock}>
              {(data) => <EstadoStockContenido data={data} />}
            </Consulta>
          </Tarjeta>
        )}
        {listo && (
          <Tarjeta titulo="Valor por categoría (MXN)">
            <Consulta consulta={valor}>
              {(data) => <ValorCategoriaContenido data={data} />}
            </Consulta>
          </Tarjeta>
        )}
        {listo && (
          <div className="xl:col-span-2">
            <Tarjeta titulo="Cobertura de inventario (días)">
              <Consulta consulta={cobertura}>
                {(data) => <CoberturaContenido data={data} />}
              </Consulta>
            </Tarjeta>
          </div>
        )}
      </div>
    </div>
  )
}
