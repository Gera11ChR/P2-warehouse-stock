import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components/ToastProvider'
import GestionCatalogo from '../GestionCatalogo'

// S05 (AC-NAV-001.1, AC-CAT-001.1): la pantalla de Configuración → Gestión de
// catálogo monta el MISMO CatalogManagementPanel (sin subsistema duplicado).
// Los hooks de datos se simulan: aquí solo se prueba la composición.

vi.mock('../../hooks/useCategorias', () => ({
  useCategorias: () => ({
    data: [{ id: 1, nombre: 'Cables', is_active: true }],
    isLoading: false,
    isError: false,
  }),
}))
vi.mock('../../hooks/useUms', () => ({
  useUms: () => ({
    data: [{ id: 1, nombre: 'Metros', is_active: true }],
    isLoading: false,
    isError: false,
  }),
}))
vi.mock('../../hooks/useCategoriaAdmin', () => ({
  useCategoriaAdmin: () => ({
    renombrar: { mutate: vi.fn() },
    eliminar: { mutate: vi.fn() },
  }),
}))
vi.mock('../../hooks/useUmAdmin', () => ({
  useUmAdmin: () => ({
    crear: { mutate: vi.fn() },
    renombrar: { mutate: vi.fn() },
    eliminar: { mutate: vi.fn() },
  }),
}))

function renderPagina() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <GestionCatalogo />
      </ToastProvider>
    </QueryClientProvider>,
  )
}

describe('GestionCatalogo — Configuración → Gestión de catálogo (S05)', () => {
  it('muestra el encabezado reubicado y los bloques Categorías y Unidades de Medida', () => {
    renderPagina()

    expect(
      screen.getByRole('heading', {
        name: 'Gestión de catálogo — Categorías y Unidades de Medida',
      }),
    ).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Categorías' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Unidades de Medida' })).toBeInTheDocument()
    expect(screen.getByText('Cables')).toBeInTheDocument()
    expect(screen.getByText('Metros')).toBeInTheDocument()
  })

  it('conserva las operaciones existentes del panel (crear, renombrar y eliminar)', () => {
    renderPagina()

    expect(screen.getAllByRole('button', { name: /Nueva/ })).toHaveLength(2)
    for (const nombre of [
      'Modificar categoría Cables',
      'Eliminar categoría Cables',
      'Modificar U.M. Metros',
      'Eliminar U.M. Metros',
    ]) {
      expect(screen.getByRole('button', { name: nombre })).toBeInTheDocument()
    }
  })
})
