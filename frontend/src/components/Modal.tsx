import type { ReactNode } from 'react'
import { X } from 'lucide-react'

interface ModalProps {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
}

export default function Modal({ open, title, onClose, children }: ModalProps) {
  if (!open) {
    return null
  }
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 max-md:p-3">
      <div className="w-full max-w-lg max-h-[85vh] flex flex-col rounded-lg bg-white shadow-xl max-md:max-h-[calc(100dvh-1.5rem)] max-md:min-h-0">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <h3 className="text-lg font-semibold text-slate-800 max-md:min-w-0">{title}</h3>
          <button
            type="button"
            onClick={onClose}
            className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 tap max-md:grid max-md:place-items-center"
            aria-label="Cerrar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-5 py-4 max-md:min-h-0">{children}</div>
      </div>
    </div>
  )
}
