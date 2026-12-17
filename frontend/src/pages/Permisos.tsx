import { useMemo, useRef, useState, type FormEvent } from 'react'
import AdminDialog from '../components/AdminDialog'
import { useAuth } from '../auth/useAuth'
import { etiquetaRol } from '../auth/navAccess'
import { useActualizarPermisos, usePermisos } from '../hooks/useAdministracion'
import { useElevacion } from '../hooks/useElevacion'
import { useToast } from '../hooks/useToasts'
import type { AccountPermissions, RolePermissions } from '../services/usuarios'
import { esElevacionCancelada } from '../utils/elevacion'
import { esAccesoDenegado, mensajeErrorAdmin } from '../utils/errorAdmin'
import { etiquetaPermiso } from '../utils/permisosEtiquetas'

// T29 — Configuración → Permisos (REQ-RBAC-008). Muestra la matriz que
// devuelve GET /permisos (inicial, configurable y techo por rol) y las
// concesiones vigentes. El servidor aplica el techo, la regla «no otorgar lo
// que no se posee», la prohibición de autocambio y la elevación TOTP; la
// interfaz solo evita ofrecer lo que sabe que será rechazado.

const MSG_CANCELADA = 'Operación cancelada: no se verificó el código TOTP.'

function Etiquetas({ codigos, vacio }: { codigos: string[]; vacio: string }) {
  if (codigos.length === 0) return <p className="text-xs text-[#6b7b90]">{vacio}</p>
  return (
    <ul className="flex flex-wrap gap-1.5">
      {codigos.map((c) => (
        <li key={c} className="rounded-md bg-[#e9f0ff] px-2 py-1 text-[10px] font-bold text-[#164da4] max-md:wrap-anywhere">
          {etiquetaPermiso(c)}
        </li>
      ))}
    </ul>
  )
}

export default function Permisos() {
  const { user } = useAuth()
  const { pushToast } = useToast()
  const datos = usePermisos()
  const guardar = useActualizarPermisos()
  const { ejecutar, dialogo, elevando } = useElevacion()
  const [cuenta, setCuenta] = useState<AccountPermissions | null>(null)

  const propios = useMemo(() => new Set(user?.permissions ?? []), [user])

  return (
    <section aria-labelledby="permisos-titulo" className="space-y-4 max-md:[&_[role=dialog]_h2]:wrap-anywhere">
      <div>
        <h1 id="permisos-titulo" className="text-xl font-bold text-[#17243a]">Permisos</h1>
        <p className="text-xs text-[#6b7b90]">
          Permisos adicionales de Supervisor Zonal y Técnico Cuadrilla dentro de su organización.
          Los permisos de Administrador y de Plataforma son fijos. Los cambios requieren
          verificación TOTP.
        </p>
      </div>

      {datos.isLoading && <p role="status" className="text-sm text-[#6b7b90]">Cargando permisos…</p>}
      {datos.isError && (
        <div role="alert" className="space-y-2 text-sm text-[#992f39]">
          <p>
            {esAccesoDenegado(datos.error)
              ? 'Su cuenta no tiene acceso a la administración de permisos.'
              : mensajeErrorAdmin(datos.error, 'No fue posible cargar los permisos.')}
          </p>
          {!esAccesoDenegado(datos.error) && (
            <button type="button" onClick={() => void datos.refetch()} className="tap rounded-[9px] border border-[#d7e1ec] px-3 py-1.5 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa]">
              Reintentar
            </button>
          )}
        </div>
      )}

      {datos.isSuccess && (
        <>
          <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-4 shadow-[0_2px_12px_#182e4d09]">
            <h2 className="mb-3 text-sm font-bold text-[#17243a]">Matriz por rol</h2>
            <div className="grid gap-4 md:grid-cols-2 max-md:grid-cols-[minmax(0,1fr)]">
              {Object.entries(datos.data.roles).map(([rol, r]) => (
                <div key={rol} className="space-y-2">
                  <h3 className="text-xs font-bold text-[#43546b]">{etiquetaRol(rol)}</h3>
                  <p className="text-[11px] text-[#6b7b90]">Permisos iniciales (no revocables)</p>
                  <Etiquetas codigos={r.initial} vacio="Sin permisos iniciales." />
                  <p className="text-[11px] text-[#6b7b90]">Concedibles por el Administrador</p>
                  <Etiquetas codigos={r.configurable} vacio="Ninguno." />
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-4 shadow-[0_2px_12px_#182e4d09]">
            <h2 className="mb-3 text-sm font-bold text-[#17243a]">Cuentas</h2>
            {datos.data.accounts.length === 0 ? (
              <p className="text-sm text-[#6b7b90]">
                No hay cuentas de Supervisor Zonal o Técnico Cuadrilla en su organización.
              </p>
            ) : (
              <div className="relative overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <caption className="sr-only">Permisos adicionales por cuenta</caption>
                  <thead>
                    <tr className="border-b border-[#E2E8F0] text-[#6b7b90]">
                      <th scope="col" className="px-2 py-2">Usuario</th>
                      <th scope="col" className="px-2 py-2">Nombre</th>
                      <th scope="col" className="px-2 py-2">Rol</th>
                      <th scope="col" className="px-2 py-2">Estado</th>
                      <th scope="col" className="px-2 py-2">Permisos adicionales</th>
                      <th scope="col" className="px-2 py-2 text-right">Acciones</th>
                    </tr>
                  </thead>
                  <tbody>
                    {datos.data.accounts.map((a) => {
                      const propia = user?.account.id === a.account_id
                      return (
                        <tr key={a.account_id} className="border-b border-[#E2E8F0] last:border-0">
                          <td className="px-2 py-2 font-semibold text-[#17243a] max-md:wrap-anywhere">{a.login}</td>
                          <td className="px-2 py-2 max-md:wrap-anywhere">{a.display_name}</td>
                          <td className="px-2 py-2">{etiquetaRol(a.role)}</td>
                          <td className="px-2 py-2">{a.active ? 'Activo' : 'Inactivo'}</td>
                          <td className="px-2 py-2">{a.grants.length === 0 ? 'Ninguno' : `${a.grants.length} concedido(s)`}</td>
                          <td className="px-2 py-2 text-right">
                            <button
                              type="button"
                              disabled={propia}
                              title={propia ? 'No puede modificar sus propios permisos' : undefined}
                              aria-label={`Editar permisos de ${a.login}`}
                              onClick={() => setCuenta(a)}
                              className="tap rounded-[9px] border border-[#d7e1ec] px-2.5 py-1.5 font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:cursor-not-allowed disabled:opacity-50"
                            >
                              Editar permisos
                            </button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {cuenta !== null && datos.data && (
        <EditorPermisos
          key={cuenta.account_id}
          cuenta={cuenta}
          rol={datos.data.roles[cuenta.role]}
          propios={propios}
          suspended={elevando}
          onClose={() => setCuenta(null)}
          onGuardar={async (permissions) => {
            try {
              await ejecutar(() =>
                guardar.mutateAsync({ accountId: cuenta.account_id, permissions }),
              )
              pushToast('Permisos actualizados')
              setCuenta(null)
              return null
            } catch (error) {
              return esElevacionCancelada(error) ? MSG_CANCELADA : mensajeErrorAdmin(error)
            }
          }}
        />
      )}
      {dialogo}
    </section>
  )
}

interface EditorProps {
  cuenta: AccountPermissions
  rol: RolePermissions | undefined
  propios: Set<string>
  suspended: boolean
  onClose: () => void
  onGuardar: (permissions: string[]) => Promise<string | null>
}

function EditorPermisos({ cuenta, rol, propios, suspended, onClose, onGuardar }: EditorProps) {
  const [seleccion, setSeleccion] = useState<string[]>([...cuenta.grants])
  const [error, setError] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const primeroRef = useRef<HTMLInputElement>(null)
  const alertaRef = useRef<HTMLParagraphElement>(null)

  const configurables = rol?.configurable ?? []
  const iniciales = rol?.initial ?? []

  const alternar = (codigo: string) =>
    setSeleccion((actual) =>
      actual.includes(codigo) ? actual.filter((c) => c !== codigo) : [...actual, codigo],
    )

  const enviar = async (event: FormEvent) => {
    event.preventDefault()
    if (enviando) return
    const igual =
      seleccion.length === cuenta.grants.length &&
      seleccion.every((c) => cuenta.grants.includes(c))
    setError(null)
    if (igual) {
      setAviso('No hay cambios que guardar.')
      return
    }
    setAviso(null)
    setEnviando(true)
    const resultado = await onGuardar([...seleccion].sort())
    setEnviando(false)
    if (resultado !== null) {
      setError(resultado)
      setTimeout(() => alertaRef.current?.focus(), 0)
    }
  }

  return (
    <AdminDialog
      open
      title={`Permisos de ${cuenta.login}`}
      onClose={onClose}
      busy={enviando}
      suspended={suspended}
      initialFocusRef={primeroRef}
    >
      <form onSubmit={enviar} noValidate aria-label={`Permisos de ${cuenta.login}`}>
        {error !== null && (
          <p ref={alertaRef} tabIndex={-1} role="alert" className="mb-4 rounded-[9px] bg-[#fdecec] p-3 text-xs font-semibold text-[#992f39]">
            {error}
          </p>
        )}
        {aviso !== null && (
          <p role="status" className="mb-4 rounded-[9px] bg-[#edf4ff] p-3 text-xs text-[#385c93]">{aviso}</p>
        )}
        <p className="text-xs text-[#43546b] max-md:wrap-anywhere">
          {cuenta.display_name} · {etiquetaRol(cuenta.role)}
        </p>
        <p className="mb-1 mt-4 text-[11px] font-[680] text-[#43546b]">Permisos iniciales del rol (no revocables)</p>
        <Etiquetas codigos={iniciales} vacio="Sin permisos iniciales." />

        <fieldset className="mt-4" disabled={enviando}>
          <legend className="mb-1 text-[11px] font-[680] text-[#43546b]">Permisos adicionales</legend>
          {configurables.length === 0 && (
            <p className="text-xs text-[#6b7b90]">Este rol no tiene permisos adicionales configurables.</p>
          )}
          <div className="space-y-1.5 max-md:space-y-2">
            {configurables.map((codigo, i) => {
              const marcado = seleccion.includes(codigo)
              // Un permiso que el Administrador no posee no puede otorgarse
              // (REQ-RBAC-008); si ya estuviera concedido se permite quitarlo.
              const bloqueado = !propios.has(codigo) && !marcado
              return (
                <label key={codigo} className={`tap flex items-center gap-2 text-xs ${bloqueado ? 'text-[#8b9bab]' : 'cursor-pointer text-[#17243a]'}`}>
                  <input
                    ref={i === 0 ? primeroRef : undefined}
                    type="checkbox"
                    checked={marcado}
                    disabled={bloqueado}
                    onChange={() => alternar(codigo)}
                    className="h-4 w-4 accent-[#083D91]"
                  />
                  <span className="max-md:wrap-anywhere">{etiquetaPermiso(codigo)}</span>
                  {bloqueado && <span className="text-[10px]">(no puede otorgarlo: su cuenta no lo posee)</span>}
                </label>
              )
            })}
          </div>
        </fieldset>

        <div className="mt-6 flex justify-end gap-2.5">
          <button type="button" onClick={onClose} disabled={enviando} className="tap rounded-[9px] border border-[#d7e1ec] bg-white px-4 py-2 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:opacity-50">
            Cancelar
          </button>
          <button type="submit" disabled={enviando} className="tap rounded-[9px] bg-[#083D91] px-4 py-2 text-xs font-bold text-white hover:bg-[#062E6F] disabled:opacity-50">
            {enviando ? 'Guardando…' : 'Guardar permisos'}
          </button>
        </div>
      </form>
    </AdminDialog>
  )
}
