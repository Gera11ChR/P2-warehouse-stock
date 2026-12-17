import { useRef, useState } from 'react'
import { Plus, RefreshCw } from 'lucide-react'
import AdminDialog from '../components/AdminDialog'
import OrganizacionFormDialog from '../components/OrganizacionFormDialog'
import {
  useAuditoriaCentral,
  useOrganizacion,
  useOrganizaciones,
  useSolicitarOrganizacion,
} from '../hooks/usePlataforma'
import { useElevacion } from '../hooks/useElevacion'
import { useToast } from '../hooks/useToasts'
import type { ProvisioningRequest, ProvisioningRequestCreate } from '../services/plataforma'
import { esElevacionCancelada } from '../utils/elevacion'
import { esAccesoDenegado, mensajeErrorAdmin } from '../utils/errorAdmin'
import {
  estadoOrganizacion,
  estadoSolicitud,
  formatoFecha,
  resumenSeguro,
} from '../utils/plataformaEtiquetas'

// T30 — Panel de plataforma mínimo (REQ-UI-008, AC-UI-008.1/.2). Solo plano de
// control: listar/crear organizaciones, estado y resultado de aprovisionamiento
// y auditoría central. NO hay acceso a datos operativos de ningún tenant, ni
// activación del primer Administrador, ni recuperación, ni credenciales, ni
// facturación, métricas o administración de usuarios de tenant. El cambio de
// estado (suspender/reactivar) no forma parte del panel mínimo.

const MSG_CANCELADA = 'Operación cancelada: no se verificó el código TOTP.'
const BTN = 'tap rounded-[9px] border border-[#d7e1ec] px-3 py-1.5 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:opacity-50'
const CELDA = 'px-2 py-2'

function Solicitudes({ solicitudes }: { solicitudes: ProvisioningRequest[] }) {
  if (solicitudes.length === 0) return <p className="text-xs text-[#6b7b90]">Sin solicitudes registradas.</p>
  return (
    <ul className="space-y-3">
      {solicitudes.map((r) => {
        const resultado = resumenSeguro(r.result)
        return (
          <li key={r.id} className="rounded-[10px] border border-[#E2E8F0] p-3 text-xs">
            <p className="font-semibold text-[#17243a]">
              {estadoSolicitud(r.status)} · {formatoFecha(r.created_at)}
            </p>
            <p className="text-[#6b7b90] max-md:wrap-anywhere">Solicitada por {r.requested_by}</p>
            {resultado.length > 0 && (
              <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 max-md:grid-cols-[auto_minmax(0,1fr)]">
                {resultado.map(([k, v]) => (
                  <div key={k} className="contents">
                    <dt className="font-semibold text-[#43546b]">{k}</dt>
                    <dd className="break-words text-[#17243a] max-md:wrap-anywhere">{v}</dd>
                  </div>
                ))}
              </dl>
            )}
          </li>
        )
      })}
    </ul>
  )
}

function DetalleOrganizacion({ id, onClose }: { id: string; onClose: () => void }) {
  const detalle = useOrganizacion(id)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  const org = detalle.data
  return (
    <AdminDialog open title={org ? org.display_name : 'Organización'} onClose={onClose} initialFocusRef={cerrarRef}>
      {detalle.isLoading && <p role="status" className="text-sm text-[#6b7b90]">Cargando organización…</p>}
      {detalle.isError && (
        <p role="alert" className="text-sm text-[#992f39]">
          {mensajeErrorAdmin(detalle.error, 'No fue posible cargar la organización.')}
        </p>
      )}
      {org && (
        <div className="space-y-4 text-xs">
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 max-md:grid-cols-[auto_minmax(0,1fr)]">
            <dt className="font-semibold text-[#43546b]">Identificador</dt>
            <dd className="font-mono max-md:wrap-anywhere">{org.slug}</dd>
            <dt className="font-semibold text-[#43546b]">Estado</dt>
            <dd>{estadoOrganizacion(org.state).texto}</dd>
            {org.failed_step && (
              <>
                <dt className="font-semibold text-[#43546b]">Paso fallido</dt>
                <dd className="max-md:wrap-anywhere">{org.failed_step}</dd>
              </>
            )}
            <dt className="font-semibold text-[#43546b]">Creada</dt>
            <dd>{formatoFecha(org.created_at)}</dd>
            <dt className="font-semibold text-[#43546b]">Actualizada</dt>
            <dd>{formatoFecha(org.updated_at)}</dd>
          </dl>
          {org.state === 'PENDING_ADMIN_ACTIVATION' && (
            <p role="note" className="rounded-[9px] bg-[#fff7e6] p-3 text-[#8a5a00]">
              El aprovisionamiento terminó y la organización espera la activación de su primer
              Administrador. Esta pantalla solo muestra el estado.
            </p>
          )}
          <div>
            <h3 className="mb-2 text-sm font-bold text-[#17243a]">Solicitudes de aprovisionamiento</h3>
            <Solicitudes solicitudes={org.requests} />
          </div>
        </div>
      )}
      <div className="mt-5 flex justify-end">
        <button ref={cerrarRef} type="button" onClick={onClose} className={BTN}>Cerrar</button>
      </div>
    </AdminDialog>
  )
}

export default function Plataforma() {
  const { pushToast, pushError } = useToast()
  const lista = useOrganizaciones()
  const solicitar = useSolicitarOrganizacion()
  const { eventos, consultar } = useAuditoriaCentral()
  const { ejecutar, dialogo, elevando } = useElevacion()

  const [formAbierto, setFormAbierto] = useState(false)
  const [detalleId, setDetalleId] = useState<string | null>(null)
  const [filtroEvento, setFiltroEvento] = useState('')
  const [filtroActor, setFiltroActor] = useState('')
  const [filtroOrg, setFiltroOrg] = useState('')
  const [filtroLimite, setFiltroLimite] = useState('100')
  const [errorFiltros, setErrorFiltros] = useState<string | null>(null)
  const [errorAuditoria, setErrorAuditoria] = useState<string | null>(null)

  const onSolicitar = async (payload: ProvisioningRequestCreate): Promise<string | null> => {
    try {
      await ejecutar(() => solicitar.mutateAsync(payload))
      pushToast('Solicitud de organización registrada')
      setFormAbierto(false)
      return null
    } catch (error) {
      return esElevacionCancelada(error) ? MSG_CANCELADA : mensajeErrorAdmin(error)
    }
  }

  const consultarAuditoria = async () => {
    const limite = Number(filtroLimite)
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
    if (!Number.isInteger(limite) || limite < 1 || limite > 500) {
      setErrorFiltros('El límite debe ser un número entre 1 y 500.')
      return
    }
    if (filtroOrg.trim() !== '' && !uuid.test(filtroOrg.trim())) {
      setErrorFiltros('El identificador de organización debe ser un UUID válido.')
      return
    }
    setErrorFiltros(null)
    setErrorAuditoria(null)
    try {
      await ejecutar(() =>
        consultar.mutateAsync({
          event: filtroEvento.trim() || undefined,
          actor: filtroActor.trim() || undefined,
          organization_id: filtroOrg.trim() || undefined,
          limit: limite,
        }),
      )
    } catch (error) {
      const msg = esElevacionCancelada(error) ? MSG_CANCELADA : mensajeErrorAdmin(error)
      setErrorAuditoria(msg)
      pushError(msg)
    }
  }

  const orgs = lista.data?.organizations ?? []

  return (
    <section aria-labelledby="plataforma-titulo" className="space-y-6 max-md:[&_[role=dialog]_h2]:wrap-anywhere">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 id="plataforma-titulo" className="text-xl font-bold text-[#17243a]">Panel de plataforma</h1>
          <p className="text-xs text-[#6b7b90]">
            Administración de organizaciones y auditoría central. No da acceso a datos operativos de
            ninguna organización.
          </p>
        </div>
        <div className="flex gap-2">
          <button type="button" onClick={() => void lista.refetch()} disabled={lista.isFetching} className={`${BTN} inline-flex items-center gap-1.5`}>
            <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
            Actualizar
          </button>
          <button type="button" onClick={() => setFormAbierto(true)} className="tap inline-flex items-center gap-2 rounded-[9px] bg-[#083D91] px-4 py-2.5 text-xs font-bold text-white hover:bg-[#062E6F]">
            <Plus aria-hidden="true" className="h-4 w-4" />
            Nueva organización
          </button>
        </div>
      </div>

      <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-4 shadow-[0_2px_12px_#182e4d09]">
        <h2 className="mb-3 text-sm font-bold text-[#17243a]">Organizaciones</h2>
        {lista.isLoading && <p role="status" className="text-sm text-[#6b7b90]">Cargando organizaciones…</p>}
        {lista.isError && (
          <div role="alert" className="space-y-2 text-sm text-[#992f39]">
            <p>
              {esAccesoDenegado(lista.error)
                ? 'Su cuenta no tiene acceso al panel de plataforma.'
                : mensajeErrorAdmin(lista.error, 'No fue posible cargar las organizaciones.')}
            </p>
            {!esAccesoDenegado(lista.error) && (
              <button type="button" onClick={() => void lista.refetch()} className={BTN}>Reintentar</button>
            )}
          </div>
        )}
        {lista.isSuccess && orgs.length === 0 && <p className="text-sm text-[#6b7b90]">No hay organizaciones registradas.</p>}
        {orgs.length > 0 && (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">Organizaciones registradas</caption>
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[#6b7b90]">
                  <th scope="col" className={CELDA}>Nombre</th>
                  <th scope="col" className={CELDA}>Identificador</th>
                  <th scope="col" className={CELDA}>Estado</th>
                  <th scope="col" className={CELDA}>Paso fallido</th>
                  <th scope="col" className={CELDA}>Actualizada</th>
                  <th scope="col" className={`${CELDA} text-right`}>Acciones</th>
                </tr>
              </thead>
              <tbody>
                {orgs.map((o) => {
                  const est = estadoOrganizacion(o.state)
                  return (
                    <tr key={o.id} className="border-b border-[#E2E8F0] last:border-0">
                      <td className={`${CELDA} font-semibold text-[#17243a] max-md:wrap-anywhere`}>{o.display_name}</td>
                      <td className={`${CELDA} font-mono max-md:wrap-anywhere`}>{o.slug}</td>
                      <td className={CELDA}>
                        <span className={`rounded-md px-2 py-1 text-[10px] font-bold ${est.clase}`}>{est.texto}</span>
                      </td>
                      <td className={`${CELDA} max-md:wrap-anywhere`}>{o.failed_step ?? '—'}</td>
                      <td className={CELDA}>{formatoFecha(o.updated_at)}</td>
                      <td className={`${CELDA} text-right`}>
                        <button type="button" onClick={() => setDetalleId(o.id)} aria-label={`Ver detalle de ${o.display_name}`} className={BTN}>
                          Ver detalle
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

      {lista.isSuccess && lista.data.requests.length > 0 && (
        <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-4 shadow-[0_2px_12px_#182e4d09]">
          <h2 className="mb-3 text-sm font-bold text-[#17243a]">Solicitudes de aprovisionamiento</h2>
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">Solicitudes de aprovisionamiento</caption>
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[#6b7b90]">
                  <th scope="col" className={CELDA}>Identificador</th>
                  <th scope="col" className={CELDA}>Nombre</th>
                  <th scope="col" className={CELDA}>Estado</th>
                  <th scope="col" className={CELDA}>Solicitada por</th>
                  <th scope="col" className={CELDA}>Fecha</th>
                </tr>
              </thead>
              <tbody>
                {lista.data.requests.map((r) => (
                  <tr key={r.id} className="border-b border-[#E2E8F0] last:border-0">
                    <td className={`${CELDA} font-mono max-md:wrap-anywhere`}>{r.slug}</td>
                    <td className={`${CELDA} max-md:wrap-anywhere`}>{r.display_name}</td>
                    <td className={CELDA}>{estadoSolicitud(r.status)}</td>
                    <td className={`${CELDA} max-md:wrap-anywhere`}>{r.requested_by}</td>
                    <td className={CELDA}>{formatoFecha(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-4 shadow-[0_2px_12px_#182e4d09]">
        <h2 className="mb-1 text-sm font-bold text-[#17243a]">Auditoría central</h2>
        <p className="mb-3 text-xs text-[#6b7b90]">La consulta requiere verificación TOTP.</p>
        <form
          aria-label="Filtros de auditoría central"
          noValidate
          onSubmit={(e) => {
            e.preventDefault()
            void consultarAuditoria()
          }}
          className="mb-4 flex flex-wrap items-end gap-3"
        >
          {[
            ['aud-evento', 'Evento', filtroEvento, setFiltroEvento, 50],
            ['aud-actor', 'Actor', filtroActor, setFiltroActor, 100],
            ['aud-org', 'Organización (UUID)', filtroOrg, setFiltroOrg, 36],
          ].map(([id, etiqueta, valor, set, max]) => (
            <div key={id as string} className="max-md:w-full max-md:min-w-0">
              <label htmlFor={id as string} className="mb-1 block text-xs font-[680] text-[#43546b]">{etiqueta as string}</label>
              <input id={id as string} value={valor as string} onChange={(e) => (set as (v: string) => void)(e.target.value)} maxLength={max as number} className="rounded-[10px] border border-[#d7e1ec] px-3 py-2 text-xs focus:outline-2 focus:outline-[#4e82d0] max-md:w-full max-md:max-w-full max-md:min-w-0" />
            </div>
          ))}
          <div>
            <label htmlFor="aud-limite" className="mb-1 block text-xs font-[680] text-[#43546b]">Límite</label>
            <input id="aud-limite" inputMode="numeric" value={filtroLimite} onChange={(e) => setFiltroLimite(e.target.value)} className="w-20 rounded-[10px] border border-[#d7e1ec] px-3 py-2 text-xs focus:outline-2 focus:outline-[#4e82d0]" />
          </div>
          <button type="submit" disabled={consultar.isPending} className="tap rounded-[9px] bg-[#083D91] px-4 py-2 text-xs font-bold text-white hover:bg-[#062E6F] disabled:opacity-50">
            {consultar.isPending ? 'Consultando…' : 'Consultar auditoría'}
          </button>
        </form>
        {errorFiltros && <p role="alert" className="mb-3 text-xs font-semibold text-[#992f39]">{errorFiltros}</p>}
        {errorAuditoria && <p role="alert" className="mb-3 text-xs font-semibold text-[#992f39]">{errorAuditoria}</p>}
        {eventos === undefined && !errorAuditoria && (
          <p className="text-xs text-[#6b7b90]">Use «Consultar auditoría» para cargar los eventos.</p>
        )}
        {eventos !== undefined && eventos.length === 0 && (
          <p className="text-sm text-[#6b7b90]">No hay eventos que coincidan con la consulta.</p>
        )}
        {eventos !== undefined && eventos.length > 0 && (
          <div className="relative overflow-x-auto">
            <table className="w-full text-left text-xs">
              <caption className="sr-only">Eventos de auditoría central</caption>
              <thead>
                <tr className="border-b border-[#E2E8F0] text-[#6b7b90]">
                  <th scope="col" className={CELDA}>Fecha</th>
                  <th scope="col" className={CELDA}>Evento</th>
                  <th scope="col" className={CELDA}>Actor</th>
                  <th scope="col" className={CELDA}>Resultado</th>
                  <th scope="col" className={CELDA}>Objetivo</th>
                  <th scope="col" className={CELDA}>Correlación</th>
                </tr>
              </thead>
              <tbody>
                {eventos.map((ev) => (
                  <tr key={ev.id} className="border-b border-[#E2E8F0] last:border-0">
                    <td className={CELDA}>{formatoFecha(ev.at)}</td>
                    <td className={`${CELDA} max-md:wrap-anywhere`}>{ev.event}</td>
                    <td className={`${CELDA} max-md:wrap-anywhere`}>{ev.actor}</td>
                    <td className={CELDA}>{ev.result}</td>
                    <td className={`${CELDA} break-all`}>{ev.target ?? '—'}</td>
                    <td className={`${CELDA} break-all font-mono`}>{ev.correlation_id ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <OrganizacionFormDialog open={formAbierto} suspended={elevando} onClose={() => setFormAbierto(false)} onSolicitar={onSolicitar} />
      {detalleId !== null && <DetalleOrganizacion id={detalleId} onClose={() => setDetalleId(null)} />}
      {dialogo}
    </section>
  )
}
