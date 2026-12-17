import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AxiosError, type AxiosResponse } from 'axios'
import { AuthContext, type AuthContextValue, type SessionUser } from '../../auth/authContext'
import { PERMISOS_POR_ROL } from '../../test/permisosPorRol'
import Metricas from '../Metricas'
import { getCobertura, getEstadoStock, getValorCategoria } from '../../services/metricas'
import { listEquipos } from '../../services/equipos'
import type { Cobertura, EstadoStock, ValorCategoria } from '../../schemas/metricas'
import type { Equipo } from '../../types'

// S06 T02 — página Métricas con servicios simulados que devuelven los
// fixtures AC-STK/COB/VAL de spec.md §5. Cubre AC-UI-002.1, AC-UI-002.2 y
// AC-VAL-003.2: todo número del DOM proviene de la respuesta (o de las
// etiquetas fijas del selector), y los estados de carga/error/vacío/sin consumo.

vi.mock('../../services/metricas', () => ({
  getEstadoStock: vi.fn(),
  getCobertura: vi.fn(),
  getValorCategoria: vi.fn(),
}))
vi.mock('../../services/equipos', () => ({
  listEquipos: vi.fn(),
}))

const estadoMock = vi.mocked(getEstadoStock)
const coberturaMock = vi.mocked(getCobertura)
const valorMock = vi.mocked(getValorCategoria)
const equiposMock = vi.mocked(listEquipos)

const GENERADO = '2026-12-14T10:00:00-06:00'

// AC-STK-001.1 / AC-STK-002.1
const ESTADO: EstadoStock = {
  scope: 'general_fo',
  generated_at: GENERADO,
  total: 8,
  sin_minimo: 1,
  estados: [
    { estado: 'CRITICO', cantidad: 4, porcentaje: 50.0 },
    { estado: 'BAJO', cantidad: 2, porcentaje: 25.0 },
    { estado: 'OPTIMO', cantidad: 2, porcentaje: 25.0 },
  ],
}

function fila(p: Partial<Cobertura['items'][number]>): Cobertura['items'][number] {
  return {
    origen: 'GENERAL',
    almacen_id: 1,
    material_id: 1,
    codigo: null,
    descripcion: '',
    u_m: null,
    stock_actual: 0,
    salidas_ventana: 0,
    consumo_promedio_diario: 0,
    dias_cobertura: null,
    sin_consumo_registrado: false,
    ...p,
  }
}

// AC-COB-001.1 (DROP, Módem), AC-COB-003.1 (sin salida), AC-COB-003.2 (agotado);
// orden del contrato: días ascendentes y después las filas sin consumo.
const COBERTURA_GENERAL: Cobertura = {
  scope: 'general_fo',
  generated_at: GENERADO,
  equipo_id: null,
  window_days: 30,
  total: 4,
  sin_consumo_registrado: 1,
  items: [
    fila({ material_id: 4, codigo: 'AGT', descripcion: 'Splitter agotado', u_m: 'PZA', salidas_ventana: 30, consumo_promedio_diario: 1, dias_cobertura: 0 }),
    fila({ origen: 'FO', almacen_id: null, material_id: 2, codigo: 'MDM', descripcion: 'Módem ONT', u_m: 'PZA', stock_actual: 90, salidas_ventana: 180, consumo_promedio_diario: 6, dias_cobertura: 15 }),
    fila({ material_id: 1, codigo: 'DRP', descripcion: 'Cable DROP', u_m: 'M', stock_actual: 12000, salidas_ventana: 3600, consumo_promedio_diario: 120, dias_cobertura: 100 }),
    fila({ origen: 'FO', almacen_id: null, material_id: 5, codigo: 'RST', descripcion: 'Roseta sin salida', u_m: 'PZA', stock_actual: 40, sin_consumo_registrado: true }),
  ],
}

// AC-COB-002.1
const COBERTURA_UNIDAD: Cobertura = {
  scope: 'unidad',
  generated_at: GENERADO,
  equipo_id: 9,
  window_days: 7,
  total: 1,
  sin_consumo_registrado: 0,
  items: [
    fila({ origen: 'UNIDAD', almacen_id: null, material_id: 3, codigo: 'CNX', descripcion: 'Conector SC', u_m: 'PZA', stock_actual: 14, salidas_ventana: 21, consumo_promedio_diario: 3, dias_cobertura: 4.7 }),
  ],
}

// AC-VAL-001.1 (valores exactos; el total no es la suma de lo mostrado)
const VALOR_GENERAL: ValorCategoria = {
  scope: 'general_fo',
  generated_at: GENERADO,
  equipo_id: null,
  moneda: 'MXN',
  total: 1651.999,
  categorias: [
    { categoria_id: 1, categoria: 'Cables', valor: 1500.0, porcentaje: 90.8 },
    { categoria_id: 2, categoria: 'Herrajes', valor: 149.999, porcentaje: 9.1 },
    { categoria_id: null, categoria: 'Sin categoría', valor: 2.0, porcentaje: 0.1 },
  ],
}

// AC-VAL-002.1
const VALOR_UNIDAD: ValorCategoria = {
  scope: 'unidad',
  generated_at: GENERADO,
  equipo_id: 9,
  moneda: 'MXN',
  total: 5000.0,
  categorias: [{ categoria_id: 1, categoria: 'Cables', valor: 5000.0, porcentaje: 100.0 }],
}

function equipo(equipo_id: number, nombre: string): Equipo {
  return { equipo_id, nombre, descripcion: null, is_active: true, integrantes: [] }
}

const EQUIPOS = [equipo(7, 'Unidad Norte'), equipo(9, 'Unidad Sur')]

function usuario(permissions: readonly string[]): SessionUser {
  return {
    account: { id: 'acc-1', login: 'u.1', display_name: 'Persona' },
    role: 'OA',
    organization: { id: 'org-1', slug: 'dms', display_name: 'DMS Telecom SA' },
    permissions: [...permissions],
    mfa_enrolled: false,
  }
}

function montar(permissions: readonly string[] = PERMISOS_POR_ROL.OA) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const valor: AuthContextValue = {
    status: 'authenticated',
    user: usuario(permissions),
    notice: null,
    login: vi.fn(),
    logout: vi.fn(),
    retry: vi.fn(),
    completarMfa: vi.fn(),
    cancelarMfa: vi.fn(),
  }
  const vista = render(
    <QueryClientProvider client={client}>
      <AuthContext.Provider value={valor}>
        <Metricas />
      </AuthContext.Provider>
    </QueryClientProvider>,
  )
  return { ...vista, client }
}

const tarjeta = (nombre: string) => screen.getByRole('region', { name: nombre })
/** Longitud de arco (primer valor de `stroke-dasharray`) de cada segmento. */
const arcos = (region: HTMLElement) =>
  [...region.querySelectorAll('circle[stroke-dasharray]')].map((c) =>
    Number(c.getAttribute('stroke-dasharray')?.split(' ')[0]),
  )
/** Números de cada nodo de texto del DOM (sin pegar nodos vecinos). */
function numerosDelDom(): string[] {
  const recorrido = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  const numeros: string[] = []
  for (let nodo = recorrido.nextNode(); nodo !== null; nodo = recorrido.nextNode()) {
    numeros.push(...((nodo.textContent ?? '').match(/\d+(?:,\d{3})*(?:\.\d+)?/g) ?? []))
  }
  return numeros
}

beforeEach(() => {
  vi.clearAllMocks()
  estadoMock.mockResolvedValue(ESTADO)
  coberturaMock.mockImplementation(async (scope) =>
    scope === 'unidad' ? COBERTURA_UNIDAD : COBERTURA_GENERAL,
  )
  valorMock.mockImplementation(async (scope) =>
    scope === 'unidad' ? VALOR_UNIDAD : VALOR_GENERAL,
  )
  equiposMock.mockResolvedValue(EQUIPOS)
})

describe('Métricas — datos reales y selector (AC-UI-002.1)', () => {
  it('General / FO: leyendas, barras e importes iguales a los fixtures; ningún otro número', async () => {
    montar()
    const estado = tarjeta('Estado de stock (General / FO)')
    await within(estado).findByText('Crítico')
    for (const [etiqueta, cantidad, pct] of [
      ['Crítico', '4', '(50.0 %)'],
      ['Bajo', '2', '(25.0 %)'],
      ['Óptimo', '2', '(25.0 %)'],
    ]) {
      const li = within(estado).getByText(etiqueta).closest('li') as HTMLElement
      expect(li).toHaveTextContent(`${etiqueta}${cantidad}${pct}`)
    }
    expect(estado).toHaveTextContent('Posiciones clasificadas: 8')
    expect(estado).toHaveTextContent('1 posiciones sin stock mínimo definido no se clasifican.')
    expect(within(estado).getByRole('img', { name: /estado de stock/ })).toBeInTheDocument()

    const cobertura = tarjeta('Cobertura de inventario (días)')
    const filas = await within(cobertura).findAllByTestId('cobertura-fila')
    expect(filas.map((f) => f.textContent)).toEqual([
      'Splitter agotadoAGT · Sección General0.0 dStock: 0 PZA · Consumo diario: 1',
      'Módem ONTMDM · Inventario FO15.0 dStock: 90 PZA · Consumo diario: 6',
      'Cable DROPDRP · Sección General100.0 dStock: 12,000 M · Consumo diario: 120',
      'Roseta sin salidaRST · Inventario FOSin consumo registradoStock: 40 PZA · Consumo diario: 0',
    ])
    // Ancho = dias / máx(dias): geometría de presentación.
    expect(within(cobertura).getAllByTestId('cobertura-barra').map((b) => b.style.width)).toEqual([
      '0%',
      '15%',
      '100%',
    ])
    expect(cobertura).toHaveTextContent('Ventana: 30 días · 1 sin consumo registrado')

    const valor = tarjeta('Valor por categoría (MXN)')
    await within(valor).findByText('Cables')
    expect(within(valor).getByTestId('valor-total')).toHaveTextContent('1,652.00 MXN')

    expect(getCobertura).toHaveBeenCalledWith('general_fo', null)
    expect(getValorCategoria).toHaveBeenCalledWith('general_fo', null)
    expect(listEquipos).not.toHaveBeenCalled()

    const permitidos = new Set([
      // etiquetas fijas del selector
      '30', '7',
      // estado de stock
      '4', '2', '50.0', '25.0', '8', '1',
      // cobertura (ventana, contador, días, stock y consumo diario)
      '0.0', '15.0', '100.0', '0', '90', '12,000', '40', '6', '120',
      // valor por categoría
      '1,500.00', '150.00', '2.00', '1,652.00', '90.8', '9.1', '0.1',
    ])
    expect(numerosDelDom().filter((n) => !permitidos.has(n))).toEqual([])
  })

  it('Por Unidad (7 días): elegir una Unidad llama con scope=unidad&equipo_id y pinta sus valores', async () => {
    const user = userEvent.setup()
    montar()
    await within(tarjeta('Valor por categoría (MXN)')).findByText('Cables')

    await user.click(screen.getByRole('button', { name: 'Por Unidad (7 días)' }))
    expect(screen.getByRole('button', { name: 'Por Unidad (7 días)' })).toHaveAttribute('aria-pressed', 'true')
    const select = await screen.findByRole('combobox', { name: 'Unidad' })
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'Unidad Norte',
      'Unidad Sur',
    ])
    await waitFor(() => expect(getCobertura).toHaveBeenCalledWith('unidad', 7))

    await user.selectOptions(select, '9')
    await waitFor(() => expect(getCobertura).toHaveBeenCalledWith('unidad', 9))
    expect(getValorCategoria).toHaveBeenCalledWith('unidad', 9)

    const cobertura = tarjeta('Cobertura de inventario (días)')
    expect(await within(cobertura).findByText('Conector SC')).toBeInTheDocument()
    expect(cobertura).toHaveTextContent('4.7 d')
    expect(cobertura).toHaveTextContent('Ventana: 7 días · 0 sin consumo registrado')
    const valor = tarjeta('Valor por categoría (MXN)')
    expect(within(valor).getByTestId('valor-total')).toHaveTextContent('5,000.00 MXN')
    expect(valor).toHaveTextContent('100.0 %')
    // La tarjeta de estado (siempre General/FO) sigue visible para OA.
    expect(tarjeta('Estado de stock (General / FO)')).toBeInTheDocument()
  })

  it('volver a General / FO tras elegir una Unidad no contamina su clave ni su solicitud', async () => {
    const user = userEvent.setup()
    const { client } = montar()
    await within(tarjeta('Valor por categoría (MXN)')).findByText('Cables')
    await user.click(screen.getByRole('button', { name: 'Por Unidad (7 días)' }))
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Unidad' }), '9')
    await waitFor(() => expect(getValorCategoria).toHaveBeenCalledWith('unidad', 9))

    await user.click(screen.getByRole('button', { name: 'General / FO (30 días)' }))
    await within(tarjeta('Valor por categoría (MXN)')).findByText('Herrajes')
    expect(getCobertura).not.toHaveBeenCalledWith('general_fo', 9)
    expect(getValorCategoria).not.toHaveBeenCalledWith('general_fo', 9)
    for (const tipo of ['cobertura', 'valor-categoria']) {
      expect(
        client
          .getQueryCache()
          .findAll({ queryKey: ['metricas', tipo, 'general_fo'] })
          .map((q) => q.queryKey),
      ).toEqual([['metricas', tipo, 'general_fo', null]])
    }
  })

  it('toda categoría con valor > 0 tiene un arco > 0 en la dona, incluso 0.1 % y 0.0 %', async () => {
    valorMock.mockResolvedValue({
      ...VALOR_GENERAL,
      total: 1652.003,
      categorias: [
        ...VALOR_GENERAL.categorias,
        { categoria_id: 3, categoria: 'Consumibles', valor: 0.004, porcentaje: 0.0 },
      ],
    })
    montar()
    const valor = tarjeta('Valor por categoría (MXN)')
    await within(valor).findByText('Consumibles')
    const largos = arcos(valor)
    expect(largos).toHaveLength(4)
    for (const largo of largos) expect(largo).toBeGreaterThan(0)
    // Estado de stock: los tres estados con cantidad > 0 también se dibujan.
    const estado = tarjeta('Estado de stock (General / FO)')
    await within(estado).findByText('Crítico')
    const largosEstado = arcos(estado)
    expect(largosEstado).toHaveLength(3)
    for (const largo of largosEstado) expect(largo).toBeGreaterThan(0)
  })
})

describe('Métricas — reconciliación mostrada (AC-VAL-003.2)', () => {
  it('muestra 1,500.00 / 150.00 / 2.00 y el total 1,652.00 MXN con la nota de redondeo', async () => {
    montar()
    const valor = tarjeta('Valor por categoría (MXN)')
    await within(valor).findByText('Cables')
    const filas = within(valor).getAllByRole('listitem').map((li) => li.textContent)
    expect(filas).toEqual([
      'Cables1,500.00 MXN90.8 %',
      'Herrajes150.00 MXN9.1 %',
      'Sin categoría2.00 MXN0.1 %',
      'Total1,652.00 MXN',
    ])
    expect(valor).toHaveTextContent(
      'la suma de las categorías mostradas puede diferir ligeramente del total',
    )
    expect(valor).toHaveTextContent('Los porcentajes se calculan sobre los valores exactos.')
  })
})

describe('Métricas — estados (AC-UI-002.2)', () => {
  it('carga: indicador mientras la solicitud está pendiente', () => {
    estadoMock.mockReturnValue(new Promise(() => {}))
    coberturaMock.mockReturnValue(new Promise(() => {}))
    valorMock.mockReturnValue(new Promise(() => {}))
    montar()
    expect(screen.getAllByRole('status').map((s) => s.textContent)).toEqual([
      'Cargando…',
      'Cargando…',
      'Cargando…',
    ])
  })

  it('error: mensaje del servidor (403) o genérico; nunca datos', async () => {
    const respuesta = {
      status: 403,
      data: { error: { code: 'FORBIDDEN', message: 'Permiso insuficiente' } },
    } as AxiosResponse
    estadoMock.mockRejectedValue(new AxiosError('HTTP 403', 'ERR_BAD_REQUEST', undefined, undefined, respuesta))
    coberturaMock.mockRejectedValue(new Error('forma inesperada'))
    valorMock.mockRejectedValue(new Error('red'))
    montar()
    expect(
      await within(tarjeta('Estado de stock (General / FO)')).findByRole('alert'),
    ).toHaveTextContent('Permiso insuficiente')
    expect(
      await within(tarjeta('Cobertura de inventario (días)')).findByRole('alert'),
    ).toHaveTextContent('No se pudieron cargar las métricas.')
    expect(
      await within(tarjeta('Valor por categoría (MXN)')).findByRole('alert'),
    ).toHaveTextContent('No se pudieron cargar las métricas.')
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('vacío: «Sin datos» en las tres tarjetas, sin porcentajes inventados', async () => {
    estadoMock.mockResolvedValue({
      ...ESTADO,
      total: 0,
      sin_minimo: 0,
      estados: ESTADO.estados.map((e) => ({ ...e, cantidad: 0, porcentaje: null })),
    })
    coberturaMock.mockResolvedValue({ ...COBERTURA_GENERAL, total: 0, sin_consumo_registrado: 0, items: [] })
    valorMock.mockResolvedValue({ ...VALOR_GENERAL, total: 0, categorias: [] })
    montar()
    for (const nombre of [
      'Estado de stock (General / FO)',
      'Cobertura de inventario (días)',
      'Valor por categoría (MXN)',
    ]) {
      expect(await within(tarjeta(nombre)).findByText('Sin datos')).toBeInTheDocument()
    }
    expect(document.body).not.toHaveTextContent('%')
  })

  it('sin consumo registrado: texto en lugar de barra; nunca Infinity ni NaN', async () => {
    montar()
    const cobertura = tarjeta('Cobertura de inventario (días)')
    const fila = (await within(cobertura).findByText('Roseta sin salida')).closest('li') as HTMLElement
    expect(fila).toHaveTextContent('Sin consumo registrado')
    expect(within(fila).queryByTestId('cobertura-barra')).not.toBeInTheDocument()
    expect(fila).not.toHaveTextContent(/ d\b/)
    expect(document.body).not.toHaveTextContent(/Infinity|NaN|∞/)
  })

  it('sin inv_general.ver + inv_fo.ver: sin opción General/FO ni tarjeta de estado; arranca en Por Unidad', async () => {
    montar(PERMISOS_POR_ROL.SZ)
    expect(screen.queryByRole('button', { name: 'General / FO (30 días)' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Por Unidad (7 días)' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.queryByRole('region', { name: 'Estado de stock (General / FO)' })).not.toBeInTheDocument()
    await waitFor(() => expect(getCobertura).toHaveBeenCalledWith('unidad', 7))
    expect(getValorCategoria).toHaveBeenCalledWith('unidad', 7)
    expect(getEstadoStock).not.toHaveBeenCalled()
    expect(getCobertura).not.toHaveBeenCalledWith('general_fo', null)
    expect(getValorCategoria).not.toHaveBeenCalledWith('general_fo', null)
  })

  it('con solo uno de los dos permisos de lectura tampoco se ofrece General/FO', () => {
    montar([...PERMISOS_POR_ROL.SZ, 'inv_fo.ver'])
    expect(screen.queryByRole('button', { name: 'General / FO (30 días)' })).not.toBeInTheDocument()
    expect(getEstadoStock).not.toHaveBeenCalled()
  })

  it('GET /equipos pendiente: «Cargando Unidades…» en la vista Por Unidad, sin consultas por Unidad', () => {
    equiposMock.mockReturnValue(new Promise(() => {}))
    montar(PERMISOS_POR_ROL.SZ)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando Unidades…')
    expect(screen.queryByRole('combobox', { name: 'Unidad' })).not.toBeInTheDocument()
    expect(screen.queryByText('Sin Unidades asignadas')).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Cobertura de inventario (días)' })).not.toBeInTheDocument()
    expect(getCobertura).not.toHaveBeenCalled()
    expect(getValorCategoria).not.toHaveBeenCalled()
  })

  it('sin Unidades asignadas: aviso y ninguna consulta por Unidad', async () => {
    equiposMock.mockResolvedValue([])
    montar(PERMISOS_POR_ROL.TC)
    expect(await screen.findByText('Sin Unidades asignadas')).toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Unidad' })).not.toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Cobertura de inventario (días)' })).not.toBeInTheDocument()
    expect(getCobertura).not.toHaveBeenCalled()
    expect(getValorCategoria).not.toHaveBeenCalled()
  })
})
