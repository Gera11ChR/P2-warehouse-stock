import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import InventarioPorEquipos from '../InventarioPorEquipos'
import { renderAdmin, sesionOA } from '../../test/adminHarness'
import { listEquipos, inventarioEquipo } from '../../services/equipos'

// ============================================================================
// PESTAÑAS DE LA UNIDAD (S03, REQ-CUI-001)
// Etiquetas: Inventario · Configuración · Consumo · Actividades. Los `value`s
// internos y la compuerta de permisos de Configuración no cambian.
// ============================================================================

vi.mock('../../services/equipos', () => ({
  listEquipos: vi.fn(),
  inventarioEquipo: vi.fn(),
  createEquipo: vi.fn(),
  updateEquipo: vi.fn(),
  deleteEquipo: vi.fn(),
  patchInventarioLocal: vi.fn(),
}))
vi.mock('../../components/SeguimientoPanel', () => ({
  default: () => <div>panel consumo</div>,
}))
vi.mock('../../components/ActividadesPanel', () => ({
  default: () => <div>panel actividades</div>,
}))
vi.mock('../../hooks/useCategorias', () => ({ useCategorias: () => ({ data: [] }) }))
vi.mock('../../hooks/useUms', () => ({ useUms: () => ({ data: [] }) }))

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(listEquipos).mockResolvedValue([
    {
      equipo_id: 1,
      nombre: 'PARTNER 2017',
      descripcion: null,
      is_active: true,
      integrantes: [],
    },
  ])
  vi.mocked(inventarioEquipo).mockResolvedValue([])
})

async function tabs() {
  await screen.findByRole('option', { name: /PARTNER 2017/ })
  return screen
    .getAllByRole('button')
    .map((b) => b.textContent)
    .filter((t) => ['Inventario', 'Configuración', 'Consumo', 'Actividades', 'Consulta', 'CONSUMO', 'ACTIVIDADES'].includes(t ?? ''))
}

describe('InventarioPorEquipos — pestañas (REQ-CUI-001)', () => {
  it('AC-CUI-001.1: muestra Inventario, Configuración, Consumo y Actividades, en ese orden, y no Consulta/CONSUMO/ACTIVIDADES', async () => {
    renderAdmin(<InventarioPorEquipos />)

    expect(await tabs()).toEqual([
      'Inventario',
      'Configuración',
      'Consumo',
      'Actividades',
    ])
    expect(screen.queryByRole('button', { name: 'Consulta' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'CONSUMO' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'ACTIVIDADES' })).not.toBeInTheDocument()
  })

  it('AC-CUI-001.1: con una Unidad seleccionada «Consulta» no aparece en ningún lado (el select se llama «Vista de inventario»)', async () => {
    const user = userEvent.setup()
    const { container } = renderAdmin(<InventarioPorEquipos />)
    await tabs()
    await user.selectOptions(screen.getByRole('combobox', { name: /unidad/i }), '1')

    const vista = await screen.findByLabelText('Vista de inventario')
    expect(vista.tagName).toBe('SELECT')
    // Las opciones conservan sus valores.
    expect(
      within(vista)
        .getAllByRole('option')
        .map((o) => (o as HTMLOptionElement).value),
    ).toEqual(['inventario', 'descripcion', 'integrantes'])
    expect(container.textContent ?? '').not.toMatch(/\bConsulta\b/)
    expect(screen.queryByLabelText('Consulta')).not.toBeInTheDocument()
    expect(screen.queryByText('Consulta')).not.toBeInTheDocument()
  })

  it('la pestaña Configuración conserva su compuerta de permisos', async () => {
    renderAdmin(<InventarioPorEquipos />, sesionOA({ permissions: ['unidades.ver'] }))

    expect(await tabs()).toEqual(['Inventario', 'Consumo', 'Actividades'])
    expect(
      screen.queryByRole('button', { name: 'Configuración' }),
    ).not.toBeInTheDocument()
  })

  it('las pestañas conservan sus destinos (Consumo y Actividades montan su panel)', async () => {
    const user = userEvent.setup()
    renderAdmin(<InventarioPorEquipos />)
    await tabs()
    const barra = screen.getByRole('button', { name: 'Consumo' }).parentElement!

    await user.click(within(barra).getByRole('button', { name: 'Consumo' }))
    expect(screen.getByText('panel consumo')).toBeInTheDocument()

    await user.click(within(barra).getByRole('button', { name: 'Actividades' }))
    expect(screen.getByText('panel actividades')).toBeInTheDocument()
    expect(screen.queryByText('panel consumo')).not.toBeInTheDocument()

    await user.click(within(barra).getByRole('button', { name: 'Inventario' }))
    expect(screen.queryByText('panel actividades')).not.toBeInTheDocument()
  })
})
