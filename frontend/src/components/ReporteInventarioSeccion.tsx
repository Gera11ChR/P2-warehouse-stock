import { useState } from 'react'
import axios from 'axios'
import {
  useExportarReporteUnidad,
  useReporteUnidad,
} from '../hooks/useReportes'
import ReporteSubseccion from './ReporteSubseccion'
import type { EquipoOpcion } from './ReporteSubseccion'
import ReporteDocumentoSelector from './ReporteDocumentoSelector'
import ReporteInventarioTable from './ReporteInventarioTable'
import ReporteUnidadExportButtons from './ReporteUnidadExportButtons'
import ReporteUnidadExportFeedback from './ReporteUnidadExportFeedback'
import type { ReporteUnidadTipo } from '../types'

// ============================================================================
// SUBSECCIÓN REPORTES › INVENTARIO — contenedor (RF-7..RF-12)
//
// Unidad + selector **Documento** (Inventario | Referencia, por defecto
// Inventario) y un ÚNICO botón de exportación que sigue al documento elegido:
//
//  - `documento` es estado local de presentación (RF-7/RF-8); la verdad de
//    los datos es SIEMPRE el `json` del backend para ese documento:
//    `useReporteUnidad(documento, equipoId)` alimenta la tabla
//    (CANTIDAD / U.M. / DESCRIPCIÓN). El frontend no agrega, ordena ni
//    recalcula nada.
//  - Sin Unidad no se consulta (el `equipo_id` es requerido por el
//    contrato) y el único botón queda deshabilitado con el motivo visible
//    y asociado por `aria-describedby` (RF-10).
//  - Mientras el documento elegido carga, falla o está vacío, el botón se
//    deshabilita con su motivo (RF-10). Referencia vacía muestra además su
//    propio aviso y no ofrece descarga (RF-11); un error NUNCA se
//    reinterpreta como reporte vacío (fail-closed).
//  - Cambiar de Unidad o de Documento reinicia el feedback de exportación
//    anterior (RF-12) para no mostrar el resultado de otra selección.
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
const MOTIVO_REF_VACIA =
  'La Referencia de la Unidad está vacía; no hay nada que exportar'
const MOTIVO_DESCARGA_ANTERIOR = 'Terminando la descarga anterior…'

const MOTIVOS: Record<
  ReporteUnidadTipo,
  { cargando: string; error: string; vacio: string }
> = {
  inventario: {
    cargando: 'Cargando el inventario de la Unidad…',
    error:
      'No se pudo cargar el inventario de la Unidad, por lo que no es posible exportar.',
    vacio: 'La Unidad no tiene materiales con stock; no hay nada que exportar.',
  },
  referencia: {
    cargando: 'Cargando la Referencia de la Unidad…',
    error:
      'No se pudo cargar la Referencia de la Unidad, por lo que no es posible exportar.',
    vacio: MOTIVO_REF_VACIA,
  },
}

const MENSAJE_ERROR_LECTURA: Record<ReporteUnidadTipo, string> = {
  inventario: 'No se pudo cargar el inventario de la Unidad.',
  referencia: 'No se pudo cargar la Referencia de la Unidad.',
}

export default function ReporteInventarioSeccion({
  equipos,
  equipoId,
  onEquipoChange,
}: {
  equipos: EquipoOpcion[]
  equipoId: number | null
  onEquipoChange: (id: number | null) => void
}) {
  // Documento elegido: por defecto Inventario (RF-8). Una única consulta
  // JSON, la del documento elegido; no hay segunda fuente de verdad.
  const [documento, setDocumento] = useState<ReporteUnidadTipo>('inventario')

  // RF-12: época de la selección (Unidad + Documento). Cada cambio la
  // incrementa; solo se muestra el feedback de la exportación iniciada en la
  // época vigente. `reiniciar()` es no-op mientras hay una descarga en curso,
  // así que la época es la que impide que un resultado viejo se cuele bajo la
  // nueva selección.
  const [revision, setRevision] = useState(0)
  const [revisionExport, setRevisionExport] = useState(0)

  const reporte = useReporteUnidad(documento, equipoId)
  const exportacion = useExportarReporteUnidad(documento)

  const lineas = reporte.data?.lineas ?? []

  // Descarga iniciada con otra selección que aún no termina: ni su spinner ni
  // su feedback pertenecen a la selección visible.
  const descargaAjena = exportacion.isPending && revisionExport !== revision
  const loadingExport = exportacion.isPending && revisionExport === revision
  const statusVisible =
    revisionExport === revision ? exportacion.status : { estado: 'idle' as const }

  // Motivo único del documento elegido: gobierna `disabled` y
  // `aria-describedby` del único botón (RF-10). Mientras termina una descarga
  // ajena el botón queda bloqueado con un motivo transitorio (RF-12).
  const motivo = descargaAjena
    ? MOTIVO_DESCARGA_ANTERIOR
    : equipoId === null
      ? MOTIVO_SIN_UNIDAD
      : motivoLista(reporte, MOTIVOS[documento])

  const exportar = () => {
    if (equipoId === null) return
    // La exportación pertenece a la selección vigente desde este instante.
    setRevisionExport(revision)
    exportacion.exportar(equipoId)
  }

  // RF-12: cambiar de Documento invalida el feedback de exportación anterior.
  const cambiarDocumento = (tipo: ReporteUnidadTipo) => {
    setRevision((r) => r + 1)
    exportacion.reiniciar()
    setDocumento(tipo)
  }

  return (
    <ReporteSubseccion
      idPrefix={ID_PREFIX}
      descripcion="Inventario actual y Referencia semanal de la Unidad. Selecciona una Unidad para ver su inventario y exportar el documento elegido."
      equipos={equipos}
      equipoId={equipoId}
      desde=""
      hasta=""
      mostrarFechas={false}
      textoUnidadVacia="Selecciona una Unidad"
      onEquipoChange={(id) => {
        // RF-12: el feedback de la exportación anterior no sobrevive al
        // cambio de Unidad.
        setRevision((r) => r + 1)
        exportacion.reiniciar()
        onEquipoChange(id)
      }}
      onDesdeChange={() => undefined}
      onHastaChange={() => undefined}
      acciones={
        <>
          <ReporteDocumentoSelector
            idPrefix={ID_PREFIX}
            valor={documento}
            onChange={cambiarDocumento}
          />
          <ReporteUnidadExportButtons
            tipo={documento}
            onExport={exportar}
            disabled={motivo !== undefined}
            loading={loadingExport}
            describedBy={motivo !== undefined ? ID_MOTIVO : undefined}
          />
        </>
      }
      exportDisabledReason={motivo}
    >
      {equipoId === null && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-500">
            Selecciona una Unidad para ver su inventario.
          </p>
        </div>
      )}

      {equipoId !== null && reporte.isLoading && (
        <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
          <p className="text-slate-500">Cargando reporte...</p>
        </div>
      )}

      {equipoId !== null && reporte.isError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <p className="text-red-700">{MENSAJE_ERROR_LECTURA[documento]}</p>
          <p className="mt-1 text-sm text-red-600">
            {errorMessage(reporte.error)}
          </p>
        </div>
      )}

      {equipoId !== null && reporte.isSuccess && (
        <>
          {documento === 'referencia' && lineas.length === 0 ? (
            // RF-11: Referencia vacía no ofrece descarga ni usa el mensaje
            // genérico de tabla vacía de Inventario.
            <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
              <p className="text-slate-500">{MOTIVO_REF_VACIA}</p>
            </div>
          ) : (
            <ReporteInventarioTable lineas={lineas} />
          )}
        </>
      )}

      <ReporteUnidadExportFeedback status={statusVisible} />
    </ReporteSubseccion>
  )
}
