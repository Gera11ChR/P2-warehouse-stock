import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useState } from 'react'
import ReporteInventarioSeccion from '../ReporteInventarioSeccion'
import {
  descargarReporteUnidadXlsx,
  ErrorDescargaReporte,
  listarReporteUnidad,
} from '../../services/reportes'
import { guardarBlob } from '../../utils/descargaArchivo'
import type { ReporteUnidad, ReporteUnidadTipo } from '../../types'

// ============================================================================
// SUBSECCIÓN REPORTES › INVENTARIO — integración (T10, RF-14/RF-15)
// Hooks REALES y capa HTTP mockeada (patrón de ReporteActividadesSeccion).
// ============================================================================

vi.mock('../../services/reportes', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/reportes')>()),
  listarReporteUnidad: vi.fn(),
  descargarReporteUnidadXlsx: vi.fn(),
}))
vi.mock('../../utils/descargaArchivo', () => ({
  guardarBlob: vi.fn(),
  nombreArchivoDescarga: vi.fn(),
}))

const mockedListar = vi.mocked(listarReporteUnidad)
const mockedDescargar = vi.mocked(descargarReporteUnidadXlsx)

const EQUIPOS = [
  { equipo_id: 5, nombre: 'CONSTRUCCIÓN' },
  { equipo_id: 6, nombre: 'PARTNER 2015' },
]

const reporte = (
  equipoId: number,
  lineas: ReporteUnidad['lineas'],
): ReporteUnidad => ({
  equipo_id: equipoId,
  equipo_nombre: EQUIPOS.find((e) => e.equipo_id === equipoId)?.nombre ?? '',
  fecha: '2026-10-28',
  lineas,
})

const LINEAS_INV = [
  { material_id: 1, cantidad: 1.5, u_m: 'PZ', descripcion: 'FLEJE' },
  { material_id: 2, cantidad: 33, u_m: null, descripcion: 'HEBILLAS 5/8' },
]
const LINEAS_REF = [
  { material_id: 1, cantidad: 10, u_m: 'PZ', descripcion: 'FLEJE' },
]

/** Respuestas por (tipo, Unidad); por defecto ambas con líneas. */
let datos: Record<string, ReporteUnidad['lineas']> = {}
function configurarListado() {
  mockedListar.mockImplementation(async (tipo: ReporteUnidadTipo, id: number) => {
    const clave = `${tipo}:${id}`
    return reporte(
      id,
      clave in datos
        ? datos[clave]
        : tipo === 'inventario'
          ? LINEAS_INV
          : LINEAS_REF,
    )
  })
}

function Controlado({ inicial = 5 as number | null }) {
  const [equipoId, setEquipoId] = useState<number | null>(inicial)
  return (
    <ReporteInventarioSeccion
      equipos={EQUIPOS}
      equipoId={equipoId}
      onEquipoChange={setEquipoId}
    />
  )
}

function renderSeccion(inicial: number | null = 5) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  render(
    <QueryClientProvider client={queryClient}>
      <Controlado inicial={inicial} />
    </QueryClientProvider>,
  )
}

const botonInv = () => screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
const botonRef = () => screen.getByRole('button', { name: 'Exportar XLSX (REF)' })

beforeEach(() => {
  vi.clearAllMocks()
  datos = {}
  configurarListado()
  mockedDescargar.mockResolvedValue({
    blob: new Blob(['x']),
    nombreArchivo: 'acta.xlsx',
  })
})

describe('ReporteInventarioSeccion — estructura (RF-14)', () => {
  it('muestra Unidad y tabla CANTIDAD / U.M. / DESCRIPCIÓN, sin Desde/Hasta/Acta', async () => {
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()

    expect(screen.getByLabelText('Unidad')).toHaveValue('5')
    expect(screen.queryByLabelText('Desde')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Hasta')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Acta')).not.toBeInTheDocument()

    expect(
      screen.getAllByRole('columnheader').map((th) => th.textContent),
    ).toEqual(['Cantidad', 'U.M.', 'Descripción'])
    expect(screen.queryByText(/categor/i)).not.toBeInTheDocument()

    const filas = screen.getAllByRole('row').slice(1)
    expect(
      filas.map((f) => within(f).getAllByRole('cell').map((c) => c.textContent)),
    ).toEqual([
      ['1.5', 'PZ', 'FLEJE'],
      ['33', '—', 'HEBILLAS 5/8'],
    ])
  })

  it('consulta inventario (tabla) y referencia (motivo del botón) de la Unidad', async () => {
    renderSeccion(5)
    await screen.findByText('FLEJE')
    expect(mockedListar).toHaveBeenCalledWith('inventario', 5)
    expect(mockedListar).toHaveBeenCalledWith('referencia', 5)
  })

  it('REF no tiene vista previa: las líneas de Referencia no se muestran en la tabla', async () => {
    datos = {
      'inventario:5': LINEAS_INV,
      'referencia:5': [
        { material_id: 99, cantidad: 7, u_m: 'PZ', descripcion: 'SOLO EN REFERENCIA' },
      ],
    }
    renderSeccion(5)
    await screen.findByText('FLEJE')
    expect(screen.queryByText('SOLO EN REFERENCIA')).not.toBeInTheDocument()
  })

  it('Unidad sin stock: mensaje de tabla vacía', async () => {
    datos = { 'inventario:5': [] }
    renderSeccion(5)
    expect(
      await screen.findByText('Sin materiales en el inventario de la Unidad'),
    ).toBeInTheDocument()
  })
})

describe('ReporteInventarioSeccion — sin Unidad (RF-15)', () => {
  it('no consulta nada, pide seleccionar Unidad y deshabilita ambos botones con motivo accesible', () => {
    renderSeccion(null)
    expect(mockedListar).not.toHaveBeenCalled()
    expect(
      screen.getByText('Selecciona una Unidad para ver su inventario.'),
    ).toBeInTheDocument()

    expect(botonInv()).toBeDisabled()
    expect(botonRef()).toBeDisabled()
    const motivo = 'Selecciona una Unidad para poder exportar.'
    expect(botonInv()).toHaveAccessibleDescription(motivo)
    expect(botonRef()).toHaveAccessibleDescription(motivo)
  })

  it('elegir una Unidad carga la tabla y habilita los botones', async () => {
    const user = userEvent.setup()
    renderSeccion(null)
    await user.selectOptions(screen.getByLabelText('Unidad'), '6')
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    expect(mockedListar).toHaveBeenCalledWith('inventario', 6)
    await waitFor(() => {
      expect(botonInv()).toBeEnabled()
      expect(botonRef()).toBeEnabled()
    })
    expect(botonInv()).not.toHaveAttribute('aria-describedby')
  })
})

describe('ReporteInventarioSeccion — motivos de deshabilitado (RF-15)', () => {
  it('cargando: ambos deshabilitados con motivo visible', async () => {
    mockedListar.mockReturnValue(new Promise(() => undefined))
    renderSeccion(5)
    expect(await screen.findByText('Cargando reporte...')).toBeInTheDocument()
    expect(botonInv()).toBeDisabled()
    expect(botonRef()).toBeDisabled()
    expect(botonInv()).toHaveAccessibleDescription(/Cargando el inventario/)
    expect(botonRef()).toHaveAccessibleDescription(/Cargando la Referencia/)
  })

  it('inventario sin stock: solo INV se deshabilita y su motivo lo explica', async () => {
    datos = { 'inventario:5': [], 'referencia:5': LINEAS_REF }
    renderSeccion(5)
    await screen.findByText('Sin materiales en el inventario de la Unidad')
    await waitFor(() => expect(botonRef()).toBeEnabled())

    expect(botonInv()).toBeDisabled()
    expect(botonInv()).toHaveAccessibleDescription(
      'INV: La Unidad no tiene materiales con stock; no hay nada que exportar.',
    )
    expect(botonRef()).not.toHaveAttribute('aria-describedby')
  })

  it('Referencia vacía: solo REF se deshabilita y su motivo lo explica', async () => {
    datos = { 'inventario:5': LINEAS_INV, 'referencia:5': [] }
    renderSeccion(5)
    await screen.findByText('FLEJE')
    await waitFor(() => expect(botonRef()).toBeDisabled())

    expect(botonInv()).toBeEnabled()
    expect(botonInv()).not.toHaveAttribute('aria-describedby')
    expect(botonRef()).toHaveAccessibleDescription(
      'REF: La Referencia de la Unidad está vacía; no hay nada que exportar.',
    )
  })

  it('error de lectura del inventario: aviso en pantalla (fail-closed) y botones bloqueados', async () => {
    mockedListar.mockRejectedValue({
      isAxiosError: true,
      response: {
        status: 403,
        data: { error: { message: 'El actor no tiene acceso a esta unidad' } },
      },
    })
    renderSeccion(5)
    expect(
      await screen.findByText('No se pudo cargar el inventario de la Unidad.'),
    ).toBeInTheDocument()
    expect(botonInv()).toBeDisabled()
    expect(botonRef()).toBeDisabled()
    expect(botonInv()).toHaveAccessibleDescription(/No se pudo cargar el inventario/)
    // Nunca se reinterpreta como inventario vacío.
    expect(
      screen.queryByText('Sin materiales en el inventario de la Unidad'),
    ).not.toBeInTheDocument()
  })
})

describe('ReporteInventarioSeccion — exportación (RF-15)', () => {
  it('INV: descarga el acta de inventario de la Unidad y anuncia el archivo', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockResolvedValue({
      blob: new Blob(['x']),
      nombreArchivo: 'acta-inventario-unidad-5-2026-10-28.xlsx',
    })
    renderSeccion(5)
    await screen.findByText('FLEJE')
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())

    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('inventario', 5),
    )
    expect(guardarBlob).toHaveBeenCalledWith(
      expect.any(Blob),
      'acta-inventario-unidad-5-2026-10-28.xlsx',
    )
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Archivo generado: acta-inventario-unidad-5-2026-10-28.xlsx',
    )
  })

  it('REF: descarga el acta de referencia de la Unidad', async () => {
    const user = userEvent.setup()
    renderSeccion(5)
    await screen.findByText('FLEJE')
    await waitFor(() => expect(botonRef()).toBeEnabled())

    await user.click(botonRef())

    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('referencia', 5),
    )
    expect(mockedDescargar).toHaveBeenCalledTimes(1)
  })

  it('durante la descarga ambos botones se bloquean y solo el activo lleva aria-busy', async () => {
    const user = userEvent.setup()
    let resolver!: (v: { blob: Blob; nombreArchivo: string }) => void
    mockedDescargar.mockReturnValue(
      new Promise((r) => {
        resolver = r
      }),
    )
    renderSeccion(5)
    await screen.findByText('FLEJE')
    await waitFor(() => expect(botonRef()).toBeEnabled())

    await user.click(botonRef())

    await waitFor(() => expect(botonRef()).toHaveAttribute('aria-busy', 'true'))
    expect(botonRef()).toBeDisabled()
    expect(botonInv()).toBeDisabled()
    expect(botonInv()).toHaveAttribute('aria-busy', 'false')
    expect(screen.getByRole('status')).toHaveTextContent(
      'Generando Acta de Referencia',
    )

    resolver({ blob: new Blob(['x']), nombreArchivo: 'ref.xlsx' })
    await waitFor(() => expect(botonInv()).toBeEnabled())
    expect(botonRef()).toBeEnabled()
    expect(botonRef()).toHaveAttribute('aria-busy', 'false')
  })

  it.each([
    [404, 'No hay líneas para el reporte indicado', /No hay materiales para exportar/],
    [422, 'El reporte excede el límite de líneas permitido', /límite de 1000 líneas/],
    [403, 'El actor no tiene acceso a esta unidad', /No tienes permiso/],
  ])(
    'error %i: alerta con el mensaje operativo y el detalle del servidor',
    async (httpStatus, detalle, patron) => {
      const user = userEvent.setup()
      mockedDescargar.mockRejectedValue(
        new ErrorDescargaReporte(httpStatus, detalle),
      )
      renderSeccion(5)
      await screen.findByText('FLEJE')
      await waitFor(() => expect(botonInv()).toBeEnabled())

      await user.click(botonInv())

      const alerta = await screen.findByRole('alert')
      expect(alerta).toHaveTextContent(patron)
      expect(alerta).toHaveTextContent(`Detalle del servidor: ${detalle}`)
      expect(guardarBlob).not.toHaveBeenCalled()
      // Tras el error se puede reintentar.
      expect(botonInv()).toBeEnabled()
    },
  )

  it('lanzar una exportación reemplaza el resultado de la otra (un solo aviso)', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockRejectedValueOnce(new ErrorDescargaReporte(404))
    renderSeccion(5)
    await screen.findByText('FLEJE')
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())
    expect(await screen.findByRole('alert')).toBeInTheDocument()

    await user.click(botonRef())
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent('Archivo generado'),
    )
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('cambiar de Unidad reinicia el resultado de la exportación anterior', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockRejectedValue(new ErrorDescargaReporte(404))
    renderSeccion(5)
    await screen.findByText('FLEJE')
    await waitFor(() => expect(botonInv()).toBeEnabled())
    await user.click(botonInv())
    expect(await screen.findByRole('alert')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    await waitFor(() =>
      expect(screen.queryByRole('alert')).not.toBeInTheDocument(),
    )
    expect(mockedListar).toHaveBeenCalledWith('inventario', 6)
  })

  it('sin Unidad el clic no dispara ninguna descarga', async () => {
    const user = userEvent.setup()
    renderSeccion(null)
    await user.click(botonInv())
    await user.click(botonRef())
    expect(mockedDescargar).not.toHaveBeenCalled()
  })
})
