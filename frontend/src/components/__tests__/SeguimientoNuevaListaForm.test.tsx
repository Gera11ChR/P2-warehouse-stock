import type { ComponentProps } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import SeguimientoNuevaListaForm from '../SeguimientoNuevaListaForm'

import type { InventarioEquipoRow } from '../../types'

function fila(overrides: Partial<InventarioEquipoRow>): InventarioEquipoRow {
  return {
    equipo_id: 1,
    material_id: 10,
    codigo: 'CBL-001',
    descripcion: 'Cable UTP Cat 6',
    u_m: 'METRO (M)',
    stock_minimo: 5,
    stock_actual: 5,
    valor_unitario: 1,
    alerta_stock: false,
    estado_stock: 'OPTIMO',
    ultimo_movimiento_id: null,
    stock_minimo_local: null,
    categoria_local_id: null,
    um_local_id: null,
    stock_minimo_efectivo: 5,
    categoria_efectiva: 'Cables',
    um_efectivo: 'METRO (M)',
    ...overrides,
  }
}

const CLAVE = expect.stringMatching(/^consumo-\S+$/)

const materiales: InventarioEquipoRow[] = [
  fila({ material_id: 10, descripcion: 'Cable UTP Cat 6', stock_actual: 5 }),
  fila({ material_id: 20, descripcion: 'Conector RJ45', stock_actual: 3 }),
]

function renderForm(
  onSubmit = vi.fn(),
  props: Partial<ComponentProps<typeof SeguimientoNuevaListaForm>> = {},
) {
  return render(
    <SeguimientoNuevaListaForm
      materiales={materiales}
      onSubmit={onSubmit}
      onCancel={() => undefined}
      {...props}
    />,
  )
}

describe('SeguimientoNuevaListaForm (consumo directo) validación', () => {
  it('envío vacío → error de mínimo una línea y no llama onSubmit', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    renderForm(onSubmit)

    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent(
      /al menos una línea/i,
    )
  })

  it('agregar línea + submit → payload items correcto (default cantidad 1)', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    renderForm(onSubmit)

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    expect(onSubmit).toHaveBeenCalledTimes(1)
    expect(onSubmit).toHaveBeenCalledWith({
      items: [{ material_id: 10, cantidad_consumida: 1 }],
      clave_idempotencia: CLAVE,
    })
  })

  it('incluye observaciones en el payload solo cuando se escribe', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    renderForm(onSubmit)

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await user.type(screen.getByLabelText(/Observaciones/i), 'Obra zona norte')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    expect(onSubmit).toHaveBeenCalledWith({
      items: [{ material_id: 10, cantidad_consumida: 1 }],
      observaciones: 'Obra zona norte',
      clave_idempotencia: CLAVE,
    })
  })

  it('cantidad > stock → guardia de presentación y NO llama onSubmit', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    renderForm(onSubmit)

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10') // stock 5
    await user.clear(screen.getByLabelText(/Cantidad/i))
    await user.type(screen.getByLabelText(/Cantidad/i), '99')

    expect(screen.getByText(/Máx\. 5/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getByText(/excede el stock disponible/i)).toBeInTheDocument()
  })
})

describe('SeguimientoNuevaListaForm cantidades decimales (RF-6)', () => {
  async function conLinea(onSubmit = vi.fn()) {
    const user = userEvent.setup()
    renderForm(onSubmit)
    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10') // stock 5
    return user
  }

  it('el campo Cantidad acepta hasta 3 decimales (min 0.001, step 0.001, decimal)', async () => {
    await conLinea()
    const cantidad = screen.getByLabelText('Cantidad')
    expect(cantidad).toHaveAttribute('min', '0.001')
    expect(cantidad).toHaveAttribute('step', '0.001')
    expect(cantidad).toHaveAttribute('inputmode', 'decimal')
  })

  it('una cantidad decimal (2.5) se envía como número', async () => {
    const onSubmit = vi.fn()
    const user = await conLinea(onSubmit)

    await user.clear(screen.getByLabelText('Cantidad'))
    await user.type(screen.getByLabelText('Cantidad'), '2.5')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    expect(onSubmit).toHaveBeenCalledWith({
      items: [{ material_id: 10, cantidad_consumida: 2.5 }],
      clave_idempotencia: CLAVE,
    })
  })

  it('con 3 decimales (0.001) es válida', async () => {
    const onSubmit = vi.fn()
    const user = await conLinea(onSubmit)

    await user.clear(screen.getByLabelText('Cantidad'))
    await user.type(screen.getByLabelText('Cantidad'), '0.001')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))

    expect(onSubmit).toHaveBeenCalledWith({
      items: [{ material_id: 10, cantidad_consumida: 0.001 }],
      clave_idempotencia: CLAVE,
    })
  })

  it.each(['1.2345', '0', '-1'])(
    'la cantidad %s bloquea el envío con el mensaje de máximo 3 decimales',
    async (invalida) => {
      const onSubmit = vi.fn()
      const user = await conLinea(onSubmit)

      await user.clear(screen.getByLabelText('Cantidad'))
      await user.type(screen.getByLabelText('Cantidad'), invalida)
      await user.click(
        screen.getByRole('button', { name: 'Cerrar consumo' }),
      )

      expect(onSubmit).not.toHaveBeenCalled()
      expect(screen.getByRole('alert')).toHaveTextContent(
        'La cantidad debe ser un número mayor que 0, con máximo 3 decimales, en cada línea.',
      )
    },
  )
})

describe('SeguimientoNuevaListaForm duplicados', () => {
  it('deshabilita el material ya usado en otra línea', async () => {
    const user = userEvent.setup()
    renderForm()

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))

    const selects = screen.getAllByRole('combobox')
    await user.selectOptions(selects[0], '10')

    const opcionEnSegundaLinea = within(selects[1]).getByRole('option', {
      name: /Cable UTP Cat 6/,
    })
    expect(opcionEnSegundaLinea).toBeDisabled()

    const opcionLibre = within(selects[1]).getByRole('option', {
      name: /Conector RJ45/,
    })
    expect(opcionLibre).toBeEnabled()
  })
})

describe('SeguimientoNuevaListaForm estado vacío', () => {
  it('muestra mensaje cuando la unidad no tiene materiales con stock', () => {
    renderForm(vi.fn(), { materiales: [] })

    expect(
      screen.getByText('La unidad no tiene materiales con stock.'),
    ).toBeInTheDocument()
  })
})


describe('SeguimientoNuevaListaForm — «Agregar todo» (REQ-CUI-002)', () => {
  const agregarTodo = () =>
    screen.getByRole('button', { name: 'Agregar todo' })
  const cantidades = () =>
    screen.queryAllByLabelText('Cantidad') as HTMLInputElement[]

  it('se ubica en la cabecera junto al título de la lista', () => {
    renderForm()
    const titulo = screen.getByRole('heading', {
      name: 'Consumo de la unidad',
    })
    expect(titulo.parentElement).toContainElement(agregarTodo())
  })

  it('AC-CUI-002.1: agrega todo material con stock con la cantidad EN BLANCO (nunca el stock) y lo anuncia', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    const onAgregarTodo = vi.fn()
    renderForm(onSubmit, {
      onAgregarTodo,
      materiales: [...materiales, fila({ material_id: 30, stock_actual: 0 })],
    })

    await user.click(agregarTodo())

    expect(screen.getByText('Líneas: 2')).toBeInTheDocument()
    expect(cantidades().map((c) => c.value)).toEqual(['', ''])
    expect(screen.getByRole('status')).toHaveTextContent(
      'Se agregaron 2 materiales con la cantidad en blanco',
    )
    expect(onAgregarTodo).toHaveBeenCalledWith(
      expect.objectContaining({ agregadas: 2, yaPresentes: 0 }),
    )

    // Con las cantidades en blanco el cierre no se envía.
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    expect(onSubmit).not.toHaveBeenCalled()
    expect(screen.getAllByRole('alert')[0]).toHaveTextContent(
      'La cantidad debe ser un número mayor que 0',
    )

    const campos = cantidades()
    await user.type(campos[0], '2')
    await user.type(campos[1], '1.5')
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
    expect(onSubmit).toHaveBeenCalledWith({
      items: [
        { material_id: 10, cantidad_consumida: 2 },
        { material_id: 20, cantidad_consumida: 1.5 },
      ],
      clave_idempotencia: CLAVE,
    })
  })

  it('con líneas parciales agrega solo las faltantes (en blanco) y conserva las cantidades editadas', async () => {
    const user = userEvent.setup()
    renderForm()

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await user.clear(screen.getByLabelText('Cantidad'))
    await user.type(screen.getByLabelText('Cantidad'), '2')

    await user.click(agregarTodo())

    expect(screen.getByText('Líneas: 2')).toBeInTheDocument()
    expect(cantidades().map((c) => c.value)).toEqual(['2', ''])
    expect(screen.getByRole('status')).toHaveTextContent(
      'Se agregó 1 material con la cantidad en blanco; 1 material ya estaba en la lista y conserva su cantidad',
    )
  })

  it('doble clic es idempotente: no duplica líneas y avisa que no hubo cambios', async () => {
    const user = userEvent.setup()
    renderForm()

    await user.dblClick(agregarTodo())

    expect(screen.getByText('Líneas: 2')).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent(
      'La lista ya incluye todos los materiales con stock de la unidad (2). No se agregó ninguna línea.',
    )
  })

  it('descarta filas vacías al cargar todo (no bloquean el envío)', async () => {
    const user = userEvent.setup()
    renderForm()

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    expect(screen.getByText('Líneas: 1')).toBeInTheDocument()

    await user.click(agregarTodo())
    expect(screen.getByText('Líneas: 2')).toBeInTheDocument()
  })

  it('queda deshabilitado con motivo si la unidad no tiene stock', () => {
    renderForm(vi.fn(), {
      materiales: [fila({ material_id: 10, stock_actual: 0 })],
    })
    expect(agregarTodo()).toBeDisabled()
    expect(
      screen.getByText('La unidad no tiene materiales con stock.'),
    ).toBeInTheDocument()
  })

  it('queda deshabilitado si la lista no es editable', async () => {
    const user = userEvent.setup()
    renderForm(vi.fn(), { editable: false })
    expect(agregarTodo()).toBeDisabled()
    expect(screen.getByText('La lista ya no admite cambios.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Agregar línea' })).toBeDisabled()
    await user.click(agregarTodo())
    expect(screen.getByText('Líneas: 0')).toBeInTheDocument()
  })

  it('muestra estado de carga y no precarga mientras el inventario se actualiza', async () => {
    const user = userEvent.setup()
    renderForm(vi.fn(), { isLoading: true })
    expect(agregarTodo()).toBeDisabled()
    expect(agregarTodo()).toHaveAttribute('aria-busy', 'true')
    await user.click(agregarTodo())
    expect(screen.getByText('Líneas: 0')).toBeInTheDocument()
  })
})

describe('SeguimientoNuevaListaForm — clave de idempotencia por borrador (REQ-CUI-002)', () => {
  async function enviar(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole('button', { name: 'Cerrar consumo' }))
  }

  it('reenviar el MISMO borrador conserva la clave; cualquier edición la regenera', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    renderForm(onSubmit)

    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await enviar(user)
    await enviar(user)
    const [primera, segunda] = onSubmit.mock.calls.map(
      (c) => c[0].clave_idempotencia as string,
    )
    expect(primera).toBe(segunda)

    await user.clear(screen.getByLabelText('Cantidad'))
    await user.type(screen.getByLabelText('Cantidad'), '2')
    await enviar(user)
    const tercera = onSubmit.mock.calls[2][0].clave_idempotencia as string
    expect(tercera).not.toBe(primera)

    await user.type(screen.getByLabelText(/Observaciones/i), 'x')
    await enviar(user)
    const cuarta = onSubmit.mock.calls[3][0].clave_idempotencia as string
    expect(cuarta).not.toBe(tercera)

    await user.click(screen.getByRole('button', { name: 'Quitar línea 1' }))
    await user.click(screen.getByRole('button', { name: 'Agregar todo' }))
    for (const campo of screen.getAllByLabelText('Cantidad')) {
      await user.type(campo, '1')
    }
    await enviar(user)
    expect(onSubmit.mock.calls[4][0].clave_idempotencia).not.toBe(cuarta)
  })

  it('«Agregar todo» sin nada nuevo NO regenera la clave; una edición real sí', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    renderForm(onSubmit)
    const agregarTodo = () => screen.getByRole('button', { name: 'Agregar todo' })
    const clave = (n: number) =>
      onSubmit.mock.calls[n][0].clave_idempotencia as string

    // Primera carga: agrega los 2 materiales (cambio real) y se capturan cantidades.
    await user.click(agregarTodo())
    for (const campo of screen.getAllByLabelText('Cantidad')) {
      await user.type(campo, '1')
    }
    await enviar(user)

    // Dos pulsaciones más sin nada nuevo: el borrador es idéntico → misma clave.
    await user.click(agregarTodo())
    await user.click(agregarTodo())
    expect(screen.getByRole('status')).toHaveTextContent('No se agregó ninguna línea')
    await enviar(user)
    expect(clave(1)).toBe(clave(0))

    // Edición real → clave nueva.
    await user.clear(screen.getAllByLabelText('Cantidad')[0])
    await user.type(screen.getAllByLabelText('Cantidad')[0], '2')
    await enviar(user)
    expect(clave(2)).not.toBe(clave(0))

    // Agregar todo con algo realmente nuevo → clave nueva.
    await user.click(screen.getByRole('button', { name: 'Quitar línea 2' }))
    await enviar(user)
    const antes = clave(3)
    await user.click(agregarTodo())
    await user.type(screen.getAllByLabelText('Cantidad')[1], '1')
    await enviar(user)
    expect(clave(4)).not.toBe(antes)
  })

  it('cada borrador nuevo (formulario remontado) estrena clave', async () => {
    const user = userEvent.setup()
    const onSubmit = vi.fn()
    const { unmount } = renderForm(onSubmit)
    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await enviar(user)
    unmount()

    renderForm(onSubmit)
    await user.click(screen.getByRole('button', { name: 'Agregar línea' }))
    await user.selectOptions(screen.getByRole('combobox'), '10')
    await enviar(user)
    expect(onSubmit.mock.calls[1][0].clave_idempotencia).not.toBe(
      onSubmit.mock.calls[0][0].clave_idempotencia,
    )
  })

  it('no existe «Crear Seguimiento» y no hay otro paso previo al cierre', () => {
    renderForm()
    expect(
      screen.queryByRole('button', { name: 'Crear Seguimiento' }),
    ).not.toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Cerrar consumo' }),
    ).toBeInTheDocument()
  })
})
