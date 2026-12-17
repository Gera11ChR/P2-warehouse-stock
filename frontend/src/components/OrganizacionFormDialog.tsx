import { forwardRef, useEffect, useRef, useState, type FormEvent } from 'react'
import AdminDialog from './AdminDialog'
import type { ProvisioningRequestCreate } from '../services/plataforma'

// Solicitud de aprovisionamiento de una organización (REQ-UI-008). Solo
// registra la solicitud: NO crea contraseñas, no activa al primer
// Administrador y no muestra ni entrega credenciales. La validación definitiva
// es del servidor; el patrón del slug replica la regla del servicio compartido
// únicamente para orientar al operador.
const SLUG_RE = /^[a-z][a-z0-9_]{0,48}$/
const CAMPO =
  'w-full rounded-[10px] border border-[#d7e1ec] bg-white px-3 py-2.5 text-xs text-[#17243a] focus:outline-2 focus:outline-offset-1 focus:outline-[#4e82d0] aria-[invalid=true]:border-[#EF4444] max-md:min-h-11'
const ETIQUETA = 'mb-[7px] block text-xs font-[680] text-[#43546b]'

interface Props {
  open: boolean
  suspended?: boolean
  onClose: () => void
  /** Devuelve un mensaje de error o `null` si la solicitud se registró. */
  onSolicitar: (payload: ProvisioningRequestCreate) => Promise<string | null>
}

type Campo = 'slug' | 'nombre' | 'login' | 'admin'

interface CampoProps {
  id: Campo
  etiqueta: string
  valor: string
  onChange: (v: string) => void
  max: number
  error?: string
  ayuda?: string
  disabled: boolean
}

const CampoTexto = forwardRef<HTMLInputElement, CampoProps>(function CampoTexto(
  { id, etiqueta, valor, onChange, max, error, ayuda, disabled },
  ref,
) {
  return (
    <div>
      <label htmlFor={`org-${id}`} className={ETIQUETA}>{etiqueta}</label>
      <input
        id={`org-${id}`}
        ref={ref}
        value={valor}
        onChange={(e) => onChange(e.target.value)}
        maxLength={max}
        disabled={disabled}
        autoComplete="off"
        aria-invalid={error !== undefined}
        aria-describedby={`org-${id}-ayuda`}
        className={CAMPO}
      />
      <p id={`org-${id}-ayuda`} className={`mt-1 text-[11px] ${error ? 'text-[#992f39]' : 'text-[#6b7b90]'}`}>
        {error ?? ayuda ?? ''}
      </p>
    </div>
  )
})

export default function OrganizacionFormDialog(props: Props) {
  return props.open ? <Formulario {...props} /> : null
}

function Formulario({ suspended, onClose, onSolicitar }: Props) {
  const [slug, setSlug] = useState('')
  const [nombre, setNombre] = useState('')
  const [login, setLogin] = useState('')
  const [admin, setAdmin] = useState('')
  const [errores, setErrores] = useState<Partial<Record<Campo, string>>>({})
  const [errorServidor, setErrorServidor] = useState<string | null>(null)
  const [enviando, setEnviando] = useState(false)
  const slugRef = useRef<HTMLInputElement>(null)
  const nombreRef = useRef<HTMLInputElement>(null)
  const loginRef = useRef<HTMLInputElement>(null)
  const adminRef = useRef<HTMLInputElement>(null)
  const alertaRef = useRef<HTMLParagraphElement>(null)

  useEffect(() => {
    if (errorServidor !== null) alertaRef.current?.focus()
  }, [errorServidor])

  const enviar = async (event: FormEvent) => {
    event.preventDefault()
    if (enviando) return
    const nuevos: Partial<Record<Campo, string>> = {}
    if (!SLUG_RE.test(slug.trim())) {
      nuevos.slug =
        'Use minúsculas, números y guion bajo; debe iniciar con una letra (hasta 49 caracteres).'
    }
    if (nombre.trim() === '') nuevos.nombre = 'Ingrese el nombre de la organización.'
    else if (nombre.trim().length > 200) nuevos.nombre = 'Hasta 200 caracteres.'
    if (login.trim() === '') nuevos.login = 'Ingrese el usuario del primer Administrador.'
    else if (login.trim().length > 100) nuevos.login = 'Hasta 100 caracteres.'
    if (admin.trim() === '') nuevos.admin = 'Ingrese el nombre del primer Administrador.'
    else if (admin.trim().length > 150) nuevos.admin = 'Hasta 150 caracteres.'
    setErrores(nuevos)
    setErrorServidor(null)
    const primero = (['slug', 'nombre', 'login', 'admin'] as Campo[]).find((c) => nuevos[c])
    if (primero) {
      const por = { slug: slugRef, nombre: nombreRef, login: loginRef, admin: adminRef }
      por[primero].current?.focus()
      return
    }
    setEnviando(true)
    const resultado = await onSolicitar({
      slug: slug.trim(),
      display_name: nombre.trim(),
      first_oa_login: login.trim(),
      first_oa_name: admin.trim(),
    })
    setEnviando(false)
    if (resultado !== null) setErrorServidor(resultado)
  }

  return (
    <AdminDialog open title="Nueva organización" onClose={onClose} busy={enviando} suspended={suspended} initialFocusRef={slugRef}>
      <form onSubmit={enviar} noValidate aria-label="Nueva organización">
        {errorServidor !== null && (
          <p ref={alertaRef} tabIndex={-1} role="alert" className="mb-4 rounded-[9px] bg-[#fdecec] p-3 text-xs font-semibold text-[#992f39]">
            {errorServidor}
          </p>
        )}
        <p className="mb-4 rounded-[9px] bg-[#edf4ff] p-3 text-xs text-[#385c93]">
          Se registrará una solicitud de aprovisionamiento. La activación del
          primer Administrador y sus credenciales se gestionan fuera de esta
          pantalla.
        </p>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <CampoTexto ref={slugRef} id="slug" etiqueta="Identificador (slug)" valor={slug} onChange={setSlug} max={49} error={errores.slug} ayuda="Ej. telecom_norte" disabled={enviando} />
          <CampoTexto ref={nombreRef} id="nombre" etiqueta="Nombre de la organización" valor={nombre} onChange={setNombre} max={200} error={errores.nombre} disabled={enviando} />
          <CampoTexto ref={loginRef} id="login" etiqueta="Usuario del primer Administrador" valor={login} onChange={setLogin} max={100} error={errores.login} disabled={enviando} />
          <CampoTexto ref={adminRef} id="admin" etiqueta="Nombre del primer Administrador" valor={admin} onChange={setAdmin} max={150} error={errores.admin} disabled={enviando} />
        </div>
        <div className="mt-6 flex justify-end gap-2.5 max-md:sticky max-md:bottom-0 max-md:bg-white max-md:pt-3">
          <button type="button" onClick={onClose} disabled={enviando} className="tap rounded-[9px] border border-[#d7e1ec] bg-white px-4 py-2 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:opacity-50">
            Cancelar
          </button>
          <button type="submit" disabled={enviando} className="tap rounded-[9px] bg-[#083D91] px-4 py-2 text-xs font-bold text-white hover:bg-[#062E6F] disabled:opacity-50">
            {enviando ? 'Solicitando…' : 'Solicitar organización'}
          </button>
        </div>
      </form>
    </AdminDialog>
  )
}
