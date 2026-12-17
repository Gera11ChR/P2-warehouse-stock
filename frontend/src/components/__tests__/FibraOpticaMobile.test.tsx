import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import FibraOptica from '../../pages/FibraOptica'
import { listFibraStock } from '../../services/fibra'
import type { FibraStockRow } from '../../types'
import { withAdminSession } from '../../test/adminHarness'
import { installMatchMedia } from '../../test/matchMedia'

// mobile-responsive T09b — REQ-TBL-001 / REQ-DTP-001: el Inventario FO muestra
// tarjetas SOLO en móvil (< md) y conserva la tabla en escritorio y en jsdom
// sin stub de matchMedia. Nunca se renderizan ambas vistas a la vez.

vi.mock('../../hooks/useToasts', () => ({
  useToast: () => ({ pushToast: vi.fn(), pushError: vi.fn() }),
}))

vi.mock('../../services/catalog', () => ({
  listCatalog: vi.fn().mockResolvedValue({ start_index: 1, materiales: [] }),
  listCategorias: vi.fn().mockResolvedValue([]),
  listUms: vi.fn().mockResolvedValue([]),
}))

vi.mock('../../hooks/useSeccionesTransferibles', () => ({
  useSeccionesTransferibles: () => ({
    data: [
      { almacen_id: 1, nombre: 'Inventario General', tipo: 'GENERAL', transferible: true },
      { almacen_id: 2, nombre: 'Inventario FO', tipo: 'FO', transferible: true },
    ],
  }),
}))

vi.mock('../../services/fibra', () => ({
  listFibraStock: vi.fn(),
  updateFibraMaterial: vi.fn(),
  eliminarFibraMaterial: vi.fn(),
}))

const CODIGO_LARGO = 'FO-ADSS-48H-G652D-SPAN120-CUBIERTA-DOBLE-000000000000001'
const DESCRIPCION_LARGA =
  'Cable de fibra óptica monomodo ADSS de 48 hilos con vano de 120 m y cubierta doble para tendido aéreo'

const FILAS: FibraStockRow[] = [
  {
    material_id: 1,
    codigo: CODIGO_LARGO,
    descripcion: DESCRIPCION_LARGA,
    u_m: 'M',
    stock_minimo: 500,
    stock_actual: 1250.5,
    valor_unitario: 12.5,
    alerta_stock: false,
    estado_stock: 'BAJO',
  },
  {
    material_id: 2,
    codigo: null,
    descripcion: 'Manga de empalme',
    u_m: null,
    stock_minimo: null,
    stock_actual: 4,
    valor_unitario: 300,
    alerta_stock: false,
    estado_stock: 'SIN_MINIMO',
  },
]

const ENCABEZADOS = [
  'Nº',
  'Código',
  'Descripción',
  'U.M.',
  'Stock Actual',
  'Valor Unitario',
  'Stock Mínimo',
  'Alerta Stock',
]

let media: ReturnType<typeof installMatchMedia> | null = null

afterEach(() => {
  media?.restore()
  media = null
})

function renderPagina() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  render(
    withAdminSession(
      <QueryClientProvider client={queryClient}>
        <FibraOptica />
      </QueryClientProvider>,
    ),
  )
}

describe('FibraOptica — vista de escritorio (por defecto)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(listFibraStock).mockResolvedValue(FILAS)
  })

  it('sin stub de matchMedia renderiza la tabla con sus 8 columnas y ninguna tarjeta', async () => {
    renderPagina()
    const tabla = await screen.findByRole('table')
    expect(
      within(tabla)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(ENCABEZADOS)
    expect(within(tabla).getAllByRole('row')).toHaveLength(FILAS.length + 1)
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
  })

  it('con matchMedia de escritorio la tabla se mantiene', async () => {
    media = installMatchMedia(false)
    renderPagina()
    expect(await screen.findByRole('table')).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
  })
})

describe('FibraOptica — vista móvil', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(listFibraStock).mockResolvedValue(FILAS)
  })

  it('renderiza tarjetas con etiquetas y valores, sin tabla', async () => {
    media = installMatchMedia(true)
    renderPagina()
    const lista = await screen.findByRole('list')
    expect(screen.queryByRole('table')).not.toBeInTheDocument()

    const tarjetas = within(lista).getAllByRole('listitem')
    expect(tarjetas).toHaveLength(FILAS.length)

    const primera = within(tarjetas[0])
    const boton = primera.getByRole('button')
    expect(boton).toHaveTextContent('Nº 1')
    expect(boton).toHaveTextContent(CODIGO_LARGO)
    expect(boton).toHaveTextContent(DESCRIPCION_LARGA)
    expect(primera.getAllByRole('term').map((dt) => dt.textContent)).toEqual([
      'U.M.',
      'Stock Actual',
      'Valor Unitario',
      'Stock Mínimo',
      'Alerta Stock',
    ])
    const valores = primera.getAllByRole('definition').map((dd) => dd.textContent)
    expect(valores[0]).toBe('M')
    expect(valores[1]).toBe((1250.5).toLocaleString('es-MX'))
    expect(valores[2]).toContain('MXN')
    expect(valores[3]).toBe('500')
    expect(valores[4]).toBe('Bajo')
    expect(primera.getByText('Bajo')).toHaveClass('bg-amber-100', 'text-amber-700')

    // Valores ausentes conservan el «—» de la tabla.
    const segunda = within(tarjetas[1])
    expect(segunda.getByRole('button')).toHaveTextContent('—')
    expect(segunda.getAllByRole('definition').map((dd) => dd.textContent)).toEqual([
      '—',
      '4',
      expect.stringContaining('MXN'),
      '—',
      '—',
    ])
  })

  it('tocar una tarjeta selecciona la fila: aria-pressed y barra «Seleccionado:»', async () => {
    media = installMatchMedia(true)
    const user = userEvent.setup()
    renderPagina()
    const lista = await screen.findByRole('list')
    const [primera, segunda] = within(lista).getAllByRole('button')
    expect(primera).toHaveAttribute('aria-pressed', 'false')
    expect(segunda).toHaveAttribute('aria-pressed', 'false')
    expect(screen.queryByText(/Seleccionado:/)).not.toBeInTheDocument()

    await user.click(segunda)

    expect(segunda).toHaveAttribute('aria-pressed', 'true')
    expect(primera).toHaveAttribute('aria-pressed', 'false')
    expect(segunda.closest('li')).toHaveClass('border-blue-500', 'bg-blue-50')
    expect(screen.getByText(/Seleccionado:/)).toHaveTextContent('Manga de empalme')
    expect(
      screen.getByRole('button', { name: 'Ver Detalle' }),
    ).toBeInTheDocument()
  })

  it('sin filas muestra el mensaje vacío y ninguna lista ni tabla', async () => {
    vi.mocked(listFibraStock).mockResolvedValue([])
    media = installMatchMedia(true)
    renderPagina()
    expect(
      await screen.findByText('Sin materiales en el Inventario FO.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})
