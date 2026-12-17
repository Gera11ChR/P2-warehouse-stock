import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Eye, EyeOff, Lock } from 'lucide-react'
import logoDms from '../assets/company_logobrand.png'
import { useAuth } from '../auth/useAuth'

// Pantalla de acceso (T27, REQ-UI-001). Referencia visual: Option C
// (DMS_TELECOM_DEMO_VISUAL_OPCION_C.html): panel institucional oscuro 43 % /
// formulario 57 %, azul #083D91, tarjeta blanca de borde #E2E8F0.
// NO incluye selector de organización (la resuelve el backend), tarjetas de
// perfiles de demostración, credenciales de prueba ni etiquetas de MFA
// simuladas. Toda validación real ocurre en el servidor.
// REQ-MFA-009: para PA/OA, tras la contraseña se pide el código TOTP en esta
// misma tarjeta; la aplicación se abre solo cuando el servidor lo acepta.

const FUENTE = 'Inter, system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif'

const ETIQUETA = 'mb-[7px] block text-xs font-[680] text-[#43546b]'
const CAMPO =
  'w-full rounded-[10px] border border-[#d7e1ec] bg-white px-3 py-2.5 text-xs text-[#17243a] focus:outline-2 focus:outline-offset-1 focus:outline-[#4e82d0] aria-[invalid=true]:border-[#EF4444] max-md:min-h-11'
const BOTON_SECUNDARIO =
  'tap rounded-[9px] border border-[#d7e1ec] bg-white px-[15px] py-2.5 text-xs font-bold text-[#43546b] hover:bg-[#f3f6fa] disabled:cursor-not-allowed disabled:opacity-50'
const BOTON_PRIMARIO =
  'tap inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-[9px] bg-[#083D91] px-[15px] py-2.5 text-xs font-bold text-white transition hover:bg-[#062E6F] disabled:cursor-not-allowed disabled:opacity-50'
const ALERTA = 'mb-4 rounded-[9px] bg-[#fdecec] p-3 text-xs font-semibold text-[#992f39]'

export default function LoginPage() {
  const { login, notice, status, completarMfa, cancelarMfa } = useAuth()
  const pendienteMfa = status === 'mfa_pendiente'
  const [usuario, setUsuario] = useState('')
  const [clave, setClave] = useState('')
  const [persistente, setPersistente] = useState(false)
  const [verClave, setVerClave] = useState(false)
  const [enviando, setEnviando] = useState(false)
  const [errorUsuario, setErrorUsuario] = useState<string | null>(null)
  const [errorClave, setErrorClave] = useState<string | null>(null)
  const [errorServidor, setErrorServidor] = useState<string | null>(null)
  const usuarioRef = useRef<HTMLInputElement>(null)
  const claveRef = useRef<HTMLInputElement>(null)
  const [codigo, setCodigo] = useState('')
  const [errorCodigo, setErrorCodigo] = useState<string | null>(null)
  const [verificando, setVerificando] = useState(false)
  const codigoRef = useRef<HTMLInputElement>(null)

  // Foco predecible tras un fallo: los campos están deshabilitados mientras se
  // envía, por lo que el foco se mueve cuando vuelven a estar disponibles.
  useEffect(() => {
    if (errorServidor !== null && !enviando) claveRef.current?.focus()
  }, [errorServidor, enviando])
  useEffect(() => {
    if (errorCodigo !== null && !verificando) codigoRef.current?.focus()
  }, [errorCodigo, verificando])

  const enviar = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (enviando) return
    const eu = usuario.trim() === '' ? 'Ingrese su usuario o correo.' : null
    const ec = clave === '' ? 'Ingrese su contraseña.' : null
    setErrorUsuario(eu)
    setErrorClave(ec)
    setErrorServidor(null)
    if (eu !== null) {
      usuarioRef.current?.focus()
      return
    }
    if (ec !== null) {
      claveRef.current?.focus()
      return
    }
    setEnviando(true)
    try {
      await login(usuario.trim(), clave, persistente)
      // El shell autenticado reemplaza esta pantalla; PA/OA pasan al código.
      setClave('')
      setCodigo('')
      setErrorCodigo(null)
      setEnviando(false)
    } catch (error) {
      setErrorServidor(
        error instanceof Error ? error.message : 'No fue posible iniciar sesión.',
      )
      setClave('')
      setEnviando(false)
    }
  }

  const verificar = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (verificando) return
    const limpio = codigo.replace(/\s+/g, '')
    if (!/^\d{6}$/.test(limpio)) {
      setErrorCodigo('Ingrese el código de 6 dígitos de su aplicación de autenticación.')
      codigoRef.current?.focus()
      return
    }
    setVerificando(true)
    setErrorCodigo(null)
    try {
      // Éxito: el proveedor entra con `/auth/me`. Si el paso terminó
      // (intentos agotados, sesión pendiente expirada) vuelve la contraseña.
      await completarMfa(limpio)
    } catch (error) {
      setErrorCodigo(
        error instanceof Error ? error.message : 'No fue posible verificar el código.',
      )
      setCodigo('')
    } finally {
      setVerificando(false)
    }
  }

  // Cancelar el código cierra la sesión pendiente y vuelve a la contraseña.
  const cancelarCodigo = async () => {
    if (verificando) return
    setVerificando(true)
    try {
      await cancelarMfa()
    } finally {
      setVerificando(false)
      setCodigo('')
      setErrorCodigo(null)
    }
  }

  const cancelar = () => {
    setUsuario('')
    setClave('')
    setPersistente(false)
    setVerClave(false)
    setErrorUsuario(null)
    setErrorClave(null)
    setErrorServidor(null)
    usuarioRef.current?.focus()
  }

  return (
    <div
      className="grid min-h-screen grid-cols-[43%_57%] bg-[#f5f7fa] max-[820px]:grid-cols-1"
      style={{ fontFamily: FUENTE }}
    >
      <section
        aria-label="Presentación institucional"
        className="relative flex flex-col justify-between overflow-hidden bg-[radial-gradient(circle_at_25%_82%,#127a8c50,transparent_47%),linear-gradient(140deg,#0c2030,#12293e_56%,#083d91)] px-[54px] py-[52px] text-white max-[820px]:hidden"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-[20%] -right-[10%] left-[5%] h-[55%] -skew-x-[17deg] bg-[repeating-linear-gradient(150deg,transparent,transparent_13px,#78d9ee38_14px,#78d9ee12_16px,transparent_17px)]"
        />
        <div className="z-10">
          <span className="inline-flex items-center gap-3">
            <span className="flex shrink-0 items-center rounded-md bg-white px-1.5 py-1">
              <img
                src={logoDms}
                alt="Logotipo corporativo DMS Telecom"
                width={1080}
                height={413}
                className="h-8 w-auto"
              />
            </span>
            <span className="text-xl font-[850] tracking-[0.4px]">
              DMS - <span className="text-[#6cddc9]">TELECOM</span>
            </span>
          </span>
          <div className="mt-[7px] text-[11px] tracking-[2px] text-[#b1cfe0]">
            WMS PRO · GESTIÓN DE INVENTARIOS
          </div>
        </div>
        <div className="z-10">
          <h2 className="mb-[18px] max-w-[430px] text-[39px] leading-[1.16] tracking-[-1.3px]">
            Control inteligente para operaciones de fibra óptica.
          </h2>
          <p className="leading-[1.8] text-[#b1cfe0]">
            Visibilidad de existencias, seguimiento de cuadrillas y trazabilidad
            de materiales desde una sola plataforma.
          </p>
        </div>
        <p className="z-10 text-[11px] text-[#b1cfe0]">DMS - TELECOM</p>
      </section>

      <main className="grid place-items-center px-[26px] py-[45px] max-[580px]:p-5">
        <div className="w-[min(560px,100%)]">
          <div className="mb-6">
            <div className="mb-2 text-[11px] text-[#8b9bab]">
              AUTENTICACIÓN Y CONTROL DE ACCESO
            </div>
            <h1 className="text-[30px] font-bold tracking-[-0.65px] text-[#17243a]">
              Bienvenido a DMS - TELECOM
            </h1>
            <p className="mt-2 text-xs text-[#6b7b90]">
              Ingrese con su cuenta institucional para continuar.
            </p>
          </div>

          <div className="rounded-[15px] border border-[#E2E8F0] bg-white p-[25px] shadow-[0_2px_12px_#182e4d09] max-[580px]:p-[15px]">
            {notice !== null && (
              <p
                role="status"
                className="mb-4 rounded-[9px] bg-[#edf4ff] p-3 text-xs text-[#385c93]"
              >
                {notice}
              </p>
            )}
            {errorServidor !== null && (
              <p role="alert" className={ALERTA}>
                {errorServidor}
              </p>
            )}

            {pendienteMfa ? (
              <form noValidate onSubmit={verificar} aria-label="Verificación de acceso">
                <p className="mb-4 text-xs text-[#43546b]">
                  Su cuenta requiere un segundo paso. Ingrese el código de 6 dígitos de
                  su aplicación de autenticación.
                </p>
                {errorCodigo !== null && (
                  <p id="login-codigo-error" role="alert" className={ALERTA}>
                    {errorCodigo}
                  </p>
                )}
                <label htmlFor="login-codigo" className={ETIQUETA}>
                  Código de verificación (6 dígitos)
                </label>
                <input
                  id="login-codigo"
                  ref={codigoRef}
                  name="code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  autoFocus
                  maxLength={6}
                  value={codigo}
                  onChange={(e) => setCodigo(e.target.value)}
                  aria-invalid={errorCodigo !== null}
                  aria-describedby={errorCodigo ? 'login-codigo-error' : undefined}
                  disabled={verificando}
                  className={`${CAMPO} tracking-widest`}
                />
                <div className="mt-[15px] flex flex-wrap items-center justify-end gap-2.5">
                  <button
                    type="button"
                    onClick={() => void cancelarCodigo()}
                    disabled={verificando}
                    className={BOTON_SECUNDARIO}
                  >
                    Cancelar
                  </button>
                  <button type="submit" disabled={verificando} className={BOTON_PRIMARIO}>
                    {verificando ? 'Verificando…' : 'Verificar'}
                  </button>
                </div>
              </form>
            ) : (

              <form noValidate onSubmit={enviar} aria-label="Inicio de sesión">
                <div className="grid grid-cols-2 gap-[15px] max-[580px]:grid-cols-1">
                  <div>
                    <label htmlFor="login-usuario" className={ETIQUETA}>
                      Usuario o correo
                    </label>
                    <input
                      id="login-usuario"
                      ref={usuarioRef}
                      name="login"
                      type="text"
                      autoComplete="username"
                      autoFocus
                      maxLength={150}
                      value={usuario}
                      onChange={(e) => setUsuario(e.target.value)}
                      aria-invalid={errorUsuario !== null}
                      aria-describedby={errorUsuario ? 'login-usuario-error' : undefined}
                      disabled={enviando}
                      className={CAMPO}
                    />
                    {errorUsuario !== null && (
                      <p id="login-usuario-error" className="mt-1 text-[11px] text-[#992f39]">
                        {errorUsuario}
                      </p>
                    )}
                  </div>
                  <div>
                    <label htmlFor="login-clave" className={ETIQUETA}>
                      Contraseña
                    </label>
                    <div className="relative">
                      <Lock
                        aria-hidden="true"
                        className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#8b9bab]"
                      />
                      <input
                        id="login-clave"
                        ref={claveRef}
                        name="password"
                        type={verClave ? 'text' : 'password'}
                        autoComplete="current-password"
                        maxLength={128}
                        value={clave}
                        onChange={(e) => setClave(e.target.value)}
                        aria-invalid={errorClave !== null}
                        aria-describedby={errorClave ? 'login-clave-error' : undefined}
                        disabled={enviando}
                        className={`${CAMPO} pl-9 pr-10 max-md:pr-12`}
                      />
                      <button
                        type="button"
                        onClick={() => setVerClave((v) => !v)}
                        aria-label={verClave ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                        aria-pressed={verClave}
                        className="tap max-md:inline-grid max-md:place-items-center absolute right-1.5 top-1/2 -translate-y-1/2 rounded-md p-1.5 text-[#6b7b90] hover:text-[#083D91] focus:outline-2 focus:outline-[#4e82d0]"
                      >
                        {verClave ? (
                          <EyeOff aria-hidden="true" className="h-4 w-4" />
                        ) : (
                          <Eye aria-hidden="true" className="h-4 w-4" />
                        )}
                      </button>
                    </div>
                    {errorClave !== null && (
                      <p id="login-clave-error" className="mt-1 text-[11px] text-[#992f39]">
                        {errorClave}
                      </p>
                    )}
                  </div>
                </div>

                <div className="mt-[15px]">
                  <label className="tap flex cursor-pointer items-center gap-[7px] text-xs font-[680] text-[#43546b]">
                    <input
                      type="checkbox"
                      name="persistent"
                      checked={persistente}
                      onChange={(e) => setPersistente(e.target.checked)}
                      disabled={enviando}
                      className="h-4 w-4 accent-[#083D91]"
                    />
                    Mantener sesión iniciada
                  </label>
                </div>

                <div className="mt-[15px] flex flex-wrap items-center justify-end gap-2.5">
                  <button
                    type="button"
                    onClick={cancelar}
                    disabled={enviando}
                    className={BOTON_SECUNDARIO}
                  >
                    Cancelar
                  </button>
                  <button
                    type="submit"
                    disabled={enviando}
                    className={BOTON_PRIMARIO}
                  >
                    {enviando ? 'Ingresando…' : 'Ingresar al sistema →'}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      </main>
    </div>
  )
}
