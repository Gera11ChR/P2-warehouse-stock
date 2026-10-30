import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ReporteUnidadExportButtons from '../ReporteUnidadExportButtons'

const inv = () => screen.getByRole('button', { name: 'Exportar XLSX (INV)' })
const ref = () => screen.getByRole('button', { name: 'Exportar XLSX (REF)' })

describe('ReporteUnidadExportButtons', () => {
  it('invoca el handler del botón pulsado', async () => {
    const user = userEvent.setup()
    const onExportInv = vi.fn()
    const onExportRef = vi.fn()
    render(
      <ReporteUnidadExportButtons
        onExportInv={onExportInv}
        onExportRef={onExportRef}
      />,
    )

    await user.click(inv())
    expect(onExportInv).toHaveBeenCalledTimes(1)
    expect(onExportRef).not.toHaveBeenCalled()

    await user.click(ref())
    expect(onExportRef).toHaveBeenCalledTimes(1)
  })

  it('sin handler ambos botones quedan deshabilitados', () => {
    render(<ReporteUnidadExportButtons />)
    expect(inv()).toBeDisabled()
    expect(ref()).toBeDisabled()
  })

  it('deshabilita cada botón de forma independiente', () => {
    const { rerender } = render(
      <ReporteUnidadExportButtons
        onExportInv={vi.fn()}
        onExportRef={vi.fn()}
        disabledInv
      />,
    )
    expect(inv()).toBeDisabled()
    expect(ref()).toBeEnabled()

    rerender(
      <ReporteUnidadExportButtons
        onExportInv={vi.fn()}
        onExportRef={vi.fn()}
        disabledRef
      />,
    )
    expect(inv()).toBeEnabled()
    expect(ref()).toBeDisabled()
  })

  it('con loadingTipo bloquea ambos y marca aria-busy solo el activo', () => {
    render(
      <ReporteUnidadExportButtons
        onExportInv={vi.fn()}
        onExportRef={vi.fn()}
        loadingTipo="referencia"
      />,
    )
    expect(inv()).toBeDisabled()
    expect(ref()).toBeDisabled()
    expect(ref()).toHaveAttribute('aria-busy', 'true')
    expect(inv()).toHaveAttribute('aria-busy', 'false')
  })

  it('un botón bloqueado no dispara su handler', async () => {
    const user = userEvent.setup()
    const onExportInv = vi.fn()
    render(
      <ReporteUnidadExportButtons
        onExportInv={onExportInv}
        onExportRef={vi.fn()}
        loadingTipo="referencia"
      />,
    )
    await user.click(inv())
    expect(onExportInv).not.toHaveBeenCalled()
  })

  it('aria-describedby apunta al motivo de cada botón (descripción accesible)', () => {
    render(
      <>
        <ReporteUnidadExportButtons
          onExportInv={vi.fn()}
          onExportRef={vi.fn()}
          disabledInv
          describedByInv="motivo-inv"
        />
        <p id="motivo-inv">Sin stock</p>
      </>,
    )
    expect(inv()).toHaveAttribute('aria-describedby', 'motivo-inv')
    expect(inv()).toHaveAccessibleDescription('Sin stock')
    expect(ref()).not.toHaveAttribute('aria-describedby')
  })
})
