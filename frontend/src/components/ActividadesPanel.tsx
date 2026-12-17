import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, Info, X } from 'lucide-react'
import { mensajeErrorApi as errorMessage } from '../utils/errorMensaje'
import { useCrearActividad } from '../hooks/useActividades'
import { useFolio, useFolios } from '../hooks/useFolios'
import { invalidarFolios } from '../hooks/queryKeys'
import { useAppNavigation } from '../hooks/useAppNavigation'
import { useToast } from '../hooks/useToasts'
import ActividadesFormulario from './ActividadesFormulario'
import ActividadesMaterialesConsumidos from './ActividadesMaterialesConsumidos'
import ConfirmDialog from './ConfirmDialog'
import type { Actividad, ActividadCreatePayload, FolioResumen } from '../types'

// ============================================================================
// PANEL — ACTIVIDADES DE LA UNIDAD (S03: folio de consumo → actividad 1:1)
//
// Consume el estado persistido vía hooks y delega la captura al formulario.
// NUNCA decide folio, fecha, materiales ni valor unitario: los asigna
// PostgreSQL y aquí solo se representan.
//
// Folio (REQ-CUI-005): el select FOLIO lista solo los folios de la Unidad que
// entrega GET /equipos/{id}/folios (más reciente primero). Por defecto se
// preselecciona el folio PENDIENTE más reciente (sin actividad); si no hay
// pendientes, el más reciente (solo lectura). La tabla muestra las líneas
// almacenadas del folio elegido (GET .../folios/{n}). Un folio con actividad se
// muestra con su folio `R` y el formulario queda deshabilitado. Ya no se usa
// /actividades/pendiente en la UI.
//
// Workflow (form-agent): inicio (carga de folios) → captura →
// revisión/confirmación (ConfirmDialog) → resultado (exitosa / rechazada,
// RF-17) → recuperación ante error (los datos escritos se conservan: el
// formulario no se desmonta al fallar).
//
// Contrato de props: { equipoId, equipoNombre? }
// ============================================================================

function fechaLocal(iso: string): string {
  // Hora local del navegador del usuario (supuesto aprobado, REQ-ACT-009).
  return new Date(iso).toLocaleString('es-MX')
}

export default function ActividadesPanel({
  equipoId,
  equipoNombre,
}: {
  equipoId: number
  equipoNombre?: string | null
}) {
  const { pushToast, pushError } = useToast()
  const navigate = useAppNavigation()
  const queryClient = useQueryClient()
  const foliosQuery = useFolios(equipoId)
  const crearMut = useCrearActividad(equipoId)

  // Selección explícita del operador (por Unidad); sin selección rige el
  // folio pendiente más reciente.
  const [seleccion, setSeleccion] = useState<{
    equipoId: number
    folioNum: number
  } | null>(null)

  const [payloadPendiente, setPayloadPendiente] =
    useState<ActividadCreatePayload | null>(null)
  // Última actividad confirmada en ESTA unidad (el aviso solo aplica a ella).
  const [confirmada, setConfirmada] = useState<Actividad | null>(null)
  const avisoConfirmada =
    confirmada !== null && confirmada.equipo_id === equipoId ? confirmada : null

  const folios: FolioResumen[] = foliosQuery.data ?? []
  const pendienteReciente = folios
    .filter((f) => f.actividad === null)
    .reduce<FolioResumen | null>(
      (mejor, f) => (mejor === null || f.folio_num > mejor.folio_num ? f : mejor),
      null,
    )
  const masReciente = folios.reduce<FolioResumen | null>(
    (mejor, f) => (mejor === null || f.folio_num > mejor.folio_num ? f : mejor),
    null,
  )
  const elegido =
    seleccion !== null && seleccion.equipoId === equipoId
      ? (folios.find((f) => f.folio_num === seleccion.folioNum) ?? null)
      : null
  const folioActual = elegido ?? pendienteReciente ?? masReciente
  const folioNum = folioActual?.folio_num ?? null
  const detalleQuery = useFolio(equipoId, folioNum)
  const detalle =
    detalleQuery.data && detalleQuery.data.folio_num === folioNum
      ? detalleQuery.data
      : null
  // «Registrado» se deriva de AMBAS respuestas: el detalle es la más reciente
  // (otro operador pudo confirmar entre la lista y el detalle); la fila de la
  // lista es el respaldo mientras el detalle no llega.
  const registrada = detalle?.actividad ?? folioActual?.actividad ?? null

  // Si el detalle ya trae la actividad pero la lista en caché dice «pendiente»,
  // se recarga la lista para que ambas coincidan (una sola vez por discrepancia).
  const listaDesactualizada =
    detalle?.actividad != null && folioActual?.actividad === null
  useEffect(() => {
    if (listaDesactualizada) void invalidarFolios(queryClient, equipoId)
  }, [listaDesactualizada, folioNum, queryClient, equipoId])

  if (foliosQuery.isLoading) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
        <p className="text-slate-500">Cargando actividades...</p>
      </div>
    )
  }

  if (foliosQuery.isError) {
    return (
      <div className="rounded-lg border border-red-200 bg-red-50 p-6">
        <p className="text-red-700">
          No se pudieron consultar los folios de consumo de la unidad.
        </p>
        <p className="mt-1 text-sm text-red-600">
          {errorMessage(foliosQuery.error)}
        </p>
      </div>
    )
  }

  // Solo se puede confirmar sobre un folio pendiente cuyo detalle ya se leyó.
  const seguimientoIdCaptura =
    folioActual !== null && registrada === null && detalle !== null
      ? folioActual.seguimiento_id
      : null

  return (
    <div className="space-y-4">
      {avisoConfirmada && (
        <div
          role="status"
          aria-live="polite"
          className="flex items-start gap-3 rounded-lg border border-green-200 bg-green-50 p-4"
        >
          <CheckCircle2
            className="mt-0.5 h-5 w-5 shrink-0 text-green-700"
            aria-hidden="true"
          />
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold text-green-900">
              Actividad confirmada — Folio {avisoConfirmada.folio}
            </p>
            <p className="mt-1 text-sm text-green-800">
              Registrada
              {equipoNombre ? ` para la unidad ${equipoNombre}` : ''} el{' '}
              {fechaLocal(avisoConfirmada.fecha)}. El reporte se emite desde la
              sección Reportes.
            </p>
            {navigate && (
              <button
                type="button"
                onClick={() =>
                  navigate({
                    page: 'reportes',
                    sub: 'actividades',
                    equipoId,
                    actividadId: avisoConfirmada.actividad_id,
                  })
                }
                className="tap mt-2 rounded-md border border-green-300 px-3 py-1.5 text-sm font-medium text-green-800 hover:bg-green-100"
              >
                Ir a Reportes › Actividades
              </button>
            )}
          </div>
          <button
            type="button"
            onClick={() => setConfirmada(null)}
            aria-label="Cerrar aviso de actividad confirmada"
            className="tap max-md:inline-grid max-md:place-items-center rounded p-1 text-green-700 hover:bg-green-100"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      )}

      {folios.length === 0 && (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4"
        >
          <Info
            className="mt-0.5 h-5 w-5 shrink-0 text-amber-700"
            aria-hidden="true"
          />
          <p className="text-sm text-amber-900">
            La unidad no tiene folios de consumo. Cierre un consumo en la
            pestaña Consumo para poder registrar la actividad.
          </p>
        </div>
      )}

      {registrada !== null && (
        <div
          role="status"
          className="flex items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4"
        >
          <CheckCircle2
            className="mt-0.5 h-5 w-5 shrink-0 text-slate-500"
            aria-hidden="true"
          />
          <p className="text-sm text-slate-700">
            Actividad registrada — Folio {registrada.folio}
          </p>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_1.4fr] max-md:grid-cols-[minmax(0,1fr)]">
        <div className="space-y-2 max-md:min-w-0">
          <ActividadesMaterialesConsumidos
            folios={folios}
            folioNum={folioNum}
            onSeleccionarFolio={(num) =>
              setSeleccion({ equipoId, folioNum: num })
            }
            materiales={detalle?.materiales ?? []}
            cargando={folioNum !== null && detalleQuery.isLoading}
            error={detalleQuery.isError ? errorMessage(detalleQuery.error) : null}
          />
          {folioActual && (
            <p className="text-xs text-slate-500">
              Folio {folioActual.folio} cerrado el{' '}
              {fechaLocal(folioActual.fecha_cierre)}.
            </p>
          )}
        </div>

        <ActividadesFormulario
          key={folioNum ?? 'sin-folio'}
          seguimientoId={seguimientoIdCaptura}
          enviando={crearMut.isPending}
          onSubmit={setPayloadPendiente}
        />
      </div>

      <ConfirmDialog
        open={payloadPendiente !== null}
        title="Confirmar actividades"
        message="Se registrará la actividad con folio y fecha automáticos y los materiales consumidos del folio seleccionado. El registro no podrá editarse después. ¿Confirmar?"
        confirmLabel="Confirmar"
        onConfirm={() => {
          if (!payloadPendiente) return
          crearMut.mutate(payloadPendiente, {
            onSuccess: (actividad) => {
              pushToast(`Actividad ${actividad.folio} confirmada`)
              setConfirmada(actividad)
              setPayloadPendiente(null)
              // Vuelve al folio pendiente más reciente (el confirmado ya
              // tiene su folio R y queda de solo lectura).
              setSeleccion(null)
            },
            onError: (err) => {
              // Rechazada: se informa el motivo del backend y los datos
              // escritos se conservan para reintentar.
              pushError(errorMessage(err))
              setPayloadPendiente(null)
            },
          })
        }}
        onCancel={() => setPayloadPendiente(null)}
      />
    </div>
  )
}
