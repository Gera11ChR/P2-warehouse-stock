import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { mensajeErrorApi as errorMessage } from '../utils/errorMensaje'
import { BookOpen, Plus, Pencil, Trash2 } from 'lucide-react'
import {
  listEquipos,
  createEquipo,
  updateEquipo,
  deleteEquipo,
} from '../services/equipos'
import type {
  EquipoCreatePayload,
  EquipoUpdatePayload,
} from '../services/equipos'
import { useEquipoInventario } from '../hooks/useEquipoInventario'
import { useCategorias } from '../hooks/useCategorias'
import { useUms } from '../hooks/useUms'
import { usePatchConfigLocal } from '../hooks/usePatchConfigLocal'
import EquipoInventoryTable from '../components/EquipoInventoryTable'
import EquipoForm from '../components/EquipoForm'
import ConfigLocalForm from '../components/ConfigLocalForm'
import SeguimientoPanel from '../components/SeguimientoPanel'
import ActividadesPanel from '../components/ActividadesPanel'
import ReferenciaPanel from '../components/ReferenciaPanel'
import Modal from '../components/Modal'
import ConfirmDialog from '../components/ConfirmDialog'
import { useToast } from '../hooks/useToasts'
import { useElevacion } from '../hooks/useElevacion'
import { esElevacionCancelada } from '../utils/elevacion'
import type { Equipo, InventarioEquipoRow } from '../types'
import UnidadConsultaDetalle from '../components/UnidadConsultaDetalle'
import { CONSULTA_OPCIONES, type ConsultaVista } from '../utils/consultaUnidad'
import { useAuth } from '../auth/useAuth'

const TABS = [
  { value: 'consulta', label: 'Inventario' },
  { value: 'configuracion', label: 'Configuración' },
  { value: 'consumo', label: 'Consumo' },
  { value: 'actividades', label: 'Actividades' },
] as const

type TabValue = (typeof TABS)[number]['value']

export default function InventarioPorEquipos() {
  const { pushToast, pushError } = useToast()
  // Eliminar una Unidad exige elevación TOTP (REQ-STEP-002): 403
  // MFA_REQUIRED → verificación → UN reintento; cancelar no reenvía.
  const { ejecutar, dialogo, elevando } = useElevacion()
  const queryClient = useQueryClient()
  const { user } = useAuth()
  // T31-F1: representación del permiso efectivo del servidor, nunca del nombre de rol.
  const puedeAdministrar = user?.permissions.includes('unidades.admin') ?? false
  const puedeConfigurar = user?.permissions.includes('unidad_config.write') ?? false
  const puedeEditarReferencia = user?.permissions.includes('referencia.write') ?? false
  const puedeVerConfiguracion = puedeConfigurar || puedeEditarReferencia

  const [selectedEquipoId, setSelectedEquipoId] = useState<number | null>(null)
  const [formMode, setFormMode] = useState<'create' | 'edit' | null>(null)
  const [equipoToEdit, setEquipoToEdit] = useState<Equipo | null>(null)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [equipoToDelete, setEquipoToDelete] = useState<Equipo | null>(null)

  // Pestañas del área de inventario: consulta / configuración / consumo /
  // actividades.
  const [tabSeleccionada, setTab] = useState<TabValue>('consulta')
  const tab = tabSeleccionada === 'configuracion' && !puedeVerConfiguracion
    ? 'consulta' : tabSeleccionada
  const [configMaterial, setConfigMaterial] =
    useState<InventarioEquipoRow | null>(null)
  // Referencia de materiales (Etapa 3, REQ-REF-001): el botón alterna el panel
  // en Consulta y Configuración; el panel se remonta por (Unidad, subsección).
  const [referenciaAbierta, setReferenciaAbierta] = useState(false)

  // Vista de Consulta (REQ-UNI-010/011/014): la opción elegida pertenece a
  // la unidad con la que se eligió; al cambiar de unidad vuelve sola a
  // "Inventario Unidad" (sin efectos ni estado obsoleto).
  const [consultaSel, setConsultaSel] = useState<{
    equipoId: number | null
    vista: ConsultaVista
  }>({ equipoId: null, vista: 'inventario' })

  // ============================================================================
  // QUERIES
  // ============================================================================

  const {
    data: equipos = [],
    isLoading: equiposLoading,
    isError: equiposError,
  } = useQuery({
    queryKey: ['equipos'],
    queryFn: listEquipos,
  })

  // Compute effective equipo_id: use selected or default to first active
  const effectiveEquipoId = useMemo(() => {
    if (selectedEquipoId !== null) {
      return selectedEquipoId
    }
    const first = equipos.find((e) => e.is_active)
    return first?.equipo_id ?? null
  }, [selectedEquipoId, equipos])

  const {
    data: inventarioRows = [],
    isLoading: inventarioLoading,
    isError: inventarioError,
    error: inventarioErrorObj,
  } = useEquipoInventario(effectiveEquipoId)

  const consultaVista: ConsultaVista =
    consultaSel.equipoId === effectiveEquipoId
      ? consultaSel.vista
      : 'inventario'
  // Inventario visible: Consulta en su vista por defecto, o Configuración.
  const mostrarInventario = tab === 'configuracion' || consultaVista === 'inventario'
  const unidadSeleccionada = equipos.find(
    (e) => e.equipo_id === effectiveEquipoId,
  )

  // Catálogos para el formulario de configuración local (FASE 7).
  const { data: categorias = [] } = useCategorias()
  const { data: ums = [] } = useUms()

  // ============================================================================
  // MUTATIONS
  // ============================================================================

  const createMut = useMutation({
    mutationFn: createEquipo,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['equipos'] })
      pushToast('Unidad creada')
      setFormMode(null)
    },
    onError: (error) => pushError(errorMessage(error)),
  })

  const updateMut = useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: number
      payload: EquipoUpdatePayload
    }) => updateEquipo(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['equipos'] })
      queryClient.invalidateQueries({ queryKey: ['equipo', effectiveEquipoId] })
      pushToast('Unidad modificada')
      setFormMode(null)
      setEquipoToEdit(null)
    },
    onError: (error) => pushError(errorMessage(error)),
  })

  const deleteMut = useMutation({
    mutationFn: (equipoId: number) => ejecutar(() => deleteEquipo(equipoId)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['equipos'] })
      pushToast('Unidad eliminada')
      setDeleteOpen(false)
      setEquipoToDelete(null)
      // Si eliminamos el equipo actualmente seleccionado, limpiar la selección
      if (equipoToDelete?.equipo_id === selectedEquipoId) {
        setSelectedEquipoId(null)
      }
    },
    onError: (error) => {
      if (!esElevacionCancelada(error)) pushError(errorMessage(error))
    },
  })

  const patchConfigLocalMut = usePatchConfigLocal(effectiveEquipoId ?? 0)

  const handleSubmitEquipo = async (
    payload: EquipoCreatePayload | EquipoUpdatePayload,
  ) => {
    if (!puedeAdministrar) return
    if (formMode === 'create') {
      createMut.mutate(payload as EquipoCreatePayload)
    } else if (equipoToEdit) {
      updateMut.mutate({ id: equipoToEdit.equipo_id, payload })
    }
  }

  const handleDelete = () => {
    if (!puedeAdministrar) return
    if (equipoToDelete) {
      deleteMut.mutate(equipoToDelete.equipo_id)
    }
  }

  const handleEditEquipo = (equipo: Equipo) => {
    setEquipoToEdit(equipo)
    setFormMode('edit')
  }

  const handleDeleteEquipo = (equipo: Equipo) => {
    setEquipoToDelete(equipo)
    setDeleteOpen(true)
  }

  // ============================================================================
  // RENDER
  // ============================================================================

  return (
    <div className="space-y-4">
      {/* Header con acciones */}
      <div className="flex items-center justify-between max-md:flex-wrap max-md:gap-2">
        <h2 className="text-2xl font-semibold text-slate-800 max-md:min-w-0 max-md:wrap-break-word">
          Inventario por Unidad
        </h2>
        {puedeAdministrar && <button
          type="button"
          onClick={() => setFormMode('create')}
          className="tap flex items-center gap-1 rounded-md bg-green-600 px-3 py-2 text-sm font-medium text-white hover:bg-green-700"
        >
          <Plus className="h-4 w-4" /> Crear Unidad
        </button>}
      </div>

      {/* Selector de equipo */}
      <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex items-center justify-between max-md:flex-wrap max-md:gap-2">
          <div className="flex-1 max-md:min-w-0 max-md:basis-full">
            <label
              htmlFor="seleccionar-unidad"
              className="block text-sm font-medium text-slate-700"
            >
              Seleccionar Unidad
            </label>
            {equiposLoading && (
              <p className="mt-1 text-sm text-slate-500">Cargando unidades...</p>
            )}
            {equiposError && (
              <p className="mt-1 text-sm text-red-600">
                No se pudieron cargar las unidades
              </p>
            )}
            {!equiposLoading && !equiposError && (
              <select
                id="seleccionar-unidad"
                value={effectiveEquipoId ?? ''}
                onChange={(e) =>
                  setSelectedEquipoId(
                    e.target.value === '' ? null : Number(e.target.value),
                  )
                }
                className="mt-1 w-full max-w-md rounded-md border border-slate-300 px-3 py-2 text-sm font-medium"
              >
                <option value="">— Seleccione una unidad —</option>
                {equipos
                  .filter((e) => e.is_active)
                  .map((e) => (
                    <option key={e.equipo_id} value={e.equipo_id}>
                      {e.nombre} ({e.integrantes.length}{' '}
                      {e.integrantes.length === 1 ? 'integrante' : 'integrantes'})
                    </option>
                  ))}
              </select>
            )}
          </div>
          {puedeAdministrar && effectiveEquipoId !== null && (
            <div className="flex gap-2 max-md:w-full max-md:flex-wrap">
              <button
                type="button"
                onClick={() => {
                  const equipo = equipos.find(
                    (e) => e.equipo_id === effectiveEquipoId,
                  )
                  if (equipo) handleEditEquipo(equipo)
                }}
                className="tap flex items-center gap-1 rounded-md bg-yellow-500 px-3 py-2 text-sm font-medium text-white hover:bg-yellow-600 max-md:flex-1 max-md:justify-center"
              >
                <Pencil className="h-4 w-4" /> Modificar
              </button>
              <button
                type="button"
                onClick={() => {
                  const equipo = equipos.find(
                    (e) => e.equipo_id === effectiveEquipoId,
                  )
                  if (equipo) handleDeleteEquipo(equipo)
                }}
                className="tap flex items-center gap-1 rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700 max-md:flex-1 max-md:justify-center"
              >
                <Trash2 className="h-4 w-4" /> Eliminar
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Tabs del área de inventario */}
      <div className="flex flex-wrap gap-2">
        {TABS.filter(({ value }) => value !== 'configuracion' || puedeVerConfiguracion).map(({ value, label }) => (
          <button
            key={value}
            type="button"
            onClick={() => setTab(value)}
            className={`tap rounded-md px-4 py-2 text-sm font-medium ${
              tab === value
                ? 'bg-blue-600 text-white'
                : 'border border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Referencia de materiales (REQ-REF-001): solo Consulta y Configuración */}
      {(tab === 'consulta' || tab === 'configuracion') &&
        effectiveEquipoId !== null && (
          <>
            <div className="flex justify-end">
              <button
                type="button"
                onClick={() => setReferenciaAbierta((abierta) => !abierta)}
                aria-expanded={referenciaAbierta}
                aria-controls="referencia-panel"
                className="tap flex items-center gap-1 rounded-md border border-indigo-300 bg-indigo-50 px-3 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-100"
              >
                <BookOpen className="h-4 w-4" aria-hidden="true" /> Referencia
              </button>
            </div>
            {referenciaAbierta && (
              <ReferenciaPanel
                key={`${effectiveEquipoId}-${tab}`}
                id="referencia-panel"
                equipoId={effectiveEquipoId}
                equipoNombre={unidadSeleccionada?.nombre}
                modo={tab === 'configuracion' && puedeEditarReferencia ? 'configuracion' : 'consulta'}
              />
            )}
          </>
        )}

      {/* Consulta (solo lectura) / Configuración (acciones) */}
      {(tab === 'consulta' || tab === 'configuracion') && (
        <div>
          {effectiveEquipoId === null && (
            <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
              <p className="text-slate-500">
                Seleccione una unidad para ver su inventario
              </p>
            </div>
          )}

          {tab === 'consulta' && effectiveEquipoId !== null && (
            <div className="mb-3">
              <label
                htmlFor="consulta-vista"
                className="block text-sm font-medium text-slate-700"
              >
                Vista de inventario
              </label>
              <select
                id="consulta-vista"
                value={consultaVista}
                onChange={(e) =>
                  setConsultaSel({
                    equipoId: effectiveEquipoId,
                    vista: e.target.value as ConsultaVista,
                  })
                }
                className="mt-1 w-full max-w-xs rounded-md border border-slate-300 px-3 py-2 text-sm"
              >
                {CONSULTA_OPCIONES.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </div>
          )}

          {tab === 'consulta' &&
            effectiveEquipoId !== null &&
            consultaVista !== 'inventario' && (
              <UnidadConsultaDetalle
                vista={consultaVista}
                unidad={unidadSeleccionada}
              />
            )}

          {mostrarInventario && effectiveEquipoId !== null && inventarioLoading && (
            <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
              <p className="text-slate-500">Cargando inventario...</p>
            </div>
          )}

          {mostrarInventario && effectiveEquipoId !== null && inventarioError && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-6 text-center">
              <p className="text-red-700">
                No se pudo obtener el inventario de la unidad
              </p>
              <p className="mt-1 text-sm text-red-600">
                {errorMessage(inventarioErrorObj)}
              </p>
            </div>
          )}

          {effectiveEquipoId !== null &&
            !inventarioLoading &&
            !inventarioError &&
            tab === 'consulta' &&
            consultaVista === 'inventario' && (
              <>
                <EquipoInventoryTable rows={inventarioRows} />
                <p className="mt-2 text-xs text-slate-500">
                  Mostrando {inventarioRows.length} materiales (inventario
                  autónomo: solo materiales con stock real)
                </p>
              </>
            )}

          {effectiveEquipoId !== null &&
            !inventarioLoading &&
            !inventarioError &&
            tab === 'configuracion' && (
              <EquipoInventoryTable
                rows={inventarioRows}
                onConfigurar={puedeConfigurar ? setConfigMaterial : undefined}
              />
            )}
        </div>
      )}

      {/* Consumo — cierre directo con folio (S03) */}
      {tab === 'consumo' &&
        (effectiveEquipoId === null ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
            <p className="text-slate-500">Seleccione una unidad</p>
          </div>
        ) : (
          <SeguimientoPanel
            equipoId={effectiveEquipoId}
            equipoNombre={
              equipos.find((e) => e.equipo_id === effectiveEquipoId)?.nombre
            }
          />
        ))}

      {/* Actividades — registro documental de la jornada (0029) */}
      {tab === 'actividades' &&
        (effectiveEquipoId === null ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-center">
            <p className="text-slate-500">Seleccione una unidad</p>
          </div>
        ) : (
          <ActividadesPanel
            equipoId={effectiveEquipoId}
            equipoNombre={
              equipos.find((e) => e.equipo_id === effectiveEquipoId)?.nombre
            }
          />
        ))}

      {/* Modal CRUD de equipos */}
      <Modal
        open={puedeAdministrar && formMode !== null}
        title={formMode === 'create' ? 'Crear Unidad' : 'Modificar Unidad'}
        onClose={() => {
          setFormMode(null)
          setEquipoToEdit(null)
        }}
      >
        <EquipoForm
          mode={formMode ?? 'create'}
          initial={equipoToEdit ?? undefined}
          onSubmit={handleSubmitEquipo}
          onCancel={() => {
            setFormMode(null)
            setEquipoToEdit(null)
          }}
        />
      </Modal>

      {/* Confirmación de eliminación */}
      <ConfirmDialog
        open={puedeAdministrar && deleteOpen && !elevando}
        title="Eliminar Unidad"
        message={`¿Seguro que deseas eliminar la unidad "${equipoToDelete?.nombre ?? ''}"? Esta acción marcará la unidad como inactiva.`}
        onConfirm={handleDelete}
        onCancel={() => {
          setDeleteOpen(false)
          setEquipoToDelete(null)
        }}
      />
      {dialogo}

      {/* Modal de configuración local del material (FASE 7) */}
      <Modal
        open={puedeConfigurar && configMaterial !== null}
        title="Configuración local del material"
        onClose={() => setConfigMaterial(null)}
      >
        {puedeConfigurar && configMaterial && (
          <ConfigLocalForm
            material={configMaterial}
            categorias={categorias}
            ums={ums}
            onSubmit={(payload) =>
              patchConfigLocalMut.mutate(
                { materialId: configMaterial.material_id, payload },
                {
                  onSuccess: () => {
                    pushToast('Configuración local actualizada')
                    setConfigMaterial(null)
                  },
                  onError: (err) => pushError(errorMessage(err)),
                },
              )
            }
            onCancel={() => setConfigMaterial(null)}
          />
        )}
      </Modal>
    </div>
  )
}
