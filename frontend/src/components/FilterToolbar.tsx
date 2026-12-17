import { Plus, Pencil, Trash2 } from 'lucide-react'

export interface FilterState {
  buscar: string
  categoria: string
  um: string
  almacen: string
}

interface FilterToolbarProps {
  filters: FilterState
  onChange: (filters: FilterState) => void
  categorias: string[]
  unidades: string[]
  almacenes: { id: string; name: string }[]
  selectedAlmacen?: number | null
  onAlmacenChange?: (id: number) => void
  onAgregar: () => void
  onModificar: () => void
  onEliminar: () => void
}

export default function FilterToolbar({
  filters,
  onChange,
  categorias,
  unidades,
  almacenes,
  selectedAlmacen,
  onAlmacenChange,
  onAgregar,
  onModificar,
  onEliminar,
}: FilterToolbarProps) {
  const set = (key: keyof FilterState, value: string) =>
    onChange({ ...filters, [key]: value })

  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3 shadow-sm">
      <input
        type="text"
        value={filters.buscar}
        onChange={(event) => set('buscar', event.target.value)}
        placeholder="Buscar"
        className="tap rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none max-md:w-full max-md:max-w-full max-md:min-w-0"
      />
      <select
        value={filters.categoria}
        onChange={(event) => set('categoria', event.target.value)}
        className="tap rounded-md border border-slate-300 px-3 py-2 text-sm max-md:w-full max-md:max-w-full max-md:min-w-0"
      >
        <option value="">Categoría</option>
        {categorias.map((c) => (
          <option key={c} value={c}>
            {c}
          </option>
        ))}
      </select>
      <select
        value={filters.um}
        onChange={(event) => set('um', event.target.value)}
        className="tap rounded-md border border-slate-300 px-3 py-2 text-sm max-md:w-full max-md:max-w-full max-md:min-w-0"
      >
        <option value="">U.M.</option>
        {unidades.map((u) => (
          <option key={u} value={u}>
            {u}
          </option>
        ))}
      </select>

      {onAlmacenChange && (
        <select
          value={selectedAlmacen ?? ''}
          onChange={(event) =>
            onAlmacenChange(
              event.target.value === '' ? 0 : Number(event.target.value),
            )
          }
          className="tap rounded-md border border-slate-300 px-3 py-2 text-sm font-medium max-md:w-full max-md:max-w-full max-md:min-w-0"
        >
          <option value="">— Almacén —</option>
          {almacenes.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      )}

      <div className="ml-auto flex items-center gap-2 max-md:ml-0 max-md:w-full max-md:flex-wrap">
        <button
          type="button"
          onClick={onAgregar}
          className="tap flex items-center gap-1 rounded-md bg-green-600 px-3 py-2 text-sm font-medium text-white hover:bg-green-700 max-md:flex-1 max-md:justify-center"
        >
          <Plus className="h-4 w-4" /> Agregar
        </button>
        <button
          type="button"
          onClick={onModificar}
          className="tap flex items-center gap-1 rounded-md bg-yellow-500 px-3 py-2 text-sm font-medium text-white hover:bg-yellow-600 max-md:flex-1 max-md:justify-center"
        >
          <Pencil className="h-4 w-4" /> Modificar
        </button>
        <button
          type="button"
          onClick={onEliminar}
          className="tap flex items-center gap-1 rounded-md bg-red-600 px-3 py-2 text-sm font-medium text-white hover:bg-red-700 max-md:flex-1 max-md:justify-center"
        >
          <Trash2 className="h-4 w-4" /> Eliminar
        </button>
      </div>
    </div>
  )
}
