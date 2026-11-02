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
// PÁGINA REPORTES — PESTAÑA «Inventario» (T11, RF-9/RF-10; RF-14/RF-15)
//
// Integración a nivel de página completa (patrón de ReportesActividadesTab):
// capa HTTP mockeada, página y hooks REALES.
//  - La pestaña «Inventario» está DESPUÉS de «Actividades» (captura de
//    referencia: Entrega, Consumo, Actividades, Inventario).
//  - Su vista: selector de Unidad, selector «Documento» (Inventario por
//    defecto | Referencia), tabla CANTIDAD / U.M. / DESCRIPCIÓN y UN ÚNICO botón
//    dinámico `Exportar XLSX (INV)` o `Exportar XLSX (REF)` que sigue al
//    Documento elegido (RF-9, RF-10); sin Desde/Hasta/Acta.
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

// Las líneas de Referencia usan una descripción distinta de las de Inventario
// para poder distinguir en pantalla qué documento está visible.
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
      : [{ material_id: 1, cantidad: 10, u_m: 'PZ', descripcion: `FLEJE REF ${id}` }],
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

describe('Reportes — pestaña Inventario (RF-14)', () => {
  it('es la cuarta pestaña, tras Actividades', async () => {
    renderReportes()
    await screen.findByRole('tablist', { name: 'Subsecciones de reportes' })
    expect(
      screen.getAllByRole('tab').map((t) => t.textContent),
    ).toEqual(['Entrega', 'Consumo', 'Actividades', 'Inventario'])
    expect(tab('Entrega')).toHaveAttribute('aria-selected', 'true')
  })

  it('no consulta el inventario hasta abrir la pestaña', async () => {
    renderReportes()
    await screen.findByRole('tablist')
    await waitFor(() => expect(mockedListarActas).toHaveBeenCalled())
    expect(mockedListarUnidad).not.toHaveBeenCalled()
  })

  it('al abrirla: Unidad y Documento (Inventario) sin Desde/Hasta/Acta, botón único INV y la tabla de 3 columnas', async () => {
    const user = userEvent.setup()
    renderReportes({ initialEquipoId: 5 })
    await user.click(tab('Inventario'))

    expect(tab('Inventario')).toHaveAttribute('aria-selected', 'true')
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()

    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByLabelText('Unidad')).toHaveValue('5')
    expect(within(panel).queryByLabelText('Desde')).not.toBeInTheDocument()
    expect(within(panel).queryByLabelText('Hasta')).not.toBeInTheDocument()
    expect(within(panel).queryByLabelText('Acta')).not.toBeInTheDocument()

    // RF-9: selector Documento con Inventario por defecto y botón ÚNICO INV.
    expect(within(panel).getByLabelText('Documento')).toHaveValue('inventario')
    expect(
      within(panel).getByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).toBeInTheDocument()
    expect(
      within(panel).queryByRole('button', { name: 'Exportar XLSX (REF)' }),
    ).not.toBeInTheDocument()
    expect(within(panel).getAllByRole('button', { name: /Exportar XLSX/ })).toHaveLength(1)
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
    expect(tab('Inventario')).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Unidad')).toHaveValue('6')
    expect(mockedListarUnidad).toHaveBeenCalledWith('inventario', 6)
  })

  it('sin Unidad: pide seleccionarla y bloquea el botón único con su motivo', async () => {
    renderReportes({ initialSub: 'inventario' })
    expect(
      await screen.findByText('Selecciona una Unidad para ver su inventario.'),
    ).toBeInTheDocument()
    expect(mockedListarUnidad).not.toHaveBeenCalled()
    const inv = screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
    expect(inv).toBeDisabled()
    expect(inv).toHaveAccessibleDescription(
      'Selecciona una Unidad para poder exportar.',
    )
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (REF)' }),
    ).not.toBeInTheDocument()
  })

  it('se puede llegar con el teclado (End) y la pestaña conserva a11y', async () => {
    renderReportes()
    const entrega = await screen.findByRole('tab', { name: 'Entrega' })
    entrega.focus()
    fireEvent.keyDown(entrega, { key: 'End' })
    await waitFor(() =>
      expect(tab('Inventario')).toHaveAttribute('aria-selected', 'true'),
    )
    expect(tab('Inventario')).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveAttribute(
      'aria-labelledby',
      tab('Inventario').id,
    )
  })
})

describe('Reportes — selector de Unidad compartido (RF-14)', () => {
  it('la Unidad elegida en Entrega se conserva al abrir Inventario y viceversa', async () => {
    const user = userEvent.setup()
    renderReportes()
    await screen.findByRole('option', { name: 'PARTNER 2015' })
    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    await user.click(tab('Inventario'))
    expect(await screen.findByText('FLEJE 6')).toBeInTheDocument()
    expect(screen.getByLabelText('Unidad')).toHaveValue('6')

    await user.selectOptions(screen.getByLabelText('Unidad'), '5')
    await user.click(tab('Entrega'))
    expect(screen.getByLabelText('Unidad')).toHaveValue('5')
  })

  it('Desde/Hasta de las otras pestañas no se pierden al pasar por Inventario', async () => {
    const user = userEvent.setup()
    renderReportes()
    await screen.findByRole('option', { name: 'CONSTRUCCIÓN' })
    fireEvent.change(screen.getByLabelText('Desde'), {
      target: { value: '2026-10-01' },
    })
    fireEvent.change(screen.getByLabelText('Hasta'), {
      target: { value: '2026-10-28' },
    })

    await user.click(tab('Inventario'))
    expect(screen.queryByLabelText('Desde')).not.toBeInTheDocument()

    await user.click(tab('Entrega'))
    expect(screen.getByLabelText('Desde')).toHaveValue('2026-10-01')
    expect(screen.getByLabelText('Hasta')).toHaveValue('2026-10-28')
  })

  it('cambiar de Unidad en Inventario recarga el inventario de la nueva Unidad', async () => {
    const user = userEvent.setup()
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    expect(await screen.findByText('FLEJE 6')).toBeInTheDocument()
    expect(screen.queryByText('FLEJE 5')).not.toBeInTheDocument()
    expect(mockedListarUnidad).toHaveBeenCalledWith('inventario', 6)
  })
})

describe('Reportes — exportación INV/REF desde la página (RF-9, RF-10, RF-15)', () => {
  it('el botón único descarga INV y, tras elegir Documento = Referencia, REF de la Unidad seleccionada', async () => {
    const user = userEvent.setup()
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    await screen.findByText('FLEJE 5')
    const inv = screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
    await waitFor(() => expect(inv).toBeEnabled())

    await user.click(inv)
    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('inventario', 5),
    )
    expect(mockedDescargar).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(inv).toBeEnabled())

    await user.selectOptions(screen.getByLabelText('Documento'), 'referencia')
    const ref = await screen.findByRole('button', {
      name: 'Exportar XLSX (REF)',
    })
    await waitFor(() => expect(ref).toBeEnabled())
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).not.toBeInTheDocument()

    await user.click(ref)
    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('referencia', 5),
    )
    expect(mockedDescargar).toHaveBeenCalledTimes(2)
  })

  it('RF-9/RF-10: elegir Documento = Referencia muestra sus filas y el botón pasa a REF', async () => {
    const user = userEvent.setup()
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()
    expect(screen.getByText('HEBILLAS 5/8')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Documento'), 'referencia')

    expect(screen.getByLabelText('Documento')).toHaveValue('referencia')
    expect(await screen.findByText('FLEJE REF 5')).toBeInTheDocument()
    // Las filas de Inventario ya no se muestran: la verdad es el JSON de la Referencia.
    expect(screen.queryByText('FLEJE 5')).not.toBeInTheDocument()
    expect(screen.queryByText('HEBILLAS 5/8')).not.toBeInTheDocument()
    expect(mockedListarUnidad).toHaveBeenCalledWith('referencia', 5)

    const ref = screen.getByRole('button', { name: 'Exportar XLSX (REF)' })
    await waitFor(() => expect(ref).toBeEnabled())
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).not.toBeInTheDocument()
    expect(
      screen.getAllByRole('columnheader').map((th) => th.textContent),
    ).toEqual(['Cantidad', 'U.M.', 'Descripción'])
    expect(mockedDescargar).not.toHaveBeenCalled()

    // Volver a Inventario devuelve sus filas y el botón INV.
    await user.selectOptions(screen.getByLabelText('Documento'), 'inventario')
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).toBeInTheDocument()
  })

  it('RF-10/RF-11: Referencia vacía muestra su aviso, mantiene REF deshabilitado y no descarga', async () => {
    const user = userEvent.setup()
    mockedListarUnidad.mockImplementation(async (tipo, id) => ({
      ...reporte(id, tipo),
      lineas: tipo === 'referencia' ? [] : reporte(id, tipo).lineas,
    }))
    renderReportes({ initialSub: 'inventario', initialEquipoId: 5 })
    expect(await screen.findByText('FLEJE 5')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Documento'), 'referencia')

    const aviso =
      'La Referencia de la Unidad está vacía; no hay nada que exportar'
    // El mismo texto aparece como aviso de la vista y como motivo del botón.
    expect(await screen.findAllByText(aviso)).toHaveLength(2)
    expect(screen.queryByText('FLEJE 5')).not.toBeInTheDocument()
    expect(screen.queryByRole('columnheader')).not.toBeInTheDocument()

    const ref = screen.getByRole('button', { name: 'Exportar XLSX (REF)' })
    expect(ref).toBeDisabled()
    expect(ref).toHaveAccessibleDescription(aviso)

    await user.click(ref)
    expect(mockedDescargar).not.toHaveBeenCalled()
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
    await user.click(tab('Inventario'))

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
