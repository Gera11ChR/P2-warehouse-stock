const DESKTOP_MEDIA_QUERY = '(min-width: 48rem)'

class TestMediaQueryList extends EventTarget {
  readonly media: string
  matches: boolean
  readonly changeListeners = new Set<EventListenerOrEventListenerObject>()

  constructor(media: string, matches: boolean) {
    super()
    this.media = media
    this.matches = matches
  }

  override addEventListener(
    type: string,
    listener: EventListenerOrEventListenerObject | null,
    options?: boolean | AddEventListenerOptions,
  ): void {
    super.addEventListener(type, listener, options)
    if (type === 'change' && listener) this.changeListeners.add(listener)
  }

  override removeEventListener(
    type: string,
    listener: EventListenerOrEventListenerObject | null,
    options?: boolean | EventListenerOptions,
  ): void {
    super.removeEventListener(type, listener, options)
    if (type === 'change' && listener) this.changeListeners.delete(listener)
  }

  setMatches(matches: boolean): void {
    if (this.matches === matches) return
    this.matches = matches
    const values = { matches, media: this.media }
    const change =
      typeof MediaQueryListEvent === 'function'
        ? new MediaQueryListEvent('change', values)
        : Object.assign(new Event('change'), values)
    this.dispatchEvent(change)
  }
}

export function installMatchMedia(initialIsMobile: boolean) {
  const original = Object.getOwnPropertyDescriptor(window, 'matchMedia')
  const desktop = new TestMediaQueryList(DESKTOP_MEDIA_QUERY, !initialIsMobile)
  const queries = new Map([[desktop.media, desktop]])

  function matchMedia(query: string): TestMediaQueryList {
    const existing = queries.get(query)
    if (existing) return existing

    const mediaQuery = new TestMediaQueryList(query, false)
    queries.set(query, mediaQuery)
    return mediaQuery
  }

  Object.defineProperty(window, 'matchMedia', {
    configurable: true,
    writable: true,
    value: matchMedia,
  })

  return {
    setIsMobile(isMobile: boolean) {
      desktop.setMatches(!isMobile)
    },
    listenerCount(query = DESKTOP_MEDIA_QUERY): number {
      return queries.get(query)?.changeListeners.size ?? 0
    },
    restore() {
      if (original) {
        Object.defineProperty(window, 'matchMedia', original)
      } else {
        Reflect.deleteProperty(window, 'matchMedia')
      }
    },
  }
}
