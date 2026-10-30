import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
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

describe('ReporteSubseccion — mostrarFechas (RF-14)', () => {
  it('por defecto (retrocompatible) muestra Desde y Hasta', () => {
    render(<ReporteSubseccion {...base}>{null}</ReporteSubseccion>)
    expect(screen.getByLabelText('Desde')).toBeInTheDocument()
    expect(screen.getByLabelText('Hasta')).toBeInTheDocument()
  })

  it('mostrarFechas={true} explícito equivale al comportamiento por defecto', () => {
    render(
      <ReporteSubseccion {...base} mostrarFechas>
        {null}
      </ReporteSubseccion>,
    )
    expect(screen.getByLabelText('Desde')).toBeInTheDocument()
    expect(screen.getByLabelText('Hasta')).toBeInTheDocument()
  })

  it('mostrarFechas={false} omite Desde y Hasta pero conserva Unidad', () => {
    render(
      <ReporteSubseccion {...base} mostrarFechas={false}>
        {null}
      </ReporteSubseccion>,
    )
    expect(screen.queryByLabelText('Desde')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Hasta')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Unidad')).toBeInTheDocument()
  })
})
