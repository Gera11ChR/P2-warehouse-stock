import MainLayout from './layouts/MainLayout'
import LoginPage from './pages/LoginPage'
import { ToastProvider } from './components/ToastProvider'
import { AuthProvider } from './auth/AuthProvider'
import { useAuth } from './auth/useAuth'

function PantallaNeutra({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-6 text-center">
      {children}
    </div>
  )
}

// Compuerta de sesión (T27): ningún componente protegido se monta ni consulta
// la API hasta que `/auth/me` confirma la sesión (sin parpadeo de la pantalla
// de acceso mientras se restaura).
function AuthGate() {
  const { status, user, retry } = useAuth()

  if (status === 'loading') {
    return (
      <PantallaNeutra>
        <p role="status" className="text-sm text-slate-500">
          Verificando sesión…
        </p>
      </PantallaNeutra>
    )
  }
  if (status === 'unavailable') {
    return (
      <PantallaNeutra>
        <div role="alert" className="space-y-3">
          <p className="text-sm text-slate-700">
            No fue posible verificar la sesión. El servicio no responde.
          </p>
          <button
            type="button"
            onClick={retry}
            className="tap rounded-[9px] bg-[#083D91] px-4 py-2 text-xs font-bold text-white hover:bg-[#062E6F]"
          >
            Reintentar
          </button>
        </div>
      </PantallaNeutra>
    )
  }
  if (status === 'unauthenticated' || user === null) {
    return <LoginPage />
  }
  return (
    <ToastProvider key={user.account.id}>
      <MainLayout />
    </ToastProvider>
  )
}

function App() {
  return (
    <AuthProvider>
      <AuthGate />
    </AuthProvider>
  )
}

export default App
