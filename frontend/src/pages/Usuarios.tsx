import { useMemo, useState } from 'react'
import { Plus } from 'lucide-react'
import ConfirmDialog from '../components/ConfirmDialog'
import UsuarioFormDialog from '../components/UsuarioFormDialog'
import { useAuth } from '../auth/useAuth'
import { etiquetaRol } from '../auth/navAccess'
import {
  useCrearUsuario,
  useEditarUsuario,
  useUsuarios,
} from '../hooks/useAdministracion'
import { useElevacion } from '../hooks/useElevacion'
import { useToast } from '../hooks/useToasts'
import type { UserCreatePayload, UserOut, UserUpdatePayload } from '../services/usuarios'
import { esElevacionCancelada } from '../utils/elevacion'
import { esAccesoDenegado, mensajeErrorAdmin } from '../utils/errorAdmin'

// T29 — Configuración → Usuarios (REQ-RBAC-007, REQ-UI-004/007). Todo el
// estado (lista, roles, Unidades, activo) procede del servidor; las
// mutaciones usan el `id` estable de la cuenta y exigen elevación TOTP.

const MSG_CANCELADA = 'Operación cancelada: no se verificó el código TOTP.'

export default function Usuarios() {
  const { user } = useAuth()
  const { pushToast, pushError } = useToast()
  const lista = useUsuarios()
  const crear = useCrearUsuario()
  const editar = useEditarUsuario()
  const { ejecutar, dialogo, elevando } = useElevacion()

  const [busqueda, setBusqueda] = useState('')
  const [estado, setEstado] = useState('todos')
  const [rol, setRol] = useState('todos')
  const [formAbierto, setFormAbierto] = useState(false)
  const [enEdicion, setEnEdicion] = useState<UserOut | null>(null)
  const [cambioEstado, setCambioEstado] = useState<UserOut | null>(null)

  const filtrados = useMemo(() => {
    const q = busqueda.trim().toLowerCase()
    return (lista.data ?? []).filter(
      (u) =>
        (q === '' ||
          u.login.toLowerCase().includes(q) ||
          u.display_name.toLowerCase().includes(q)) &&
        (estado === 'todos' || (estado === 'activos') === u.active) &&
        (rol === 'todos' || u.role === rol),
    )
  }, [lista.data, busqueda, estado, rol])

  const abrirAlta = () => {
    setEnEdicion(null)
    setFormAbierto(true)
  }
  const abrirEdicion = (u: UserOut) => {
    setEnEdicion(u)
    setFormAbierto(true)
  }
  const cerrarForm = () => setFormAbierto(false)

  const aplicar = async (operacion: () => Promise<unknown>): Promise<string | null> => {
    try {
      await ejecutar(operacion)
      return null
    } catch (error) {
      return esElevacionCancelada(error) ? MSG_CANCELADA : mensajeErrorAdmin(error)
    }
  }

  const onCrear = async (payload: UserCreatePayload) => {
    const error = await aplicar(() => crear.mutateAsync(payload))
    if (error === null) {
      pushToast('Usuario creado')
      cerrarForm()
    }
    return error
  }
  const onEditar = async (accountId: string, payload: UserUpdatePayload) => {
    const error = await aplicar(() => editar.mutateAsync({ accountId, payload }))
    if (error === null) {
      pushToast('Usuario actualizado')
      cerrarForm()
    }
    return error
  }

  const confirmarEstado = async () => {
    const objetivo = cambioEstado
    if (!objetivo) return
    const activar = !objetivo.active
    setCambioEstado(null)
    const error = await aplicar(() =>
      editar.mutateAsync({ accountId: objetivo.id, payload: { active: activar } }),
    )
    if (error === null) pushToast(activar ? 'Usuario activado' : 'Usuario desactivado')
    else pushError(error)
  }

  return (
    <section aria-labelledby="usuarios-titulo" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 id="usuarios-titulo" className="text-xl font-bold text-[#17243a]">Usuarios</h1>
          <p className="text-xs text-[#6b7b90]">
            Cuentas de su organización. Los cambios requieren verificación TOTP.
          </p>
        </div>
        <button
          type="button"
          onClick={abrirAlta}
          className="tap inline-flex items-center gap-2 rounded-[9px] bg-[#083D91] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#062E6F]"
        >
          <Plus aria-hidden="true" className="h-4 w-4" />
          Nuevo usuario
        </button>
      </div>

      <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-4 shadow-[0_2px_12px_#182e4d09]">
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-[12rem] flex-1 max-md:w-full max-md:min-w-0 max-md:flex-none">
            <label htmlFor="usr-buscar" className="mb-1 block text-xs font-[680] text-[#43546b]">Buscar</label>
            <input
              id="usr-buscar"
              value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)}
              placeholder="Usuario o nombre"
              className="w-full rounded-[10px] border border-[#d7e1ec] px-3 py-2 text-xs focus:outline-2 focus:outline-[#4e82d0] max-md:max-w-full max-md:min-w-0"
            />
          </div>
          <div className="max-md:w-full max-md:min-w-0">
            <label htmlFor="usr-filtro-rol" className="mb-1 block text-xs font-[680] text-[#43546b]">Rol</label>
            <select id="usr-filtro-rol" value={rol} onChange={(e) => setRol(e.target.value)} className="rounded-[10px] border border-[#d7e1ec] px-3 py-2 text-xs max-md:w-full max-md:max-w-full max-md:min-w-0">
              <option value="todos">Todos</option>
              {['OA', 'SZ', 'TC'].map((r) => <option key={r} value={r}>{etiquetaRol(r)}</option>)}
            </select>
          </div>
          <div className="max-md:w-full max-md:min-w-0">
            <label htmlFor="usr-filtro-estado" className="mb-1 block text-xs font-[680] text-[#43546b]">Estado</label>
            <select id="usr-filtro-estado" value={estado} onChange={(e) => setEstado(e.target.value)} className="rounded-[10px] border border-[#d7e1ec] px-3 py-2 text-xs max-md:w-full max-md:max-w-full max-md:min-w-0">
              <option value="todos">Todos</option>
              <option value="activos">Activos</option>
              <option value="inactivos">Inactivos</option>
            </select>
          </div>
        </div>

        {lista.isLoading && <p role="status" className="text-sm text-[#6b7b90]">Cargando usuarios…</p>}
        {lista.isError && (
          <div role="alert" className="space-y-2 text-sm text-[#992f39]">
            <p>
              {esAccesoDenegado(lista.error)
                ? 'Su cuenta no tiene acceso a la administración de usuarios.'
                : mensajeErrorAdmin(lista.error, 'No fue posible cargar los usuarios.')}
            </p>
            {!esAccesoDenegado(lista.error) && (
              <button type="button" onClick={() => void lista.refetch()} className="tap rounded-[9px] border border-[#d7e1ec] px-3 py-1.5 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa]">
                Reintentar
              </button>
            )}
          </div>
        )}
        {lista.isSuccess && lista.data.length === 0 && (
          <p className="text-sm text-[#6b7b90]">No hay usuarios registrados.</p>
        )}
        {lista.isSuccess && lista.data.length > 0 && filtrados.length === 0 && (
          <p className="text-sm text-[#6b7b90]">Ningún usuario coincide con los filtros.</p>
        )}
        {filtrados.length > 0 && (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">Usuarios de la organización</caption>
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[#6b7b90]">
                  <th scope="col" className="px-2 py-2">Usuario</th>
                  <th scope="col" className="px-2 py-2">Nombre</th>
                  <th scope="col" className="px-2 py-2">Rol</th>
                  <th scope="col" className="px-2 py-2">Estado</th>
                  <th scope="col" className="px-2 py-2">Unidades</th>
                  <th scope="col" className="px-2 py-2">TOTP</th>
                  <th scope="col" className="px-2 py-2 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody>
                {filtrados.map((u) => {
                  const propia = user?.account.id === u.id
                  const motivo = propia ? 'No puede modificar su propia cuenta' : undefined
                  return (
                    <tr key={u.id} className="border-b border-[#E2E8F0] last:border-0">
                      <td className="px-2 py-2 font-semibold text-[#17243a] max-md:wrap-anywhere">{u.login}{propia && <span className="ml-1 font-normal text-[#6b7b90]">(su cuenta)</span>}</td>
                      <td className="px-2 py-2 max-md:wrap-anywhere">{u.display_name}</td>
                      <td className="px-2 py-2">{etiquetaRol(u.role)}</td>
                      <td className="px-2 py-2">
                        <span className={`rounded-md px-2 py-1 text-[10px] font-bold ${u.active ? 'bg-[#dff8eb] text-[#047857]' : 'bg-[#f1f5f9] text-[#6b7b90]'}`}>
                          {u.active ? 'Activo' : 'Inactivo'}
                        </span>
                      </td>
                      <td className="px-2 py-2 max-md:wrap-anywhere">{u.units.length === 0 ? '—' : u.units.map((x) => x.nombre).join(', ')}</td>
                      <td className="px-2 py-2">{u.mfa_enrolled ? 'Inscrito' : 'Sin inscribir'}</td>
                      <td className="px-2 py-2">
                        <div className="flex justify-end gap-2">
                          <button type="button" disabled={propia} title={motivo} onClick={() => abrirEdicion(u)} aria-label={`Editar ${u.login}`} className="tap rounded-[9px] border border-[#d7e1ec] px-2.5 py-1.5 font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:cursor-not-allowed disabled:opacity-50">
                            Editar
                          </button>
                          <button type="button" disabled={propia} title={motivo} onClick={() => setCambioEstado(u)} aria-label={`${u.active ? 'Desactivar' : 'Activar'} ${u.login}`} className="tap rounded-[9px] border border-[#d7e1ec] px-2.5 py-1.5 font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:cursor-not-allowed disabled:opacity-50">
                            {u.active ? 'Desactivar' : 'Activar'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <UsuarioFormDialog
        open={formAbierto}
        usuario={enEdicion}
        onClose={cerrarForm}
        onCrear={onCrear}
        onEditar={onEditar}
        suspended={elevando}
      />
      <ConfirmDialog
        open={cambioEstado !== null}
        title={cambioEstado?.active ? 'Desactivar usuario' : 'Activar usuario'}
        message={
          cambioEstado?.active
            ? `¿Desactivar la cuenta «${cambioEstado.login}»? Perderá el acceso y sus sesiones se revocarán.`
            : `¿Activar la cuenta «${cambioEstado?.login ?? ''}»?`
        }
        confirmLabel={cambioEstado?.active ? 'Desactivar' : 'Activar'}
        onConfirm={() => void confirmarEstado()}
        onCancel={() => setCambioEstado(null)}
      />
      {dialogo}
    </section>
  )
}
