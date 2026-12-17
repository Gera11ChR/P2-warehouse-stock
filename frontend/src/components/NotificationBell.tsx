import { useEffect, useId, useRef, useState } from 'react'
import { Bell, Check, Trash2 } from 'lucide-react'
import {
  useBorrarNotificacion,
  useMarcarNotificacionLeida,
  useNotificaciones,
} from '../hooks/useNotificaciones'
import type { Notificacion } from '../schemas/notificacion'
import { mensajeErrorApi } from '../utils/errorMensaje'

// ============================================================================
// CAMPANA DE NOTIFICACIONES (S02 T11, REQ-NOTIF-011 / REQ-NOTIF-012)
//
// Muestra lo que devuelve GET /notificaciones: el contador es `total` (exacto
// aunque la lista llegue recortada) y cada aviso se pinta tal cual. Leída y
// Borrar solo envían la acción; el resultado se recarga desde el servidor.
// La visibilidad la decide el backend: esta vista no filtra ni infiere nada.
// ============================================================================

const RELATIVO = new Intl.RelativeTimeFormat('es', { numeric: 'auto' })

/** Tiempo relativo de emisión en español («hace 5 minutos»). */
function tiempoRelativo(iso: string, ahora: number = Date.now()): string {
  const segundos = Math.round((Date.parse(iso) - ahora) / 1000)
  const abs = Math.abs(segundos)
  if (abs < 60) return RELATIVO.format(segundos, 'second')
  if (abs < 3600) return RELATIVO.format(Math.round(segundos / 60), 'minute')
  if (abs < 86400) return RELATIVO.format(Math.round(segundos / 3600), 'hour')
  return RELATIVO.format(Math.round(segundos / 86400), 'day')
}

function titulo(item: Notificacion): string {
  if (item.tipo === 'TRANSFERENCIA') return `Transferencia a ${item.origen}`
  return item.descripcion ? `${item.origen}: ${item.descripcion}` : item.origen
}

function ElementoNotificacion({ item }: { item: Notificacion }) {
  const marcar = useMarcarNotificacionLeida()
  const borrar = useBorrarNotificacion()
  const ocupado = marcar.isPending || borrar.isPending
  const error = marcar.error ?? borrar.error

  return (
    <li
      data-testid="notificacion-item"
      className={`border-b border-slate-100 px-4 py-3 last:border-b-0 ${
        item.leida ? 'bg-white' : 'bg-blue-50/60'
      }`}
    >
      <div className="flex items-start gap-2">
        {!item.leida && (
          <span
            data-testid="marcador-no-leida"
            className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-blue-600"
          >
            <span className="sr-only">No leída</span>
          </span>
        )}
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-slate-800 max-md:wrap-anywhere">
            {titulo(item)}
            {item.cancelada && (
              <span className="ml-2 inline-block rounded-full bg-slate-200 px-2 py-0.5 align-middle text-[10px] font-semibold uppercase text-slate-700">
                Cancelada
              </span>
            )}
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            <time dateTime={item.emitida_en} title={item.emitida_en}>
              {tiempoRelativo(item.emitida_en)}
            </time>
          </p>
          {error && (
            <p role="alert" className="mt-1 text-xs text-red-600 max-md:wrap-anywhere">
              {mensajeErrorApi(error, 'No se pudo actualizar la notificación')}
            </p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {!item.leida && (
            <button
              type="button"
              disabled={ocupado}
              onClick={() => marcar.mutate(item.id)}
              className="tap inline-flex items-center gap-1 rounded-md border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 max-md:justify-center"
            >
              <Check aria-hidden="true" className="h-3.5 w-3.5" />
              Leída
            </button>
          )}
          <button
            type="button"
            title="Borrar notificación"
            aria-label="Borrar notificación"
            disabled={!item.leida || ocupado}
            onClick={() => borrar.mutate(item.id)}
            className="tap rounded-md p-1 text-slate-500 hover:bg-red-50 hover:text-red-600 disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-slate-500 max-md:inline-grid max-md:place-items-center"
          >
            <Trash2 aria-hidden="true" className="h-4 w-4" />
          </button>
        </div>
      </div>
    </li>
  )
}

export default function NotificationBell() {
  const { data, isError } = useNotificaciones()
  const [abierto, setAbierto] = useState(false)
  const contenedorRef = useRef<HTMLDivElement>(null)
  const panelId = useId()

  useEffect(() => {
    if (!abierto) return
    const alPulsar = (event: MouseEvent) => {
      if (!contenedorRef.current?.contains(event.target as Node)) {
        setAbierto(false)
      }
    }
    const alTeclear = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setAbierto(false)
    }
    document.addEventListener('mousedown', alPulsar)
    document.addEventListener('keydown', alTeclear)
    return () => {
      document.removeEventListener('mousedown', alPulsar)
      document.removeEventListener('keydown', alTeclear)
    }
  }, [abierto])

  const total = data?.total ?? 0
  const items = data?.items ?? []

  return (
    <div ref={contenedorRef} className="relative">
      <button
        type="button"
        aria-label={`Notificaciones (${total})`}
        aria-haspopup="dialog"
        aria-expanded={abierto}
        aria-controls={abierto ? panelId : undefined}
        onClick={() => setAbierto((v) => !v)}
        className="tap relative grid h-9 w-9 place-items-center rounded-xl text-slate-600 hover:bg-slate-100"
      >
        <Bell aria-hidden="true" className="h-5 w-5" />
        {total > 0 && (
          <span
            data-testid="contador-notificaciones"
            aria-hidden="true"
            className="absolute -right-1 -top-1 min-w-[1.25rem] rounded-full bg-red-600 px-1 text-center text-[10px] font-bold leading-5 text-white"
          >
            {total}
          </span>
        )}
      </button>
      {abierto && (
        <div
          id={panelId}
          role="dialog"
          aria-label="Centro de Alertas"
          // Bajo `md` la campana está dentro del grupo derecho del encabezado,
          // no en el borde: el panel se ancla al viewport (márgenes de 12px) con
          // altura acotada y la lista hace scroll interno. En `md`+ conserva el
          // anclaje `absolute right-0 w-80` relativo a la campana.
          className="absolute right-0 z-50 mt-2 w-80 max-w-[calc(100vw-1.5rem)] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg max-md:fixed max-md:inset-x-3 max-md:top-16 max-md:mt-0 max-md:flex max-md:max-h-[70dvh] max-md:w-auto max-md:max-w-none max-md:flex-col"
        >
          <h2 className="border-b border-slate-200 px-4 py-3 text-sm font-semibold text-slate-800">
            Centro de Alertas
          </h2>
          {isError && items.length === 0 ? (
            <p role="alert" className="px-4 py-6 text-center text-sm text-red-600">
              No se pudieron cargar las notificaciones
            </p>
          ) : items.length === 0 ? (
            <p className="px-4 py-6 text-center text-sm text-slate-500">
              Sin notificaciones pendientes
            </p>
          ) : (
            <>
              <ul className="max-h-96 overflow-y-auto max-md:min-h-0 max-md:overscroll-contain">
                {items.map((item) => (
                  <ElementoNotificacion key={item.id} item={item} />
                ))}
              </ul>
              {total > items.length && (
                <p className="border-t border-slate-100 px-4 py-2 text-xs text-slate-500">
                  Mostrando {items.length} de {total}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
