import { useId, useRef, type ReactNode, type RefObject } from 'react'
import { X } from 'lucide-react'
import { useDialogA11y } from '../hooks/useDialogA11y'

// Diálogo modal accesible para las pantallas de administración (T29):
// role="dialog", nombre accesible, foco atrapado, Esc cierra y el foco vuelve
// al disparador. Reutiliza `useDialogA11y` (mismo comportamiento que
// ConfirmDialog).
interface AdminDialogProps {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
  /** Impide cerrar (Esc/botón) mientras hay una operación en vuelo. */
  busy?: boolean
  initialFocusRef?: RefObject<HTMLElement | null>
  maxWidth?: string
  /** Otro diálogo (p. ej. TOTP) está encima: se pausa la trampa de foco. */
  suspended?: boolean
}

export default function AdminDialog({
  open,
  title,
  onClose,
  children,
  busy = false,
  initialFocusRef,
  maxWidth = 'max-w-xl',
  suspended = false,
}: AdminDialogProps) {
  const contenedorRef = useRef<HTMLDivElement>(null)
  const tituloId = useId()
  useDialogA11y({
    open: open && !suspended,
    onClose,
    containerRef: contenedorRef,
    initialFocusRef,
    closeDisabled: busy,
  })
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-3">
      <div
        ref={contenedorRef}
        role="dialog"
        aria-modal={suspended ? undefined : true}
        aria-labelledby={tituloId}
        tabIndex={-1}
        className={`flex max-h-[90vh] w-full ${maxWidth} flex-col rounded-[15px] bg-white shadow-xl max-md:max-h-[calc(100dvh-1.5rem)] max-md:min-h-0`}
      >
        <div className="flex items-center justify-between border-b border-[#E2E8F0] px-5 py-4">
          <h2 id={tituloId} className="text-lg font-bold text-[#17243a]">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            disabled={busy}
            aria-label="Cerrar"
            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 disabled:opacity-50 tap max-md:grid max-md:place-items-center"
          >
            <X aria-hidden="true" className="h-5 w-5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4 max-md:min-h-0">{children}</div>
      </div>
    </div>
  )
}
