import { useEffect, useRef, useState } from 'react'
import { Building2, LogOut, Menu, Search } from 'lucide-react'
import NotificationBell from './NotificationBell'

interface HeaderProps {
  breadcrumb: string
  onSearch: (term: string) => void
  /**
   * T28 (REQ-UI-002): organización de la sesión como indicador de solo lectura
   * (arriba a la izquierda). Sin selector: no existe cambio de organización.
   * Se omite si la cuenta no tiene organización (Administrador de Plataforma).
   * S02 T11 (REQ-NOTIF-011): la campana de notificaciones solo se muestra
   * cuando la sesión tiene organización.
   */
  organizationName?: string | null
  /** Usuario efectivo (de /auth/me), arriba a la derecha. */
  userLabel?: string
  /** Rol efectivo en español (de /auth/me), junto al usuario. */
  roleLabel?: string
  /** Falso cuando la cuenta no puede usar la búsqueda de Sección General. */
  showSearch?: boolean
  /** T27: si se proporciona, se muestra el botón «Cerrar sesión». */
  onLogout?: () => void | Promise<void>
  /**
   * mobile-responsive (REQ-NAV-001/REQ-HDR-001): si se proporciona (solo bajo
   * `md`), se muestra el botón que abre el cajón de navegación. Sin esta prop
   * el encabezado de escritorio no cambia.
   */
  onOpenMenu?: () => void
  /** Estado del cajón para `aria-expanded`. */
  menuOpen?: boolean
  /** `id` del cajón para `aria-controls`. */
  menuControlsId?: string
}

function iniciales(nombre: string): string {
  return (
    nombre
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((parte) => parte[0])
      .join('')
      .toUpperCase() || '?'
  )
}

export default function Header({
  breadcrumb,
  onSearch,
  organizationName,
  userLabel,
  roleLabel,
  showSearch = true,
  onLogout,
  onOpenMenu,
  menuOpen = false,
  menuControlsId,
}: HeaderProps) {
  const [term, setTerm] = useState('')
  const [cerrando, setCerrando] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])

  return (
    // Bajo `md` el encabezado pasa a dos filas: fila 1 menú · organización ·
    // migas · acciones; fila 2 la búsqueda a todo el ancho (D4). En `md`+ las
    // clases de escritorio quedan intactas (solo se añaden variantes `max-md:`).
    <header className="flex h-16 items-center justify-between gap-2 border-b border-slate-200 bg-white px-3 md:gap-4 md:px-6 max-md:h-auto max-md:flex-wrap max-md:gap-x-2 max-md:gap-y-2 max-md:py-2">
      {onOpenMenu && (
        <button
          type="button"
          onClick={(event) => {
            // Safari no enfoca el botón al pulsarlo: se enfoca aquí para que el
            // cajón devuelva el foco a este disparador al cerrarse.
            event.currentTarget.focus()
            onOpenMenu()
          }}
          aria-label="Abrir menú de navegación"
          aria-expanded={menuOpen}
          aria-controls={menuControlsId}
          className="grid h-11 w-11 shrink-0 place-items-center rounded-md text-slate-700 hover:bg-slate-100 md:hidden"
        >
          <Menu aria-hidden="true" className="h-5 w-5" />
        </button>
      )}
      {organizationName && (
        <div
          role="group"
          aria-label="Organización"
          className="flex max-w-[10rem] shrink-0 items-center gap-1.5 rounded-[10px] border border-[#d7e1ec] bg-white px-2.5 py-1.5 text-xs font-[650] text-[#17243a] md:max-w-[15rem] max-md:min-w-0 max-md:max-w-[7rem]"
        >
          <Building2 aria-hidden="true" className="h-3.5 w-3.5 shrink-0 text-[#083D91]" />
          <span className="sr-only">Organización: </span>
          <span className="truncate" title={organizationName}>
            {organizationName}
          </span>
        </div>
      )}
      <nav aria-label="Ruta actual" className="min-w-0 truncate text-sm text-slate-500 max-md:flex-1">
        <span className="font-medium text-slate-800">{breadcrumb}</span>
      </nav>
      {showSearch ? (
      <div className="relative w-full max-w-md max-md:order-last max-md:min-w-0 max-md:max-w-none max-md:basis-full">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
        <input
          ref={inputRef}
          type="text"
          value={term}
          onChange={(event) => {
            setTerm(event.target.value)
            onSearch(event.target.value)
          }}
          placeholder="Buscar materiales, SKU o descripción..."
          className="w-full rounded-md border border-slate-300 py-2 pl-9 pr-3 text-sm focus:border-blue-500 focus:outline-none md:pr-16"
        />
        <span className="pointer-events-none absolute right-2 top-1/2 hidden -translate-y-1/2 rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500 md:inline">
          Ctrl + K
        </span>
      </div>
      ) : (
        <div className="flex-1 max-md:hidden" />
      )}
      {(organizationName || onLogout || userLabel) && (
        <div className="flex shrink-0 items-center gap-2">
          {organizationName && <NotificationBell />}
          {userLabel && (
            <div role="group" aria-label="Usuario" className="flex items-center gap-2.5">
              <span
                aria-hidden="true"
                className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#dfeafe] text-xs font-[850] text-[#083D91] max-md:hidden"
              >
                {iniciales(userLabel)}
              </span>
              <span className="sr-only max-w-[12rem] text-left leading-tight lg:not-sr-only">
                <span className="block truncate text-xs font-semibold text-[#17243a]">
                  <span className="sr-only">Usuario: </span>
                  {userLabel}
                </span>
                {roleLabel && (
                  <span className="block truncate text-[10px] text-[#6b7b90]">
                    <span className="sr-only">Rol: </span>
                    {roleLabel}
                  </span>
                )}
              </span>
            </div>
          )}
          {onLogout && (
            <button
              type="button"
              disabled={cerrando}
              onClick={() => {
                setCerrando(true)
                void Promise.resolve(onLogout()).finally(() => setCerrando(false))
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 px-2.5 py-1.5 text-sm text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 max-md:min-h-11 max-md:min-w-11 max-md:justify-center"
            >
              <LogOut aria-hidden="true" className="h-4 w-4" />
              <span className="sr-only md:not-sr-only">Cerrar sesión</span>
            </button>
          )}
        </div>
      )}
    </header>
  )
}
