import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import ReporteSubseccion from '../ReporteSubseccion'

const base = {
  idPrefix: 'prueba',
  equipos: [{ equipo_id: 1, nombre: 'Unidad Norte' }],
  equipoId: null,
  desde: '',
  hasta: '',
  onEquipoChange: vi.fn(),
  onDesdeChange: vi.fn(),
  onHastaChange: vi.fn(),
}

describe('ReporteSubseccion — textoUnidadVacia (RF-7 [REQ-REPINV-017])', () => {
  it('sin la prop, la opción vacía de Unidad es «Todos» (retrocompatible)', () => {
    render(<ReporteSubseccion {...base}>{null}</ReporteSubseccion>)
    const select = screen.getByLabelText('Unidad')
    expect(select).toHaveValue('')
    const opciones = within(select).getAllByRole('option')
    expect(opciones.map((o) => o.textContent)).toEqual([
      'Todos',
      'Unidad Norte',
    ])
    expect((opciones[0] as HTMLOptionElement).value).toBe('')
  })

  it('con textoUnidadVacia muestra ese texto y no «Todos»', () => {
    render(
      <ReporteSubseccion {...base} textoUnidadVacia="Selecciona una Unidad">
        {null}
      </ReporteSubseccion>,
    )
    const select = screen.getByLabelText('Unidad')
    expect(select).toHaveValue('')
    expect(
      screen.getByRole('option', { name: 'Selecciona una Unidad' }),
    ).toHaveValue('')
    expect(screen.queryByRole('option', { name: 'Todos' })).toBeNull()
    expect(
      within(select)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Selecciona una Unidad', 'Unidad Norte'])
  })

  it('el DOM es idéntico sin la prop y con textoUnidadVacia="Todos"', () => {
    const a = render(<ReporteSubseccion {...base}>{null}</ReporteSubseccion>)
    const sin = a.container.innerHTML
    a.unmount()
    const b = render(
      <ReporteSubseccion {...base} textoUnidadVacia="Todos">
        {null}
      </ReporteSubseccion>,
    )
    expect(b.container.innerHTML).toBe(sin)
  })
})
