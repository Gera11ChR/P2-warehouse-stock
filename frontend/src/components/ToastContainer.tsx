import type { ToastVariant } from '../hooks/toastContext'

interface ToastContainerProps {
  toasts: { id: number; message: string; variant: ToastVariant }[]
  onDismiss: (id: number) => void
}

const VARIANT_CLASS: Record<ToastVariant, string> = {
  success: 'bg-green-600',
  error: 'bg-red-600',
}

export default function ToastContainer({
  toasts,
  onDismiss,
}: ToastContainerProps) {
  if (toasts.length === 0) {
    return null
  }
  return (
    // Bajo `md` la pila se acota a ambos bordes del viewport y los mensajes
    // largos se parten; en `md`+ conserva el anclaje inferior derecho.
    <div className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 max-md:left-4 max-md:items-stretch">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`flex items-center gap-3 rounded-md px-4 py-3 text-white shadow-lg max-md:max-w-none ${VARIANT_CLASS[toast.variant]}`}
        >
          <span className="text-sm font-medium max-md:min-w-0 max-md:flex-1 max-md:wrap-anywhere">
            {toast.message}
          </span>
          <button
            type="button"
            onClick={() => onDismiss(toast.id)}
            className="tap text-white/80 hover:text-white max-md:-my-2.5 max-md:-mr-2 max-md:inline-grid max-md:shrink-0 max-md:place-items-center"
            aria-label="Cerrar notificación"
          >
            ✕
          </button>
        </div>
      ))}
    </div>
  )
}
