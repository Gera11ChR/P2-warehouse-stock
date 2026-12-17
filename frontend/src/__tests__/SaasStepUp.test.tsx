import { beforeEach, describe, expect, it, vi } from 'vitest'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import FibraOptica from '../pages/FibraOptica'
import SeccionGeneral from '../pages/SeccionGeneral'
import Transferencias from '../pages/Transferencias'
import InventarioPorEquipos from '../pages/InventarioPorEquipos'
import { renderAdmin } from '../test/adminHarness'
import { eliminarFibraMaterial, listFibraStock, updateFibraMaterial } from '../services/fibra'
import { listCatalog, listCategorias, listUms } from '../services/catalog'
import {
  getResumenGeneral,
  listSecciones,
  listSeccionesTransferibles,
  moverMaterial,
  stockSeccion,
} from '../services/inventory'
import { deleteEquipo, inventarioEquipo, listEquipos } from '../services/equipos'
import { cancelarMovimiento, listMovimientos } from '../services/movimientos'
import { verificarTotp } from '../services/usuarios'

// ============================================================================
// STEP-002.1 (REQ-STEP-002) — elevación TOTP en las acciones destructivas de
// Inventario FO (Modificar / Eliminar), Sección General (Mover),
// Transferencias (Cancelar movimiento) e Inventario por Unidades (Eliminar
// Unidad). Ante 403 MFA_REQUIRED se abre la verificación; tras verificar la
// solicitud se reenvía EXACTAMENTE una vez; si se cancela no se reenvía ni se
// muestra error. Páginas, hooks y diálogos reales; solo services/* mockeado.
// ============================================================================

vi.mock('../services/fibra', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/fibra')>()),
  listFibraStock: vi.fn(),
  updateFibraMaterial: vi.fn(),
  eliminarFibraMaterial: vi.fn(),
}))
vi.mock('../services/catalog', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/catalog')>()),
  listCatalog: vi.fn(),
  listCategorias: vi.fn(),
  listUms: vi.fn(),
}))
vi.mock('../services/inventory', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/inventory')>()),
  listSecciones: vi.fn(),
  stockSeccion: vi.fn(),
  listSeccionesTransferibles: vi.fn(),
  sumarCantidad: vi.fn(),
  moverMaterial: vi.fn(),
  getResumenGeneral: vi.fn(),
}))
vi.mock('../services/equipos', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/equipos')>()),
  listEquipos: vi.fn(),
  inventarioEquipo: vi.fn(),
  deleteEquipo: vi.fn(),
}))
vi.mock('../services/movimientos', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/movimientos')>()),
  listMovimientos: vi.fn(),
  cancelarMovimiento: vi.fn(),
}))
vi.mock('../services/usuarios', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../services/usuarios')>()),
  verificarTotp: vi.fn(),
}))
vi.mock('../components/SeguimientoPanel', () => ({ default: () => <div>panel consumo</div> }))
vi.mock('../components/ActividadesPanel', () => ({
  default: () => <div>panel actividades</div>,
}))

type Mock = ReturnType<typeof vi.fn>
const fn = (f: unknown) => f as Mock
type User = ReturnType<typeof userEvent.setup>

/** 403 MFA_REQUIRED con la forma que entrega axios. */
const MFA_REQUERIDO = {
  isAxiosError: true,
  response: {
    status: 403,
    data: { error: { code: 'MFA_REQUIRED', message: 'Se requiere verificación MFA' } },
  },
}

const fila = (material_id: number, codigo: string, descripcion: string, stock: number) => ({
  material_id,
  codigo,
  descripcion,
  u_m: 'PZ',
  stock_minimo: null,
  stock_actual: stock,
  valor_unitario: 1,
  alerta_stock: false,
})

beforeEach(() => {
  vi.clearAllMocks()
  fn(listCatalog).mockResolvedValue({ start_index: 1, materiales: [] })
  fn(listCategorias).mockResolvedValue([])
  fn(listUms).mockResolvedValue([{ id: 1, nombre: 'PZ', is_active: true }])
  fn(getResumenGeneral).mockResolvedValue({ valor_total: 0, moneda: 'MXN' })
  fn(listSecciones).mockResolvedValue([
    { almacen_id: 1, nombre: 'Inventario General', tipo: 'GENERAL', is_active: true },
  ])
  fn(listSeccionesTransferibles).mockResolvedValue([
    { almacen_id: 1, nombre: 'Inventario General', tipo: 'GENERAL', transferible: true },
    { almacen_id: 2, nombre: 'Inventario FO', tipo: 'FO', transferible: true },
  ])
  fn(listFibraStock).mockResolvedValue([fila(1, 'FO-1', 'Cable FO', 0)])
  fn(stockSeccion).mockResolvedValue([fila(4, 'CON-1', 'ACOPLADORES', 12)])
  fn(listEquipos).mockResolvedValue([
    { equipo_id: 5, nombre: 'PARTNER 2017', descripcion: null, is_active: true, integrantes: [] },
  ])
  fn(inventarioEquipo).mockResolvedValue([])
  fn(listMovimientos).mockResolvedValue([
    {
      id: 9,
      tipo_movimiento: 'TEAMS',
      estado: 'CONFIRMADO',
      usuario: 'demo-operador',
      origen_almacen_id: 1,
      destino_almacen_id: null,
      origen_equipo_id: null,
      destino_equipo_id: 5,
      observaciones: null,
      detalle: [{ material_id: 4, cantidad: 1 }],
    },
  ])
  fn(verificarTotp).mockResolvedValue(undefined)
})

const NOMBRE_TOTP = 'Verificación de seguridad'

interface Accion {
  pantalla: string
  accion: string
  ui: () => ReactElement
  servicio: () => Mock
  /** Respuesta del reintento aceptado. */
  respuesta: unknown
  /** Abre la acción y la confirma (primer envío). */
  disparar: (user: User) => Promise<void>
  /** Argumentos esperados en CADA envío. */
  argumentos: () => unknown[]
  /** Tras cancelar, la confirmación de la acción vuelve a estar disponible. */
  trasCancelar: () => Promise<void>
}

const ACCIONES: Accion[] = [
  {
    pantalla: 'Inventario FO',
    accion: 'Modificar material',
    ui: () => <FibraOptica />,
    servicio: () => fn(updateFibraMaterial),
    respuesta: {},
    disparar: async (user) => {
      await user.click(await screen.findByText('Cable FO'))
      await user.click(screen.getAllByRole('button', { name: 'Modificar' })[0])
      const stock = await screen.findByLabelText('Stock Actual')
      await user.clear(stock)
      await user.type(stock, '25')
      await user.click(screen.getByRole('button', { name: 'Guardar' }))
    },
    argumentos: () => [1, expect.objectContaining({ stock_actual: 25 })],
    trasCancelar: async () => {
      expect(screen.getByRole('button', { name: 'Guardar' })).toBeInTheDocument()
    },
  },
  {
    pantalla: 'Inventario FO',
    accion: 'Eliminar material',
    ui: () => <FibraOptica />,
    servicio: () => fn(eliminarFibraMaterial),
    respuesta: undefined,
    disparar: async (user) => {
      await user.click(await screen.findByText('Cable FO'))
      await user.click(screen.getAllByRole('button', { name: 'Eliminar' })[0])
      const confirmacion = await screen.findByRole('dialog', { name: 'Eliminar Material' })
      await user.click(within(confirmacion).getByRole('button', { name: 'Eliminar' }))
    },
    argumentos: () => [1, undefined],
    trasCancelar: async () => {
      expect(await screen.findByRole('dialog', { name: 'Eliminar Material' })).toBeInTheDocument()
    },
  },
  {
    pantalla: 'Sección General',
    accion: 'Mover',
    ui: () => <SeccionGeneral globalSearch="" />,
    servicio: () => fn(moverMaterial),
    respuesta: {
      material_id: 4,
      origen: 'GENERAL',
      destino: 'FO',
      stock_origen: 2,
      stock_destino: 10,
      reenvio_idempotente: false,
    },
    disparar: async (user) => {
      await user.click(await screen.findByText('ACOPLADORES'))
      await user.click(screen.getByRole('button', { name: /Mover/ }))
      const dialogo = await screen.findByRole('dialog', { name: 'Mover' })
      await user.selectOptions(within(dialogo).getByLabelText('Inventario destino'), '2')
      const cantidad = within(dialogo).getByLabelText('Cantidad a mover')
      await user.clear(cantidad)
      await user.type(cantidad, '10')
      await user.click(within(dialogo).getByRole('button', { name: /Mover 10 PZ/ }))
    },
    // Mismo payload y MISMA clave de idempotencia en el reintento.
    argumentos: () => [fn(moverMaterial).mock.calls[0][0]],
    trasCancelar: async () => {
      // El diálogo reaparece con el formulario intacto y sin error.
      const dialogo = await screen.findByRole('dialog', { name: 'Mover' })
      expect(within(dialogo).getByLabelText('Cantidad a mover')).toHaveValue('10')
      expect(within(dialogo).queryByRole('alert')).not.toBeInTheDocument()
    },
  },
  {
    pantalla: 'Transferencias',
    accion: 'Cancelar movimiento',
    ui: () => <Transferencias />,
    servicio: () => fn(cancelarMovimiento),
    respuesta: { movimiento_id: 9, estado: 'CANCELADO' },
    disparar: async (user) => {
      await user.click(await screen.findByRole('button', { name: 'Cancelar' }))
      await user.click(screen.getByRole('button', { name: 'Confirmar Cancelación' }))
    },
    argumentos: () => [9, null],
    trasCancelar: async () => {
      expect(screen.getByRole('button', { name: 'Confirmar Cancelación' })).toBeEnabled()
    },
  },
  {
    pantalla: 'Inventario por Unidades',
    accion: 'Eliminar Unidad',
    ui: () => <InventarioPorEquipos />,
    servicio: () => fn(deleteEquipo),
    respuesta: undefined,
    disparar: async (user) => {
      await screen.findByRole('option', { name: /PARTNER 2017/ })
      await user.click(screen.getByRole('button', { name: 'Eliminar' }))
      const confirmacion = await screen.findByRole('dialog', { name: 'Eliminar Unidad' })
      await user.click(within(confirmacion).getByRole('button', { name: 'Eliminar' }))
    },
    argumentos: () => [5],
    trasCancelar: async () => {
      expect(await screen.findByRole('dialog', { name: 'Eliminar Unidad' })).toBeInTheDocument()
    },
  },
]

describe.each(ACCIONES)('STEP-002.1 — $pantalla: $accion', (caso) => {
  it('403 MFA_REQUIRED abre la verificación TOTP y, tras verificar, reenvía exactamente una vez', async () => {
    const user = userEvent.setup()
    caso.servicio().mockRejectedValueOnce(MFA_REQUERIDO).mockResolvedValueOnce(caso.respuesta)
    renderAdmin(caso.ui())

    await caso.disparar(user)
    const totp = await screen.findByRole('dialog', { name: NOMBRE_TOTP })
    expect(caso.servicio()).toHaveBeenCalledTimes(1)

    await user.type(within(totp).getByLabelText('Código TOTP'), '123456')
    await user.click(within(totp).getByRole('button', { name: 'Verificar' }))

    expect(verificarTotp).toHaveBeenCalledWith('123456')
    await waitFor(() => expect(caso.servicio()).toHaveBeenCalledTimes(2))
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: NOMBRE_TOTP })).not.toBeInTheDocument(),
    )
    const esperados = caso.argumentos()
    expect(caso.servicio().mock.calls[0]).toEqual(esperados)
    expect(caso.servicio().mock.calls[1]).toEqual(esperados)
    expect(screen.queryByText('Se requiere verificación MFA')).not.toBeInTheDocument()
    // Sin reenvíos adicionales.
    await new Promise((r) => setTimeout(r, 50))
    expect(caso.servicio()).toHaveBeenCalledTimes(2)
  })

  it('cancelar la verificación no reenvía la solicitud ni muestra error', async () => {
    const user = userEvent.setup()
    caso.servicio().mockRejectedValueOnce(MFA_REQUERIDO)
    renderAdmin(caso.ui())

    await caso.disparar(user)
    const totp = await screen.findByRole('dialog', { name: NOMBRE_TOTP })
    await user.click(within(totp).getByRole('button', { name: 'Cancelar' }))

    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: NOMBRE_TOTP })).not.toBeInTheDocument(),
    )
    await caso.trasCancelar()
    await new Promise((r) => setTimeout(r, 50))
    expect(caso.servicio()).toHaveBeenCalledTimes(1)
    expect(verificarTotp).not.toHaveBeenCalled()
    expect(screen.queryByText('Se requiere verificación MFA')).not.toBeInTheDocument()
    expect(screen.queryByText(/Verificación TOTP cancelada/)).not.toBeInTheDocument()
  })
})
