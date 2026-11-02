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
// SUBSECCIÓN REPORTES › INVENTARIO — integración (T9, RF-8..RF-11)
//
// Hooks REALES y capa HTTP mockeada (mismo patrón que el resto de Reportes).
// Se verifica el comportamiento con UN documento elegido: una sola consulta
// JSON para ese documento, un solo botón dinámico, motivos accesibles cuando
// no se puede exportar y feedback de la descarga.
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

const MOTIVO_SIN_UNIDAD = 'Selecciona una Unidad para poder exportar.'
const MOTIVO_INV_VACIO =
  'La Unidad no tiene materiales con stock; no hay nada que exportar.'
const MOTIVO_REF_VACIA =
  'La Referencia de la Unidad está vacía; no hay nada que exportar'
const MOTIVO_CARGANDO_INV = 'Cargando el inventario de la Unidad…'
const MOTIVO_CARGANDO_REF = 'Cargando la Referencia de la Unidad…'
const MOTIVO_ERROR_INV =
  'No se pudo cargar el inventario de la Unidad, por lo que no es posible exportar.'
const MOTIVO_ERROR_REF =
  'No se pudo cargar la Referencia de la Unidad, por lo que no es posible exportar.'
const MOTIVO_DESCARGA_ANTERIOR = 'Terminando la descarga anterior…'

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

const botonInv = () =>
  screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
const botonRef = () =>
  screen.getByRole('button', { name: 'Exportar XLSX (REF)' })
const selectorDocumento = () => screen.getByLabelText('Documento')
/** Texto del motivo: lo renderiza ReporteSubseccion con id estable (RF-10). */
const motivoVisible = (texto: string) => screen.getByText(texto)

beforeEach(() => {
  vi.clearAllMocks()
  datos = {}
  configurarListado()
  mockedDescargar.mockResolvedValue({
    blob: new Blob(['x']),
    nombreArchivo: 'acta.xlsx',
  })
})

describe('ReporteInventarioSeccion — documento elegido (RF-8)', () => {
  it('por defecto Documento = Inventario: una sola consulta INV, tabla con las filas del servidor y botón INV', async () => {
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()

    // RF-7: selector Documento con Inventario por defecto.
    expect(selectorDocumento()).toHaveValue('inventario')
    expect(
      within(selectorDocumento())
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Inventario', 'Referencia'])

    // Una sola consulta JSON: la del documento elegido.
    expect(mockedListar).toHaveBeenCalledWith('inventario', 5)
    expect(mockedListar).not.toHaveBeenCalledWith('referencia', 5)

    // Botón único: existe INV, REF no.
    expect(botonInv()).toBeEnabled()
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (REF)' }),
    ).not.toBeInTheDocument()

    // Unidad y tabla CANTIDAD / U.M. / DESCRIPCIÓN, sin Desde/Hasta/Acta.
    expect(screen.getByLabelText('Unidad')).toHaveValue('5')
    expect(screen.queryByLabelText('Desde')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Hasta')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Acta')).not.toBeInTheDocument()

    expect(
      screen.getAllByRole('columnheader').map((th) => th.textContent),
    ).toEqual(['Cantidad', 'U.M.', 'Descripción'])

    // Renderiza EXACTAMENTE las líneas del servidor: sin agregar ni recalcular.
    const filas = screen.getAllByRole('row').slice(1)
    expect(
      filas.map((f) => within(f).getAllByRole('cell').map((c) => c.textContent)),
    ).toEqual([
      ['1.5', 'PZ', 'FLEJE'],
      ['33', '—', 'HEBILLAS 5/8'],
    ])
  })

  it('cambiar a Referencia consulta REF, muestra solo sus filas y el botón pasa a REF', async () => {
    const user = userEvent.setup()
    datos = {
      'inventario:5': [
        { material_id: 99, cantidad: 7, u_m: 'PZ', descripcion: 'SOLO INVENTARIO' },
      ],
      'referencia:5': [
        { material_id: 1, cantidad: 10, u_m: 'PZ', descripcion: 'FLEJE REF' },
      ],
    }
    renderSeccion(5)
    expect(await screen.findByText('SOLO INVENTARIO')).toBeInTheDocument()

    await user.selectOptions(selectorDocumento(), 'referencia')

    expect(selectorDocumento()).toHaveValue('referencia')
    expect(await screen.findByText('FLEJE REF')).toBeInTheDocument()
    expect(screen.queryByText('SOLO INVENTARIO')).not.toBeInTheDocument()
    expect(mockedListar).toHaveBeenCalledWith('referencia', 5)

    // El botón único sigue al documento elegido.
    expect(botonRef()).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).not.toBeInTheDocument()
  })
})

describe('ReporteInventarioSeccion — sin Unidad (RF-10)', () => {
  it('no consulta nada, pide seleccionar Unidad y el botón único queda deshabilitado con motivo accesible', async () => {
    const user = userEvent.setup()
    renderSeccion(null)

    expect(mockedListar).not.toHaveBeenCalled()
    expect(
      screen.getByText('Selecciona una Unidad para ver su inventario.'),
    ).toBeInTheDocument()
    // RF-7: el selector Documento existe y arranca en Inventario.
    expect(selectorDocumento()).toHaveValue('inventario')

    expect(botonInv()).toBeDisabled()
    expect(botonInv()).toHaveAttribute(
      'aria-describedby',
      'reportes-inventario-export-motivo',
    )
    expect(botonInv()).toHaveAccessibleDescription(MOTIVO_SIN_UNIDAD)
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (REF)' }),
    ).not.toBeInTheDocument()

    // El clic no dispara ninguna descarga.
    await user.click(botonInv())
    expect(mockedDescargar).not.toHaveBeenCalled()
  })

  it('elegir una Unidad consulta el documento elegido y habilita el botón', async () => {
    const user = userEvent.setup()
    renderSeccion(null)
    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    expect(mockedListar).toHaveBeenCalledWith('inventario', 6)
    await waitFor(() => expect(botonInv()).toBeEnabled())
    expect(botonInv()).not.toHaveAttribute('aria-describedby')
  })
})

describe('ReporteInventarioSeccion — carga (RF-10)', () => {
  it('mientras carga el documento elegido: botón deshabilitado con el motivo visible y asociado', async () => {
    mockedListar.mockImplementation(() => new Promise(() => undefined))
    renderSeccion(5)

    expect(await screen.findByText('Cargando reporte...')).toBeInTheDocument()
    expect(botonInv()).toBeDisabled()
    expect(motivoVisible(MOTIVO_CARGANDO_INV)).toHaveAttribute(
      'id',
      'reportes-inventario-export-motivo',
    )
    expect(botonInv()).toHaveAccessibleDescription(MOTIVO_CARGANDO_INV)

    // Cambiar de documento mantiene el estado de carga del documento elegido.
    await userEvent.setup().selectOptions(selectorDocumento(), 'referencia')
    await waitFor(() =>
      expect(botonRef()).toHaveAccessibleDescription(MOTIVO_CARGANDO_REF),
    )
    expect(botonRef()).toBeDisabled()
    expect(motivoVisible(MOTIVO_CARGANDO_REF)).toHaveAttribute(
      'id',
      'reportes-inventario-export-motivo',
    )
  })
})

describe('ReporteInventarioSeccion — documentos vacíos (RF-10, RF-11)', () => {
  it('Inventario sin stock: botón deshabilitado con su motivo y mensaje genérico de tabla vacía', async () => {
    datos = { 'inventario:5': [], 'referencia:5': LINEAS_REF }
    const user = userEvent.setup()
    renderSeccion(5)

    expect(
      await screen.findByText('Sin materiales en el inventario de la Unidad'),
    ).toBeInTheDocument()
    expect(botonInv()).toBeDisabled()
    expect(motivoVisible(MOTIVO_INV_VACIO)).toHaveAttribute(
      'id',
      'reportes-inventario-export-motivo',
    )
    expect(botonInv()).toHaveAccessibleDescription(MOTIVO_INV_VACIO)

    await user.click(botonInv())
    expect(mockedDescargar).not.toHaveBeenCalled()
  })

  it('Referencia vacía (RF-11): aviso propio, botón REF deshabilitado sin descarga y sin mensaje genérico de Inventario', async () => {
    datos = { 'inventario:5': LINEAS_INV, 'referencia:5': [] }
    const user = userEvent.setup()
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()

    await user.selectOptions(selectorDocumento(), 'referencia')

    // El aviso exacto está visible (también en el motivo del botón).
    await waitFor(() =>
      expect(screen.getAllByText(MOTIVO_REF_VACIA).length).toBeGreaterThan(0),
    )
    // Ni la tabla ni el mensaje genérico de Inventario se usan para Referencia.
    expect(
      screen.queryByText('Sin materiales en el inventario de la Unidad'),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('columnheader', { name: 'Cantidad' }),
    ).not.toBeInTheDocument()

    expect(botonRef()).toBeDisabled()
    expect(botonRef()).toHaveAttribute(
      'aria-describedby',
      'reportes-inventario-export-motivo',
    )
    expect(botonRef()).toHaveAccessibleDescription(
      expect.stringContaining(MOTIVO_REF_VACIA),
    )

    await user.click(botonRef())
    expect(mockedDescargar).not.toHaveBeenCalled()
  })
})

describe('ReporteInventarioSeccion — error de lectura del documento (RF-10)', () => {
  const errorServe = (mensaje: string) => ({
    isAxiosError: true,
    response: { status: 403, data: { error: { message: mensaje } } },
  })

  it('Inventario con error (403): aviso fail-closed, botón bloqueado con motivo y sin estado vacío', async () => {
    mockedListar.mockRejectedValue(
      errorServe('El actor no tiene acceso a esta unidad'),
    )
    renderSeccion(5)

    expect(
      await screen.findByText('No se pudo cargar el inventario de la Unidad.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('El actor no tiene acceso a esta unidad'),
    ).toBeInTheDocument()
    expect(botonInv()).toBeDisabled()
    expect(botonInv()).toHaveAccessibleDescription(MOTIVO_ERROR_INV)
    // Un error NUNCA se reinterpreta como inventario vacío.
    expect(
      screen.queryByText('Sin materiales en el inventario de la Unidad'),
    ).not.toBeInTheDocument()
  })

  it('Referencia con error: mensaje y motivo propios de Referencia, sin estado vacío ni botón habilitado', async () => {
    const user = userEvent.setup()
    mockedListar.mockImplementation(async (tipo: ReporteUnidadTipo, id: number) => {
      if (tipo === 'referencia') {
        throw errorServe('No tienes acceso a la Referencia de esta Unidad')
      }
      return reporte(id, LINEAS_INV)
    })
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()

    await user.selectOptions(selectorDocumento(), 'referencia')

    expect(
      await screen.findByText('No se pudo cargar la Referencia de la Unidad.'),
    ).toBeInTheDocument()
    expect(
      screen.getByText('No tienes acceso a la Referencia de esta Unidad'),
    ).toBeInTheDocument()
    expect(botonRef()).toBeDisabled()
    expect(botonRef()).toHaveAccessibleDescription(MOTIVO_ERROR_REF)
    expect(
      screen.queryByText('Sin materiales en el inventario de la Unidad'),
    ).not.toBeInTheDocument()
    expect(screen.queryByText(MOTIVO_REF_VACIA)).not.toBeInTheDocument()
  })
})

describe('ReporteInventarioSeccion — exportación (RF-9)', () => {
  it('INV: el botón único descarga el XLSX de inventario y anuncia el archivo', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockResolvedValue({
      blob: new Blob(['x']),
      nombreArchivo: 'acta-inventario-unidad-5-2026-10-28.xlsx',
    })
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())

    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('inventario', 5),
    )
    expect(mockedDescargar).toHaveBeenCalledTimes(1)
    expect(guardarBlob).toHaveBeenCalledWith(
      expect.any(Blob),
      'acta-inventario-unidad-5-2026-10-28.xlsx',
    )
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Archivo generado: acta-inventario-unidad-5-2026-10-28.xlsx',
    )
  })

  it('REF: tras cambiar a Referencia, el botón único descarga su XLSX y no el de Inventario', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockResolvedValue({
      blob: new Blob(['x']),
      nombreArchivo: 'acta-referencia-unidad-5-2026-10-28.xlsx',
    })
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()

    await user.selectOptions(selectorDocumento(), 'referencia')
    await waitFor(() => expect(botonRef()).toBeEnabled())

    await user.click(botonRef())

    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('referencia', 5),
    )
    expect(mockedDescargar).not.toHaveBeenCalledWith('inventario', 5)
    expect(await screen.findByRole('status')).toHaveTextContent(
      'Archivo generado: acta-referencia-unidad-5-2026-10-28.xlsx',
    )
  })

  it('durante la exportación el botón único se deshabilita con aria-busy y se rehabilita al resolver', async () => {
    const user = userEvent.setup()
    let resolver!: (v: { blob: Blob; nombreArchivo: string }) => void
    mockedDescargar.mockReturnValue(
      new Promise((r) => {
        resolver = r
      }),
    )
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())

    await waitFor(() => expect(botonInv()).toHaveAttribute('aria-busy', 'true'))
    expect(botonInv()).toBeDisabled()
    expect(screen.getByRole('status')).toHaveTextContent(
      'Generando Acta de Inventario…',
    )

    resolver({ blob: new Blob(['x']), nombreArchivo: 'inv.xlsx' })
    await waitFor(() => expect(botonInv()).toBeEnabled())
    expect(botonInv()).toHaveAttribute('aria-busy', 'false')
  })

  it.each([
    [404, 'No hay líneas para el reporte indicado', /No hay materiales para exportar/],
    [422, 'El reporte excede el límite de líneas permitido', /límite de 1000 líneas/],
    [403, 'El actor no tiene acceso a esta unidad', /No tienes permiso/],
  ])(
    'error %i: alerta con el mensaje operativo y el detalle del servidor, sin guardar el archivo',
    async (httpStatus, detalle, patron) => {
      const user = userEvent.setup()
      mockedDescargar.mockRejectedValue(
        new ErrorDescargaReporte(httpStatus, detalle),
      )
      renderSeccion(5)
      expect(await screen.findByText('FLEJE')).toBeInTheDocument()
      await waitFor(() => expect(botonInv()).toBeEnabled())

      await user.click(botonInv())

      const alerta = await screen.findByRole('alert')
      expect(alerta).toHaveTextContent(patron)
      expect(alerta).toHaveTextContent(`Detalle del servidor: ${detalle}`)
      expect(guardarBlob).not.toHaveBeenCalled()
      // Tras el error se puede reintentar con el mismo documento.
      expect(botonInv()).toBeEnabled()
    },
  )
})

describe('ReporteInventarioSeccion — reinicio del feedback (RF-12)', () => {
  it('cambiar de Unidad borra el aviso de la exportación anterior y consulta el documento elegido de la nueva Unidad', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockRejectedValue(new ErrorDescargaReporte(404))
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())
    expect(await screen.findByRole('alert')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidad'), '6')

    await waitFor(() =>
      expect(screen.queryByRole('alert')).not.toBeInTheDocument(),
    )
    expect(mockedListar).toHaveBeenCalledWith('inventario', 6)
  })

  it('cambiar de Documento borra el aviso anterior y actualiza consulta y etiqueta', async () => {
    const user = userEvent.setup()
    mockedDescargar.mockRejectedValue(new ErrorDescargaReporte(404))
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())
    expect(await screen.findByRole('alert')).toBeInTheDocument()

    await user.selectOptions(selectorDocumento(), 'referencia')

    await waitFor(() =>
      expect(screen.queryByRole('alert')).not.toBeInTheDocument(),
    )
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    expect(mockedListar).toHaveBeenCalledWith('referencia', 5)
    expect(botonRef()).toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Exportar XLSX (INV)' }),
    ).not.toBeInTheDocument()
  })
})

describe('ReporteInventarioSeccion — RF-12: selección durante una descarga', () => {
  /** Descarga en vuelo controlable desde la prueba. */
  function descargaDiferida() {
    let resolver!: (v: { blob: Blob; nombreArchivo: string }) => void
    let rechazar!: (error: unknown) => void
    const promesa = new Promise<{ blob: Blob; nombreArchivo: string }>(
      (resolve, reject) => {
        resolver = resolve
        rechazar = reject
      },
    )
    mockedDescargar.mockReturnValue(promesa)
    return { resolver, rechazar }
  }

  it('cambiar de Documento (INV→REF) con la descarga INV en vuelo: oculta el estado viejo y no muestra su éxito bajo REF', async () => {
    const user = userEvent.setup()
    datos = {
      'inventario:5': LINEAS_INV,
      'referencia:5': [
        { material_id: 3, cantidad: 4, u_m: 'PZ', descripcion: 'FLEJE REF' },
      ],
    }
    const { resolver } = descargaDiferida()
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())
    await waitFor(() => expect(botonInv()).toHaveAttribute('aria-busy', 'true'))
    expect(screen.getByText('Generando Acta de Inventario…')).toBeInTheDocument()

    await user.selectOptions(selectorDocumento(), 'referencia')
    expect(await screen.findByText('FLEJE REF')).toBeInTheDocument()

    // El feedback de la descarga INV desaparece de inmediato bajo REF.
    expect(
      screen.queryByText('Generando Acta de Inventario…'),
    ).not.toBeInTheDocument()
    expect(botonRef()).toHaveAttribute('aria-busy', 'false')
    // Sigue bloqueado, pero con un motivo transitorio visible y asociado.
    expect(botonRef()).toBeDisabled()
    expect(motivoVisible(MOTIVO_DESCARGA_ANTERIOR)).toHaveAttribute(
      'id',
      'reportes-inventario-export-motivo',
    )
    expect(botonRef()).toHaveAccessibleDescription(MOTIVO_DESCARGA_ANTERIOR)

    // Al resolver la descarga vieja NO aparece su éxito bajo la selección REF.
    resolver({ blob: new Blob(['x']), nombreArchivo: 'acta-inventario.xlsx' })
    await waitFor(() => expect(botonRef()).toBeEnabled())
    expect(screen.queryByText(/Archivo generado/)).not.toBeInTheDocument()
    expect(
      screen.queryByText(MOTIVO_DESCARGA_ANTERIOR),
    ).not.toBeInTheDocument()

    // La nueva selección ya puede exportar y su feedback sí es visible.
    await user.click(botonRef())
    await waitFor(() =>
      expect(mockedDescargar).toHaveBeenCalledWith('referencia', 5),
    )
    expect(await screen.findByText(/Archivo generado:/)).toBeInTheDocument()
  })

  it('cambiar de Unidad (5→6) con la descarga en vuelo: no expone el feedback de la Unidad anterior', async () => {
    const user = userEvent.setup()
    datos = {
      'inventario:5': LINEAS_INV,
      'inventario:6': [
        { material_id: 42, cantidad: 3, u_m: 'KG', descripcion: 'SOLO UNIDAD 6' },
      ],
    }
    const { resolver } = descargaDiferida()
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())
    await waitFor(() => expect(botonInv()).toHaveAttribute('aria-busy', 'true'))
    expect(screen.getByText('Generando Acta de Inventario…')).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Unidad'), '6')
    expect(await screen.findByText('SOLO UNIDAD 6')).toBeInTheDocument()
    expect(screen.getByLabelText('Unidad')).toHaveValue('6')
    expect(mockedListar).toHaveBeenCalledWith('inventario', 6)

    expect(
      screen.queryByText('Generando Acta de Inventario…'),
    ).not.toBeInTheDocument()
    expect(botonInv()).toHaveAttribute('aria-busy', 'false')
    expect(botonInv()).toHaveAccessibleDescription(MOTIVO_DESCARGA_ANTERIOR)

    resolver({ blob: new Blob(['x']), nombreArchivo: 'acta-unidad-5.xlsx' })
    await waitFor(() => expect(botonInv()).toBeEnabled())
    expect(screen.queryByText(/Archivo generado/)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('si la descarga de otra selección falla, su alerta no aparece bajo la nueva selección', async () => {
    const user = userEvent.setup()
    datos = {
      'inventario:5': LINEAS_INV,
      'referencia:5': [
        { material_id: 3, cantidad: 4, u_m: 'PZ', descripcion: 'FLEJE REF' },
      ],
    }
    const { rechazar } = descargaDiferida()
    renderSeccion(5)
    expect(await screen.findByText('FLEJE')).toBeInTheDocument()
    await waitFor(() => expect(botonInv()).toBeEnabled())

    await user.click(botonInv())
    await waitFor(() => expect(botonInv()).toHaveAttribute('aria-busy', 'true'))

    await user.selectOptions(selectorDocumento(), 'referencia')
    expect(await screen.findByText('FLEJE REF')).toBeInTheDocument()

    rechazar(
      new ErrorDescargaReporte(403, 'El actor no tiene acceso a esta unidad'),
    )

    await waitFor(() => expect(botonRef()).toBeEnabled())
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(
      screen.queryByText(/El actor no tiene acceso a esta unidad/),
    ).not.toBeInTheDocument()
    expect(screen.queryByText(/Detalle del servidor/)).not.toBeInTheDocument()
    expect(botonRef()).toHaveAttribute('aria-busy', 'false')
  })
})
