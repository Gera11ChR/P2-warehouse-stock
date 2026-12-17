import { Suspense, lazy, useCallback, useRef, useState } from 'react'
import Sidebar from '../components/Sidebar'
import Header from '../components/Header'
import { useAuth } from '../auth/useAuth'
import {
  etiquetaRol,
  primeraPaginaVisible,
  puedeVerPagina,
} from '../auth/navAccess'
import { NavigationContext } from '../hooks/navigationContext'
import { useDialogA11y } from '../hooks/useDialogA11y'
import { useIsMobile } from '../hooks/useIsMobile'
import type { NavigationTarget } from '../types'

// Code-splitting por página (Constitución §7.2.2: `vite build` sin advertencias
// de tamaño de chunk). Cada página se descarga al navegar a ella.
const SeccionGeneral = lazy(() => import('../pages/SeccionGeneral'))
const FibraOptica = lazy(() => import('../pages/FibraOptica'))
const InventarioPorEquipos = lazy(() => import('../pages/InventarioPorEquipos'))
const Transferencias = lazy(() => import('../pages/Transferencias'))
const Reportes = lazy(() => import('../pages/Reportes'))
const Auditoria = lazy(() => import('../pages/Auditoria'))
const Usuarios = lazy(() => import('../pages/Usuarios'))
const Permisos = lazy(() => import('../pages/Permisos'))
const GestionCatalogo = lazy(() => import('../pages/GestionCatalogo'))
const Plataforma = lazy(() => import('../pages/Plataforma'))
const Metricas = lazy(() => import('../pages/Metricas'))

const LABELS: Record<string, string> = {
  'seccion-general': 'Sección General',
  'fibra-optica': 'Inventario FO',
  'inventario-por-equipos': 'Inventario por Unidad',
  transferencias: 'Transferencias',
  reportes: 'Reportes',
  auditoria: 'Auditoría',
  usuarios: 'Configuración / Usuarios',
  permisos: 'Configuración / Permisos',
  catalogo: 'Configuración / Gestión de catálogo',
  plataforma: 'Panel de plataforma',
  metricas: 'Métricas',
}

// `id` del cajón de navegación móvil (aria-controls del disparador).
const MENU_ID = 'menu-principal'

const SUB_LABELS: Record<string, string> = {
  entrega: 'Entrega',
  consumo: 'Consumo',
  actividades: 'Actividades',
}

export default function MainLayout() {
  const { user, logout } = useAuth()
  // Permisos tal como los entrega /auth/me (solo en memoria). El backend sigue
  // siendo la autoridad: aquí solo se decide qué mostrar (REQ-UI-004).
  const permisos = user?.permissions ?? []
  const paginaInicial = primeraPaginaVisible(permisos)
  const [route, setRoute] = useState<NavigationTarget>({
    page: paginaInicial ?? '',
  })
  const [globalSearch, setGlobalSearch] = useState('')

  // Cajón de navegación móvil (mobile-responsive, REQ-NAV-001). Solo existe
  // bajo `md`: en escritorio `drawerAbierto` es siempre falso y no se pasan
  // las props opcionales a Sidebar/Header (DOM de escritorio sin cambios).
  const isMobile = useIsMobile()
  const [navAbierta, setNavAbierta] = useState(false)
  const drawerAbierto = isMobile && navAbierta
  // Al pasar a escritorio el cajón se reinicia cerrado (no se reabre al
  // volver a móvil). Ajuste de estado durante el render, sin efecto.
  const [eraMovil, setEraMovil] = useState(isMobile)
  if (eraMovil !== isMobile) {
    setEraMovil(isMobile)
    if (!isMobile) setNavAbierta(false)
  }
  const asideRef = useRef<HTMLElement>(null)
  const cerrarMenuRef = useRef<HTMLButtonElement>(null)
  const abrirMenu = useCallback(() => setNavAbierta(true), [])
  const cerrarMenu = useCallback(() => setNavAbierta(false), [])
  // Foco inicial en «Cerrar menú», Tab atrapado, Esc cierra y el foco vuelve
  // al disparador del encabezado.
  useDialogA11y({
    open: drawerAbierto,
    onClose: cerrarMenu,
    containerRef: asideRef,
    initialFocusRef: cerrarMenuRef,
  })

  const puedeBuscar = puedeVerPagina(permisos, 'seccion-general')

  // Navegación protegida: se ignora cualquier destino que la sesión no puede ver.
  const navegar = (target: NavigationTarget) => {
    if (puedeVerPagina(permisos, target.page)) {
      setRoute(target)
      setNavAbierta(false)
    }
  }

  const handleSearch = (term: string) => {
    setGlobalSearch(term)
    navegar({ page: 'seccion-general' })
  }

  const permitida = puedeVerPagina(permisos, route.page)

  const breadcrumb = !permitida
    ? ''
    : route.sub
      ? `${LABELS[route.page] ?? ''} / ${SUB_LABELS[route.sub] ?? route.sub}`
      : LABELS[route.page] ?? ''

  return (
    <NavigationContext.Provider value={navegar}>
      <div className="flex h-screen overflow-hidden bg-slate-100 max-md:h-dvh">
        <Sidebar
          ref={asideRef}
          current={route}
          onNavigate={navegar}
          permissions={permisos}
          {...(isMobile
            ? {
                id: MENU_ID,
                mobileOpen: drawerAbierto,
                onClose: cerrarMenu,
                closeButtonRef: cerrarMenuRef,
              }
            : {})}
        />
        <div className="flex min-w-0 flex-1 flex-col" inert={drawerAbierto}>
          <Header
            breadcrumb={breadcrumb}
            onSearch={handleSearch}
            organizationName={user?.organization?.display_name ?? null}
            userLabel={user?.account.display_name}
            roleLabel={user ? etiquetaRol(user.role) : undefined}
            showSearch={puedeBuscar}
            onLogout={logout}
            {...(isMobile
              ? { onOpenMenu: abrirMenu, menuOpen: drawerAbierto, menuControlsId: MENU_ID }
              : {})}
          />
          <main className="flex-1 overflow-y-auto p-3 md:p-6">
            <Suspense
              fallback={
                <p role="status" className="text-sm text-slate-500">
                  Cargando…
                </p>
              }
            >
              {!permitida && (
                <p role="status" className="text-sm text-slate-600">
                  Su cuenta no tiene pantallas habilitadas. Contacte al
                  administrador de su organización.
                </p>
              )}
              {permitida && route.page === 'seccion-general' && (
                <SeccionGeneral globalSearch={globalSearch} />
              )}
              {permitida && route.page === 'fibra-optica' && <FibraOptica />}
              {permitida && route.page === 'inventario-por-equipos' && <InventarioPorEquipos />}
              {permitida && route.page === 'transferencias' && <Transferencias />}
              {permitida && route.page === 'reportes' && (
                <Reportes
                  key={`${route.sub ?? ''}-${route.equipoId ?? ''}-${route.actividadId ?? ''}`}
                  initialSub={route.sub}
                  initialEquipoId={route.equipoId}
                  initialActividadId={route.actividadId}
                />
              )}
              {permitida && route.page === 'auditoria' && <Auditoria />}
              {permitida && route.page === 'usuarios' && <Usuarios />}
              {permitida && route.page === 'permisos' && <Permisos />}
              {permitida && route.page === 'catalogo' && <GestionCatalogo />}
              {permitida && route.page === 'plataforma' && <Plataforma />}
              {permitida && route.page === 'metricas' && <Metricas />}
            </Suspense>
          </main>
        </div>
        {drawerAbierto && (
          <div
            aria-hidden="true"
            onClick={cerrarMenu}
            className="fixed inset-0 z-40 bg-slate-900/40 md:hidden"
          />
        )}
      </div>
    </NavigationContext.Provider>
  )
}
