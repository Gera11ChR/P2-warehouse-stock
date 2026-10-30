import { describe, expect, it } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import ReporteInventarioTable from '../ReporteInventarioTable'
import type { LineaReporteUnidad } from '../../types'

const LINEAS: LineaReporteUnidad[] = [
  { material_id: 9, cantidad: 1.5, u_m: 'PZ', descripcion: 'FLEJE' },
  { material_id: 3, cantidad: 33, u_m: null, descripcion: 'HEBILLAS 5/8' },
  { material_id: 5, cantidad: 3.125, u_m: 'KM', descripcion: 'CARRET FO 12H' },
]

describe('ReporteInventarioTable', () => {
  it('muestra exactamente CANTIDAD, U.M. y DESCRIPCIÓN, en ese orden (RF-5)', () => {
    render(<ReporteInventarioTable lineas={LINEAS} />)
    const encabezados = screen
      .getAllByRole('columnheader')
      .map((th) => th.textContent)
    expect(encabezados).toEqual(['Cantidad', 'U.M.', 'Descripción'])
  })

  it('no existe columna de categoría ni variante', () => {
    render(<ReporteInventarioTable lineas={LINEAS} />)
    expect(screen.queryByText(/categor/i)).not.toBeInTheDocument()
  })

  it('renderiza las líneas en el orden recibido, sin reordenar ni recalcular', () => {
    render(<ReporteInventarioTable lineas={LINEAS} />)
    const filas = screen.getAllByRole('row').slice(1) // sin encabezado
    const celdas = filas.map((fila) =>
      within(fila)
        .getAllByRole('cell')
        .map((c) => c.textContent),
    )
    expect(celdas).toEqual([
      ['1.5', 'PZ', 'FLEJE'],
      ['33', '—', 'HEBILLAS 5/8'],
      ['3.125', 'KM', 'CARRET FO 12H'],
    ])
  })

  it('conserva hasta 3 decimales y separa miles', () => {
    render(
      <ReporteInventarioTable
        lineas={[
          { material_id: 1, cantidad: 1234.567, u_m: 'M', descripcion: 'X' },
        ]}
      />,
    )
    expect(screen.getByText('1,234.567')).toBeInTheDocument()
  })

  it('sin líneas muestra el mensaje vacío', () => {
    render(<ReporteInventarioTable lineas={[]} />)
    expect(
      screen.getByText('Sin materiales en el inventario de la Unidad'),
    ).toBeInTheDocument()
  })

  it('el texto de una descripción hostil se renderiza como texto (no como HTML)', () => {
    render(
      <ReporteInventarioTable
        lineas={[
          {
            material_id: 1,
            cantidad: 1,
            u_m: 'PZ',
            descripcion: '<img src=x onerror=alert(1)>',
          },
        ]}
      />,
    )
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
    expect(document.querySelector('img')).toBeNull()
  })
})
