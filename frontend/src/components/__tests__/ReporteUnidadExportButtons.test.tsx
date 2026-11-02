import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ReporteUnidadExportButtons from '../ReporteUnidadExportButtons'

const boton = (nombre: string) => screen.getByRole('button', { name: nombre })

describe('ReporteUnidadExportButtons — botón único INV/REF', () => {
  it('tipo="inventario" renderiza solo la etiqueta INV', () => {
    render(<ReporteUnidadExportButtons tipo="inventario" onExport={vi.fn()} />)

    expect(boton('Exportar XLSX (INV)')).toBeInTheDocument()
    expect(screen.queryByText('Exportar XLSX (REF)')).not.toBeInTheDocument()
    expect(boton('Exportar XLSX (INV)')).toHaveAttribute('aria-busy', 'false')
  })

  it('tipo="referencia" renderiza solo la etiqueta REF', () => {
    render(<ReporteUnidadExportButtons tipo="referencia" onExport={vi.fn()} />)

    expect(boton('Exportar XLSX (REF)')).toBeInTheDocument()
    expect(screen.queryByText('Exportar XLSX (INV)')).not.toBeInTheDocument()
  })

  it('al pulsar el botón invoca onExport una sola vez', async () => {
    const user = userEvent.setup()
    const onExport = vi.fn()
    render(<ReporteUnidadExportButtons tipo="inventario" onExport={onExport} />)

    await user.click(boton('Exportar XLSX (INV)'))
    expect(onExport).toHaveBeenCalledTimes(1)
  })

  it('sin onExport el botón queda deshabilitado', () => {
    render(<ReporteUnidadExportButtons tipo="inventario" />)

    expect(boton('Exportar XLSX (INV)')).toBeDisabled()
  })

  it('disabled deshabilita el botón y no dispara el handler', async () => {
    const user = userEvent.setup()
    const onExport = vi.fn()
    render(
      <ReporteUnidadExportButtons
        tipo="referencia"
        onExport={onExport}
        disabled
      />,
    )

    const botonRef = boton('Exportar XLSX (REF)')
    expect(botonRef).toBeDisabled()

    await user.click(botonRef)
    expect(onExport).not.toHaveBeenCalled()
  })

  it('loading deshabilita, marca aria-busy y conserva la etiqueta dinámica', async () => {
    const user = userEvent.setup()
    const onExport = vi.fn()
    render(
      <ReporteUnidadExportButtons
        tipo="referencia"
        onExport={onExport}
        loading
      />,
    )

    const botonRef = boton('Exportar XLSX (REF)')
    expect(botonRef).toBeDisabled()
    expect(botonRef).toHaveAttribute('aria-busy', 'true')

    await user.click(botonRef)
    expect(onExport).not.toHaveBeenCalled()
  })

  it('describedBy asocia el motivo visible; sin él el atributo no existe', () => {
    const { rerender } = render(
      <>
        <ReporteUnidadExportButtons
          tipo="inventario"
          onExport={vi.fn()}
          disabled
          describedBy="motivo-inv"
        />
        <p id="motivo-inv">
          La Unidad no tiene materiales con stock; no hay nada que exportar.
        </p>
      </>,
    )

    const botonInv = boton('Exportar XLSX (INV)')
    expect(botonInv).toHaveAttribute('aria-describedby', 'motivo-inv')
    expect(botonInv).toHaveAccessibleDescription(
      'La Unidad no tiene materiales con stock; no hay nada que exportar.',
    )

    rerender(
      <ReporteUnidadExportButtons tipo="inventario" onExport={vi.fn()} />,
    )
    expect(boton('Exportar XLSX (INV)')).not.toHaveAttribute('aria-describedby')
  })

  it('rerender de inventario a referencia actualiza la etiqueta', () => {
    const { rerender } = render(
      <ReporteUnidadExportButtons tipo="inventario" onExport={vi.fn()} />,
    )
    expect(boton('Exportar XLSX (INV)')).toBeInTheDocument()

    rerender(
      <ReporteUnidadExportButtons tipo="referencia" onExport={vi.fn()} />,
    )
    expect(boton('Exportar XLSX (REF)')).toBeInTheDocument()
    expect(screen.queryByText('Exportar XLSX (INV)')).not.toBeInTheDocument()
  })
})
