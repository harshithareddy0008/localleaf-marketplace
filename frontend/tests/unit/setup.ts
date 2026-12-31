import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class {
    observe() {}
    unobserve() {}
    disconnect() {}
  })
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: true,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }))
  Object.defineProperty(window, 'isSecureContext', { value: true, configurable: true })
  Element.prototype.scrollIntoView = () => {}
  CSS.escape ??= (value: string) => value.replace(/[^\w-]/g, String.raw`\$&`)
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
