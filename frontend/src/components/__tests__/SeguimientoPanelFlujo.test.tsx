import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import SeguimientoPanel from '../SeguimientoPanel'
import { ToastProvider } from '../ToastProvider'
import { inventarioEquipo } from '../../services/equipos'
import { cerrarSeguimiento, listSeguimientos } from '../../services/seguimientos'
import { cerrarConsumoDirecto } from '../../services/consumo'
import {
  ErrorDescargaReporte,
  descargarActaXlsx,
} from '../../services/reportes'
import { guardarBlob } from '../../utils/descargaArchivo'
import type {
  ConsumoDirectoResultado,
  InventarioEquipoRow,
  Seguimiento,
} from '../../types'

// Flujo del panel con hooks REALES y la capa HTTP mockeada.
vi.mock('../../services/equipos', () => ({ inventarioEquipo: vi.fn() }))
vi.mock('../../services/seguimientos', () => ({
  listSeguimientos: vi.fn(),
  getSeguimiento: vi.fn(),
  cerrarSeguimiento: vi.fn(),
}))
vi.mock('../../services/consumo', () => ({ cerrarConsumoDirecto: vi.fn() }))
vi.mock('../../services/reportes', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../services/reportes')>()),
  descargarActaXlsx: vi.fn(),
}))
vi.mock('../../utils/descargaArchivo', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../utils/descargaArchivo')>()),
  guardarBlob: vi.fn(),
}))

const mInventario = vi.mocked(inventarioEquipo)
const mLista = vi.mocked(listSeguimientos)
const mConsumo = vi.mocked(cerrarConsumoDirecto)
const mCerrar = vi.mocked(cerrarSeguimiento)
const mExportar = vi.mocked(descargarActaXlsx)

const fila: InventarioEquipoRow = {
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
}

const abierto: Seguimiento = {
  id: 3,
  equipo_id: 1,
  fecha: '2026-10-01',
  observaciones: null,
  usuario: 'demo-operador',
  estado: 'ABIERTA',
  created_at: '',
  updated_at: '',
  closed_at: null,
  items: [
    { id: 1, material_id: 10, cantidad_tomada: 5, cantidad_consumida: null },
  ],
}

const resultado: ConsumoDirectoResultado = {
  folio: 'C-0088',
  folio_num: 88,
  acta_id: 41,
  seguimiento_id: 9,
  equipo_id: 1,
  fecha_cierre: '2026-12-09T10:00:00',
  materiales: [],
}

function renderPanel() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <SeguimientoPanel equipoId={1} equipoNombre="PARTNER 2017" />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { claves: () => invalidate.mock.calls.map((c) => c[0]?.queryKey) }
}

beforeEach(() => {
  vi.clearAllMocks()
  mInventario.mockResolvedValue([fila])
})

describe('SeguimientoPanel — flujo con hooks reales (/equipos/{id}/seguimientos)', () => {
  it('cierre: llama a cerrar con { seguimientoId } y payload, invalida seguimientos/equipo/actas de consumo y anuncia el Acta de Consumo', async () => {
    const user = userEvent.setup()
    mLista
      .mockResolvedValueOnce([abierto])
      .mockResolvedValue([{ ...abierto, estado: 'CERRADA' }])
    mCerrar.mockResolvedValue({ ...abierto, estado: 'CERRADA' })
    const { claves } = renderPanel()

    await user.type(await screen.findByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    await waitFor(() => expect(mCerrar).toHaveBeenCalledTimes(1))
    expect(mCerrar).toHaveBeenCalledWith(1, 3, {
      consumidos: [{ material_id: 10, cantidad_consumida: 2 }],
    })
    expect(await screen.findByText('Acta de Consumo generada')).toBeInTheDocument()
    expect(claves()).toEqual(
      expect.arrayContaining([
        ['seguimientos', 1],
        ['equipo', 1],
        ['reportes', 'actas', 'consumo'],
      ]),
    )
    // Recarga del estado persistido: la lista se vuelve a pedir y ya no hay ABIERTA.
    await waitFor(() => expect(mLista).toHaveBeenCalledTimes(2))
    await waitFor(() =>
      expect(screen.queryByText(/Seguimiento abierto — /)).not.toBeInTheDocument(),
    )
    expect(screen.getByText('Consumo de la unidad')).toBeInTheDocument()
  })

  it('cierre rechazado (409): sin aviso de acta ni invalidación de actas', async () => {
    const user = userEvent.setup()
    mLista.mockResolvedValue([abierto])
    mCerrar.mockRejectedValue({
      isAxiosError: true,
      response: { status: 409, data: { error: { message: 'Seguimiento no ABIERTA' } } },
    })
    const { claves } = renderPanel()

    await user.type(await screen.findByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    await waitFor(() => expect(mCerrar).toHaveBeenCalled())
    expect(screen.queryByText('Acta de Consumo generada')).not.toBeInTheDocument()
    expect(claves()).not.toContainEqual(['reportes', 'actas', 'consumo'])
  })

  it('AC-CUI-002.2: Cerrar consumo → confirmar → UNA solicitud POST /consumos con la clave; recarga seguimientos, inventario y actas de consumo', async () => {
    const user = userEvent.setup()
    mLista.mockResolvedValue([])
    mConsumo.mockResolvedValue(resultado)
    const { claves } = renderPanel()

    await user.click(await screen.findByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByLabelText('Material'), '10')
    await user.clear(screen.getByLabelText('Cantidad'))
    await user.type(screen.getByLabelText('Cantidad'), '2.5')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    expect(mConsumo).not.toHaveBeenCalled() // exige confirmación
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    await waitFor(() => expect(mConsumo).toHaveBeenCalledTimes(1))
    expect(mConsumo).toHaveBeenCalledWith(1, {
      items: [{ material_id: 10, cantidad_consumida: 2.5 }],
      clave_idempotencia: expect.stringMatching(/^consumo-\S+$/),
    })
    expect(claves()).toEqual(
      expect.arrayContaining([
        ['seguimientos', 1],
        ['equipo', 1],
        ['reportes', 'actas', 'consumo'],
      ]),
    )
  })

  it('un cierre fallido conserva el borrador y reintenta con la MISMA clave; tras el éxito el borrador se limpia', async () => {
    const user = userEvent.setup()
    mLista.mockResolvedValue([])
    mConsumo
      .mockRejectedValueOnce(new Error('red caída'))
      .mockResolvedValue(resultado)
    renderPanel()

    await user.click(await screen.findByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByLabelText('Material'), '10')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))
    await waitFor(() => expect(mConsumo).toHaveBeenCalledTimes(1))
    expect(screen.queryByText(/Folio C-0088/)).not.toBeInTheDocument()
    expect(screen.getByText('Líneas: 1')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))
    await waitFor(() => expect(mConsumo).toHaveBeenCalledTimes(2))
    expect(mConsumo.mock.calls[1][1].clave_idempotencia).toBe(
      mConsumo.mock.calls[0][1].clave_idempotencia,
    )
    expect(await screen.findByText(/Folio C-0088/)).toBeInTheDocument()
    expect(screen.getByText('Líneas: 0')).toBeInTheDocument()

    // Otro borrador después del éxito → clave nueva.
    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByLabelText('Material'), '10')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))
    await waitFor(() => expect(mConsumo).toHaveBeenCalledTimes(3))
    expect(mConsumo.mock.calls[2][1].clave_idempotencia).not.toBe(
      mConsumo.mock.calls[0][1].clave_idempotencia,
    )
  })

  describe('REQ-CUI-003 — folio y Exportar acta', () => {
    async function cerrarConsumo(user: ReturnType<typeof userEvent.setup>) {
      await user.click(await screen.findByRole('button', { name: 'Agregar línea' }))
      await user.selectOptions(screen.getByLabelText('Material'), '10')
      await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
      await user.click(screen.getByRole('button', { name: 'Confirmar' }))
      await screen.findByText(/Consumo cerrado — Folio C-0088/)
    }

    it('AC-CUI-003.1: muestra el folio y «Exportar acta» pide ESA acta_id con formato normal|extenso (nunca xlsx)', async () => {
      const user = userEvent.setup()
      mLista.mockResolvedValue([])
      mConsumo.mockResolvedValue(resultado)
      mExportar.mockResolvedValue({
        blob: new Blob(['x']),
        nombreArchivo: 'acta-consumo.xlsx',
      })
      renderPanel()
      await cerrarConsumo(user)

      await user.click(screen.getByRole('button', { name: 'Exportar acta' }))
      await waitFor(() => expect(mExportar).toHaveBeenCalledTimes(1))
      expect(mExportar).toHaveBeenLastCalledWith('consumo', 'normal', {
        acta_id: 41,
      })
      await waitFor(() => expect(vi.mocked(guardarBlob)).toHaveBeenCalledTimes(1))

      await user.selectOptions(screen.getByLabelText('Formato del acta'), 'extenso')
      await user.click(screen.getByRole('button', { name: 'Exportar acta' }))
      await waitFor(() => expect(mExportar).toHaveBeenCalledTimes(2))
      expect(mExportar).toHaveBeenLastCalledWith('consumo', 'extenso', {
        acta_id: 41,
      })
      for (const [, formato] of mExportar.mock.calls) {
        expect(['normal', 'extenso']).toContain(formato)
      }
      expect(mConsumo).toHaveBeenCalledTimes(1)
    })

    it('AC-CUI-003.2: un fallo de exportación muestra error, deja el botón habilitado y NO reenvía el cierre', async () => {
      const user = userEvent.setup()
      mLista.mockResolvedValue([])
      mConsumo.mockResolvedValue(resultado)
      mExportar
        .mockRejectedValueOnce(new ErrorDescargaReporte(500))
        .mockResolvedValue({
          blob: new Blob(['x']),
          nombreArchivo: 'acta-consumo.xlsx',
        })
      renderPanel()
      await cerrarConsumo(user)

      const boton = screen.getByRole('button', { name: 'Exportar acta' })
      await user.click(boton)
      expect(
        await screen.findByText(/No se pudo generar el archivo del Acta de Consumo/),
      ).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Exportar acta' })).toBeEnabled()
      expect(vi.mocked(guardarBlob)).not.toHaveBeenCalled()
      expect(mConsumo).toHaveBeenCalledTimes(1)

      // Reintento: vuelve a exportar la misma acta, sin tocar el cierre.
      await user.click(screen.getByRole('button', { name: 'Exportar acta' }))
      await waitFor(() => expect(mExportar).toHaveBeenCalledTimes(2))
      expect(mExportar).toHaveBeenLastCalledWith('consumo', 'normal', {
        acta_id: 41,
      })
      await waitFor(() => expect(vi.mocked(guardarBlob)).toHaveBeenCalledTimes(1))
      expect(mConsumo).toHaveBeenCalledTimes(1)
    })
  })

  it('F3: POST exitoso + recarga de seguimientos fallida → el folio y «Exportar acta» siguen visibles, sin segundo POST', async () => {
    const user = userEvent.setup()
    mLista
      .mockResolvedValueOnce([])
      .mockRejectedValue(new Error('recarga fallida'))
    mConsumo.mockResolvedValue(resultado)
    mExportar.mockResolvedValue({
      blob: new Blob(['x']),
      nombreArchivo: 'acta-consumo.xlsx',
    })
    renderPanel()

    await user.click(await screen.findByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByLabelText('Material'), '10')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    await user.click(screen.getByRole('button', { name: 'Confirmar' }))

    // La recarga falla (error del panel), pero el resultado confirmado persiste.
    expect(
      await screen.findByText(
        'No se pudieron cargar los seguimientos de consumo de la unidad.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByText(/Consumo cerrado — Folio C-0088/)).toBeInTheDocument()
    const exportar = screen.getByRole('button', { name: 'Exportar acta' })
    expect(exportar).toBeEnabled()

    await user.click(exportar)
    await waitFor(() => expect(mExportar).toHaveBeenCalledTimes(1))
    expect(mExportar).toHaveBeenLastCalledWith('consumo', 'normal', { acta_id: 41 })
    expect(mConsumo).toHaveBeenCalledTimes(1)
  })

  it('drenaje heredado: el panel aparece SOLO mientras exista una fila ABIERTA y desaparece al cerrarla', async () => {
    const user = userEvent.setup()
    mLista
      .mockResolvedValueOnce([abierto])
      .mockResolvedValue([{ ...abierto, estado: 'CERRADA' }])
    mCerrar.mockResolvedValue({ ...abierto, estado: 'CERRADA' })
    renderPanel()

    expect(await screen.findByText('Cierre del seguimiento')).toBeInTheDocument()
    // El formulario de consumo directo convive debajo del drenaje.
    expect(screen.getByRole('button', { name: 'Cerrar consumo' })).toBeInTheDocument()

    await user.type(screen.getByLabelText('Consumido'), '2')
    await user.click(screen.getByRole('button', { name: 'Cerrar Seguimiento' }))
    const dialogo = screen.getByRole('dialog')
    await user.click(within(dialogo).getByRole('button', { name: 'Confirmar' }))
    await waitFor(() => expect(mCerrar).toHaveBeenCalledTimes(1))

    await waitFor(() =>
      expect(screen.queryByText('Cierre del seguimiento')).not.toBeInTheDocument(),
    )
    expect(screen.queryByText(/Seguimiento abierto — /)).not.toBeInTheDocument()
  })

  it('"Agregar todo" precarga LOCALMENTE con cantidades en blanco: sin red, sin cierre', async () => {
    const user = userEvent.setup()
    mLista.mockResolvedValue([])
    renderPanel()

    await user.click(await screen.findByRole('button', { name: /Agregar todo/ }))

    expect(screen.getByLabelText('Cantidad')).toHaveValue(null)
    expect(mConsumo).not.toHaveBeenCalled()
  })
})
