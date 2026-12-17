import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Transferencias from '../../pages/Transferencias'
import { listFibraStock } from '../../services/fibra'
import { stockSeccion } from '../../services/inventory'
import { listEquipos, inventarioEquipo } from '../../services/equipos'
import {
  eliminarBorrador,
  listMovimientos,
  procesarMovimiento,
} from '../../services/movimientos'
import type { Movimiento } from '../../types'
import { withAdminSession } from '../../test/adminHarness'
import { installMatchMedia } from '../../test/matchMedia'

// mobile-responsive T09d — REQ-TBL-001 / REQ-DTP-001: los materiales
// disponibles de Transferencias se muestran como tarjetas SOLO en móvil
// (< md); escritorio y jsdom sin stub conservan la tabla. Nunca ambas.
// T09e: lo mismo para el historial de movimientos, con sus acciones.

vi.mock('../../hooks/useToasts', () => ({
  useToast: () => ({ pushToast: vi.fn(), pushError: vi.fn() }),
}))

vi.mock('../../hooks/useSeccionesTransferibles', () => ({
  useSeccionesTransferibles: () => ({
    data: [
      { almacen_id: 1, nombre: 'Inventario General', tipo: 'GENERAL', transferible: true },
      { almacen_id: 2, nombre: 'Inventario FO', tipo: 'FO', transferible: true },
    ],
  }),
}))

vi.mock('../../services/equipos', () => ({
  listEquipos: vi.fn(),
  inventarioEquipo: vi.fn(),
}))

vi.mock('../../services/inventory', () => ({
  stockSeccion: vi.fn(),
  getResumenGeneral: vi.fn().mockResolvedValue({ valor_total: 0, moneda: 'MXN' }),
}))

vi.mock('../../services/fibra', () => ({
  listFibraStock: vi.fn(),
}))

vi.mock('../../services/movimientos', () => ({
  listMovimientos: vi.fn(),
  crearBorrador: vi.fn(),
  procesarMovimiento: vi.fn(),
  eliminarBorrador: vi.fn(),
  cancelarMovimiento: vi.fn(),
}))

const CODIGO_LARGO = 'FO-ADSS-48H-G652D-SPAN120-CUBIERTA-DOBLE-000000000000001'
const DESCRIPCION_LARGA =
  'Cable de fibra óptica monomodo ADSS de 48 hilos con vano de 120 m y cubierta doble para tendido aéreo'

const STOCK_FO = [
  {
    material_id: 1,
    codigo: CODIGO_LARGO,
    descripcion: DESCRIPCION_LARGA,
    u_m: 'M',
    stock_minimo: null,
    stock_actual: 1250.5,
    valor_unitario: 12.5,
    alerta_stock: false,
    estado_stock: 'SIN_MINIMO',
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

let media: ReturnType<typeof installMatchMedia> | null = null

afterEach(() => {
  media?.restore()
  media = null
})

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(listFibraStock).mockResolvedValue(STOCK_FO as never)
  vi.mocked(stockSeccion).mockResolvedValue([])
  vi.mocked(listEquipos).mockResolvedValue([
    { equipo_id: 5, nombre: 'Equipo QA', descripcion: null, is_active: true, integrantes: [] },
  ])
  vi.mocked(inventarioEquipo).mockResolvedValue([])
  vi.mocked(listMovimientos).mockResolvedValue([])
})

function renderPagina() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  render(
    withAdminSession(
      <QueryClientProvider client={queryClient}>
        <Transferencias />
      </QueryClientProvider>,
    ),
  )
}

/** Origen = Inventario FO para poblar los materiales disponibles. */
async function elegirOrigenFo(user: ReturnType<typeof userEvent.setup>) {
  const combos = await screen.findAllByRole('combobox')
  await user.selectOptions(combos[0], '2')
  await screen.findByText('Manga de empalme')
}

describe('Transferencias — materiales disponibles en escritorio (por defecto)', () => {
  it('sin stub de matchMedia mantiene la tabla y ninguna tarjeta', async () => {
    const user = userEvent.setup()
    renderPagina()
    await elegirOrigenFo(user)

    const tabla = screen.getByText('Manga de empalme').closest('table')
    expect(tabla).not.toBeNull()
    expect(
      within(tabla as HTMLTableElement)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Nº', 'Código', 'Descripción', 'U.M.', 'Disponible', ''])
    for (const boton of screen.getAllByRole('button', { name: /Agregar/ })) {
      expect(boton.closest('ul')).toBeNull()
      expect(boton.closest('tr')).not.toBeNull()
    }
  })
})

describe('Transferencias — materiales disponibles en móvil', () => {
  it('renderiza tarjetas con etiquetas, valores y textos largos, sin tabla', async () => {
    media = installMatchMedia(true)
    const user = userEvent.setup()
    renderPagina()
    await elegirOrigenFo(user)

    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    const botones = screen.getAllByRole('button', { name: /Agregar/ })
    expect(botones).toHaveLength(STOCK_FO.length)
    const lista = botones[0].closest('ul') as HTMLUListElement
    expect(lista).toHaveAttribute('role', 'list')
    const tarjetas = within(lista).getAllByRole('listitem')
    expect(tarjetas).toHaveLength(STOCK_FO.length)

    const primera = within(tarjetas[0])
    expect(tarjetas[0]).toHaveTextContent('Nº 1')
    expect(primera.getByText(CODIGO_LARGO)).toBeInTheDocument()
    expect(primera.getByText(DESCRIPCION_LARGA)).toBeInTheDocument()
    expect(primera.getAllByRole('term').map((dt) => dt.textContent)).toEqual([
      'U.M.',
      'Disponible',
    ])
    expect(primera.getAllByRole('definition').map((dd) => dd.textContent)).toEqual([
      'M',
      (1250.5).toLocaleString('es-MX'),
    ])

    const segunda = within(tarjetas[1])
    expect(tarjetas[1]).toHaveTextContent('Nº 2')
    expect(segunda.getAllByRole('definition').map((dd) => dd.textContent)).toEqual([
      '—',
      '4',
    ])
    // Cada tarjeta tiene una sola acción: «Agregar».
    for (const tarjeta of tarjetas) {
      expect(within(tarjeta).getAllByRole('button')).toHaveLength(1)
    }
  })

  it('«Agregar» añade la línea al carrito una vez y luego queda deshabilitado', async () => {
    media = installMatchMedia(true)
    const user = userEvent.setup()
    renderPagina()
    await elegirOrigenFo(user)

    expect(screen.getByRole('heading', { name: 'Carrito (0)' })).toBeInTheDocument()
    const [agregarPrimera, agregarSegunda] = screen.getAllByRole('button', {
      name: /Agregar/,
    })
    expect(agregarPrimera).toBeEnabled()

    await user.click(agregarSegunda)

    expect(screen.getByRole('heading', { name: 'Carrito (1)' })).toBeInTheDocument()
    expect(agregarSegunda).toBeDisabled()
    expect(agregarPrimera).toBeEnabled()

    // Un segundo clic sobre el deshabilitado no duplica la línea.
    await user.click(agregarSegunda)
    expect(screen.getByRole('heading', { name: 'Carrito (1)' })).toBeInTheDocument()
  })

  it('sin filas muestra el mensaje vacío (TEAMS) y ninguna lista ni tabla', async () => {
    media = installMatchMedia(true)
    renderPagina()
    expect(
      await screen.findByText('Seleccione una sección origen para ver su inventario.'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Agregar/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})

const MOVIMIENTOS: Movimiento[] = [
  {
    id: 101,
    tipo_movimiento: 'TEAMS',
    estado: 'BORRADOR',
    usuario: 'qa',
    origen_almacen_id: 1,
    destino_almacen_id: null,
    origen_equipo_id: null,
    destino_equipo_id: 5,
    observaciones: null,
    detalle: [
      { material_id: 1, cantidad: 2 },
      { material_id: 2, cantidad: 1 },
    ],
  },
  {
    id: 102,
    tipo_movimiento: 'TEAMS',
    estado: 'CONFIRMADO',
    usuario: 'qa',
    origen_almacen_id: 2,
    destino_almacen_id: null,
    origen_equipo_id: null,
    destino_equipo_id: 5,
    observaciones: null,
    detalle: [{ material_id: 1, cantidad: 3 }],
  },
  {
    id: 103,
    tipo_movimiento: 'DEVOL',
    estado: 'CANCELADO',
    usuario: 'qa',
    origen_almacen_id: null,
    destino_almacen_id: 1,
    origen_equipo_id: 5,
    destino_equipo_id: null,
    observaciones: null,
    detalle: [{ material_id: 2, cantidad: 1 }],
  },
]

describe('Transferencias — historial en escritorio (por defecto)', () => {
  beforeEach(() => {
    vi.mocked(listMovimientos).mockResolvedValue(MOVIMIENTOS)
  })

  it('sin stub de matchMedia mantiene la tabla del historial y ninguna tarjeta', async () => {
    renderPagina()
    const celda = await screen.findByText('101')
    const tabla = celda.closest('table') as HTMLTableElement
    expect(tabla).not.toBeNull()
    expect(
      within(tabla)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['ID', 'Tipo', 'Recorrido', 'Líneas', 'Estado', ''])
    expect(within(tabla).getAllByRole('row')).toHaveLength(MOVIMIENTOS.length + 1)
    expect(screen.queryByText('ID 101')).not.toBeInTheDocument()
  })
})

describe('Transferencias — historial en móvil', () => {
  beforeEach(() => {
    vi.mocked(listMovimientos).mockResolvedValue(MOVIMIENTOS)
    vi.mocked(procesarMovimiento).mockResolvedValue(undefined as never)
    vi.mocked(eliminarBorrador).mockResolvedValue(undefined as never)
  })

  async function tarjetasHistorial() {
    const cabecera = await screen.findByText('ID 101')
    const lista = cabecera.closest('ul') as HTMLUListElement
    expect(lista).toHaveAttribute('role', 'list')
    return within(lista).getAllByRole('listitem')
  }

  it('renderiza tarjetas con ID, Tipo, Recorrido, Líneas y Estado, sin tabla', async () => {
    media = installMatchMedia(true)
    renderPagina()
    const tarjetas = await tarjetasHistorial()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(tarjetas).toHaveLength(MOVIMIENTOS.length)

    const borrador = within(tarjetas[0])
    expect(tarjetas[0]).toHaveTextContent('ID 101')
    expect(borrador.getByText('TRANSF')).toBeInTheDocument()
    expect(borrador.getAllByRole('term').map((dt) => dt.textContent)).toEqual([
      'Recorrido',
      'Líneas',
      'Estado',
    ])
    const valores = borrador.getAllByRole('definition').map((dd) => dd.textContent)
    expect(valores[0]).toContain('→ Equipo QA')
    expect(valores[1]).toBe('2')
    expect(valores[2]).toBe('Borrador')
    expect(borrador.getByText('Borrador')).toHaveClass('bg-slate-100', 'text-slate-700')

    expect(within(tarjetas[1]).getByText('Confirmado')).toHaveClass(
      'bg-green-100',
      'text-green-700',
    )
    const devolucion = within(tarjetas[2])
    expect(devolucion.getByText('DEVOL')).toBeInTheDocument()
    expect(devolucion.getAllByRole('definition')[0].textContent).toMatch(/^Equipo QA → /)
    expect(devolucion.getByText('Cancelado')).toHaveClass('bg-red-100', 'text-red-700')
  })

  it('BORRADOR ofrece Procesar y Eliminar con las mismas mutaciones', async () => {
    media = installMatchMedia(true)
    const user = userEvent.setup()
    renderPagina()
    const [borrador] = await tarjetasHistorial()
    expect(
      within(borrador)
        .getAllByRole('button')
        .map((b) => b.textContent),
    ).toEqual(['Procesar', 'Eliminar'])

    await user.click(within(borrador).getByRole('button', { name: 'Procesar' }))
    expect(procesarMovimiento).toHaveBeenCalledTimes(1)
    expect(vi.mocked(procesarMovimiento).mock.calls[0][0]).toBe(101)

    await user.click(within(borrador).getByRole('button', { name: 'Eliminar' }))
    expect(eliminarBorrador).toHaveBeenCalledTimes(1)
    expect(vi.mocked(eliminarBorrador).mock.calls[0][0]).toBe(101)
  })

  it('CONFIRMADO ofrece «Cancelar», que abre el modal de cancelación', async () => {
    media = installMatchMedia(true)
    const user = userEvent.setup()
    renderPagina()
    const [, confirmado] = await tarjetasHistorial()
    expect(within(confirmado).getAllByRole('button')).toHaveLength(1)
    expect(screen.queryByText('Cancelar Movimiento')).not.toBeInTheDocument()

    await user.click(within(confirmado).getByRole('button', { name: /Cancelar/ }))

    expect(await screen.findByText('Cancelar Movimiento')).toBeInTheDocument()
  })

  it('CANCELADO muestra el botón deshabilitado de movimiento revertido', async () => {
    media = installMatchMedia(true)
    renderPagina()
    const [, , cancelado] = await tarjetasHistorial()
    const botones = within(cancelado).getAllByRole('button')
    expect(botones).toHaveLength(1)
    expect(botones[0]).toHaveTextContent('Movimiento Revertido / Cancelado')
    expect(botones[0]).toHaveAttribute('title', 'Movimiento Revertido / Cancelado')
    expect(botones[0]).toBeDisabled()
  })

  it('sin movimientos muestra «Sin movimientos.» y ninguna tarjeta de historial', async () => {
    vi.mocked(listMovimientos).mockResolvedValue([])
    media = installMatchMedia(true)
    renderPagina()
    expect(await screen.findByText('Sin movimientos.')).toBeInTheDocument()
    expect(screen.queryByText(/^ID \d+/)).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})
