import { useMemo, useState } from 'react'
import { mensajeErrorApi as errorMessage } from '../utils/errorMensaje'
import { useSeguimientos } from '../hooks/useSeguimientos'
import { useEquipoInventario } from '../hooks/useEquipoInventario'
import { useCerrarConsumo } from '../hooks/useCerrarConsumo'
import { useCerrarSeguimiento } from '../hooks/useCerrarSeguimiento'
import { useToast } from '../hooks/useToasts'
import SeguimientoNuevaListaForm from './SeguimientoNuevaListaForm'
import SeguimientoCierreForm from './SeguimientoCierreForm'
import ConfirmDialog from './ConfirmDialog'
import ActaGeneradaAviso from './ActaGeneradaAviso'
import ConsumoCerradoAviso from './ConsumoCerradoAviso'
import { useAppNavigation } from '../hooks/useAppNavigation'
import type {
  CerrarSeguimientoPayload,
  ConsumoDirectoPayload,
  ConsumoDirectoResultado,
} from '../types'

// ============================================================================
// PANEL — CONSUMO DE LA UNIDAD (S03: cierre directo + folios)
//
// Consume el estado persistido vía hooks y delega la captura de intención al
// formulario. NUNCA calcula stock ni consumos: el cierre lo ejecuta el backend
// en UNA transacción (POST /equipos/{id}/consumos) y la UI solo inicia y
// representa el resultado.
//
// Contrato de props: { equipoId, equipoNombre? }
//
// Flujo (REQ-CUI-002/003): el formulario entrega el borrador (con su clave de
// idempotencia) → ConfirmDialog «Cerrar consumo» → UNA solicitud. Solo en el
// `onSuccess` se muestra el aviso con el folio y «Exportar acta» (el servidor
// ya aceptó el cierre). No existe el paso «Crear Seguimiento».
//
// Drenaje heredado: mientras la Unidad tenga un seguimiento ABIERTA anterior a
// S03, su resumen y `SeguimientoCierreForm` se muestran ARRIBA del formulario
// para poder cerrarlo; con ninguno ABIERTA ese panel no se renderiza.
// ============================================================================

export default function SeguimientoPanel({
  equipoId,
  equipoNombre,
}: {
  equipoId: number
  equipoNombre?: string | null
}) {
  const { pushToast, pushError } = useToast()
  const navigate = useAppNavigation()

  // Equipo del último cierre aceptado (el aviso solo aplica a ESE equipo:
  // evita mostrar un acta ajena si el operador cambia de equipo).
  const [actaConsumoEquipoId, setActaConsumoEquipoId] = useState<number | null>(
    null,
  )
  // Último cierre directo aceptado (el aviso solo aplica a ESA Unidad).
  const [consumoCerrado, setConsumoCerrado] =
    useState<ConsumoDirectoResultado | null>(null)
  // Borrador pendiente de confirmación y versión del formulario (remontarlo
  // tras un éxito descarta el borrador y estrena clave de idempotencia).
  const [consumoPendiente, setConsumoPendiente] =
    useState<ConsumoDirectoPayload | null>(null)
  const [formVersion, setFormVersion] = useState(0)
  const avisoConsumo =
    consumoCerrado !== null && consumoCerrado.equipo_id === equipoId ? (
      <ConsumoCerradoAviso
        key={consumoCerrado.acta_id}
        resultado={consumoCerrado}
        equipoNombre={equipoNombre}
        onDismiss={() => setConsumoCerrado(null)}
      />
    ) : null
  const avisoActa =
    actaConsumoEquipoId === equipoId ? (
      <ActaGeneradaAviso
        tipo="CONSUMO"
        equipoNombre={equipoNombre}
        onVerActa={
          navigate
            ? () =>
                navigate({
                  page: 'reportes',
                  sub: 'consumo',
                  equipoId,
                })
            : undefined
        }
        onDismiss={() => setActaConsumoEquipoId(null)}
      />
    ) : null

  const {
    isLoading: seguimientosLoading,
    isError: seguimientosError,
    error: seguimientosErrorObj,
    abierta,
  } = useSeguimientos(equipoId)

  const inventarioQuery = useEquipoInventario(equipoId)

  const consumoMut = useCerrarConsumo(equipoId)
  const cerrarMut = useCerrarSeguimiento(equipoId)

  // Payload de cierre pendiente de confirmación (estado temporal UX).
  const [cierrePendiente, setCierrePendiente] =
    useState<CerrarSeguimientoPayload | null>(null)
  const [cierreConfirmOpen, setCierreConfirmOpen] = useState(false)

  // Mapa de PRESENTACIÓN material_id → descripción (solo etiquetas para el
  // formulario de cierre; el stock lo resuelve el backend).
  const descripcionPorMaterial = useMemo(() => {
    const mapa: Record<number, string> = {}
    for (const fila of inventarioQuery.data ?? []) {
      mapa[fila.material_id] = fila.descripcion
    }
    return mapa
  }, [inventarioQuery.data])

  // ── Estados FAIL-CLOSED (loading / error) ─────────────────────────────────

  // El resultado del cierre confirmado vive en estado local: NO depende de la
  // recarga posterior de seguimientos, así que el folio y «Exportar acta»
  // siguen visibles aunque esa recarga falle o esté en curso.
  if (seguimientosLoading) {
    return (
      <div className="space-y-4">
        {avisoConsumo}
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-500">Cargando seguimientos...</p>
        </div>
      </div>
    )
  }

  if (seguimientosError) {
    return (
      <div className="space-y-4">
        {avisoConsumo}
        <div className="rounded-lg border border-red-200 bg-red-50 p-6">
          <p className="text-red-700">
            No se pudieron cargar los seguimientos de consumo de la unidad.
          </p>
          <p className="mt-1 text-sm text-red-600">
            {errorMessage(seguimientosErrorObj)}
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {avisoConsumo}
      {avisoActa}

      {/* Drenaje heredado: solo mientras exista un seguimiento ABIERTA */}
      {abierta && (
        <>
          <div className="rounded-lg border border-amber-200 bg-white p-4 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-semibold text-slate-800">
                Seguimiento abierto — {abierta.fecha}
              </h3>
              <span className="inline-flex rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-700">
                ABIERTA
              </span>
            </div>
            {abierta.observaciones && (
              <p className="mt-2 text-sm text-slate-600">
                {abierta.observaciones}
              </p>
            )}
            <div className="relative overflow-x-auto">
              <table className="mt-3 w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Material</th>
                    <th className="px-3 py-2">Cantidad tomada</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {abierta.items.map((item) => (
                    <tr key={item.id}>
                      <td className="px-3 py-2 text-slate-700">
                        {descripcionPorMaterial[item.material_id] ??
                          item.material_id}
                      </td>
                      <td className="px-3 py-2 font-semibold text-slate-700">
                        {item.cantidad_tomada.toLocaleString('es-MX')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
            <h4 className="text-sm font-semibold text-slate-800">
              Cierre del seguimiento
            </h4>
            <SeguimientoCierreForm
              items={abierta.items}
              materiales={descripcionPorMaterial}
              onSubmit={(payload) => {
                setCierrePendiente(payload)
                setCierreConfirmOpen(true)
              }}
              onCancel={() => undefined}
            />
          </div>

          <ConfirmDialog
            open={cierreConfirmOpen}
            title="Cerrar seguimiento"
            message="Se registrará lo consumido y se descontará del inventario de la unidad. ¿Confirmar?"
            confirmLabel="Confirmar"
            onConfirm={() => {
              if (cierrePendiente) {
                cerrarMut.mutate(
                  { seguimientoId: abierta.id, payload: cierrePendiente },
                  {
                    onSuccess: () => {
                      pushToast('Seguimiento cerrado correctamente')
                      setActaConsumoEquipoId(equipoId)
                      setCierreConfirmOpen(false)
                      setCierrePendiente(null)
                    },
                    onError: (err) => pushError(errorMessage(err)),
                  },
                )
              }
            }}
            onCancel={() => {
              setCierreConfirmOpen(false)
              setCierrePendiente(null)
            }}
          />
        </>
      )}

      {/* Consumo directo */}
      {inventarioQuery.isLoading && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-500">Cargando inventario de la unidad...</p>
        </div>
      )}

      {inventarioQuery.isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-6">
          <p className="text-red-700">
            No se pudo obtener el inventario de la unidad.
          </p>
          <p className="mt-1 text-sm text-red-600">
            {errorMessage(inventarioQuery.error)}
          </p>
        </div>
      )}

      {!inventarioQuery.isLoading && !inventarioQuery.isError && (
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <SeguimientoNuevaListaForm
            key={`${equipoId}-${formVersion}`}
            materiales={inventarioQuery.data ?? []}
            isLoading={inventarioQuery.isFetching}
            editable={!consumoMut.isPending}
            onSubmit={setConsumoPendiente}
            onCancel={() => undefined}
          />
        </div>
      )}

      <ConfirmDialog
        open={consumoPendiente !== null}
        title="Cerrar consumo"
        message="Se descontará lo consumido del inventario de la unidad, se registrará el Acta de Consumo y se asignará un folio. ¿Confirmar?"
        confirmLabel="Confirmar"
        onConfirm={() => {
          if (consumoPendiente === null || consumoMut.isPending) return
          const payload = consumoPendiente
          setConsumoPendiente(null)
          consumoMut.mutate(payload, {
            onSuccess: (resultado) => {
              pushToast(`Consumo cerrado — folio ${resultado.folio}`)
              setConsumoCerrado(resultado)
              setFormVersion((version) => version + 1)
            },
            // El borrador y su clave se conservan: reintentar el mismo envío es
            // seguro (idempotente) y no duplica el cierre.
            onError: (err) => pushError(errorMessage(err)),
          })
        }}
        onCancel={() => setConsumoPendiente(null)}
      />
    </div>
  )
}
