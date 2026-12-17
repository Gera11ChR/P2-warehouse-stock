import { act, renderHook } from '@testing-library/react'
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { installMatchMedia } from '../../test/matchMedia'
import { useIsMobile } from '../useIsMobile'

const DESKTOP_MEDIA_QUERY = '(min-width: 48rem)'

describe('useIsMobile', () => {
  it('usa el modo de escritorio si matchMedia no está disponible', () => {
    expect(window.matchMedia).toBeUndefined()
    const { result } = renderHook(useIsMobile)
    expect(result.current).toBe(false)
  })

  describe('con matchMedia', () => {
    let media: ReturnType<typeof installMatchMedia>

    beforeEach(() => {
      media = installMatchMedia(false)
    })

    afterEach(() => {
      vi.restoreAllMocks()
      media.restore()
    })

    it.each([
      [375, true],
      [767, true],
      [767.5, true],
      [768, false],
      [1024, false],
    ])('para %dpx devuelve %s con la consulta de Tailwind md', (width, expected) => {
      media.setIsMobile(width < 768)
      const matchMedia = vi.spyOn(window, 'matchMedia')

      const { result } = renderHook(useIsMobile)

      expect(matchMedia).toHaveBeenCalledWith(DESKTOP_MEDIA_QUERY)
      expect(result.current).toBe(expected)
    })

    it('actualiza el resultado al cruzar el breakpoint en ambos sentidos', () => {
      const { result } = renderHook(useIsMobile)
      expect(result.current).toBe(false)

      act(() => media.setIsMobile(true))
      expect(result.current).toBe(true)

      act(() => media.setIsMobile(false))
      expect(result.current).toBe(false)
    })

    it('lee el estado actual si cambia justo antes de suscribirse', () => {
      const query = window.matchMedia(DESKTOP_MEDIA_QUERY)
      const addEventListener = query.addEventListener.bind(query)
      vi.spyOn(query, 'addEventListener').mockImplementationOnce((...args) => {
        media.setIsMobile(true)
        addEventListener(...args)
      })

      const { result } = renderHook(useIsMobile)

      expect(result.current).toBe(true)
    })

    it('conserva la suscripción al volver a renderizar', () => {
      const query = window.matchMedia(DESKTOP_MEDIA_QUERY)
      const addListener = vi.spyOn(query, 'addEventListener')
      const removeListener = vi.spyOn(query, 'removeEventListener')
      const { rerender } = renderHook(useIsMobile)

      rerender()

      expect(addListener).toHaveBeenCalledTimes(1)
      expect(removeListener).not.toHaveBeenCalled()
      expect(media.listenerCount()).toBe(1)
    })

    it('elimina la suscripción al desmontarse', () => {
      const { unmount } = renderHook(useIsMobile)
      expect(media.listenerCount()).toBe(1)

      unmount()

      expect(media.listenerCount()).toBe(0)
    })

    it('mantiene una sola suscripción activa después del montaje en StrictMode', () => {
      const { unmount } = renderHook(useIsMobile, { wrapper: StrictMode })
      expect(media.listenerCount()).toBe(1)

      unmount()

      expect(media.listenerCount()).toBe(0)
    })
  })
})
