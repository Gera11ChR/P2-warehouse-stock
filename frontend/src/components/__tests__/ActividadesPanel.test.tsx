import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import ActividadesPanel from '../ActividadesPanel'
import { ToastProvider } from '../ToastProvider'
import { crearActividad } from '../../services/actividades'
import { listarFolios, obtenerFolio } from '../../services/folios'
import type {
  Actividad,
  FolioDetalle,
  FolioMaterial,
  FolioResumen,
} from '../../types'

// ============================================================================
// PANEL — ACTIVIDADES DE LA UNIDAD (S03: folio → actividad 1:1)
// REQ-CUI-005 (select FOLIO: solo folios de la API, por defecto el pendiente
// más reciente, líneas almacenadas, folio registrado en solo lectura, sin datos
// de muestra), REQ-ACT-017 (estados exitosa/rechazada con datos conservados).
// Hooks REALES y capa HTTP mockeada (patrón de SeguimientoPanelFlujo).
// ============================================================================

vi.mock('../../services/actividades', () => ({
  listarActividades: vi.fn(),
  crearActividad: vi.fn(),
}))
vi.mock('../../services/folios', () => ({
  listarFolios: vi.fn(),
  obtenerFolio: vi.fn(),
}))

const mListar = vi.mocked(listarFolios)
const mFolio = vi.mocked(obtenerFolio)
const mCrear = vi.mocked(crearActividad)

const cable: FolioMaterial = {
  material_id: 3,
  codigo: null,
  descripcion: 'Cable FO',
  u_m: 'MTS',
  cantidad_consumida: 4,
  valor_unitario: 7.5,
}
const conector: FolioMaterial = {
  material_id: 5,
  codigo: 'RJ45',
  descripcion: 'Conector RJ45',
  u_m: 'PZ',
  cantidad_consumida: 12,
  valor_unitario: null, // folio retroactivo: precio histórico NO disponible
}
const gratis: FolioMaterial = {
  material_id: 6,
  codigo: null,
  descripcion: 'Cinta de regalo',
  u_m: 'PZ',
  cantidad_consumida: 2,
  valor_unitario: 0, // cero REAL (no es «no disponible»)
}

// API: del más reciente al más antiguo.
const F90: FolioDetalle = {
  folio: 'C-0090',
  folio_num: 90,
  seguimiento_id: 900,
  acta_id: 40,
  fecha_cierre: '2026-10-23T09:00:00Z',
  fecha: '2026-10-23',
  actividad: { actividad_id: 12, folio: 'R0012' }, // ya registrada
  materiales: [cable],
}
const F89: FolioDetalle = {
  folio: 'C-0089',
  folio_num: 89,
  seguimiento_id: 890,
  acta_id: 39,
  fecha_cierre: '2026-10-22T09:00:00Z',
  fecha: '2026-10-22',
  actividad: null, // pendiente MÁS RECIENTE
  materiales: [cable, gratis],
}
const F88: FolioDetalle = {
  folio: 'C-0088',
  folio_num: 88,
  seguimiento_id: 880,
  acta_id: null,
  fecha_cierre: '2026-10-21T09:00:00Z',
  fecha: '2026-10-21',
  actividad: null, // pendiente más antiguo (retroactivo)
  materiales: [conector],
}
const TODOS = [F90, F89, F88]

const actividad: Actividad = {
  actividad_id: 13,
  folio: 'R0013',
  folio_num: 13,
  seguimiento_id: 890,
  equipo_id: 4,
  equipo_nombre: 'Unidad Norte',
  fecha: '2026-10-23T10:00:00Z',
  usuario: 'demo-operador',
  vehiculo: 'Camioneta 12',
  clientes: 'Cliente A',
  direcciones: 'Calle 1',
  actividades: ['Tendido de fibra'],
  comentarios: null,
  materiales: [{ ...cable, valor_unitario: 7.5 }],
}

function resumen(d: FolioDetalle): FolioResumen {
  const rest: Partial<FolioDetalle> = { ...d }
  delete rest.materiales
  return rest as FolioResumen
}

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <ActividadesPanel equipoId={4} equipoNombre="Unidad Norte" />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { claves: () => invalidate.mock.calls.map((c) => c[0]?.queryKey) }
}

const selectFolio = () => screen.getByLabelText('FOLIO') as HTMLSelectElement

beforeEach(() => {
  vi.clearAllMocks()
  mListar.mockResolvedValue(TODOS.map(resumen))
  mFolio.mockImplementation(async (_equipo, num) => {
    const f = TODOS.find((x) => x.folio_num === num)
    if (!f) throw new Error(`folio ${num} inexistente`)
    return f
  })
})

describe('ActividadesPanel — select FOLIO (REQ-CUI-005)', () => {
  it('muestra el estado de carga mientras consulta', () => {
    mListar.mockReturnValue(new Promise(() => {}))
    renderPanel()
    expect(screen.getByText('Cargando actividades...')).toBeInTheDocument()
  })

  it('FAIL-CLOSED: un error de consulta se muestra y NO se traduce a «sin folios»', async () => {
    mListar.mockRejectedValue({
      isAxiosError: true,
      response: {
        status: 403,
        data: { error: { message: 'No autorizado para esta Unidad.' } },
      },
    })
    renderPanel()
    expect(
      await screen.findByText(
        'No se pudieron consultar los folios de consumo de la unidad.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText('No autorizado para esta Unidad.')).toBeInTheDocument()
    expect(screen.queryByText(/no tiene folios de consumo/)).not.toBeInTheDocument()
  })

  it('AC-CUI-005.1: select FOLIO arriba a la derecha de MATERIALES CONSUMIDOS, solo con los folios de la API y su etiqueta `C-0088 · 21/10/2026`', async () => {
    renderPanel()
    await screen.findByText('Cable FO')

    const seccion = screen.getByRole('region', { name: 'Materiales consumidos' })
    const select = within(seccion).getByLabelText('FOLIO')
    expect(select.tagName).toBe('SELECT')
    // Mismo encabezado que el título, alineado a la derecha.
    const titulo = within(seccion).getByRole('heading', {
      name: 'Materiales Consumidos',
    })
    expect(titulo.parentElement?.parentElement).toContainElement(select)
    expect(select.parentElement?.className).toMatch(/ml-auto/)

    expect(
      within(select)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual([
      'C-0090 · 23/10/2026',
      'C-0089 · 22/10/2026',
      'C-0088 · 21/10/2026',
    ])
    expect(mListar).toHaveBeenCalledTimes(1)
    expect(mListar).toHaveBeenCalledWith(4)
  })

  it('AC-CUI-005.1: por defecto preselecciona el folio PENDIENTE más reciente y la tabla muestra sus líneas almacenadas; al cambiar de folio la tabla cambia', async () => {
    const user = userEvent.setup()
    renderPanel()

    // C-0090 es el más reciente pero ya tiene actividad: el default es C-0089.
    expect(await screen.findByText('Cable FO')).toBeInTheDocument()
    expect(selectFolio()).toHaveValue('89')
    expect(mFolio).toHaveBeenLastCalledWith(4, 89)
    expect(screen.getByText('Cinta de regalo')).toBeInTheDocument()
    expect(screen.queryByText('Conector RJ45')).not.toBeInTheDocument()

    await user.selectOptions(selectFolio(), '88')

    expect(await screen.findByText('Conector RJ45')).toBeInTheDocument()
    expect(mFolio).toHaveBeenLastCalledWith(4, 88)
    expect(screen.queryByText('Cinta de regalo')).not.toBeInTheDocument()
    expect(screen.getByText('12')).toBeInTheDocument()
    expect(screen.getByText(/Folio C-0088 cerrado el/)).toBeInTheDocument()
  })

  it('un precio histórico no disponible (null) se muestra «—», distinto de un cero real', async () => {
    const user = userEvent.setup()
    renderPanel()
    await screen.findByText('Cinta de regalo') // C-0089 (default): precio 0

    const filaCero = screen.getByText('Cinta de regalo').closest('tr')!
    expect(within(filaCero).getByText(/0\.00/)).toBeInTheDocument()
    expect(within(filaCero).queryByText('—', { selector: 'span[title]' })).toBeNull()
    expect(screen.queryByLabelText('Precio histórico no disponible')).toBeNull()

    await user.selectOptions(selectFolio(), '88') // línea con valor_unitario null
    await screen.findByText('Conector RJ45')
    const filaNula = screen.getByText('Conector RJ45').closest('tr')!
    expect(
      within(filaNula).getByLabelText('Precio histórico no disponible'),
    ).toHaveTextContent('—')
    expect(within(filaNula).queryByText(/MXN/)).not.toBeInTheDocument()
    expect(within(filaNula).queryByText(/0\.00/)).not.toBeInTheDocument()
    expect(
      screen.getByText(/Precio histórico no disponible \(folio retroactivo\)/),
    ).toBeInTheDocument()
  })

  it('AC-CUI-005.2: un folio con actividad se muestra con su folio R y el formulario no puede enviarse', async () => {
    const user = userEvent.setup()
    renderPanel()
    await screen.findByText('Cable FO')
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeEnabled()

    await user.selectOptions(selectFolio(), '90')

    expect(
      await screen.findByText('Actividad registrada — Folio R0012'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
    expect(
      screen.getByLabelText('Vehículo').closest('fieldset'),
    ).toHaveAttribute('disabled')
    expect(mCrear).not.toHaveBeenCalled()

    // Volver a un folio pendiente reactiva el formulario.
    await user.selectOptions(selectFolio(), '88')
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Confirmar' })).toBeEnabled(),
    )
    expect(screen.queryByText(/Actividad registrada/)).not.toBeInTheDocument()
  })

  it('AC-CUI-005.2: lista y detalle discrepan (otro operador confirmó entre ambas lecturas): manda el detalle → aviso con el folio R, formulario deshabilitado y la lista se recarga una vez', async () => {
    // La lista (caché) aún dice «pendiente»; el detalle ya trae la actividad.
    mListar.mockResolvedValue([resumen(F89)])
    mFolio.mockResolvedValue({
      ...F89,
      actividad: { actividad_id: 12, folio: 'R0012' },
    })
    renderPanel()

    expect(
      await screen.findByText('Actividad registrada — Folio R0012'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
    expect(
      screen.getByLabelText('Vehículo').closest('fieldset'),
    ).toHaveAttribute('disabled')

    // Se refresca la lista para que ambas coincidan; sin bucle.
    await waitFor(() => expect(mListar).toHaveBeenCalledTimes(2))
    await new Promise((r) => setTimeout(r, 50))
    expect(mListar).toHaveBeenCalledTimes(2)
    expect(mCrear).not.toHaveBeenCalled()
  })

  it('tras la recarga, si la lista ya refleja la actividad el panel sigue en solo lectura', async () => {
    const registrado = { ...F89, actividad: { actividad_id: 12, folio: 'R0012' } }
    mListar
      .mockResolvedValueOnce([resumen(F89)])
      .mockResolvedValue([resumen(registrado)])
    mFolio.mockResolvedValue(registrado)
    renderPanel()

    expect(
      await screen.findByText('Actividad registrada — Folio R0012'),
    ).toBeInTheDocument()
    await waitFor(() => expect(mListar).toHaveBeenCalledTimes(2))
    expect(screen.getByText('Actividad registrada — Folio R0012')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
  })

  it('AC-CUI-005.3: sin folios el select queda vacío con aviso, sin datos de muestra y sin poder confirmar', async () => {
    mListar.mockResolvedValue([])
    renderPanel()

    expect(
      await screen.findByText(/La unidad no tiene folios de consumo/),
    ).toBeInTheDocument()
    const select = selectFolio()
    expect(within(select).queryAllByRole('option')).toHaveLength(0)
    expect(select).toBeDisabled()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText('Cable FO')).not.toBeInTheDocument()
    expect(screen.queryByText(/C-00/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
    expect(mFolio).not.toHaveBeenCalled()
  })

  it('si todos los folios ya tienen actividad, se muestra el más reciente en solo lectura', async () => {
    mListar.mockResolvedValue([resumen(F90)])
    renderPanel()
    expect(
      await screen.findByText('Actividad registrada — Folio R0012'),
    ).toBeInTheDocument()
    expect(selectFolio()).toHaveValue('90')
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
  })

  it('FAIL-CLOSED: si falla el detalle del folio no se muestran líneas ni se puede confirmar', async () => {
    mFolio.mockRejectedValue({
      isAxiosError: true,
      response: { status: 404, data: { error: { message: 'Folio no encontrado.' } } },
    })
    renderPanel()
    expect(
      await screen.findByText(/No se pudieron cargar las líneas del folio/),
    ).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
  })

  it('no usa /actividades/pendiente (la UI solo lee folios)', async () => {
    renderPanel()
    await screen.findByText('Cable FO')
    // El servicio de actividades ya no expone /pendiente: solo se leyeron folios.
    expect(mListar).toHaveBeenCalled()
    expect(mFolio).toHaveBeenCalled()
  })
})

describe('ActividadesPanel — confirmación (REQ-ACT-017)', () => {
  async function llenar(user: ReturnType<typeof userEvent.setup>) {
    await user.type(await screen.findByLabelText('Vehículo'), 'Camioneta 12')
    await user.type(screen.getByLabelText('SOLICITANTE(S)'), 'Cliente A')
    await user.type(screen.getByLabelText('Dirección(es)'), 'Calle 1')
    await user.type(
      screen.getByLabelText('Actividad realizada 1'),
      'Tendido de fibra',
    )
  }
  async function capturarYClicConfirmar(
    user: ReturnType<typeof userEvent.setup>,
  ) {
    await llenar(user)
    // Botón del formulario (abre el diálogo de confirmación).
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))
    expect(
      screen.getByRole('heading', { name: 'Confirmar actividades' }),
    ).toBeInTheDocument()
    // Botón del diálogo: el DOM ya tiene dos «Confirmar».
    const botones = screen.getAllByRole('button', { name: 'Confirmar' })
    await user.click(botones[botones.length - 1])
  }

  it('éxito: envía el seguimiento_id del folio elegido con `clientes`, muestra folio R, invalida folios y re-lee: el folio confirmado queda de solo lectura', async () => {
    const user = userEvent.setup()
    mCrear.mockResolvedValue(actividad)
    // Tras confirmar, el servidor ya marca C-0089 como registrado (R0013).
    const registrado = { ...F89, actividad: { actividad_id: 13, folio: 'R0013' } }
    mListar
      .mockResolvedValueOnce(TODOS.map(resumen))
      .mockResolvedValue([F90, registrado, F88].map(resumen))
    const { claves } = renderPanel()

    await capturarYClicConfirmar(user)

    await waitFor(() => expect(mCrear).toHaveBeenCalledTimes(1))
    expect(mCrear).toHaveBeenCalledWith(4, {
      seguimiento_id: 890, // el del folio C-0089 (default)
      vehiculo: 'Camioneta 12',
      clientes: 'Cliente A',
      direcciones: 'Calle 1',
      actividades: ['Tendido de fibra'],
      comentarios: null,
    })

    expect(await screen.findByText('Actividad R0013 confirmada')).toBeInTheDocument()
    expect(
      await screen.findByText('Actividad confirmada — Folio R0013'),
    ).toBeInTheDocument()

    // Invalidación de folios + historial + auditoría (sin estado local).
    expect(claves()).toEqual(
      expect.arrayContaining([['folios', 4], ['actividades', 4], ['auditoria']]),
    )

    // Relectura: el selector pasa al siguiente pendiente (C-0088).
    await waitFor(() => expect(mListar).toHaveBeenCalledTimes(2))
    await waitFor(() => expect(selectFolio()).toHaveValue('88'))

    // El folio ya confirmado se ve registrado y de solo lectura.
    await user.selectOptions(selectFolio(), '89')
    expect(
      await screen.findByText('Actividad registrada — Folio R0013'),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeDisabled()
  })

  it('rechazada: muestra el mensaje del backend y conserva los datos escritos', async () => {
    const user = userEvent.setup()
    mCrear.mockRejectedValue({
      isAxiosError: true,
      response: {
        status: 409,
        data: {
          error: { message: 'El folio ya tiene una actividad registrada.' },
        },
      },
    })
    const { claves } = renderPanel()

    await capturarYClicConfirmar(user)

    expect(
      await screen.findByText('El folio ya tiene una actividad registrada.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByText(/Actividad confirmada — Folio/),
    ).not.toBeInTheDocument()
    // Los datos se conservan para reintentar (el formulario no se desmonta).
    expect(screen.getByLabelText('Vehículo')).toHaveValue('Camioneta 12')
    expect(screen.getByLabelText('Actividad realizada 1')).toHaveValue(
      'Tendido de fibra',
    )
    // Sin éxito no hay invalidación de folios/historial/auditoría.
    expect(claves()).toEqual([])
  })

  it('cancelar el diálogo no llama al backend', async () => {
    const user = userEvent.setup()
    renderPanel()
    await llenar(user)

    await user.click(screen.getByRole('button', { name: 'Confirmar' }))
    await user.click(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancelar' }),
    )

    expect(mCrear).not.toHaveBeenCalled()
    expect(
      screen.queryByRole('heading', { name: 'Confirmar actividades' }),
    ).not.toBeInTheDocument()
    // El botón del formulario sigue activo para reintentar.
    expect(screen.getByRole('button', { name: 'Confirmar' })).toBeEnabled()
  })
})
