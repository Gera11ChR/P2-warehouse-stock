import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import AdminDialog from './AdminDialog'
import { etiquetaRol } from '../auth/navAccess'
import type { UserCreatePayload, UserOut, UserUpdatePayload } from '../services/usuarios'
import { useUnidadesAsignables } from '../hooks/useAdministracion'

// Alta y edición de cuentas (T29, REQ-RBAC-007). El contrato (UserCreate /
// UserUpdate) no admite renombrar el usuario ni cambiar la contraseña, por lo
// que en edición el usuario es de solo lectura y no hay campo de contraseña.
// Los límites de longitud replican el esquema congelado; la validación
// definitiva es siempre del servidor.

const ROLES_ASIGNABLES = ['OA', 'SZ', 'TC'] as const
const CAMPO =
  'w-full rounded-[10px] border border-[#d7e1ec] bg-white px-3 py-2.5 text-xs text-[#17243a] focus:outline-2 focus:outline-offset-1 focus:outline-[#4e82d0] aria-[invalid=true]:border-[#EF4444] disabled:bg-[#f3f6fa] max-md:min-h-11'
const ETIQUETA = 'mb-[7px] block text-xs font-[680] text-[#43546b]'

interface Props {
  open: boolean
  /** Cuenta a editar; `null` = alta. */
  usuario: UserOut | null
  onClose: () => void
  /** Devuelve un mensaje de error o `null` si la operación se aplicó. */
  onCrear: (payload: UserCreatePayload) => Promise<string | null>
  onEditar: (accountId: string, payload: UserUpdatePayload) => Promise<string | null>
  /** Hay una verificación TOTP abierta encima de este diálogo. */
  suspended?: boolean
}

type Errores = Partial<Record<'login' | 'nombre' | 'clave', string>>

function mismoConjunto(a: number[], b: number[]) {
  const sa = [...a].sort((x, y) => x - y)
  const sb = [...b].sort((x, y) => x - y)
  return sa.length === sb.length && sa.every((v, i) => v === sb[i])
}

export default function UsuarioFormDialog(props: Props) {
  // Se remonta por cuenta/apertura para reiniciar el estado del formulario.
  return props.open ? <Formulario key={props.usuario?.id ?? 'nuevo'} {...props} /> : null
}

function Formulario({ usuario, onClose, onCrear, onEditar, suspended }: Props) {
  const edicion = usuario !== null
  const [login, setLogin] = useState(usuario?.login ?? '')
  const [nombre, setNombre] = useState(usuario?.display_name ?? '')
  const [rol, setRol] = useState(usuario?.role ?? 'TC')
  const [clave, setClave] = useState('')
  const [verClave, setVerClave] = useState(false)
  const [activo, setActivo] = useState(true)
  const [unidades, setUnidades] = useState<number[]>(
    usuario?.units.map((u) => u.equipo_id) ?? [],
  )
  const [errores, setErrores] = useState<Errores>({})
  const [errorServidor, setErrorServidor] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const loginRef = useRef<HTMLInputElement>(null)
  const nombreRef = useRef<HTMLInputElement>(null)
  const claveRef = useRef<HTMLInputElement>(null)
  const alertaRef = useRef<HTMLParagraphElement>(null)

  const equipos = useUnidadesAsignables(true)
  const usaUnidades = rol !== 'OA'

  useEffect(() => {
    if (errorServidor !== null) alertaRef.current?.focus()
  }, [errorServidor])

  // Opciones: Unidades activas + las ya asignadas (aunque estén inactivas).
  const opciones = new Map<number, { nombre: string; activa: boolean }>()
  for (const e of equipos.data ?? []) {
    if (e.is_active) opciones.set(e.equipo_id, { nombre: e.nombre, activa: true })
  }
  for (const u of usuario?.units ?? []) {
    if (!opciones.has(u.equipo_id)) {
      opciones.set(u.equipo_id, { nombre: u.nombre, activa: u.is_active })
    }
  }

  const alternarUnidad = (id: number) =>
    setUnidades((actual) =>
      actual.includes(id) ? actual.filter((x) => x !== id) : [...actual, id],
    )

  const enviar = async (event: FormEvent) => {
    event.preventDefault()
    if (enviando) return
    const nuevos: Errores = {}
    if (!edicion) {
      const l = login.trim()
      if (l === '') nuevos.login = 'Ingrese el usuario.'
      else if (l.length > 100) nuevos.login = 'El usuario admite hasta 100 caracteres.'
    }
    const n = nombre.trim()
    if (n === '') nuevos.nombre = 'Ingrese el nombre.'
    else if (n.length > 150) nuevos.nombre = 'El nombre admite hasta 150 caracteres.'
    if (!edicion) {
      if (clave.length < 12 || clave.length > 128) {
        nuevos.clave = 'La contraseña debe tener entre 12 y 128 caracteres.'
      }
    }
    setErrores(nuevos)
    setErrorServidor(null)
    setAviso(null)
    if (nuevos.login) return void loginRef.current?.focus()
    if (nuevos.nombre) return void nombreRef.current?.focus()
    if (nuevos.clave) return void claveRef.current?.focus()

    const deseadas = usaUnidades ? unidades : []
    setEnviando(true)
    let resultado: string | null
    if (!edicion) {
      resultado = await onCrear({
        login: login.trim(),
        display_name: n,
        role: rol,
        password: clave,
        active: activo,
        unit_ids: deseadas,
      })
    } else {
      const payload: UserUpdatePayload = {}
      if (n !== usuario.display_name) payload.display_name = n
      if (rol !== usuario.role) payload.role = rol
      const originales = usuario.units.map((u) => u.equipo_id)
      if (!mismoConjunto(deseadas, originales)) payload.unit_ids = deseadas
      if (Object.keys(payload).length === 0) {
        setEnviando(false)
        setAviso('No hay cambios que guardar.')
        return
      }
      resultado = await onEditar(usuario.id, payload)
    }
    setEnviando(false)
    if (resultado !== null) setErrorServidor(resultado)
  }

  return (
    <AdminDialog
      open
      title={edicion ? 'Editar usuario' : 'Nuevo usuario'}
      onClose={onClose}
      busy={enviando}
      suspended={suspended}
      initialFocusRef={edicion ? nombreRef : loginRef}
    >
      <form onSubmit={enviar} noValidate aria-label={edicion ? 'Editar usuario' : 'Nuevo usuario'}>
        {errorServidor !== null && (
          <p
            ref={alertaRef}
            tabIndex={-1}
            role="alert"
            className="mb-4 rounded-[9px] bg-[#fdecec] p-3 text-xs font-semibold text-[#992f39]"
          >
            {errorServidor}
          </p>
        )}
        {aviso !== null && (
          <p role="status" className="mb-4 rounded-[9px] bg-[#edf4ff] p-3 text-xs text-[#385c93]">
            {aviso}
          </p>
        )}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="usr-login" className={ETIQUETA}>Usuario</label>
            <input
              id="usr-login"
              ref={loginRef}
              value={login}
              onChange={(e) => setLogin(e.target.value)}
              readOnly={edicion}
              disabled={enviando}
              maxLength={100}
              autoComplete="off"
              aria-invalid={errores.login !== undefined}
              aria-describedby={errores.login ? 'usr-login-error' : edicion ? 'usr-login-nota' : undefined}
              className={CAMPO}
            />
            {edicion && (
              <p id="usr-login-nota" className="mt-1 text-[11px] text-[#6b7b90]">
                El usuario no puede modificarse.
              </p>
            )}
            {errores.login && <p id="usr-login-error" className="mt-1 text-[11px] text-[#992f39]">{errores.login}</p>}
          </div>
          <div>
            <label htmlFor="usr-nombre" className={ETIQUETA}>Nombre</label>
            <input
              id="usr-nombre"
              ref={nombreRef}
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              disabled={enviando}
              maxLength={150}
              autoComplete="off"
              aria-invalid={errores.nombre !== undefined}
              aria-describedby={errores.nombre ? 'usr-nombre-error' : undefined}
              className={CAMPO}
            />
            {errores.nombre && <p id="usr-nombre-error" className="mt-1 text-[11px] text-[#992f39]">{errores.nombre}</p>}
          </div>
          <div>
            <label htmlFor="usr-rol" className={ETIQUETA}>Rol</label>
            <select
              id="usr-rol"
              value={rol}
              onChange={(e) => setRol(e.target.value)}
              disabled={enviando}
              className={CAMPO}
            >
              {ROLES_ASIGNABLES.map((r) => (
                <option key={r} value={r}>{etiquetaRol(r)}</option>
              ))}
            </select>
          </div>
          {!edicion && (
            <div>
              <label htmlFor="usr-clave" className={ETIQUETA}>Contraseña inicial</label>
              <div className="relative">
                <input
                  id="usr-clave"
                  ref={claveRef}
                  type={verClave ? 'text' : 'password'}
                  value={clave}
                  onChange={(e) => setClave(e.target.value)}
                  disabled={enviando}
                  maxLength={128}
                  autoComplete="new-password"
                  aria-invalid={errores.clave !== undefined}
                  aria-describedby="usr-clave-ayuda"
                  className={`${CAMPO} pr-10 max-md:pr-12`}
                />
                <button
                  type="button"
                  onClick={() => setVerClave((v) => !v)}
                  aria-label={verClave ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  aria-pressed={verClave}
                  className="tap max-md:inline-grid max-md:place-items-center absolute right-1.5 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-[#6b7b90] hover:text-[#083D91]"
                >
                  {verClave ? <EyeOff aria-hidden="true" className="h-4 w-4" /> : <Eye aria-hidden="true" className="h-4 w-4" />}
                </button>
              </div>
              <p id="usr-clave-ayuda" className={`mt-1 text-[11px] ${errores.clave ? 'text-[#992f39]' : 'text-[#6b7b90]'}`}>
                {errores.clave ?? 'Entre 12 y 128 caracteres.'}
              </p>
            </div>
          )}
        </div>

        {!edicion && (
          <div className="mt-4">
            <label className="tap flex cursor-pointer items-center gap-2 text-xs font-[680] text-[#43546b]">
              <input
                type="checkbox"
                checked={activo}
                onChange={(e) => setActivo(e.target.checked)}
                disabled={enviando}
                className="h-4 w-4 accent-[#083D91]"
              />
              Cuenta activa
            </label>
          </div>
        )}

        {usaUnidades && (
          <fieldset className="mt-4" disabled={enviando}>
            <legend className={ETIQUETA}>Unidades asignadas</legend>
            {equipos.isLoading && <p role="status" className="text-xs text-[#6b7b90]">Cargando Unidades…</p>}
            {equipos.isError && (
              <p role="alert" className="text-xs text-[#992f39]">
                No se pudieron cargar las Unidades disponibles.
              </p>
            )}
            {!equipos.isLoading && opciones.size === 0 && !equipos.isError && (
              <p className="text-xs text-[#6b7b90]">No hay Unidades activas disponibles.</p>
            )}
            <div className="grid max-h-44 grid-cols-1 gap-1.5 overflow-y-auto sm:grid-cols-2 max-md:gap-2">
              {[...opciones.entries()].map(([id, o]) => (
                <label key={id} className="tap flex cursor-pointer items-center gap-2 text-xs text-[#17243a]">
                  <input
                    type="checkbox"
                    checked={unidades.includes(id)}
                    onChange={() => alternarUnidad(id)}
                    className="h-4 w-4 accent-[#083D91]"
                  />
                  <span className="truncate">{o.nombre}{o.activa ? '' : ' (inactiva)'}</span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        <div className="mt-6 flex justify-end gap-2.5 max-md:sticky max-md:bottom-0 max-md:bg-white max-md:pt-3">
          <button
            type="button"
            onClick={onClose}
            disabled={enviando}
            className="tap rounded-[9px] border border-[#d7e1ec] bg-white px-4 py-2 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:opacity-50"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={enviando}
            className="tap rounded-[9px] bg-[#083D91] px-4 py-2 text-xs font-bold text-white hover:bg-[#062E6F] disabled:opacity-50"
          >
            {enviando ? 'Guardando…' : edicion ? 'Guardar cambios' : 'Crear usuario'}
          </button>
        </div>
      </form>
    </AdminDialog>
  )
}
