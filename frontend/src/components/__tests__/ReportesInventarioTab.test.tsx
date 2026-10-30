import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Reportes from '../../pages/Reportes'
import { ToastProvider } from '../../components/ToastProvider'
import { listEquipos } from '../../services/equipos'
import {
  descargarReporteUnidadXlsx,
  ErrorDescargaReporte,
  listarActas,
  listarReporteUnidad,
} from '../../services/reportes'
import type { ReporteUnidad } from '../../types'

// ============================================================================
// PÁGINA REPORTES — PESTAÑA «INVENTARIO» (T11, RF-14/RF-15)
//
// Integración a nivel de página completa (patrón de ReportesActividadesTab):
// capa HTTP mockeada, página y hooks REALES.
//  - La pestaña «INVENTARIO» está DESPUÉS de «Actividades» (captura de
//    referencia: Entrega, Consumo, Actividades, INVENTARIO).
//  - Su vista: selector de Unidad, tabla CANTIDAD / U.M. / DESCRIPCIÓN y los
//    botones `Exportar XLSX (INV)` / `Exportar XLSX (REF)`; sin Desde/Hasta/Acta.
//  - El selector de Unidad es COMPARTIDO con las demás pestañas y cambiarlo
//    reinicia el estado de exportación.
// ============================================================================

vi.mock('../../services/equipos', () => ({
  listEquipos: vi.fn(),
}))
vi.mock('../../services/reportes', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/reportes')>()),
  listarActas: vi.fn(),
  listarReporteUnidad: vi.fn(),
  descargarReporteUnidadXlsx: vi.fn(),
}))
vi.mock('../../utils/descargaArchivo', () => ({
  guardarBlob: vi.fn(),
  nombreArchivoDescarga: vi.fn(),
}))

const mockedListEquipos = vi.mocked(listEquipos)
const mockedListarActas = vi.mocked(listarActas)
const mockedListarUnidad = vi.mocked(listarReporteUnidad)
const mockedDescargar = vi.mocked(descargarReporteUnidadXlsx)

const EQUIPOS = [
  { equipo_id: 5, nombre: 'CONSTRUCCIÓN' },
  { equipo_id: 6, nombre: 'PARTNER 2015' },
]

const reporte = (id: number, tipo: 'inventario' | 'referencia'): ReporteUnidad => ({
  equipo_id: id,
  equipo_nombre: EQUIPOS.find((e) => e.equipo_id === id)?.nombre ?? '',
  fecha: '2026-10-28',
  lineas:
    tipo === 'inventario'
      ? [
          { material_id: 1, cantidad: 1.5, u_m: 'PZ', descripcion: `FLEJE ${id}` },
          { material_id: 2, cantidad: 33, u_m: 'PZ', descripcion: 'HEBILLAS 5/8' },
        ]
      : [{ material_id: 1, cantidad: 10, u_m: 'PZ', descripcion: `FLEJE ${id}` }],
})

function renderReportes(props: React.ComponentProps<typeof Reportes> = {}) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <Reportes {...props} />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { queryClient }
}

const tab = (nombre: string) => screen.getByRole('tab', { name: nombre })

beforeEach(() => {
  vi.clearAllMocks()
  mockedListarActas.mockResolvedValue([])
  mockedListarUnidad.mockImplementation(async (tipo, id) => reporte(id, tipo))
  mockedDescargar.mockResolvedValue({
    blob: new Blob(['x']),
    nombreArchivo: 'acta.xlsx',
  })
  mockedListEquipos.mockResolvedValue(
    EQUIPOS.map((e) => ({
      ...e,
      descripcion: null,
      is_active: true,
      integrantes: ['operador-a'],
    })),
  )
})

describe('Reportes — pestaña INVENTARIO (RF-14)', () => {
  it('es la cuarta pestaña, tras Actividades', async () => {
    renderReportes()
    await screen.findByRole('tablist', { name: 'Subsecciones de reportes' })
    expect(
      screen.getAllByRole('tab').map((t) => t.textContent),
    ).toEqual(['Entrega', 'Consumo', 'Actividades', 'INVENTARIO'])
    expect(tab('Entrega')).toHaveAttribute('aria-selected', 'true')
  })

  it('no consulta el inventario hasta abrir la pestaña', async () => {
    renderReportes()
    await screen.findByRole('tablist')
    await waitFor(() => expect(mockedListarActas).toHaveBeenCalled())
    expect(mockedListarUnidad).not.toHaveBeenCalled()
  })

  it('al abrirla: Unidad sin Desde/Hasta/Acta, los dos botones y la tabla de 3 columnas', async () => {
    const user = userEvent.setup()
    renderReportes({ initialEquipoId: 5 })
    await user.click(tab('INVENTARIO'))

    expect(tab('INVENTARIO')).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()

    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByLabelText('Unidad')).toHaveValue('5')
    expect(within(panel).queryByLabelText('Desde')).not.toBeInTheDocument()
    expect(within(panel).queryByLabelText('Hasta')).not.toBeInTheDocument()
    expect(within(panel).queryByLabelText('Acta')).not.toBeInTheDocument()

    expect(
      within(panel).getByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).toBeInTheDocument()
    expect(
      within(panel).getByRole('button', { name: 'Exportar XLSX (REF)' }),
    ).toBeInTheDocument()
    // Ya no aparecen los botones de las actas de Entrega/Consumo.
    expect(
      within(panel).queryByRole('button', { name: /Normal|Extenso/ }),
    ).not.toBeInTheDocument()

    expect(
      within(panel).getAllByRole('columnheader').map((th) => th.textContent),
    ).toEqual(['Cantidad', 'U.M.', 'Descripción'])
  })

  it('initialSub="inventario" abre la pestaña con la Unidad preseleccionada', async () => {
    renderReportes({ initialSub: 'inventario', initialEquipoId: 6 })
    expect(await screen.findByText('FLEJE 6')).toBeInTheDocument()
    expect(tab('INVENTARIO')).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Unidad')).toHaveValue('6')
    expect(mockedListarUnidad).toHaveBeenCalledWith('inventario', 6)
  })

  it('sin Unidad: pide seleccionarla y bloquea ambos botones', async () => {
    renderReportes({ initialSub: 'inventario' })
    expect(
      await screen.findByText('Selecciona una Unidad para ver su inventario.'),
    ).toBeInTheDocument()
    expect(mockedListarUnidad).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Exportar XLSX (INV)' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Exportar XLSX (REF)' })).toBeDisabled()
  })

  it('se puede llegar con el teclado (End) y la pestaña conserva a11y', async () => {
    renderReportes()
    const entrega = await screen.findByRole('tab', { name: 'Entrega' })
    entrega.focus()
    fireEvent.keyDown(entrega, { key: 'End' })
    await waitFor(() =>
      expect(tab('INVENTARIO')).toHaveAttribute('aria-selected', 'true'),
    )
    expect(tab('INVENTARIO')).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveAttribute(
      'aria-labelledby',
      tab('INVENTARIO').id,
    )
  })
})

describe('Reportes — selector de Unidad compartido (RF-14)', () => {
  it('la Unidad elegida en Entrega se conserva al abrir INVENTARIO y viceversa', async () => {
    const user = userEvent.setup()
    renderReportes()
    await screen.findByRole('option', { name: 'PARTNER 2015' })
    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    await user.click(tab('INVENTARIO'))
    expect(await screen.findByText('FLEJE 6')).toBeInTheDocument()
    expect(screen.getByLabelText('Unidad')).toHaveValue('6')

    await user.selectOptions(screen.getByLabelText('Unidad'), '5')
    await user.click(tab('Entrega'))
    expect(screen.getByLabelText('Unidad')).toHaveValue('5')
  })

  it('Desde/Hasta de las otras pestañas no se pierden al pasar por INVENTARIO', async () => {
    const user = userEvent.setup()
    renderReportes()
    await screen.findByRole('option', { name: 'CONSTRUCCIÓN' })
    fireEvent.change(screen.getByLabelText('Desde'), {
      target: { value: '2026-10-01' },
    })
    fireEvent.change(screen.getByLabelText('Hasta'), {
      target: { value: '2026-10-28' },
    })

    await user.click(tab('INVENTARIO'))
    expect(screen.queryByLabelText('Desde')).not.toBeInTheDocument()

    await user.click(tab('Entrega'))
    expect(screen.getByLabelText('Desde')).toHaveValue('2026-10-01')
    expect(screen.getByLabelText('Hasta')).toHaveValue('2026-10-28')
  })

  it('cambiar de Unidad en INVENTARIO recarga el inventario de la nueva Unidad', async () => {
    const user = userEvent.setup()
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    expect(await screen.findByText('FLEJE 6')).toBeInTheDocument()
    expect(screen.queryByText('FLEJE 5')).not.toBeInTheDocument()
    expect(mockedListarUnidad).toHaveBeenCalledWith('inventario', 6)
  })
})

describe('Reportes — exportación INV/REF desde la página (RF-15)', () => {
  it('INV y REF descargan el acta de la Unidad seleccionada', async () => {
    const user = userEvent.setup()
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    await screen.findByText('FLEJE 5')
    const inv = screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
    const ref = screen.getByRole('button', { name: 'Exportar XLSX (REF)' })
    await waitFor(() => {
      expect(inv).toBeEnabled()
      expect(ref).toBeEnabled()
    })

    await user.click(inv)
    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('inventario', 5),
    )
    await waitFor(() => expect(inv).toBeEnabled())

    await user.click(ref)
    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('referencia', 5),
    )
  })

  it('cambiar de Unidad reinicia el estado de exportación (no muestra el error de otra Unidad)', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockRejectedValue(
      new ErrorDescargaReporte(404, 'No hay líneas para el reporte indicado'),
    )
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    await screen.findByText('FLEJE 5')
    const inv = screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
    await waitFor(() => expect(inv).toBeEnabled())
    await user.click(inv)
    expect(await screen.findByRole('alert')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    await waitFor(() =>
      expect(screen.queryByRole('alert')).not.toBeInTheDocument(),
    )
    expect(await screen.findByText('FLEJE 6')).toBeInTheDocument()
  })

  it('al cambiar de pestaña y volver, la sección arranca con el estado de exportación limpio', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockRejectedValue(new ErrorDescargaReporte(422))
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    await screen.findByText('FLEJE 5')
    const inv = screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
    await waitFor(() => expect(inv).toBeEnabled())
    await user.click(inv)
    expect(await screen.findByRole('alert')).toBeInTheDocument()

    await user.click(tab('Entrega'))
    await user.click(tab('INVENTARIO'))

    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('Reportes — regresión de las pestañas existentes', () => {
  it('Entrega, Consumo y Actividades siguen mostrando Desde y Hasta', async () => {
    const user = userEvent.setup()
    renderReportes()
    for (const nombre of ['Entrega', 'Consumo', 'Actividades']) {
      await user.click(tab(nombre))
      expect(await screen.findByLabelText('Desde')).toBeInTheDocument()
      expect(screen.getByLabelText('Hasta')).toBeInTheDocument()
    }
  })

  it('Entrega conserva sus botones Normal y Extenso', async () => {
    renderReportes()
    expect(
      await screen.findByRole('button', { name: 'Exportar XLSX (Normal)' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Exportar XLSX (Extenso)' }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).not.toBeInTheDocument()
  })
})
