import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import InventoryTable from '../InventoryTable'
import EquipoInventoryTable from '../EquipoInventoryTable'
import FibraOptica from '../../pages/FibraOptica'
import { listFibraStock } from '../../services/fibra'
import type {
  EstadoStock,
  FibraStockRow,
  InventarioEquipoRow,
  InventoryRow,
} from '../../types'
import { withAdminSession } from '../../test/adminHarness'

// S02 T10 — AC-HEALTH-004.2 / AC-HEALTH-005.1: la celda ALERTA STOCK de
// Inventario General, Unidades e Inventario FO muestra el badge tomado SOLO
// de `estado_stock` (Crítico rojo, Bajo ámbar, Óptimo verde, "—" sin mínimo).
// Ninguna regla local (1.5× del mínimo, stock ≤ 0) ni `alerta_stock` decide
// el badge; columnas y orden no cambian.

vi.mock('../../hooks/useToasts', () => ({
  useToast: () => ({ pushToast: vi.fn(), pushError: vi.fn() }),
}))

vi.mock('../../services/catalog', () => ({
  listCatalog: vi.fn().mockResolvedValue({ start_index: 1, materiales: [] }),
  listCategorias: vi.fn().mockResolvedValue([]),
  listUms: vi.fn().mockResolvedValue([]),
}))

vi.mock('../../hooks/useSeccionesTransferibles', () => ({
  useSeccionesTransferibles: () => ({ data: [] }),
}))

vi.mock('../../services/fibra', () => ({
  listFibraStock: vi.fn(),
  updateFibraMaterial: vi.fn(),
  eliminarFibraMaterial: vi.fn(),
}))

interface Caso {
  descripcion: string
  stock_actual: number
  stock_minimo: number | null
  alerta_stock: boolean
  estado_stock: EstadoStock
  etiqueta: string
  color: RegExp | null
}

const CASOS: Caso[] = [
  // Los cuatro estados del servidor.
  { descripcion: 'Material crítico', stock_actual: 2, stock_minimo: 5, alerta_stock: true,
    estado_stock: 'CRITICO', etiqueta: 'Crítico', color: /\bbg-red-100\b/ },
  { descripcion: 'Material bajo', stock_actual: 6, stock_minimo: 5, alerta_stock: false,
    estado_stock: 'BAJO', etiqueta: 'Bajo', color: /\bbg-amber-100\b/ },
  { descripcion: 'Material óptimo', stock_actual: 50, stock_minimo: 5, alerta_stock: false,
    estado_stock: 'OPTIMO', etiqueta: 'Óptimo', color: /\bbg-green-100\b/ },
  { descripcion: 'Material sin mínimo', stock_actual: 3, stock_minimo: null, alerta_stock: false,
    estado_stock: 'SIN_MINIMO', etiqueta: '—', color: null },
  // Antes "bajo" por la regla local 1.5× (7 ≤ 7.5); ahora sigue al servidor.
  { descripcion: 'Antes bajo por 1.5x', stock_actual: 7, stock_minimo: 5, alerta_stock: false,
    estado_stock: 'OPTIMO', etiqueta: 'Óptimo', color: /\bbg-green-100\b/ },
  // Antes "crítico" por la regla local stock ≤ 0; sin mínimo, el servidor dice SIN_MINIMO.
  { descripcion: 'Antes crítico por stock cero', stock_actual: 0, stock_minimo: null,
    alerta_stock: false, estado_stock: 'SIN_MINIMO', etiqueta: '—', color: null },
  // `alerta_stock` no decide el badge.
  { descripcion: 'Alerta sin decidir el badge', stock_actual: 5, stock_minimo: 5, alerta_stock: true,
    estado_stock: 'BAJO', etiqueta: 'Bajo', color: /\bbg-amber-100\b/ },
]

function base(caso: Caso, index: number) {
  return {
    material_id: index + 1,
    codigo: `M-${index + 1}`,
    descripcion: caso.descripcion,
    u_m: 'PZ',
    stock_minimo: caso.stock_minimo,
    stock_actual: caso.stock_actual,
    valor_unitario: 1,
    alerta_stock: caso.alerta_stock,
    estado_stock: caso.estado_stock,
  }
}

const FILAS_GENERAL: InventoryRow[] = CASOS.map((caso, i) => ({
  ...base(caso, i),
  almacen_id: 1,
  almacen: 'Inventario General',
}))

const FILAS_UNIDAD: InventarioEquipoRow[] = CASOS.map((caso, i) => ({
  ...base(caso, i),
  equipo_id: 1,
  ultimo_movimiento_id: null,
  stock_minimo_local: null,
  categoria_local_id: null,
  um_local_id: null,
  stock_minimo_efectivo: caso.stock_minimo,
  categoria_efectiva: null,
  um_efectivo: 'PZ',
}))

const FILAS_FO: FibraStockRow[] = CASOS.map((caso, i) => base(caso, i))

const COLUMNAS_GENERAL = ['Nº', 'Código', 'Descripción', 'Categoría', 'U.M.', 'Stock Actual',
  'Valor Unitario', 'Stock Mínimo', 'Alerta Stock', 'Almacén']
const COLUMNAS_UNIDAD = ['Nº', 'Código', 'Descripción', 'Categoría', 'U.M.', 'Stock Actual',
  'Valor Unitario', 'Stock Mínimo', 'Alerta Stock']
const COLUMNAS_FO = ['Nº', 'Código', 'Descripción', 'U.M.', 'Stock Actual', 'Valor Unitario',
  'Stock Mínimo', 'Alerta Stock']

function encabezados(tabla: HTMLElement): string[] {
  return within(tabla).getAllByRole('columnheader').map((th) => th.textContent ?? '')
}

function celdas(tabla: HTMLElement, descripcion: string) {
  const fila = within(tabla).getByText(descripcion).closest('tr') as HTMLElement
  const columnas = encabezados(tabla)
  const tds = within(fila).getAllByRole('cell')
  return {
    alerta: tds[columnas.indexOf('Alerta Stock')],
    stock: tds[columnas.indexOf('Stock Actual')],
  }
}

function comprobarBadges(tabla: HTMLElement) {
  for (const caso of CASOS) {
    const { alerta, stock } = celdas(tabla, caso.descripcion)
    expect(alerta).toHaveTextContent(new RegExp(`^${caso.etiqueta}$`))
    const badge = alerta.querySelector('span') as HTMLElement
    if (caso.color) {
      expect(badge.className).toMatch(caso.color)
    } else {
      expect(badge.className).toBe('text-slate-400')
    }
    // Ninguna celda conserva el chip anterior derivado de alerta_stock.
    expect(alerta).not.toHaveTextContent('Alerta Stock')
    // La píldora de Stock Actual tampoco aplica umbrales locales.
    const pildora = stock.querySelector('span') as HTMLElement
    expect(pildora.className).toMatch(caso.color ?? /\bbg-slate-100\b/)
  }
}

describe('Badge de estado_stock (S02 T10)', () => {
  it('Inventario General: badge desde estado_stock y columnas sin cambios', () => {
    render(<InventoryTable rows={FILAS_GENERAL} selectedCodigo={null} onSelect={vi.fn()} />)
    const tabla = screen.getByRole('table')
    expect(encabezados(tabla)).toEqual(COLUMNAS_GENERAL)
    comprobarBadges(tabla)
  })

  it('Unidad: badge desde estado_stock y columnas sin cambios', () => {
    render(<EquipoInventoryTable rows={FILAS_UNIDAD} />)
    const tabla = screen.getByRole('table')
    expect(encabezados(tabla)).toEqual(COLUMNAS_UNIDAD)
    comprobarBadges(tabla)
  })

  describe('Inventario FO', () => {
    beforeEach(() => {
      vi.mocked(listFibraStock).mockResolvedValue(FILAS_FO)
    })

    it('badge desde estado_stock y columnas sin cambios', async () => {
      const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
      render(
        withAdminSession(
          <QueryClientProvider client={queryClient}>
            <FibraOptica />
          </QueryClientProvider>,
        ),
      )
      await screen.findByText(CASOS[0].descripcion)
      const tabla = screen.getByRole('table')
      expect(encabezados(tabla)).toEqual(COLUMNAS_FO)
      comprobarBadges(tabla)
    })
  })
})
