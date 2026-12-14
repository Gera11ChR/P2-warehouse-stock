import CatalogManagementPanel from '../components/CatalogManagementPanel'

// S05 (REQ-NAV-001, REQ-CAT-001) — Configuración → Gestión de catálogo.
// Reubicación pura: el bloque se trasladó tal cual desde Sección General y
// reutiliza el mismo CatalogManagementPanel (sin lógica, consultas ni estado
// propios). La visibilidad exige `catalogo.admin` (navAccess); la autoridad
// de validación y RBAC sigue siendo del backend.

export default function GestionCatalogo() {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="text-lg font-semibold text-slate-800">
        Gestión de catálogo — Categorías y Unidades de Medida
      </h3>
      <p className="mt-1 text-xs text-slate-500">
        Cree, renombre o desactive (soft-delete) categorías y unidades de
        medida. La autoridad de validación y RBAC es del backend.
      </p>
      <div className="mt-4">
        <CatalogManagementPanel />
      </div>
    </section>
  )
}
