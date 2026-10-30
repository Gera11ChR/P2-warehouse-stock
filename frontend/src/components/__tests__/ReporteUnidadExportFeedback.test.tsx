import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import ReporteUnidadExportFeedback from '../ReporteUnidadExportFeedback'

describe('ReporteUnidadExportFeedback — estados de la exportación INV/REF', () => {
  it('idle: región viva vacía (nada que anunciar)', () => {
    render(<ReporteUnidadExportFeedback status={{ estado: 'idle' }} />)
    expect(screen.getByRole('status')).toBeEmptyDOMElement()
    expect(screen.getByRole('status')).toHaveAttribute('aria-live', 'polite')
  })

  it.each([
    ['inventario', 'Generando Acta de Inventario'],
    ['referencia', 'Generando Acta de Referencia'],
  ] as const)('loading %s: anuncia qué acta se genera', (tipo, texto) => {
    render(<ReporteUnidadExportFeedback status={{ estado: 'loading', tipo }} />)
    expect(screen.getByRole('status')).toHaveTextContent(texto)
  })

  it('success: indica el archivo y dónde revisarlo', () => {
    render(
      <ReporteUnidadExportFeedback
        status={{
          estado: 'success',
          tipo: 'inventario',
          nombreArchivo: 'acta-inventario-unidad-5-2026-10-28.xlsx',
        }}
      />,
    )
    expect(screen.getByRole('status')).toHaveTextContent(
      'Archivo generado: acta-inventario-unidad-5-2026-10-28.xlsx. Revisa la descarga de tu navegador.',
    )
  })

  it('error 404: «nada que exportar / Unidad no disponible» y conserva el detalle del servidor', () => {
    render(
      <ReporteUnidadExportFeedback
        status={{
          estado: 'error',
          tipo: 'inventario',
          httpStatus: 404,
          detalle: 'No hay líneas para el reporte indicado',
        }}
      />,
    )
    const alerta = screen.getByRole('alert')
    expect(alerta).toHaveTextContent('No hay materiales para exportar')
    expect(alerta).toHaveTextContent('Acta de Inventario')
    expect(alerta).toHaveTextContent(
      'Detalle del servidor: No hay líneas para el reporte indicado',
    )
  })

  it('error 422: parámetros inválidos o tope de 1000 líneas', () => {
    render(
      <ReporteUnidadExportFeedback
        status={{ estado: 'error', tipo: 'referencia', httpStatus: 422 }}
      />,
    )
    const alerta = screen.getByRole('alert')
    expect(alerta).toHaveTextContent('Acta de Referencia')
    expect(alerta).toHaveTextContent('límite de 1000 líneas')
    expect(alerta).not.toHaveTextContent('Detalle del servidor')
  })

  it.each([401, 403])('error %i: sin permiso para exportar', (httpStatus) => {
    render(
      <ReporteUnidadExportFeedback
        status={{ estado: 'error', tipo: 'inventario', httpStatus }}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent(
      'No tienes permiso para exportar el Acta de Inventario',
    )
  })

  it('error sin respuesta (red) o 500: mensaje genérico con aviso a soporte', () => {
    render(
      <ReporteUnidadExportFeedback
        status={{ estado: 'error', tipo: 'inventario' }}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent(
      'No se pudo generar el archivo del Acta de Inventario',
    )
  })

  it('error: no hay región de estado, solo la alerta', () => {
    render(
      <ReporteUnidadExportFeedback
        status={{ estado: 'error', tipo: 'inventario', httpStatus: 404 }}
      />,
    )
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })
})
