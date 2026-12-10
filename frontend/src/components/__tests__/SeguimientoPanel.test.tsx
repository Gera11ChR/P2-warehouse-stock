import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import SeguimientoPanel from '../SeguimientoPanel'
import { ToastProvider } from '../ToastProvider'
import { NavigationContext } from '../../hooks/navigationContext'
import type { AppNavigate } from '../../hooks/navigationContext'
import { useSeguimientos } from '../../hooks/useSeguimientos'
import { useEquipoInventario } from '../../hooks/useEquipoInventario'
import { useCerrarConsumo } from '../../hooks/useCerrarConsumo'
import { useCerrarSeguimiento } from '../../hooks/useCerrarSeguimiento'
import type { Seguimiento, InventarioEquipoRow } from '../../types'

vi.mock('../../hooks/useSeguimientos', () => ({ useSeguimientos: vi.fn() }))
vi.mock('../../hooks/useEquipoInventario', () => ({
  useEquipoInventario: vi.fn(),
}))
vi.mock('../../hooks/useCerrarConsumo', () => ({
  useCerrarConsumo: vi.fn(),
}))
// Evita red: el aviso de folio usa la exportación real (cubierta en el flujo).
vi.mock('../ConsumoCerradoAviso', () => ({
  default: ({ resultado }: { resultado: { folio: string } }) => (
    <p>Folio {resultado.folio}</p>
  ),
}))
vi.mock('../../hooks/useCerrarSeguimiento', () => ({
  useCerrarSeguimiento: vi.fn(),
}))

const mockedUseSeguimientos = vi.mocked(useSeguimientos)
const mockedUseEquipoInventario = vi.mocked(useEquipoInventario)
const mockedUseCerrarConsumo = vi.mocked(useCerrarConsumo)
const mockedUseCerrarSeguimiento = vi.mocked(useCerrarSeguimiento)

function fila(overrides: Partial<InventarioEquipoRow>): InventarioEquipoRow {
  return {
    equipo_id: 1,
    material_id: 10,
    codigo: 'CBL-001',
    descripcion: 'Cable UTP Cat 6',
    u_m: 'METRO (M)',
    stock_minimo: 5,
    stock_actual: 5,
    valor_unitario: 1,
    alerta_stock: false,
    estado_stock: 'OPTIMO',
    ultimo_movimiento_id: null,
    stock_minimo_local: null,
    categoria_local_id: null,
    um_local_id: null,
    stock_minimo_efectivo: 5,
    categoria_efectiva: 'Cables',
    um_efectivo: 'METRO (M)',
    ...overrides,
  }
}

function querySeguimientos(
  overrides: Partial<ReturnType<typeof useSeguimientos>> = {},
): ReturnType<typeof useSeguimientos> {
  return {
    data: [],
    isLoading: false,
    isError: false,
    error: null,
    abierta: null,
    ...overrides,
  } as ReturnType<typeof useSeguimientos>
}

const consumoMutate = vi.fn()
const cerrarMutate = vi.fn()

beforeEach(() => {
  vi.clearAllMocks()
  mockedUseCerrarConsumo.mockReturnValue({
    mutate: consumoMutate,
    isPending: false,
  } as unknown as ReturnType<typeof useCerrarConsumo>)
  mockedUseCerrarSeguimiento.mockReturnValue({
    mutate: cerrarMutate,
  } as unknown as ReturnType<typeof useCerrarSeguimiento>)
  mockedUseEquipoInventario.mockReturnValue({
    data: [fila({})],
    isLoading: false,
    isError: false,
    error: null,
  } as unknown as ReturnType<typeof useEquipoInventario>)
})

function renderPanel() {
  return render(
    <ToastProvider>
      <SeguimientoPanel equipoId={1} />
    </ToastProvider>,
  )
}

const seguimientoAbierto: Seguimiento = {
  id: 3,
  equipo_id: 1,
  fecha: '2026-09-28T10:00:00',
  observaciones: 'Obra zona norte',
  usuario: 'demo-operador',
  estado: 'ABIERTA',
  created_at: '2026-09-28T10:00:00',
  updated_at: '2026-09-28T10:00:00',
  closed_at: null,
  items: [
    {
      id: 1,
      material_id: 10,
      cantidad_tomada: 5,
      cantidad_consumida: null,
    },
  ],
}

describe('SeguimientoPanel — sin seguimiento abierto (consumo directo)', () => {
  it('renderiza el formulario de consumo directo y NO el drenaje heredado ni «Crear Seguimiento»', () => {
    mockedUseSeguimientos.mockReturnValue(querySeguimientos())
    renderPanel()

    expect(screen.getByText('Consumo de la unidad')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Cerrar consumo' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Agregar línea' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Crear Seguimiento' }),
    ).not.toBeInTheDocument()
    // AC-CUI-003.x: sin fila ABIERTA no se renderiza el panel de drenaje.
    expect(screen.queryByText(/Seguimiento abierto/)).not.toBeInTheDocument()
    expect(screen.queryByText('Cierre del seguimiento')).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Cerrar Seguimiento' }),
    ).not.toBeInTheDocument()
  })

  it('AC-CUI-002.2: Cerrar consumo → confirmación → UNA solicitud con la clave; cancelar no envía', async () => {
    const user = userEvent.setup()
    mockedUseSeguimientos.mockReturnValue(querySeguimientos())
    renderPanel()

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    // Confirmación previa: aún no hay solicitud.
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(consumoMutate).not.toHaveBeenCalled()
    await user.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancelar' }),
    )
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(consumoMutate).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    expect(consumoMutate).toHaveBeenCalledTimes(1)
    expect(consumoMutate).toHaveBeenCalledWith(
      {
        items: [{ material_id: 10, cantidad_consumida: 1 }],
        clave_idempotencia: expect.stringMatching(/^consumo-\S+$/),
      },
      expect.any(Object),
    )
  })

  it('AC-CUI-003.1: tras el éxito muestra el folio devuelto por el servidor y limpia el borrador', async () => {
    const user = userEvent.setup()
    mockedUseSeguimientos.mockReturnValue(querySeguimientos())
    consumoMutate.mockImplementation((_payload, opts) =>
      opts.onSuccess({
        folio: 'C-0088',
        folio_num: 88,
        acta_id: 41,
        seguimiento_id: 9,
        equipo_id: 1,
        fecha_cierre: '2026-12-09T10:00:00',
        materiales: [],
      }),
    )
    renderPanel()

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    expect(screen.queryByText('Folio C-0088')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    expect(screen.getByText('Folio C-0088')).toBeInTheDocument()
    expect(screen.getByText('Líneas: 0')).toBeInTheDocument()
  })
})

describe('SeguimientoPanel — con seguimiento ABIERTA (drenaje heredado)', () => {
  it('renderiza el cierre y abre el ConfirmDialog al enviar', async () => {
    const user = userEvent.setup()
    mockedUseSeguimientos.mockReturnValue(
      querySeguimientos({ abierta: seguimientoAbierto }),
    )
    renderPanel()

    expect(screen.getByText(/Seguimiento abierto — /)).toBeInTheDocument()
    // El formulario de consumo directo sigue disponible debajo del drenaje.
    expect(
      screen.getByRole('button', { name: 'Cerrar consumo' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Obra zona norte')).toBeInTheDocument()
    // Descripción presente en resumen y en el formulario de cierre.
    expect(screen.getAllByText('Cable UTP Cat 6').length).toBeGreaterThan(0)

    await user.type(screen.getByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))

    expect(screen.getByText('Cerrar seguimiento')).toBeInTheDocument()
    expect(
      screen.getByText(/Se registrará lo consumido y se descontará/),
    ).toBeInTheDocument()
    expect(cerrarMutate).not.toHaveBeenCalled()

    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    expect(cerrarMutate).toHaveBeenCalledTimes(1)
    expect(cerrarMutate).toHaveBeenCalledWith(
      {
        seguimientoId: 3,
        payload: { consumidos: [{ material_id: 10, cantidad_consumida: 2 }] },
      },
      expect.any(Object),
    )
  })
})


describe('SeguimientoPanel — Acta de Consumo tras el cierre (REQ-P2-CON-005)', () => {
  function abrirConfirmacionDeCierre() {
    cerrarMutate.mockReset()
    mockedUseSeguimientos.mockReturnValue(
      querySeguimientos({ abierta: seguimientoAbierto }),
    )
  }

  it('no muestra el aviso hasta que el servidor acepta el cierre', async () => {
    const user = userEvent.setup()
    abrirConfirmacionDeCierre()
    renderPanel()

    await user.type(screen.getByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    expect(cerrarMutate).toHaveBeenCalledTimes(1)
    expect(screen.queryByText('Acta de Consumo generada')).not.toBeInTheDocument()
  })

  it('tras el cierre exitoso informa el Acta de Consumo y navega a Reportes > Consumo del equipo', async () => {
    const user = userEvent.setup()
    const navigate = vi.fn<AppNavigate>()
    abrirConfirmacionDeCierre()
    cerrarMutate.mockImplementation((_vars, opts) => opts.onSuccess())
    render(
      <NavigationContext.Provider value={navigate}>
        <ToastProvider>
          <SeguimientoPanel equipoId={1} equipoNombre="PARTNER 2017" />
        </ToastProvider>
      </NavigationContext.Provider>,
    )

    await user.type(screen.getByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    expect(screen.getByText('Acta de Consumo generada')).toBeInTheDocument()
    expect(screen.getByText(/PARTNER 2017/)).toBeInTheDocument()

    await user.click(
      screen.getByRole('button', { name: 'Ir a Reportes > Consumo' }),
    )
    expect(navigate).toHaveBeenCalledWith({
      page: 'reportes',
      sub: 'consumo',
      equipoId: 1,
    })
  })

  it('sin navegación disponible no ofrece una acción muerta', async () => {
    const user = userEvent.setup()
    abrirConfirmacionDeCierre()
    cerrarMutate.mockImplementation((_vars, opts) => opts.onSuccess())
    renderPanel()

    await user.type(screen.getByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    expect(screen.getByText('Acta de Consumo generada')).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: /Ir a Reportes/ }),
    ).not.toBeInTheDocument()
  })
})
