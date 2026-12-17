import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import InventoryTable from '../InventoryTable'
import type { InventoryRow } from '../../types'
import { installMatchMedia } from '../../test/matchMedia'

// mobile-responsive T09a — REQ-TBL-001 / REQ-DTP-001: InventoryTable muestra
// tarjetas SOLO en móvil (< md) y conserva la tabla en escritorio y en jsdom
// sin stub de matchMedia. Nunca se renderizan ambas vistas a la vez.

const CODIGO_LARGO = 'FO-SM-G652D-ADSS-48H-SPAN120-0000000000000000000001'
const DESCRIPCION_LARGA =
  'Cable de fibra óptica monomodo ADSS de 48 hilos con vano de 120 m y cubierta doble para tendido aéreo'

const FILAS: InventoryRow[] = [
  {
    material_id: 10,
    codigo: CODIGO_LARGO,
    descripcion: DESCRIPCION_LARGA,
    u_m: 'M',
    stock_minimo: 100,
    stock_actual: 1234.5,
    valor_unitario: 12.5,
    alerta_stock: true,
    estado_stock: 'CRITICO',
    almacen_id: 1,
    almacen: 'Inventario General',
  },
  {
    material_id: 11,
    codigo: 'CON-SC-01',
    descripcion: 'Conector SC',
    u_m: null,
    stock_minimo: null,
    stock_actual: 40,
    valor_unitario: 3,
    alerta_stock: false,
    estado_stock: 'SIN_MINIMO',
    almacen_id: 1,
    almacen: 'Inventario General',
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
  'Almacén',
]

let media: ReturnType<typeof installMatchMedia> | null = null

afterEach(() => {
  media?.restore()
  media = null
})

function renderTabla(selectedCodigo: string | null = null) {
  const onSelect = vi.fn()
  render(
    <InventoryTable
      rows={FILAS}
      selectedCodigo={selectedCodigo}
      onSelect={onSelect}
      categoriaPorMaterial={{ 10: 'Fibra óptica' }}
    />,
  )
  return { onSelect }
}

describe('InventoryTable — escritorio (por defecto)', () => {
  it('sin stub de matchMedia renderiza la tabla original y ninguna tarjeta', () => {
    renderTabla()
    const tabla = screen.getByRole('table')
    const encabezados = within(tabla)
      .getAllByRole('columnheader')
      .map((th) => th.textContent)
    expect(encabezados).toEqual(ENCABEZADOS)
    expect(within(tabla).getAllByRole('row')).toHaveLength(FILAS.length + 1)
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('con matchMedia de escritorio mantiene la tabla y la selección por fila', async () => {
    media = installMatchMedia(false)
    const { onSelect } = renderTabla()
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
    await userEvent.click(screen.getByText('Conector SC'))
    expect(onSelect).toHaveBeenCalledTimes(1)
    expect(onSelect).toHaveBeenCalledWith(FILAS[1])
  })
})

describe('InventoryTable — móvil', () => {
  it('renderiza tarjetas con etiquetas y valores, sin tabla', () => {
    media = installMatchMedia(true)
    renderTabla()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()

    const tarjetas = within(screen.getByRole('list')).getAllByRole('listitem')
    expect(tarjetas).toHaveLength(FILAS.length)

    const primera = within(tarjetas[0])
    const boton = primera.getByRole('button')
    expect(boton).toHaveTextContent('Nº 1')
    expect(boton).toHaveTextContent(CODIGO_LARGO)
    expect(boton).toHaveTextContent(DESCRIPCION_LARGA)
    expect(
      primera.getAllByRole('term').map((dt) => dt.textContent),
    ).toEqual([
      'Categoría',
      'U.M.',
      'Stock Actual',
      'Valor Unitario',
      'Stock Mínimo',
      'Alerta Stock',
      'Almacén',
    ])
    const valores = primera.getAllByRole('definition').map((dd) => dd.textContent)
    expect(valores[0]).toBe('Fibra óptica')
    expect(valores[1]).toBe('M')
    expect(valores[2]).toBe((1234.5).toLocaleString('es-MX'))
    expect(valores[3]).toContain('MXN')
    expect(valores[4]).toBe('100')
    expect(valores[5]).toBe('Crítico')
    expect(valores[6]).toBe('Inventario General')
    expect(primera.getByText('Crítico')).toHaveClass('bg-red-100', 'text-red-700')

    // Valores ausentes conservan el «—» de la tabla.
    const segunda = within(tarjetas[1])
    expect(segunda.getAllByRole('definition').map((dd) => dd.textContent)).toEqual([
      '—',
      '—',
      '40',
      expect.stringContaining('MXN'),
      '—',
      '—',
      'Inventario General',
    ])
  })

  it('tocar una tarjeta llama a onSelect una vez con su fila', async () => {
    media = installMatchMedia(true)
    const { onSelect } = renderTabla()
    const botones = screen.getAllByRole('button')
    expect(botones).toHaveLength(FILAS.length)
    await userEvent.click(botones[1])
    expect(onSelect).toHaveBeenCalledTimes(1)
    expect(onSelect).toHaveBeenCalledWith(FILAS[1])
  })

  it('expone la fila seleccionada con aria-pressed', () => {
    media = installMatchMedia(true)
    renderTabla('CON-SC-01')
    const [primera, segunda] = screen.getAllByRole('button')
    expect(primera).toHaveAttribute('aria-pressed', 'false')
    expect(segunda).toHaveAttribute('aria-pressed', 'true')
    expect(segunda.closest('li')).toHaveClass('border-blue-500', 'bg-blue-50')
    expect(primera.closest('li')).not.toHaveClass('bg-blue-50')
  })

  it('pasar de móvil a escritorio vuelve a la tabla sin duplicar vistas', () => {
    media = installMatchMedia(true)
    renderTabla()
    expect(screen.getByRole('list')).toBeInTheDocument()
    act(() => media?.setIsMobile(false))
    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.queryByRole('list')).not.toBeInTheDocument()
  })
})
