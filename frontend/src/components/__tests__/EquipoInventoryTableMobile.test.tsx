import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import EquipoInventoryTable from '../EquipoInventoryTable'
import type { InventarioEquipoRow } from '../../types'
import { installMatchMedia } from '../../test/matchMedia'

// mobile-responsive T09c — REQ-TBL-001 / REQ-DTP-001: el inventario de la
// Unidad muestra tarjetas SOLO en móvil (< md) y conserva la tabla en
// escritorio y en jsdom sin stub de matchMedia. Sin selección de fila: la
// única acción es «Configurar» y solo con `onConfigurar` (pestaña
// Configuración).

const CODIGO_LARGO = 'FO-ADSS-48H-G652D-SPAN120-CUBIERTA-DOBLE-000000000000001'
const DESCRIPCION_LARGA =
  'Cable de fibra óptica monomodo ADSS de 48 hilos con vano de 120 m y cubierta doble para tendido aéreo'
const CATEGORIA_LARGA = 'Materiales-de-planta-externa-para-redes-de-acceso-FTTH'

const FILAS: InventarioEquipoRow[] = [
  {
    equipo_id: 7,
    material_id: 10,
    codigo: CODIGO_LARGO,
    descripcion: DESCRIPCION_LARGA,
    u_m: 'M',
    stock_minimo: 100,
    stock_actual: 1250.5,
    valor_unitario: 12.5,
    alerta_stock: true,
    estado_stock: 'CRITICO',
    ultimo_movimiento_id: 3,
    stock_minimo_local: 300,
    categoria_local_id: null,
    um_local_id: null,
    stock_minimo_efectivo: 300,
    categoria_efectiva: CATEGORIA_LARGA,
    um_efectivo: 'M',
  },
  {
    equipo_id: 7,
    material_id: 11,
    codigo: null,
    descripcion: 'Manga de empalme',
    u_m: null,
    stock_minimo: null,
    stock_actual: 4,
    valor_unitario: 300,
    alerta_stock: false,
    estado_stock: 'SIN_MINIMO',
    ultimo_movimiento_id: null,
    stock_minimo_local: null,
    categoria_local_id: null,
    um_local_id: null,
    stock_minimo_efectivo: null,
    categoria_efectiva: null,
    um_efectivo: null,
  },
]

const ENCABEZADOS = [
  'Nº',
  'Código',
  'Descripción',
  'Categoría',
  'U.M.',
  'Stock Actual',
  'Valor Unitario',
  'Stock Mínimo',
  'Alerta Stock',
]

const VACIO = 'No hay registros de inventario para esta unidad.'

let media: ReturnType<typeof installMatchMedia> | null = null

afterEach(() => {
  media?.restore()
  media = null
})

function encabezados() {
  return within(screen.getByRole('table'))
    .getAllByRole('columnheader')
    .map((th) => th.textContent)
}

describe('EquipoInventoryTable — escritorio (por defecto)', () => {
  it('sin stub de matchMedia renderiza la tabla de 9 columnas y ninguna tarjeta', () => {
    render(<EquipoInventoryTable rows={FILAS} />)
    expect(encabezados()).toEqual(ENCABEZADOS)
    expect(within(screen.getByRole('table')).getAllByRole('row')).toHaveLength(
      FILAS.length + 1,
    )
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('con onConfigurar añade la columna de acciones y mantiene la tabla', async () => {
    media = installMatchMedia(false)
    const onConfigurar = vi.fn()
    render(<EquipoInventoryTable rows={FILAS} onConfigurar={onConfigurar} />)
    expect(encabezados()).toEqual([...ENCABEZADOS, ''])
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    await userEvent.click(screen.getAllByRole('button', { name: 'Configurar' })[0])
    expect(onConfigurar).toHaveBeenCalledTimes(1)
    expect(onConfigurar).toHaveBeenCalledWith(FILAS[0])
  })

  it('sin filas conserva la tabla y el mensaje vacío', () => {
    render(<EquipoInventoryTable rows={[]} />)
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByText(VACIO)).toBeInTheDocument()
  })
})

describe('EquipoInventoryTable — móvil', () => {
  it('renderiza tarjetas de solo lectura con etiquetas y valores, sin tabla', () => {
    media = installMatchMedia(true)
    render(<EquipoInventoryTable rows={FILAS} />)
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    // Consulta: ni selección ni «Configurar».
    expect(screen.queryByRole('button')).not.toBeInTheDocument()

    const tarjetas = within(screen.getByRole('list')).getAllByRole('listitem')
    expect(tarjetas).toHaveLength(FILAS.length)

    const primera = within(tarjetas[0])
    expect(tarjetas[0]).toHaveTextContent('Nº 1')
    expect(primera.getByText(CODIGO_LARGO)).toBeInTheDocument()
    expect(primera.getByText(DESCRIPCION_LARGA)).toBeInTheDocument()
    expect(primera.getAllByRole('term').map((dt) => dt.textContent)).toEqual([
      'Categoría',
      'U.M.',
      'Stock Actual',
      'Valor Unitario',
      'Stock Mínimo',
      'Alerta Stock',
    ])
    const valores = primera.getAllByRole('definition').map((dd) => dd.textContent)
    expect(valores[0]).toBe(CATEGORIA_LARGA)
    expect(valores[1]).toBe('M')
    expect(valores[2]).toBe((1250.5).toLocaleString('es-MX'))
    expect(valores[3]).toContain('MXN')
    expect(valores[4]).toBe('300local')
    expect(valores[5]).toBe('Crítico')
    expect(primera.getByText('local')).toHaveClass('bg-blue-100', 'text-blue-700')
    expect(primera.getByText('Crítico')).toHaveClass('bg-red-100', 'text-red-700')

    // Valores ausentes conservan el «—» y sin config local no hay badge.
    const segunda = within(tarjetas[1])
    expect(tarjetas[1]).toHaveTextContent('Nº 2')
    expect(segunda.getAllByRole('definition').map((dd) => dd.textContent)).toEqual([
      '—',
      '—',
      '4',
      expect.stringContaining('MXN'),
      '—',
      '—',
    ])
    expect(segunda.queryByText('local')).not.toBeInTheDocument()
  })

  it('con onConfigurar cada tarjeta ofrece «Configurar» y lo llama una vez con su fila', async () => {
    media = installMatchMedia(true)
    const onConfigurar = vi.fn()
    render(<EquipoInventoryTable rows={FILAS} onConfigurar={onConfigurar} />)
    expect(screen.queryByRole('table')).not.toBeInTheDocument()

    const tarjetas = within(screen.getByRole('list')).getAllByRole('listitem')
    for (const tarjeta of tarjetas) {
      expect(
        within(tarjeta).getAllByRole('button').map((b) => b.textContent),
      ).toEqual(['Configurar'])
    }

    await userEvent.click(
      within(tarjetas[1]).getByRole('button', { name: 'Configurar' }),
    )
    expect(onConfigurar).toHaveBeenCalledTimes(1)
    expect(onConfigurar).toHaveBeenCalledWith(FILAS[1])
  })

  it('sin filas muestra el mensaje vacío, sin lista ni tabla', () => {
    media = installMatchMedia(true)
    render(<EquipoInventoryTable rows={[]} onConfigurar={vi.fn()} />)
    expect(screen.getByText(VACIO)).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })
})
