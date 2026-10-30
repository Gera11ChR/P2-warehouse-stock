import axios from 'axios'
import {
  useExportarReporteUnidad,
  useReporteUnidad,
} from '../hooks/useReportes'
import ReporteSubseccion from './ReporteSubseccion'
import type { EquipoOpcion } from './ReporteSubseccion'
import ReporteInventarioTable from './ReporteInventarioTable'
import ReporteUnidadExportButtons from './ReporteUnidadExportButtons'
import ReporteUnidadExportFeedback from './ReporteUnidadExportFeedback'
import type { ReporteUnidadTipo } from '../types'

// ============================================================================
// SUBSECCIÓN REPORTES › INVENTARIO — contenedor (RF-14, RF-15)
//
// Replica la integración de «Entrega» (filtro de Unidad + tabla) aplicada al
// stock actual de la Unidad, con dos acciones: `Exportar XLSX (INV)` (acta de
// Inventario) y `Exportar XLSX (REF)` (acta de Referencia). Sin filtros
// Desde / Hasta / Acta: el inventario es un saldo actual, no un evento.
//
//  - La tabla (CANTIDAD / U.M. / DESCRIPCIÓN) muestra el reporte `json` de
//    INVENTARIO; REF no tiene vista previa, pero su listado `json` se
//    consulta para explicar por qué su botón está deshabilitado (Referencia
//    vacía / no cargada) en lugar de dejar un botón mudo.
//  - Sin Unidad (equipo_id es requerido por el contrato) no se consulta nada
//    y ambos botones quedan deshabilitados con el motivo visible.
//  - Mientras una exportación está en curso AMBOS botones se bloquean; solo
//    el activo lleva aria-busy. Cambiar de Unidad reinicia el resultado de la
//    exportación anterior (no se muestra el de otra Unidad).
// El frontend no agrega, ordena ni recalcula: renderiza lo que entrega el
// backend congelado.
// ============================================================================

function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detalle = error.response?.data as
      | { error?: { message?: string } }
      | undefined
    if (detalle?.error?.message) {
      return detalle.error.message
    }
  }
  return 'Ocurrió un error'
}

interface EstadoLista {
  isLoading: boolean
  isError: boolean
  data?: { lineas: unknown[] }
}

/** Motivo por el que la exportación no tiene nada que generar (o undefined). */
function motivoLista(
  lista: EstadoLista,
  textos: { cargando: string; error: string; vacio: string },
): string | undefined {
  if (lista.isLoading) return textos.cargando
  if (lista.isError) return textos.error
  if ((lista.data?.lineas.length ?? 0) === 0) return textos.vacio
  return undefined
}

const ID_PREFIX = 'reportes-inventario'
const ID_MOTIVO = `${ID_PREFIX}-export-motivo`
const MOTIVO_SIN_UNIDAD = 'Selecciona una Unidad para poder exportar.'

export default function ReporteInventarioSeccion({
  equipos,
  equipoId,
  onEquipoChange,
}: {
  equipos: EquipoOpcion[]
  equipoId: number | null
  onEquipoChange: (id: number | null) => void
}) {
  const inventario = useReporteUnidad('inventario', equipoId)
  const referencia = useReporteUnidad('referencia', equipoId)
  const exportInv = useExportarReporteUnidad('inventario')
  const exportRef = useExportarReporteUnidad('referencia')

  const lineas = inventario.data?.lineas ?? []

  const motivoInv =
    equipoId === null
      ? MOTIVO_SIN_UNIDAD
      : motivoLista(inventario, {
          cargando: 'Cargando el inventario de la Unidad…',
          error:
            'No se pudo cargar el inventario de la Unidad, por lo que no es posible exportar.',
          vacio:
            'La Unidad no tiene materiales con stock; no hay nada que exportar.',
        })
  const motivoRef =
    equipoId === null
      ? MOTIVO_SIN_UNIDAD
      : motivoLista(referencia, {
          cargando: 'Cargando la Referencia de la Unidad…',
          error:
            'No se pudo cargar la Referencia de la Unidad, por lo que no es posible exportar.',
          vacio: 'La Referencia de la Unidad está vacía; no hay nada que exportar.',
        })

  // Un único texto de motivo (lo renderiza ReporteSubseccion con id estable):
  // sin Unidad es común; si no, cada motivo lleva el prefijo de su botón.
  const motivoExportacion =
    equipoId === null
      ? MOTIVO_SIN_UNIDAD
      : [
          motivoInv && `INV: ${motivoInv}`,
          motivoRef && `REF: ${motivoRef}`,
        ]
          .filter(Boolean)
          .join(' ') || undefined

  const loadingTipo: ReporteUnidadTipo | null = exportInv.isPending
    ? 'inventario'
    : exportRef.isPending
      ? 'referencia'
      : null

  // Como mucho una de las dos exportaciones tiene resultado (al lanzar una se
  // reinicia la otra), así que se muestra la que no está en reposo.
  const statusVisible =
    exportInv.status.estado !== 'idle' ? exportInv.status : exportRef.status

  const exportar = (tipo: ReporteUnidadTipo) => {
    if (equipoId === null) return
    const [esta, otra] =
      tipo === 'inventario' ? [exportInv, exportRef] : [exportRef, exportInv]
    otra.reiniciar()
    esta.exportar(equipoId)
  }

  const reiniciarExportaciones = () => {
    exportInv.reiniciar()
    exportRef.reiniciar()
  }

  return (
    <ReporteSubseccion
      idPrefix={ID_PREFIX}
      descripcion="Inventario actual y Referencia semanal de la Unidad. Selecciona una Unidad para ver su inventario y exportar las actas."
      equipos={equipos}
      equipoId={equipoId}
      desde=""
      hasta=""
      mostrarFechas={false}
      onEquipoChange={(id) => {
        reiniciarExportaciones()
        onEquipoChange(id)
      }}
      onDesdeChange={() => undefined}
      onHastaChange={() => undefined}
      acciones={
        <ReporteUnidadExportButtons
          onExportInv={() => exportar('inventario')}
          onExportRef={() => exportar('referencia')}
          disabledInv={motivoInv !== undefined}
          disabledRef={motivoRef !== undefined}
          loadingTipo={loadingTipo}
          describedByInv={motivoInv !== undefined ? ID_MOTIVO : undefined}
          describedByRef={motivoRef !== undefined ? ID_MOTIVO : undefined}
        />
      }
      exportDisabledReason={motivoExportacion}
    >
      {equipoId === null && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-500">
            Selecciona una Unidad para ver su inventario.
          </p>
        </div>
      )}

      {equipoId !== null && inventario.isLoading && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-500">Cargando reporte...</p>
        </div>
      )}

      {equipoId !== null && inventario.isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <p className="text-red-700">
            No se pudo cargar el inventario de la Unidad.
          </p>
          <p className="mt-1 text-sm text-red-600">
            {errorMessage(inventario.error)}
          </p>
        </div>
      )}

      {equipoId !== null && inventario.isSuccess && (
        <ReporteInventarioTable lineas={lineas} />
      )}

      <ReporteUnidadExportFeedback status={statusVisible} />
    </ReporteSubseccion>
  )
}
