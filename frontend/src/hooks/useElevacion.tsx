import { useCallback, useRef, useState, type ReactNode } from 'react'
import ElevacionTotpDialog from '../components/ElevacionTotpDialog'
import { useAuth } from '../auth/useAuth'
import { ElevacionCancelada } from '../utils/elevacion'
import { esMfaRequerido } from '../utils/errorAdmin'

/**
 * Envuelve una operación privilegiada: si el servidor responde 403
 * MFA_REQUIRED abre la verificación TOTP y, solo si el operador la completa,
 * reintenta la operación UNA vez. Si cancela se rechaza con ElevacionCancelada
 * (no es un error de la operación). Nunca simula una elevación.
 */
export function useElevacion() {
  const { user } = useAuth()
  const [abierto, setAbierto] = useState(false)
  const pendiente = useRef<{ ok: () => void; cancel: () => void } | null>(null)

  const solicitar = useCallback(
    () =>
      new Promise<void>((resolve, reject) => {
        pendiente.current = {
          ok: () => resolve(),
          cancel: () => reject(new ElevacionCancelada()),
        }
        setAbierto(true)
      }),
    [],
  )

  const ejecutar = useCallback(
    async <T,>(operacion: () => Promise<T>): Promise<T> => {
      try {
        return await operacion()
      } catch (error) {
        if (!esMfaRequerido(error)) throw error
        await solicitar()
        return operacion()
      }
    },
    [solicitar],
  )

  const cerrar = (accion: 'ok' | 'cancel') => {
    const actual = pendiente.current
    pendiente.current = null
    setAbierto(false)
    actual?.[accion]()
  }

  const dialogo: ReactNode = (
    <ElevacionTotpDialog
      open={abierto}
      mfaEnrolled={user?.mfa_enrolled ?? false}
      onVerified={() => cerrar('ok')}
      onCancel={() => cerrar('cancel')}
    />
  )

  return { ejecutar, dialogo, elevando: abierto }
}
