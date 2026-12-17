import type { Ref, RefObject } from 'react'
import {
  ArrowRightLeft,
  BarChart3,
  Boxes,
  Building2,
  Cable,
  FileBarChart,
  KeyRound,
  ShieldCheck,
  Tags,
  Users,
  Wrench,
  X,
} from 'lucide-react'
import { puedeVerPagina } from '../auth/navAccess'
import logoDms from '../assets/company_logobrand.png'
import type { NavigationTarget } from '../types'

interface NavItem {
  label: string
  page: string
  sub?: string
  icon: typeof Boxes
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Sección General', page: 'seccion-general', icon: Boxes },
  // RF-1/RF-10: una sola entrada, sin subentradas. La ruta interna
  // `fibra-optica` se conserva (identificador técnico, no texto visible).
  { label: 'Inventario FO', page: 'fibra-optica', icon: Cable },
  { label: 'Inventario por Unidad', page: 'inventario-por-equipos', icon: Wrench },
  { label: 'Transferencias', page: 'transferencias', icon: ArrowRightLeft },
  { label: 'Reportes', page: 'reportes', icon: FileBarChart },
  { label: 'Auditoría', page: 'auditoria', icon: ShieldCheck },
]

// S06 (Q10, D6): «Métricas» es la primera entrada visible y solo aparece con
// permisos explícitos (como las entradas de S01): sin `permissions` el menú
// conserva las seis entradas operativas heredadas.
const METRICAS_ITEM: NavItem = { label: 'Métricas', page: 'metricas', icon: BarChart3 }

// T28 (REQ-UI-004) + S05 (REQ-NAV-001): bajo «Configuración» van «Usuarios»,
// «Permisos» y «Gestión de catálogo» (reubicada desde Sección General en S05).
// El panel de plataforma (PA) es una entrada propia (REQ-UI-008, pantalla en T30).
const CONFIG_ITEMS: NavItem[] = [
  { label: 'Usuarios', page: 'usuarios', icon: Users },
  { label: 'Permisos', page: 'permisos', icon: KeyRound },
  { label: 'Gestión de catálogo', page: 'catalogo', icon: Tags },
]
const PLATAFORMA_ITEM: NavItem = {
  label: 'Panel de plataforma',
  page: 'plataforma',
  icon: Building2,
}

interface SidebarProps {
  current: NavigationTarget
  onNavigate: (target: NavigationTarget) => void
  /**
   * Permisos de la sesión (de /auth/me). Si se omite se muestran solo las seis
   * entradas operativas heredadas y ninguna de S01. Ocultar nunca sustituye la
   * autorización del servidor.
   */
  permissions?: readonly string[]
  /**
   * Cajón móvil (mobile-responsive, REQ-NAV-001). Todas las props son
   * opcionales y MainLayout solo las pasa bajo `md`: sin ellas el DOM de
   * escritorio no cambia (sin botón de cierre ni rol de diálogo).
   */
  id?: string
  /** Cajón abierto en móvil (bajo `md`); cerrado se oculta con CSS. */
  mobileOpen?: boolean
  /** Si se proporciona, se muestra el botón «Cerrar menú» (fuera de <nav>). */
  onClose?: () => void
  closeButtonRef?: RefObject<HTMLButtonElement | null>
  /** Contenedor del cajón para el foco atrapado (useDialogA11y). */
  ref?: Ref<HTMLElement>
}

export default function Sidebar({
  current,
  onNavigate,
  permissions,
  id,
  mobileOpen = false,
  onClose,
  closeButtonRef,
  ref,
}: SidebarProps) {
  const visible = (item: NavItem) =>
    permissions === undefined || puedeVerPagina(permissions, item.page)
  const metricas =
    permissions !== undefined && visible(METRICAS_ITEM) ? [METRICAS_ITEM] : []
  const operativos = NAV_ITEMS.filter(visible)
  const config =
    permissions === undefined ? [] : CONFIG_ITEMS.filter(visible)
  const plataforma =
    permissions !== undefined && visible(PLATAFORMA_ITEM) ? [PLATAFORMA_ITEM] : []

  const isActive = (item: NavItem) =>
    current.page === item.page && current.sub === (item.sub ?? current.sub)

  const renderItem = (item: NavItem) => {
    const active = isActive(item)
    const Icon = item.icon
    return (
      <div key={item.label}>
        <button
          type="button"
          onClick={() => onNavigate({ page: item.page, sub: item.sub })}
          title={item.label}
          aria-current={active ? 'page' : undefined}
          className={`tap flex w-full items-center justify-start gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
            active ? 'bg-blue-600 text-white' : 'hover:bg-slate-800'
          }`}
        >
          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{item.label}</span>
        </button>
      </div>
    )
  }

  return (
    <aside
      ref={ref}
      id={id}
      role={mobileOpen ? 'dialog' : undefined}
      aria-modal={mobileOpen ? true : undefined}
      aria-label={mobileOpen ? 'Menú de navegación' : undefined}
      // Bajo `md` la barra lateral es un cajón fijo fuera de pantalla; a partir
      // de `md` conserva exactamente el ancho y la altura de escritorio.
      // Al abrir, `visibility` cambia sin transición: si se interpolara, en
      // el instante inicial el cajón seguiría `hidden` y el foco inicial en
      // «Cerrar menú» fallaría en un navegador real. Cerrado conserva las
      // clases originales.
      className={`flex h-screen shrink-0 flex-col bg-slate-900 text-slate-200 md:w-64 max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-50 max-md:h-dvh max-md:w-72 max-md:max-w-[85vw] max-md:duration-200 motion-reduce:transition-none ${
        mobileOpen
          ? 'max-md:transition-[transform]'
          : 'max-md:invisible max-md:-translate-x-full max-md:transition-[transform,visibility]'
      }`}
    >
      {/* Marca corporativa (REQ-P2-UI-001): logo en la esquina superior izquierda.
          El PNG es transparente con trazos negros: se asienta sobre una ficha
          clara para conservar el contraste en el sidebar oscuro. */}
      <div className="flex h-16 items-center justify-start gap-2 border-b border-slate-700 px-3">
        <span className="flex shrink-0 items-center rounded-md bg-white px-1.5 py-1">
          <img
            src={logoDms}
            alt="Logotipo corporativo DMS Telecom"
            width={1080}
            height={413}
            className="h-8 w-auto"
          />
        </span>
        {/* mobile-responsive: bajo `md` la barra es un cajón con rótulos
            visibles; los valores base son los de escritorio (sin cambio en `md`+). */}
        <span className="text-base font-semibold text-white max-md:min-w-0 max-md:truncate">
          DMS - TELECOM
        </span>
        {onClose && (
          <button
            ref={closeButtonRef}
            type="button"
            onClick={onClose}
            aria-label="Cerrar menú"
            className="ml-auto grid shrink-0 place-items-center rounded-md text-slate-300 hover:bg-slate-800 hover:text-white max-md:h-11 max-md:w-11 md:hidden"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        )}
      </div>
      <nav
        aria-label="Navegación principal"
        className="flex-1 space-y-1 overflow-y-auto p-3 max-md:overscroll-contain"
      >
        {metricas.map(renderItem)}
        {operativos.map(renderItem)}
        {config.length > 0 && (
          <div role="group" aria-labelledby="nav-config-titulo" className="pt-3">
            <p
              id="nav-config-titulo"
              className="px-3 pb-1 text-xs font-semibold uppercase tracking-wide text-slate-400"
            >
              Configuración
            </p>
            {config.map(renderItem)}
          </div>
        )}
        {plataforma.map(renderItem)}
      </nav>
    </aside>
  )
}
