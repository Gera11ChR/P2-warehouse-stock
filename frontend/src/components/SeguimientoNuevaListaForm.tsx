import { useState } from 'react'
import type { FormEvent } from 'react'
import { Loader2, Plus, Trash2 } from 'lucide-react'
import { consumoDirectoSchema } from '../schemas/consumo'
import {
  calcularAgregarTodo,
  mensajeAgregarTodo,
} from '../utils/agregarTodo'
import type {
  AgregarTodoResultado,
  SeguimientoLinea,
} from '../utils/agregarTodo'
import { generarClaveIdempotencia } from '../utils/operadorPayload'
import type { ConsumoDirectoPayload, InventarioEquipoRow } from '../types'

// ============================================================================
// FORMULARIO — CONSUMO DIRECTO DE LA UNIDAD (S03, REQ-CUI-002)
//
// Editor de líneas (carrito temporal, SOLO UX): cada línea es
// material_id + cantidad_consumida. El `max` por línea es una GUARDIA DE
// PRESENTACIÓN (stock_actual > 0 del inventario de la unidad); la autoridad
// del contrato sigue siendo el backend (validación Pydantic + PostgreSQL).
// El formulario NUNCA descuenta stock: captura la intención y la valida con
// `consumoDirectoSchema` (mín. 1 línea, positivos, sin duplicados). Un único
// paso: «Cerrar consumo» entrega el payload al padre, que pide confirmación y
// envía UNA solicitud POST /equipos/{id}/consumos (no existe «Crear Seguimiento»).
//
// "+ Agregar todo": precarga LOCALMENTE, sin red, un renglón por cada material
// con stock que falte en el borrador, con la cantidad EN BLANCO (el operador
// captura lo consumido; nunca se precarga el stock).
//
// Clave de idempotencia: UNA por borrador (`crypto.randomUUID` vía
// `generarClaveIdempotencia`). Se regenera con CUALQUIER edición real del
// borrador (otro borrador = otra intención; un «Agregar todo» sin efecto no
// cuenta como edición) y se conserva al reintentar el mismo envío
// (red caída, doble clic) para que el backend no duplique el cierre. Tras un
// éxito el padre remonta el formulario (borrador y clave nuevos).
//
// Contrato de props:
//   { materiales, onSubmit, onCancel,
//     editable?, isLoading?, onAgregarTodo?, titulo? }
//  - editable (def. true): false → todo el formulario deshabilitado.
//  - isLoading: el inventario se está refrescando; bloquea "Agregar todo"
//    para no precargar con stock obsoleto.
//  - onAgregarTodo: callback informativo tras la precarga local.
// ============================================================================

interface SeguimientoNuevaListaFormProps {
  materiales: InventarioEquipoRow[]
  onSubmit: (payload: ConsumoDirectoPayload) => void
  onCancel: () => void
  titulo?: string
  editable?: boolean
  isLoading?: boolean
  onAgregarTodo?: (resultado: AgregarTodoResultado) => void
}

export default function SeguimientoNuevaListaForm({
  materiales,
  onSubmit,
  onCancel,
  titulo = 'Consumo de la unidad',
  editable = true,
  isLoading = false,
  onAgregarTodo,
}: SeguimientoNuevaListaFormProps) {
  const [lineas, setLineas] = useState<SeguimientoLinea[]>([])
  const [observaciones, setObservaciones] = useState('')
  const [errores, setErrores] = useState<string[]>([])
  const [aviso, setAviso] = useState<string | null>(null)
  const [clave, setClave] = useState(() => generarClaveIdempotencia('consumo'))

  // Cualquier edición del borrador es otra intención: nueva clave.
  const borradorEditado = () => setClave(generarClaveIdempotencia('consumo'))

  // Solo materiales con stock real (REQ-DOMAIN-001/002: sin fantasmas).
  const materialesDisponibles = materiales.filter((m) => m.stock_actual > 0)

  const idsUsados = lineas
    .map((l) => l.materialId)
    .filter((id): id is number => id !== null)

  const stockDe = (materialId: number | null): number => {
    if (materialId === null) return 0
    return (
      materiales.find((m) => m.material_id === materialId)?.stock_actual ?? 0
    )
  }

  const sinStock = materialesDisponibles.length === 0
  const agregarTodoBloqueo: string | null = !editable
    ? 'La lista ya no admite cambios.'
    : sinStock
      ? 'La unidad no tiene materiales con stock.'
      : isLoading
        ? 'Actualizando el inventario de la unidad…'
        : null

  const handleAgregarTodo = () => {
    if (agregarTodoBloqueo !== null) return
    const resultado = calcularAgregarTodo(lineas, materiales)
    setLineas(resultado.lineas)
    // Solo un borrador distinto es otra intención: si no hubo nada nuevo que
    // agregar (ni filas vacías que descartar) la clave se conserva, para que
    // reintentar un cierre cuya respuesta se perdió siga siendo idempotente.
    const cambio =
      resultado.lineas.length !== lineas.length ||
      resultado.lineas.some(
        (l, i) =>
          l.materialId !== lineas[i].materialId ||
          l.cantidad !== lineas[i].cantidad,
      )
    if (cambio) borradorEditado()
    setErrores([])
    setAviso(mensajeAgregarTodo(resultado))
    onAgregarTodo?.(resultado)
  }

  const handleAgregarLinea = () => {
    setLineas([...lineas, { materialId: null, cantidad: '1' }])
    borradorEditado()
    setErrores([])
    setAviso(null)
  }

  const handleQuitarLinea = (index: number) => {
    setLineas(lineas.filter((_, i) => i !== index))
    borradorEditado()
    setErrores([])
    setAviso(null)
  }

  const handleCambiarLinea = (
    index: number,
    cambios: Partial<SeguimientoLinea>,
  ) => {
    setLineas(
      lineas.map((linea, i) => (i === index ? { ...linea, ...cambios } : linea)),
    )
    borradorEditado()
    setErrores([])
    setAviso(null)
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()

    // Guardia de presentación por línea: la cantidad nunca excede el stock
    // disponible del material (el backend revalida el contrato).
    for (const linea of lineas) {
      if (linea.materialId === null) continue
      const cantidad = Number(linea.cantidad)
      if (Number.isFinite(cantidad) && cantidad > stockDe(linea.materialId)) {
        setErrores([
          `La cantidad excede el stock disponible del material seleccionado (${stockDe(linea.materialId)}).`,
        ])
        return
      }
    }

    const payload: ConsumoDirectoPayload = {
      items: lineas.map((linea) => ({
        material_id: linea.materialId ?? 0,
        cantidad_consumida: Number(linea.cantidad) || 0,
      })),
      clave_idempotencia: clave,
    }
    if (observaciones.trim() !== '') {
      payload.observaciones = observaciones.trim()
    }

    const resultado = consumoDirectoSchema.safeParse(payload)
    if (!resultado.success) {
      const mensajes: string[] = []
      for (const issue of resultado.error.issues) {
        if (issue.message.includes('duplicado')) {
          mensajes.push(issue.message)
        } else if (
          issue.path.length === 1 &&
          issue.path[0] === 'items' &&
          issue.code === 'too_small'
        ) {
          mensajes.push('Agregue al menos una línea al consumo.')
        } else if (issue.path[2] === 'material_id') {
          mensajes.push('Seleccione un material válido para cada línea.')
        } else if (issue.path[2] === 'cantidad_consumida') {
          mensajes.push(
            'La cantidad debe ser un número mayor que 0, con máximo 3 decimales, en cada línea.',
          )
        } else {
          mensajes.push(issue.message)
        }
      }
      setErrores(mensajes)
      return
    }

    setErrores([])
    onSubmit(resultado.data)
  }

  const cabecera = (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h3 className="text-base font-semibold text-slate-800">{titulo}</h3>
      <button
        type="button"
        onClick={handleAgregarTodo}
        disabled={agregarTodoBloqueo !== null}
        aria-busy={isLoading}
        aria-describedby="seguimiento-agregar-todo-ayuda"
        title={agregarTodoBloqueo ?? undefined}
        className="tap flex items-center gap-1 rounded-md border border-green-600 px-3 py-1.5 text-sm font-medium text-green-700 hover:bg-green-50 disabled:cursor-not-allowed disabled:opacity-50"
      >
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : (
          <Plus className="h-4 w-4" aria-hidden="true" />
        )}{' '}
        Agregar todo
      </button>
      <span id="seguimiento-agregar-todo-ayuda" className="sr-only">
        {agregarTodoBloqueo
          ? `Agregar todo no está disponible. ${agregarTodoBloqueo}`
          : 'Carga en la lista los materiales con stock de la unidad, con la cantidad en blanco, sin duplicar los ya agregados.'}
      </span>
    </div>
  )

  if (sinStock) {
    return (
      <div className="space-y-4">
        {cabecera}
        <div className="rounded-md border border-slate-200 bg-slate-50 p-4 text-center">
          <p className="text-sm text-slate-600">
            La unidad no tiene materiales con stock.
          </p>
        </div>
        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="tap rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
          >
            Cancelar
          </button>
        </div>
      </div>
    )
  }

  return (
    <form onSubmit={handleSubmit} noValidate>
      <fieldset
        disabled={!editable}
        className="m-0 min-w-0 space-y-4 border-0 p-0"
      >
        {cabecera}
        {!editable && agregarTodoBloqueo && (
          <p className="text-xs text-slate-500">{agregarTodoBloqueo}</p>
        )}
        <div className="space-y-2 border-t border-slate-200 pt-3">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Materiales consumidos
            </label>
            <span className="text-xs text-slate-500">
              Líneas: {lineas.length}
            </span>
          </div>

          {lineas.length === 0 && (
            <p className="text-xs text-slate-500">
              No hay líneas agregadas. Agregue líneas una a una o use «Agregar
              todo» para cargar los materiales con stock de la unidad (cantidad
              en blanco).
            </p>
          )}

          {/* Región viva: anuncia el resultado de "Agregar todo" (idempotente). */}
          <div role="status" aria-live="polite">
            {aviso && (
              <p className="rounded-md border border-green-200 bg-green-50 p-2 text-xs font-medium text-green-800">
                {aviso}
              </p>
            )}
          </div>

          {lineas.map((linea, index) => {
            const cantidadNum = Number(linea.cantidad)
            const stockLinea = stockDe(linea.materialId)
            const excede =
              linea.materialId !== null &&
              Number.isFinite(cantidadNum) &&
              cantidadNum > stockLinea
            return (
              <div
                key={index}
                className="flex items-end gap-2 rounded-md border border-slate-200 bg-slate-50 p-3 max-md:flex-wrap"
              >
                <div className="flex-1 max-md:w-full max-md:min-w-0 max-md:flex-none">
                  <label
                    htmlFor={`seguimiento-material-${index}`}
                    className="text-xs font-semibold uppercase tracking-wide text-slate-400"
                  >
                    Material
                  </label>
                  <select
                    id={`seguimiento-material-${index}`}
                    value={linea.materialId ?? ''}
                    onChange={(event) =>
                      handleCambiarLinea(index, {
                        materialId:
                          event.target.value === ''
                            ? null
                            : Number(event.target.value),
                      })
                    }
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm max-md:max-w-full max-md:min-w-0"
                  >
                    <option value="">— Seleccione material —</option>
                    {materialesDisponibles.map((m) => (
                      <option
                        key={m.material_id}
                        value={m.material_id}
                        disabled={idsUsados.includes(m.material_id)}
                      >
                        {m.descripcion} ({m.stock_actual})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="w-32 max-md:max-w-full max-md:min-w-0">
                  <label
                    htmlFor={`seguimiento-cantidad-${index}`}
                    className="text-xs font-semibold uppercase tracking-wide text-slate-400"
                  >
                    Cantidad
                  </label>
                  <input
                    id={`seguimiento-cantidad-${index}`}
                    type="number"
                    min={0.001}
                    max={stockDe(linea.materialId)}
                    step={0.001}
                    inputMode="decimal"
                    value={linea.cantidad}
                    onChange={(event) =>
                      handleCambiarLinea(index, { cantidad: event.target.value })
                    }
                    className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                  />
                  {excede && (
                    <p className="mt-1 text-xs font-medium text-red-600 max-md:wrap-anywhere">
                      Máx. {stockLinea}
                    </p>
                  )}
                </div>

                <button
                  type="button"
                  onClick={() => handleQuitarLinea(index)}
                  className="tap max-md:inline-grid max-md:place-items-center rounded-md border border-slate-300 p-2 text-red-600 hover:bg-red-50 hover:text-red-800"
                  title="Quitar línea"
                  aria-label={`Quitar línea ${index + 1}`}
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            )
          })}

          <button
            type="button"
            onClick={handleAgregarLinea}
            className="tap flex items-center gap-1 rounded-md bg-green-600 px-3 py-2 text-sm font-medium text-white hover:bg-green-700"
          >
            <Plus className="h-4 w-4" /> Agregar línea
          </button>
        </div>

        <div>
          <label
            htmlFor="seguimiento-observaciones"
            className="text-xs font-semibold uppercase tracking-wide text-slate-400"
          >
            Observaciones (opcional)
          </label>
          <textarea
            id="seguimiento-observaciones"
            value={observaciones}
            onChange={(event) => {
              setObservaciones(event.target.value)
              borradorEditado()
            }}
            maxLength={2000}
            rows={2}
            placeholder="Ej. Consumo de obra en Zona Norte"
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
        </div>

        {errores.length > 0 && (
          <div className="space-y-1 rounded-md border border-red-200 bg-red-50 p-3">
            {errores.map((mensaje, index) => (
              <p
                key={index}
                className="text-xs font-medium text-red-600"
                role="alert"
              >
                {mensaje}
              </p>
            ))}
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <button
            type="button"
            onClick={onCancel}
            className="tap rounded-md border border-slate-300 px-4 py-2 text-sm font-medium text-slate-600 hover:bg-slate-50"
          >
            Cancelar
          </button>
          <button
            type="submit"
            className="tap rounded-md bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700"
          >
            Cerrar consumo
          </button>
        </div>
      </fieldset>
    </form>
  )
}
