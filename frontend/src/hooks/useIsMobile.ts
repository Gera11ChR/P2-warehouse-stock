import { useSyncExternalStore } from 'react'

// Coincide con `md` de Tailwind (`--breakpoint-md: 48rem`).
const DESKTOP_MEDIA_QUERY = '(min-width: 48rem)'

function getDesktopMediaQuery(): MediaQueryList | undefined {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return undefined
  }
  return window.matchMedia(DESKTOP_MEDIA_QUERY)
}

function subscribe(onChange: () => void): () => void {
  const mediaQuery = getDesktopMediaQuery()
  mediaQuery?.addEventListener('change', onChange)
  return () => mediaQuery?.removeEventListener('change', onChange)
}

function getSnapshot(): boolean {
  return getDesktopMediaQuery()?.matches === false
}

function getServerSnapshot(): boolean {
  return false
}

export function useIsMobile(): boolean {
  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot)
}
