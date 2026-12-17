import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import ToastContainer from '../ToastContainer'
import { ToastProvider } from '../ToastProvider'
import { useToast } from '../../hooks/useToasts'

// mobile-responsive T06 (DIA-001.2): mensajes largos sin espacios y control
// de cierre operable. La geometría (ajuste al viewport de 360px) se verifica
// en el chequeo de navegador de T13; aquí solo el comportamiento.

const MENSAJE_LARGO = `Material ${'FO-SM-G652D-'.repeat(12)}actualizado`

describe('ToastContainer', () => {
  it('sin avisos no renderiza nada', () => {
    const { container } = render(<ToastContainer toasts={[]} onDismiss={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('muestra un mensaje largo sin espacios y «Cerrar notificación» llama a onDismiss con su id', async () => {
    const user = userEvent.setup()
    const onDismiss = vi.fn()
    render(
      <ToastContainer
        toasts={[
          { id: 1, message: MENSAJE_LARGO, variant: 'error' },
          { id: 2, message: 'Material eliminado', variant: 'success' },
        ]}
        onDismiss={onDismiss}
      />,
    )

    expect(screen.getByText(MENSAJE_LARGO)).toBeInTheDocument()
    expect(screen.getByText('Material eliminado')).toBeInTheDocument()
    const cerrar = screen.getAllByRole('button', { name: 'Cerrar notificación' })
    expect(cerrar).toHaveLength(2)

    await user.click(cerrar[0])
    expect(onDismiss).toHaveBeenCalledTimes(1)
    expect(onDismiss).toHaveBeenCalledWith(1)
  })

  it('con ToastProvider, cerrar un aviso largo lo retira y conserva los demás', async () => {
    const user = userEvent.setup()
    function Emisor() {
      const { pushToast, pushError } = useToast()
      return (
        <>
          <button type="button" onClick={() => pushError(MENSAJE_LARGO)}>
            emitir-largo
          </button>
          <button type="button" onClick={() => pushToast('Material eliminado')}>
            emitir-corto
          </button>
        </>
      )
    }
    render(
      <ToastProvider>
        <Emisor />
      </ToastProvider>,
    )

    await user.click(screen.getByRole('button', { name: 'emitir-largo' }))
    await user.click(screen.getByRole('button', { name: 'emitir-corto' }))
    expect(screen.getByText(MENSAJE_LARGO)).toBeInTheDocument()

    await user.click(screen.getAllByRole('button', { name: 'Cerrar notificación' })[0])
    expect(screen.queryByText(MENSAJE_LARGO)).not.toBeInTheDocument()
    expect(screen.getByText('Material eliminado')).toBeInTheDocument()
  })
})
