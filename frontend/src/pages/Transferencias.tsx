import { useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Plus, Search, Trash2, Undo2, X } from 'lucide-react'
import Modal from '../components/Modal'
import ActaGeneradaAviso from '../components/ActaGeneradaAviso'
import { useAppNavigation } from '../hooks/useAppNavigation'
import { useIsMobile } from '../hooks/useIsMobile'
import { listEquipos, inventarioEquipo } from '../services/equipos'
import { stockSeccion } from '../services/inventory'
import { listFibraStock } from '../services/fibra'
import { useSeccionesTransferibles } from '../hooks/useSeccionesTransferibles'
import {
  cancelarMovimiento,
  crearBorrador,
  eliminarBorrador,
  listMovimientos,
  procesarMovimiento,
} from '../services/movimientos'
import type { MovimientoBorradorCreatePayload } from '../services/movimientos'
import { useToast } from '../hooks/useToasts'
import { useElevacion } from '../hooks/useElevacion'
import { esElevacionCancelada } from '../utils/elevacion'
import { mensajeErrorApi as errorMessage } from '../utils/errorMensaje'
import {
  invalidarResumenGeneral,
  invalidarTrasConfirmarMovimiento,
} from '../hooks/queryKeys'
import { etiquetaSeccion, etiquetaSeccionPorId } from '../utils/seccionLabel'
import { esCantidadDecimalValida, formatearCantidad } from '../utils/cantidad'
import type { CartLine, Movimiento, TipoMovimiento } from '../types'
import { ESTADOS_MOVIMIENTO, etiquetaTipoMovimiento } from '../types'

/** Orígenes DISTINTOS de un movimiento TEAMS (cada línea o, si no trae, el de
 *  la cabecera), en orden de aparición. */
function origenesDeMovimiento(m: Movimiento): number[] {
  const ids = new Set<number>()
  for (const d of m.detalle) {
    const id = d.origen_almacen_id ?? m.origen_almacen_id
    if (id != null) ids.add(id)
  }
  if (ids.size === 0 && m.origen_almacen_id != null) ids.add(m.origen_almacen_id)
  return [...ids]
}

const BADGE_ESTADO: Record<string, string> = {
  BORRADOR: 'bg-slate-100 text-slate-700',
  CONFIRMADO: 'bg-green-100 text-green-700',
  CANCELADO: 'bg-red-100 text-red-700',
}

function CartRows({
  lines,
  field,
  onChange,
  onRemove,
  origenLabel,
}: {
  lines: CartLine[]
  field: 'cantidad_transferir' | 'cantidad_devolver'
  onChange: (materialId: number, cantidad: number) => void
  onRemove: (materialId: number) => void
  /** Etiqueta de la sección de origen de la línea (solo TEAMS). */
  origenLabel?: (id: number) => string
}) {
  if (lines.length === 0) {
    return (
      <p className="p-4 text-center text-sm text-slate-500">
        Carrito vacío. Seleccione materiales y agregue cantidades.
      </p>
    )
  }
  return (
    <ul className="divide-y divide-slate-100">
      {lines.map((line) => {
        const cantidad = line[field] ?? 0
        // Cantidad decimal > 0 con hasta 3 decimales (RF-6); el backend
        // decide (400/422). Saldo estimado: proyección VISUAL redondeada a
        // milésimas solo para evitar artefactos de coma flotante.
        const invalida = !esCantidadDecimalValida(cantidad)
        const saldoEstimado =
          Math.round((line.stock_disponible - cantidad) * 1000) / 1000
        return (
          <li key={line.material_id} className="p-3">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium text-slate-800">
                  {line.descripcion}
                </p>
                <p className="text-xs text-slate-500 max-md:wrap-anywhere">
                  {line.codigo ?? '—'} · {line.u_m ?? '—'} · Disponible:{' '}
                  {formatearCantidad(line.stock_disponible)}
                </p>
                {origenLabel && line.origen_almacen_id != null && (
                  <p className="text-xs text-slate-500 max-md:wrap-anywhere">
                    Origen:{' '}
                    <span
                      data-testid={`origen-linea-${line.material_id}`}
                      className="font-medium text-slate-700"
                    >
                      {origenLabel(line.origen_almacen_id)}
                    </span>
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
                <input
                  type="number"
                  inputMode="decimal"
                  min={0.001}
                  step={0.001}
                  aria-label={`Cantidad de ${line.descripcion}`}
                  value={line[field] ?? ''}
                  onChange={(event) =>
                    onChange(line.material_id, Number(event.target.value))
                  }
                  className={`w-24 rounded-md border px-2 py-1 text-sm max-md:min-h-11 ${
                    invalida ? 'border-red-400' : 'border-slate-300'
                  }`}
                />
                <button
                  type="button"
                  onClick={() => onRemove(line.material_id)}
                  className="tap max-md:inline-grid max-md:place-items-center rounded p-1 text-red-600 hover:bg-red-50"
                  title="Quitar línea"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
            <p
              className={`mt-1 text-xs ${
                saldoEstimado < 0 ? 'font-semibold text-red-600' : 'text-slate-500'
              }`}
            >
              <span className="mr-1 inline-flex rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-700">
                Proyección visual
              </span>
              Saldo estimado después de la operación:{' '}
              {formatearCantidad(saldoEstimado)}
              {saldoEstimado < 0 && ' — supera el stock disponible (visual)'}
            </p>
          </li>
        )
      })}
    </ul>
  )
}

export default function Transferencias() {
  const { pushToast, pushError } = useToast()
  // Cancelar un movimiento exige elevación TOTP (REQ-STEP-002): 403
  // MFA_REQUIRED → verificación → UN reintento; cancelar no reenvía.
  const { ejecutar, dialogo } = useElevacion()
  const queryClient = useQueryClient()
  const navigate = useAppNavigation()
  const isMobile = useIsMobile()

  const [tab, setTab] = useState<TipoMovimiento>('TEAMS')

  // Acta de Entrega (REQ-P2-REP-003): el servidor la registra en la MISMA
  // transacción que la confirmación TEAMS. Solo se informa en el `onSuccess`
  // de procesar (nunca por predicción) y solo para movimientos TEAMS: DEVOL
  // no genera acta. Se recuerda el borrador en curso para conocer el equipo
  // destino real devuelto por el servidor (no el estado mutable de la UI).
  const borradorEnCurso = useRef<Movimiento | null>(null)
  const [actaEntrega, setActaEntrega] = useState<{
    equipoId: number | null
  } | null>(null)

  // TEAMS state: sección origen → equipo destino
  const [seccionOrigen, setSeccionOrigen] = useState<number | null>(null)
  const [equipoDestino, setEquipoDestino] = useState<number | null>(null)
  // DEVOL state: equipo origen → sección destino
  const [equipoOrigen, setEquipoOrigen] = useState<number | null>(null)
  const [seccionDestino, setSeccionDestino] = useState<number | null>(null)

  const [busqueda, setBusqueda] = useState('')
  const [observaciones, setObservaciones] = useState('')
  const [carrito, setCarrito] = useState<CartLine[]>([])

  // Cancelación (FASE 4)
  const [cancelOpen, setCancelOpen] = useState(false)
  const [movimientoACancelar, setMovimientoACancelar] =
    useState<Movimiento | null>(null)
  const [motivoCancelacion, setMotivoCancelacion] = useState('')

  // ============================================================================
  // QUERIES
  // ============================================================================

  // Secciones candidatas a ser extremo de una transferencia (FASE 7):
  // GENERAL activas + «Inventario FO»; las no transferibles se excluyen como
  // extremo en la UI (la validación final es del backend).
  const { data: secciones = [], isError: seccionesError } =
    useSeccionesTransferibles()

  const { data: equipos = [], isError: equiposError } = useQuery({
    queryKey: ['equipos'],
    queryFn: listEquipos,
  })

  // REQ-TRF-001: ¿la sección es el Inventario FO? Su stock vive en
  // inventario_fibra (único, RF-1), nunca en inventario_almacen.
  const esSeccionFo = (id: number | null): boolean =>
    secciones.find((s) => s.almacen_id === id)?.tipo === 'FO'

  const origenEsFo = esSeccionFo(seccionOrigen)

  // REQ-TRF-001: si el origen TEAMS es el Inventario FO, la consulta de
  // origen se direcciona a /fibra (inventario_fibra); en caso contrario se
  // conserva la consulta por sección (inventario_almacen). Ambas filas
  // comparten el mismo esquema de presentación (material_id/codigo/
  // descripcion/u_m/stock_actual), por lo que `filasDisponibles` no cambia.
  const stockOrigenQuery = useQuery({
    queryKey: origenEsFo ? ['fibra'] : ['stock', seccionOrigen],
    queryFn: () =>
      origenEsFo ? listFibraStock() : stockSeccion(seccionOrigen!),
    enabled: tab === 'TEAMS' && seccionOrigen !== null,
  })

  const inventarioEquipoQuery = useQuery({
    queryKey: ['equipo', equipoOrigen],
    queryFn: () => inventarioEquipo(equipoOrigen!),
    enabled: tab === 'DEVOL' && equipoOrigen !== null,
  })

  const movimientosQuery = useQuery({
    queryKey: ['movimientos'],
    queryFn: () => listMovimientos(),
  })

  // ============================================================================
  // FILAS DISPONIBLES (según tab)
  // ============================================================================

  const filasDisponibles = useMemo<CartLine[]>(() => {
    const term = busqueda.trim().toLowerCase()
    if (tab === 'TEAMS') {
      const rows = stockOrigenQuery.data ?? []
      return rows
        .filter(
          (r) =>
            !term ||
            r.descripcion.toLowerCase().includes(term) ||
            (r.codigo ?? '').toLowerCase().includes(term),
        )
        .map((r) => ({
          material_id: r.material_id,
          codigo: r.codigo,
          descripcion: r.descripcion,
          u_m: r.u_m,
          stock_disponible: r.stock_actual,
          // Cada línea conserva la sección desde la que se agrega.
          origen_almacen_id: seccionOrigen,
        }))
    }
    const rows = inventarioEquipoQuery.data ?? []
    return rows
      .filter((r) => r.stock_actual > 0)
      .filter(
        (r) =>
          !term ||
          r.descripcion.toLowerCase().includes(term) ||
          (r.codigo ?? '').toLowerCase().includes(term),
      )
      .map((r) => ({
        material_id: r.material_id,
        codigo: r.codigo,
        descripcion: r.descripcion,
        u_m: r.u_m,
        stock_disponible: r.stock_actual,
      }))
  }, [
    tab,
    busqueda,
    seccionOrigen,
    stockOrigenQuery.data,
    inventarioEquipoQuery.data,
  ])

  // ============================================================================
  // CARRITO
  // ============================================================================

  const field: 'cantidad_transferir' | 'cantidad_devolver' =
    tab === 'TEAMS' ? 'cantidad_transferir' : 'cantidad_devolver'

  const agregarAlCarrito = (fila: CartLine) => {
    setCarrito((prev) => {
      if (prev.some((l) => l.material_id === fila.material_id)) {
        return prev
      }
      return [...prev, { ...fila, [field]: 1 }]
    })
  }

  const actualizarCantidad = (materialId: number, cantidad: number) => {
    setCarrito((prev) =>
      prev.map((l) =>
        l.material_id === materialId ? { ...l, [field]: cantidad } : l,
      ),
    )
  }

  const quitarDelCarrito = (materialId: number) => {
    setCarrito((prev) => prev.filter((l) => l.material_id !== materialId))
  }

  const limpiarCarrito = () => setCarrito([])

  const carritoInvalido =
    carrito.length === 0 ||
    carrito.some((l) => {
      const c = l[field] ?? 0
      return !esCantidadDecimalValida(c)
    })

  // Ergonomía `justificacion_opcional` (REQ-ERG-006/008): el motivo es
  // OPCIONAL en TODO movimiento (TEAMS/DEVOL) y en toda cancelación. La UI
  // envía `null` cuando el texto está vacío; el backend conserva su contrato
  // (el borrador lo recibe como `observaciones`).

  // --- Simulación UX de stock (solo proyección visual) ----------------------
  // Aritmética del CARRITO (suma de cantidades tecleadas), NUNCA stock
  // confirmado. El saldo definitivo lo calcula el servidor en el commit.
  const totalCantidades = carrito.reduce((suma, l) => {
    const c = l[field] ?? 0
    return esCantidadDecimalValida(c) ? suma + c : suma
  }, 0)

  // Líneas cuya proyección visual deja saldo negativo: bloquean Confirmar
  // (validación por línea, previa al commit; el servidor sigue siendo la
  // autoridad final del stock).
  const lineasSaldoNegativo = carrito.filter((l) => {
    const c = l[field] ?? 0
    return (
      esCantidadDecimalValida(c) &&
      Math.round((l.stock_disponible - c) * 1000) < 0
    )
  })
  const bloqueoPorStock = lineasSaldoNegativo.length > 0

  // TEAMS multi-origen: el origen vive en CADA línea del carrito (se fija al
  // agregarla), así que solo hace falta la unidad destino y que todas las
  // líneas tengan origen. La sección seleccionada solo decide qué inventario
  // se consulta; cambiarla NO altera lo ya agregado.
  const extremosValidos =
    tab === 'TEAMS'
      ? equipoDestino !== null &&
        carrito.every((l) => l.origen_almacen_id != null)
      : equipoOrigen !== null && seccionDestino !== null

  // CONTRATO (REQ-API-009, EARS v1.1): el backend valida el borrador con un
  // modelo extra="forbid". El ÚNICO campo válido para el motivo en el payload
  // del borrador es `observaciones` — inventar un campo `motivo` aquí
  // produciría un 422. El campo es OPCIONAL (REQ-ERG-006): vacío se envía
  // como `null`, sin redefinir el contrato TEAMS/DEVOL.
  const payload: MovimientoBorradorCreatePayload | null =
    extremosValidos && !carritoInvalido && !bloqueoPorStock
      ? tab === 'TEAMS'
        ? {
            tipo_movimiento: 'TEAMS',
            destino_equipo_id: equipoDestino,
            observaciones: observaciones.trim() || null,
            // Origen POR LÍNEA: el backend valida y descuenta cada línea
            // contra su inventario real (General / Inventario FO).
            detalle: carrito.map((l) => ({
              material_id: l.material_id,
              cantidad: l[field] ?? 0,
              origen_almacen_id: l.origen_almacen_id ?? null,
            })),
          }
        : {
            tipo_movimiento: 'DEVOL',
            origen_equipo_id: equipoOrigen,
            destino_almacen_id: seccionDestino,
            observaciones: observaciones.trim() || null,
            detalle: carrito.map((l) => ({
              material_id: l.material_id,
              cantidad: l[field] ?? 0,
            })),
          }
      : null

  // ============================================================================
  // MUTACIONES
  // ============================================================================

  const crearBorradorMut = useMutation({
    mutationFn: crearBorrador,
    onError: (error) => pushError(errorMessage(error)),
    onSuccess: (movimiento) => {
      borradorEnCurso.current = movimiento
      procesarMut.mutate(movimiento.id)
    },
  })

  const procesarMut = useMutation({
    mutationFn: procesarMovimiento,
    onSuccess: (_data, movimientoId) => {
      pushToast('Movimiento CONFIRMADO por el servidor')
      // Movimiento confirmado: el borrador en curso (flujo directo) o, si se
      // procesó desde la tabla de historial, el de esa lista.
      const confirmado: Pick<
        Movimiento,
        'tipo_movimiento' | 'destino_equipo_id'
      > | null =
        borradorEnCurso.current ??
        movimientos.find((m) => m.id === movimientoId) ??
        null
      if (confirmado?.tipo_movimiento === 'TEAMS') {
        setActaEntrega({ equipoId: confirmado.destino_equipo_id ?? null })
      }
      const tipo = confirmado?.tipo_movimiento ?? null
      borradorEnCurso.current = null
      // Recarga el estado PERSISTIDO: movimientos, stocks (General/FO),
      // inventario de equipos, auditoría y — si es TEAMS — las actas de
      // Entrega (el trigger de PostgreSQL ya la registró en la misma
      // transacción), de modo que aparezca en Reportes > Entrega sin recargar.
      void invalidarTrasConfirmarMovimiento(queryClient, tipo)
      limpiarCarrito()
    },
    onError: (error) => {
      borradorEnCurso.current = null
      pushError(`${errorMessage(error)} — el borrador se conserva en el historial`)
      queryClient.invalidateQueries({ queryKey: ['movimientos'] })
      limpiarCarrito()
    },
  })

  const eliminarBorradorMut = useMutation({
    mutationFn: eliminarBorrador,
    onSuccess: () => {
      pushToast('Borrador eliminado')
      queryClient.invalidateQueries({ queryKey: ['movimientos'] })
    },
    onError: (error) => pushError(errorMessage(error)),
  })

  const cancelarMut = useMutation({
    mutationFn: ({
      id,
      motivo,
    }: {
      id: number
      motivo: string | null
    }) => ejecutar(() => cancelarMovimiento(id, motivo)),
    onSuccess: (_data, variables) => {
      pushToast('Movimiento CANCELADO y stock restaurado por el servidor')
      queryClient.invalidateQueries({ queryKey: ['movimientos'] })
      queryClient.invalidateQueries({ queryKey: ['auditoria'] })
      queryClient.invalidateQueries({ queryKey: ['secciones'] })
      // RF-4/RF-5: la cancelación restituye existencias → Valor Total.
      void invalidarResumenGeneral(queryClient)
      const m = movimientos.find((mov) => mov.id === variables.id)
      if (m) {
        // REQ-TRF-002: el stock restaurado puede vivir en el Inventario FO
        // único: se invalida ['fibra'] además de la invalidación por
        // sección. Multi-origen: se invalidan TODOS los orígenes del
        // movimiento (cabecera + cada línea), no solo el de la cabecera.
        for (const origenId of origenesDeMovimiento(m)) {
          queryClient.invalidateQueries({ queryKey: ['stock', origenId] })
        }
        if (m.destino_almacen_id != null) {
          queryClient.invalidateQueries({
            queryKey: ['stock', m.destino_almacen_id],
          })
        }
        queryClient.invalidateQueries({ queryKey: ['fibra'] })
        if (m.origen_equipo_id != null) {
          queryClient.invalidateQueries({
            queryKey: ['equipo', m.origen_equipo_id],
          })
        }
        if (m.destino_equipo_id != null) {
          queryClient.invalidateQueries({
            queryKey: ['equipo', m.destino_equipo_id],
          })
        }
      }
      setCancelOpen(false)
      setMovimientoACancelar(null)
      setMotivoCancelacion('')
    },
    onError: (error) => {
      if (!esElevacionCancelada(error)) pushError(errorMessage(error))
    },
  })

  const confirmarCancelacion = () => {
    // Contrato REQ-API-009 intacto: cancelar recibe `motivo` (string, campo
    // ya existente). Ergonomía `justificacion_opcional` (REQ-ERG-008): la UI
    // envía `null` cuando el texto está vacío; el backend ya tolera el
    // motivo nulo (default en fn_cancelar_movimiento).
    if (movimientoACancelar) {
      cancelarMut.mutate({
        id: movimientoACancelar.id,
        motivo: motivoCancelacion.trim() || null,
      })
    }
  }

  const confirmar = () => {
    if (payload) {
      setActaEntrega(null)
      crearBorradorMut.mutate(payload)
    }
  }

  // ============================================================================
  // HISTORIAL
  // ============================================================================

  const movimientos: Movimiento[] = movimientosQuery.data ?? []

  /** Etiqueta de sección para el historial: GENERAL con el nombre del
   *  almacén; el Inventario FO como «Inventario FO»; un id desconocido como
   *  «Sección #id». */
  const nombreSeccion = (id: number | null): string =>
    etiquetaSeccionPorId(id, secciones)
  const nombreEquipo = (id: number | null): string =>
    equipos.find((e) => e.equipo_id === id)?.nombre ?? `Unidad ${id}`

  const detalleMovimiento = (m: Movimiento): string => {
    if (m.tipo_movimiento === 'TEAMS') {
      // Una sola operación = una sola fila, con todos sus orígenes.
      const origenes = origenesDeMovimiento(m)
      const origen =
        origenes.length > 0
          ? origenes.map((id) => nombreSeccion(id)).join(' + ')
          : nombreSeccion(m.origen_almacen_id)
      return `${origen} → ${nombreEquipo(m.destino_equipo_id)}`
    }
    return `${nombreEquipo(m.origen_equipo_id)} → ${nombreSeccion(
      m.destino_almacen_id,
    )}`
  }

  // ============================================================================
  // RENDER
  // ============================================================================

  return (
    <div className="space-y-4">
      <h2 className="text-2xl font-semibold text-slate-800">Transferencias</h2>

      {actaEntrega && (
        <ActaGeneradaAviso
          tipo="ENTREGA"
          equipoNombre={
            actaEntrega.equipoId !== null
              ? nombreEquipo(actaEntrega.equipoId)
              : null
          }
          onVerActa={
            navigate
              ? () =>
                  navigate({
                    page: 'reportes',
                    sub: 'entrega',
                    ...(actaEntrega.equipoId !== null
                      ? { equipoId: actaEntrega.equipoId }
                      : {}),
                  })
              : undefined
          }
          onDismiss={() => setActaEntrega(null)}
        />
      )}

      {/* Tabs */}
      <div className="flex gap-2">
        {(['TEAMS', 'DEVOL'] as TipoMovimiento[]).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => {
              setTab(t)
              setCarrito([])
              setBusqueda('')
            }}
            className={`tap rounded-md px-4 py-2 text-sm font-medium ${
              tab === t
                ? 'bg-blue-600 text-white'
                : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-50'
            }`}
          >
            {etiquetaTipoMovimiento(t)}
          </button>
        ))}
      </div>

      {/* Selectores de extremos */}
      <div className="grid gap-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2">
        {tab === 'TEAMS' ? (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Sección Origen (consulta)
              </label>
              <select
                value={seccionOrigen ?? ''}
                onChange={(e) =>
                  setSeccionOrigen(
                    e.target.value === '' ? null : Number(e.target.value),
                  )
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">— Seleccione sección —</option>
                {secciones
                  .filter((s) => s.transferible)
                  .map((s) => (
                    <option key={s.almacen_id} value={s.almacen_id}>
                      {etiquetaSeccion(s)}
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Unidad Destino
              </label>
              <select
                value={equipoDestino ?? ''}
                onChange={(e) =>
                  setEquipoDestino(
                    e.target.value === '' ? null : Number(e.target.value),
                  )
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">— Seleccione unidad —</option>
                {equipos
                  .filter((e) => e.is_active)
                  .map((e) => (
                    <option key={e.equipo_id} value={e.equipo_id}>
                      {e.nombre}
                    </option>
                  ))}
              </select>
            </div>
          </>
        ) : (
          <>
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Unidad Origen
              </label>
              <select
                value={equipoOrigen ?? ''}
                onChange={(e) =>
                  setEquipoOrigen(
                    e.target.value === '' ? null : Number(e.target.value),
                  )
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">— Seleccione unidad —</option>
                {equipos
                  .filter((e) => e.is_active)
                  .map((e) => (
                    <option key={e.equipo_id} value={e.equipo_id}>
                      {e.nombre}
                    </option>
                  ))}
              </select>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700">
                Sección Destino
              </label>
              <select
                value={seccionDestino ?? ''}
                onChange={(e) =>
                  setSeccionDestino(
                    e.target.value === '' ? null : Number(e.target.value),
                  )
                }
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="">— Seleccione sección —</option>
                {secciones
                  .filter((s) => s.transferible)
                  .map((s) => (
                    <option key={s.almacen_id} value={s.almacen_id}>
                      {etiquetaSeccion(s)}
                    </option>
                  ))}
              </select>
            </div>
          </>
        )}
        <div className="sm:col-span-2">
          <label
            htmlFor="transferencias-motivo"
            className="block text-sm font-medium text-slate-700"
          >
            Motivo / Observaciones (opcional)
          </label>
          <input
            id="transferencias-motivo"
            type="text"
            value={observaciones}
            onChange={(e) => setObservaciones(e.target.value)}
            maxLength={2000}
            placeholder="Motivo de la operación (opcional)"
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
        </div>
      </div>

      {(seccionesError || equiposError) && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          No se pudieron cargar secciones/equipos. Revise la conexión con el
          backend.
        </div>
      )}

      {/* Buscador + materiales disponibles */}
      <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center gap-2 border-b border-slate-100 p-3">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder={
              tab === 'TEAMS'
                ? 'Buscar en inventario de la sección…'
                : 'Buscar en inventario de la unidad…'
            }
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        {tab === 'TEAMS' && stockOrigenQuery.isLoading && (
          <p className="p-4 text-sm text-slate-500">Cargando inventario…</p>
        )}
        {tab === 'TEAMS' && stockOrigenQuery.isError && (
          <p className="p-4 text-sm text-red-600">
            No se pudo obtener el inventario de la sección origen.
          </p>
        )}
        {tab === 'DEVOL' && inventarioEquipoQuery.isLoading && (
          <p className="p-4 text-sm text-slate-500">
            Cargando inventario de la unidad…
          </p>
        )}
        {tab === 'DEVOL' && inventarioEquipoQuery.isError && (
          <p className="p-4 text-sm text-red-600">
            No se pudo obtener el inventario de la unidad origen.
          </p>
        )}

        {/* Móvil (< md): filas como tarjetas en lugar de la tabla (nunca
            ambas). Sin selección de fila: la única acción es «Agregar». */}
        {filasDisponibles.length > 0 && isMobile && (
          <ul role="list" className="divide-y divide-slate-100">
            {filasDisponibles.map((fila, index) => (
              <li key={fila.material_id} className="p-3">
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="font-mono text-xs font-semibold text-slate-500">
                    Nº {index + 1}
                  </span>
                  <span className="max-w-full font-mono text-sm text-slate-700 wrap-anywhere">
                    {fila.codigo ?? '—'}
                  </span>
                  <span className="max-w-full text-sm font-medium text-slate-800 wrap-anywhere">
                    {fila.descripcion}
                  </span>
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
                  <div className="min-w-0">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">U.M.</dt>
                    <dd className="text-slate-500 wrap-anywhere">{fila.u_m ?? '—'}</dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Disponible</dt>
                    <dd className="font-semibold text-slate-700">
                      {fila.stock_disponible.toLocaleString('es-MX')}
                    </dd>
                  </div>
                </dl>
                <button
                  type="button"
                  onClick={() => agregarAlCarrito(fila)}
                  disabled={carrito.some(
                    (l) => l.material_id === fila.material_id,
                  )}
                  className="tap mt-3 flex w-full items-center justify-center gap-1 rounded-md bg-green-600 px-3 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-40"
                >
                  <Plus className="h-4 w-4" /> Agregar
                </button>
              </li>
            ))}
          </ul>
        )}

        {filasDisponibles.length > 0 && !isMobile && (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2">Nº</th>
                  <th className="px-4 py-2">Código</th>
                  <th className="px-4 py-2">Descripción</th>
                  <th className="px-4 py-2">U.M.</th>
                  <th className="px-4 py-2">Disponible</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {/* REQ-UI-001/002: Nº dinámico 1-indexed SOLO para display.
                    material_id no se muestra — el operador trabaja con
                    Código/Descripción. La clave React sigue siendo material_id
                    (interna, no visible). */}
                {filasDisponibles.map((fila, index) => (
                  <tr key={fila.material_id} className="hover:bg-slate-50">
                    <td className="px-4 py-2 font-mono text-slate-600">
                      {index + 1}
                    </td>
                    <td className="px-4 py-2 font-mono text-slate-700">
                      {fila.codigo ?? '—'}
                    </td>
                    <td className="px-4 py-2 text-slate-700">
                      {fila.descripcion}
                    </td>
                    <td className="px-4 py-2 text-slate-500">{fila.u_m ?? '—'}</td>
                    <td className="px-4 py-2 font-semibold text-slate-700">
                      {fila.stock_disponible.toLocaleString('es-MX')}
                    </td>
                    <td className="px-4 py-2 text-right">
                      <button
                        type="button"
                        onClick={() => agregarAlCarrito(fila)}
                        disabled={carrito.some(
                          (l) => l.material_id === fila.material_id,
                        )}
                        className="rounded-md bg-green-600 px-2 py-1 text-xs font-medium text-white hover:bg-green-700 disabled:opacity-40"
                      >
                        <Plus className="inline h-3 w-3" /> Agregar
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {filasDisponibles.length === 0 &&
          !stockOrigenQuery.isLoading &&
          !inventarioEquipoQuery.isLoading && (
            <p className="p-4 text-sm text-slate-500">
              {tab === 'TEAMS'
                ? 'Seleccione una sección origen para ver su inventario.'
                : 'Seleccione una unidad origen para ver su inventario (solo materiales con stock > 0).'}
            </p>
          )}
      </div>

      {/* Carrito + Revisar */}
      <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between border-b border-slate-100 p-3">
          <h3 className="text-sm font-semibold text-slate-800">
            Carrito ({carrito.length})
          </h3>
          <button
            type="button"
            onClick={limpiarCarrito}
            className="tap max-md:justify-center flex items-center gap-1 text-xs font-medium text-red-600 hover:text-red-800"
          >
            <X className="h-3 w-3" /> Vaciar
          </button>
        </div>
        <CartRows
          lines={carrito}
          field={field}
          onChange={actualizarCantidad}
          onRemove={quitarDelCarrito}
          origenLabel={tab === 'TEAMS' ? (id) => nombreSeccion(id) : undefined}
        />
        {carrito.length > 0 && (
          <div className="border-t border-slate-100 bg-slate-50/70 p-3">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-xs text-slate-600">
              <span>
                <span className="font-semibold text-slate-800">
                  {carrito.length}
                </span>{' '}
                {carrito.length === 1
                  ? 'línea en el carrito'
                  : 'líneas en el carrito'}
              </span>
              <span>
                Total de unidades a mover:{' '}
                <span className="font-semibold text-slate-800">
                  {totalCantidades.toLocaleString('es-MX')}
                </span>{' '}
                (suma del carrito — proyección visual)
              </span>
            </div>
            {bloqueoPorStock && (
              <p className="mt-2 rounded-md border border-red-200 bg-red-50 p-2 text-xs font-medium text-red-700">
                {lineasSaldoNegativo.length}{' '}
                {lineasSaldoNegativo.length === 1
                  ? 'línea deja un saldo estimado negativo'
                  : 'líneas dejan un saldo estimado negativo'}{' '}
                (proyección visual). Ajuste las cantidades para poder confirmar.
              </p>
            )}
          </div>
        )}
        <div className="flex items-center justify-between border-t border-slate-100 p-3">
          <p className="text-xs text-slate-400">
            Proyección visual — el saldo definitivo lo calcula el servidor.
          </p>
          <button
            type="button"
            onClick={confirmar}
            disabled={
              carritoInvalido ||
              !extremosValidos ||
              bloqueoPorStock ||
              crearBorradorMut.isPending ||
              procesarMut.isPending
            }
            title={
              bloqueoPorStock
                ? 'Hay líneas con saldo estimado negativo (proyección visual)'
                : undefined
            }
            className="tap flex items-center gap-1 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >
            <Check className="h-4 w-4" />{' '}
            {tab === 'TEAMS' ? 'Confirmar Transferencia' : 'Confirmar Devolución'}
          </button>
        </div>
      </div>

      {/* Historial de movimientos */}
      <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 p-3">
          <h3 className="text-sm font-semibold text-slate-800">
            Historial de movimientos
          </h3>
        </div>
        {movimientosQuery.isLoading && (
          <p className="p-4 text-sm text-slate-500">Cargando historial…</p>
        )}
        {movimientosQuery.isError && (
          <p className="p-4 text-sm text-red-600">
            No se pudo obtener el historial de movimientos.
          </p>
        )}
        {/* Móvil (< md): movimientos como tarjetas en lugar de la tabla
            (nunca ambas); mismas acciones y handlers que la tabla. */}
        {movimientos.length > 0 && isMobile && (
          <ul role="list" className="divide-y divide-slate-100">
            {movimientos.map((m) => (
              <li key={m.id} className="p-3">
                <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5">
                  <span className="font-mono text-xs font-semibold text-slate-500 wrap-anywhere">
                    ID {m.id}
                  </span>
                  <span className="text-sm font-semibold text-slate-700">
                    {etiquetaTipoMovimiento(m.tipo_movimiento)}
                  </span>
                </div>
                <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
                  <div className="col-span-2 min-w-0">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Recorrido</dt>
                    <dd className="text-slate-700 wrap-anywhere">{detalleMovimiento(m)}</dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Líneas</dt>
                    <dd className="text-slate-700">{m.detalle.length}</dd>
                  </div>
                  <div className="min-w-0">
                    <dt className="text-xs uppercase tracking-wide text-slate-500">Estado</dt>
                    <dd>
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${
                          BADGE_ESTADO[m.estado] ?? 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {ESTADOS_MOVIMIENTO[m.estado]}
                      </span>
                    </dd>
                  </div>
                </dl>
                {m.estado === 'BORRADOR' && (
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => procesarMut.mutate(m.id)}
                      disabled={procesarMut.isPending}
                      className="tap flex-1 rounded-md bg-green-600 px-3 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-40"
                    >
                      Procesar
                    </button>
                    <button
                      type="button"
                      onClick={() => eliminarBorradorMut.mutate(m.id)}
                      className="tap flex-1 rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700"
                    >
                      Eliminar
                    </button>
                  </div>
                )}
                {m.estado === 'CONFIRMADO' && (
                  <button
                    type="button"
                    onClick={() => {
                      setMovimientoACancelar(m)
                      setMotivoCancelacion('')
                      setCancelOpen(true)
                    }}
                    className="tap mt-3 flex w-full items-center justify-center gap-1 rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700"
                  >
                    <Undo2 className="h-4 w-4" /> Cancelar
                  </button>
                )}
                {m.estado === 'CANCELADO' && (
                  <button
                    type="button"
                    disabled
                    title="Movimiento Revertido / Cancelado"
                    className="tap mt-3 w-full cursor-not-allowed rounded-md bg-slate-100 px-3 py-2 text-sm font-medium text-slate-400"
                  >
                    Movimiento Revertido / Cancelado
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        {movimientos.length > 0 && !isMobile && (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2">ID</th>
                  <th className="px-4 py-2">Tipo</th>
                  <th className="px-4 py-2">Recorrido</th>
                  <th className="px-4 py-2">Líneas</th>
                  <th className="px-4 py-2">Estado</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {movimientos.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50">
                    <td className="px-4 py-2 font-mono text-slate-600">{m.id}</td>
                    <td className="px-4 py-2 font-semibold text-slate-700">
                      {etiquetaTipoMovimiento(m.tipo_movimiento)}
                    </td>
                    <td className="px-4 py-2 text-slate-700">
                      {detalleMovimiento(m)}
                    </td>
                    <td className="px-4 py-2 text-slate-700">
                      {m.detalle.length}
                    </td>
                    <td className="px-4 py-2">
                      <span
                        className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${
                          BADGE_ESTADO[m.estado] ?? 'bg-slate-100 text-slate-700'
                        }`}
                      >
                        {ESTADOS_MOVIMIENTO[m.estado]}
                      </span>
                    </td>
                    <td className="px-4 py-2 text-right">
                      {m.estado === 'BORRADOR' && (
                        <div className="flex justify-end gap-1">
                          <button
                            type="button"
                            onClick={() => procesarMut.mutate(m.id)}
                            disabled={procesarMut.isPending}
                            className="rounded-md bg-green-600 px-2 py-1 text-xs font-medium text-white hover:bg-green-700"
                          >
                            Procesar
                          </button>
                          <button
                            type="button"
                            onClick={() => eliminarBorradorMut.mutate(m.id)}
                            className="rounded-md bg-red-600 px-2 py-1 text-xs font-medium text-white hover:bg-red-700"
                          >
                            Eliminar
                          </button>
                        </div>
                      )}
                      {m.estado === 'CONFIRMADO' && (
                        <button
                          type="button"
                          onClick={() => {
                            setMovimientoACancelar(m)
                            setMotivoCancelacion('')
                            setCancelOpen(true)
                          }}
                          className="flex items-center gap-1 rounded-md bg-red-600 px-2 py-1 text-xs font-medium text-white hover:bg-red-700"
                        >
                          <Undo2 className="h-3 w-3" /> Cancelar
                        </button>
                      )}
                      {m.estado === 'CANCELADO' && (
                        <button
                          type="button"
                          disabled
                          title="Movimiento Revertido / Cancelado"
                          className="rounded-md bg-slate-100 px-2 py-1 text-xs font-medium text-slate-400 cursor-not-allowed"
                        >
                          Movimiento Revertido / Cancelado
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {movimientos.length === 0 &&
          !movimientosQuery.isLoading &&
          !movimientosQuery.isError && (
            <p className="p-4 text-sm text-slate-500">Sin movimientos.</p>
          )}
      </div>

      {/* Modal de cancelación (FASE 4) */}
      <Modal
        open={cancelOpen}
        title="Cancelar Movimiento"
        onClose={() => setCancelOpen(false)}
      >
        <div className="space-y-4">
          <p className="text-sm text-slate-700">
            La cancelación revierte el movimiento{' '}
            <span className="font-semibold">
              #{movimientoACancelar?.id ?? ''}{' '}
              {movimientoACancelar
                ? etiquetaTipoMovimiento(movimientoACancelar.tipo_movimiento)
                : ''}
            </span>{' '}
            y restaura el stock de origen y destino. Esta acción es irreversible
            y queda registrada en auditoría.
          </p>
          <div>
            <label
              htmlFor="cancelacion-motivo"
              className="block text-sm font-medium text-slate-700"
            >
              Motivo (opcional)
            </label>
            <textarea
              id="cancelacion-motivo"
              value={motivoCancelacion}
              onChange={(e) => setMotivoCancelacion(e.target.value)}
              rows={3}
              maxLength={500}
              placeholder="Motivo de la cancelación (opcional)"
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setCancelOpen(false)}
              className="tap rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
            >
              Volver
            </button>
            <button
              type="button"
              onClick={confirmarCancelacion}
              disabled={cancelarMut.isPending}
              className="tap rounded-md bg-red-600 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              {cancelarMut.isPending ? 'Cancelando…' : 'Confirmar Cancelación'}
            </button>
          </div>
        </div>
      </Modal>
      {dialogo}
    </div>
  )
}
