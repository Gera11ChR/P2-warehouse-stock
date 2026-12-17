import { useEffect, useRef, useState, type FormEvent } from 'react'
import AdminDialog from './AdminDialog'
import { verificarTotp } from '../services/usuarios'
import { mensajeErrorAdmin } from '../utils/errorAdmin'

// Verificación TOTP de elevación (REQ-AUTHN-009, REQ-UI-007): se muestra solo
// cuando el servidor respondió 403 MFA_REQUIRED. El código se envía a
// POST /auth/totp/verify y no se conserva en ningún almacenamiento.
interface Props {
  open: boolean
  mfaEnrolled: boolean
  onVerified: () => void
  onCancel: () => void
}

export default function ElevacionTotpDialog({
  open,
  mfaEnrolled,
  onVerified,
  onCancel,
}: Props) {
  const [codigo, setCodigo] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  // Los campos están deshabilitados durante el envío: el foco vuelve al código
  // cuando se habilitan de nuevo tras un fallo.
  useEffect(() => {
    if (error !== null && !enviando) inputRef.current?.focus()
  }, [error, enviando])

  const cerrar = () => {
    setCodigo('')
    setError(null)
    onCancel()
  }

  const enviar = async (event: FormEvent) => {
    event.preventDefault()
    if (enviando) return
    const limpio = codigo.replace(/\s+/g, '')
    if (!/^\d{6}$/.test(limpio)) {
      setError('Ingrese el código de 6 dígitos de su aplicación de autenticación.')
      inputRef.current?.focus()
      return
    }
    setEnviando(true)
    setError(null)
    try {
      await verificarTotp(limpio)
      setCodigo('')
      onVerified()
    } catch (e) {
      setError(mensajeErrorAdmin(e))
      setCodigo('')
    } finally {
      setEnviando(false)
    }
  }

  return (
    <AdminDialog
      open={open}
      title="Verificación de seguridad"
      onClose={cerrar}
      busy={enviando}
      initialFocusRef={inputRef}
      maxWidth="max-w-md"
    >
      <form onSubmit={enviar} noValidate aria-label="Verificación TOTP">
        <p className="text-sm text-[#43546b]">
          Esta operación requiere confirmar su identidad. Ingrese el código de 6
          dígitos de su aplicación de autenticación.
        </p>
        {!mfaEnrolled && (
          <p role="note" className="mt-3 rounded-[9px] bg-[#fff7e6] p-3 text-xs text-[#8a5a00]">
            Su cuenta no tiene TOTP inscrito. La inscripción se realiza con la
            herramienta local de administración; contacte al responsable del
            sistema.
          </p>
        )}
        <label htmlFor="totp-codigo" className="mb-[7px] mt-4 block text-xs font-[680] text-[#43546b]">
          Código TOTP
        </label>
        <input
          id="totp-codigo"
          ref={inputRef}
          type="text"
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={8}
          value={codigo}
          onChange={(e) => setCodigo(e.target.value)}
          disabled={enviando}
          aria-invalid={error !== null}
          aria-describedby={error ? 'totp-error' : undefined}
          className="w-full rounded-[10px] border border-[#d7e1ec] px-3 py-2.5 text-sm tracking-widest focus:outline-2 focus:outline-offset-1 focus:outline-[#4e82d0]"
        />
        {error !== null && (
          <p id="totp-error" role="alert" className="mt-2 text-xs font-semibold text-[#992f39]">
            {error}
          </p>
        )}
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={cerrar}
            disabled={enviando}
            className="tap rounded-[9px] border border-[#d7e1ec] bg-white px-4 py-2 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:opacity-50"
          >
            Cancelar
          </button>
          <button
            type="submit"
            disabled={enviando}
            className="tap rounded-[9px] bg-[#083D91] px-4 py-2 text-xs font-bold text-white hover:bg-[#062E6F] disabled:opacity-50"
          >
            {enviando ? 'Verificando…' : 'Verificar'}
          </button>
        </div>
      </form>
    </AdminDialog>
  )
}
