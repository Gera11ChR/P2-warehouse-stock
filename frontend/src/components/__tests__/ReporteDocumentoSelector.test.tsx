import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ReporteDocumentoSelector from '../ReporteDocumentoSelector'
import ReporteSubseccion from '../ReporteSubseccion'

describe('ReporteDocumentoSelector — RF-7 [REQ-REPINV-017]', () => {
  it('renderiza la etiqueta «Documento» asociada a un select (nombre accesible)', () => {
    render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="inventario"
        onChange={vi.fn()}
      />,
    )
    const select = screen.getByRole('combobox', { name: 'Documento' })
    expect(select.tagName).toBe('SELECT')
    expect(screen.getByLabelText('Documento')).toBe(select)
    expect(screen.getByText('Documento').tagName).toBe('LABEL')
  })

  it('idPrefix produce el id `${idPrefix}-documento`', () => {
    render(
      <ReporteDocumentoSelector
        idPrefix="mi-prefijo"
        valor="inventario"
        onChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('combobox', { name: 'Documento' })).toHaveAttribute(
      'id',
      'mi-prefijo-documento',
    )
    expect(screen.getByText('Documento')).toHaveAttribute(
      'for',
      'mi-prefijo-documento',
    )
  })

  it('tiene exactamente dos opciones: Inventario y Referencia, en ese orden, sin opción vacía', () => {
    render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="inventario"
        onChange={vi.fn()}
      />,
    )
    const opciones = within(
      screen.getByRole('combobox', { name: 'Documento' }),
    ).getAllByRole('option')
    expect(opciones.map((o) => o.textContent)).toEqual([
      'Inventario',
      'Referencia',
    ])
    expect(opciones.map((o) => (o as HTMLOptionElement).value)).toEqual([
      'inventario',
      'referencia',
    ])
    expect(screen.queryByRole('option', { name: 'Todos' })).toBeNull()
  })

  it('valor por defecto «inventario» deja seleccionada la opción Inventario', () => {
    render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="inventario"
        onChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('combobox', { name: 'Documento' })).toHaveValue(
      'inventario',
    )
    expect(
      (screen.getByRole('option', { name: 'Inventario' }) as HTMLOptionElement)
        .selected,
    ).toBe(true)
  })

  it('refleja `valor` controlado = referencia', () => {
    render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="referencia"
        onChange={vi.fn()}
      />,
    )
    expect(screen.getByRole('combobox', { name: 'Documento' })).toHaveValue(
      'referencia',
    )
  })

  it('al cambiar la selección llama onChange con el valor tipado', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    const { rerender } = render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="inventario"
        onChange={onChange}
      />,
    )
    const select = screen.getByRole('combobox', { name: 'Documento' })

    await user.selectOptions(select, 'referencia')
    expect(onChange).toHaveBeenLastCalledWith('referencia')

    rerender(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="referencia"
        onChange={onChange}
      />,
    )
    await user.selectOptions(select, 'Inventario')
    expect(onChange).toHaveBeenLastCalledWith('inventario')
    expect(onChange).toHaveBeenCalledTimes(2)
  })

  it('es operable por teclado: alcanzable con Tab y permite cambiar el valor estando enfocado', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="inventario"
        onChange={onChange}
      />,
    )
    const select = screen.getByRole('combobox', { name: 'Documento' })
    await user.tab()
    expect(select).toHaveFocus()

    // Select nativo: la navegación con flechas la resuelve el navegador (jsdom
    // no la simula); aquí se verifica que, con el foco, el cambio se emite.
    await user.selectOptions(select, 'referencia')
    expect(onChange).toHaveBeenCalledWith('referencia')
    expect(select).toHaveFocus()
  })

  it('disabled deshabilita el select', () => {
    render(
      <ReporteDocumentoSelector
        idPrefix="inv"
        valor="inventario"
        onChange={vi.fn()}
        disabled
      />,
    )
    expect(screen.getByRole('combobox', { name: 'Documento' })).toBeDisabled()
  })

  it('se inyecta por el slot `acciones` de ReporteSubseccion y sustituye a Normal/Extenso', () => {
    render(
      <ReporteSubseccion
        idPrefix="inv"
        equipos={[{ equipo_id: 1, nombre: 'Unidad Norte' }]}
        equipoId={null}
        desde=""
        hasta=""
        onEquipoChange={vi.fn()}
        onDesdeChange={vi.fn()}
        onHastaChange={vi.fn()}
        mostrarFechas={false}
        acciones={
          <ReporteDocumentoSelector
            idPrefix="inv"
            valor="inventario"
            onChange={vi.fn()}
          />
        }
      >
        {null}
      </ReporteSubseccion>,
    )
    expect(
      screen.getByRole('combobox', { name: 'Documento' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Unidad' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /normal/i })).toBeNull()
    expect(screen.queryByRole('button', { name: /extenso/i })).toBeNull()
  })

  it('dentro del slot `acciones`: ids y etiquetas únicos (Unidad ≠ Documento) y fila con flex-wrap', () => {
    const { container } = render(
      <ReporteSubseccion
        idPrefix="inv"
        equipos={[{ equipo_id: 1, nombre: 'Unidad Norte' }]}
        equipoId={null}
        desde=""
        hasta=""
        onEquipoChange={vi.fn()}
        onDesdeChange={vi.fn()}
        onHastaChange={vi.fn()}
        mostrarFechas={false}
        textoUnidadVacia="Selecciona una Unidad"
        acciones={
          <ReporteDocumentoSelector
            idPrefix="inv"
            valor="inventario"
            onChange={vi.fn()}
          />
        }
      >
        {null}
      </ReporteSubseccion>,
    )
    const unidad = screen.getByRole('combobox', { name: 'Unidad' })
    const documento = screen.getByRole('combobox', { name: 'Documento' })
    expect(unidad).toHaveAttribute('id', 'inv-equipo')
    expect(documento).toHaveAttribute('id', 'inv-documento')
    // Sin Desde / Hasta / Acta (RF-7) y sin ids duplicados.
    expect(screen.queryByLabelText('Desde')).toBeNull()
    expect(screen.queryByLabelText('Hasta')).toBeNull()
    expect(screen.queryByLabelText('Acta')).toBeNull()
    const ids = Array.from(container.querySelectorAll('[id]')).map((n) => n.id)
    expect(new Set(ids).size).toBe(ids.length)
    // Unidad y Documento comparten la misma fila flex con wrap.
    expect(unidad.parentElement?.parentElement).toBe(
      documento.parentElement?.parentElement,
    )
    expect(unidad.parentElement?.parentElement).toHaveClass('flex-wrap')
  })

  it('paridad estructural con el selector «Acta»: mismo wrapper, label y select (clases)', () => {
    render(
      <ReporteSubseccion
        idPrefix="par"
        equipos={[]}
        equipoId={null}
        desde=""
        hasta=""
        onEquipoChange={vi.fn()}
        onDesdeChange={vi.fn()}
        onHastaChange={vi.fn()}
        mostrarFechas={false}
        selectorOperacion={{
          etiqueta: 'Acta',
          valor: null,
          opciones: [],
          onChange: vi.fn(),
        }}
        acciones={
          <ReporteDocumentoSelector
            idPrefix="par"
            valor="inventario"
            onChange={vi.fn()}
          />
        }
      >
        {null}
      </ReporteSubseccion>,
    )
    const acta = screen.getByRole('combobox', { name: 'Acta' })
    const doc = screen.getByRole('combobox', { name: 'Documento' })
    // select
    expect(doc.className).toBe(acta.className)
    // wrapper (min-w-48 flex-1)
    expect(doc.parentElement?.className).toBe(acta.parentElement?.className)
    expect(doc.parentElement).toHaveClass('min-w-48', 'flex-1')
    // label encima del control, mismas clases
    const labelActa = screen.getByText('Acta')
    const labelDoc = screen.getByText('Documento')
    expect(labelDoc.className).toBe(labelActa.className)
    expect(labelDoc.nextElementSibling).toBe(doc)
    expect(labelActa.nextElementSibling).toBe(acta)
  })
})
