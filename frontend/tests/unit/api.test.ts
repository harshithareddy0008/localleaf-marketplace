import { describe, expect, it, vi } from 'vitest'
import { findLocations, searchBusinesses } from '@/services/api'
import type { SearchRequest } from '@/types/api'
import { searchResponse } from '../fixtures'

const REQUEST: SearchRequest = {
  query: 'cafes',
  latitude: 1,
  longitude: 2,
  radius_m: 2000,
  use_query_location: true,
}

function respond(body: unknown, init: ResponseInit = {}) {
  const text = typeof body === 'string' ? body : JSON.stringify(body)
  const fetchMock = vi.fn(async (_url: string, _init: RequestInit) => new Response(text, init))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('API client', () => {
  it('sends the search as JSON', async () => {
    const fetchMock = respond(searchResponse())
    await searchBusinesses(REQUEST)
    const [url, init] = fetchMock.mock.calls[0] ?? []
    expect(url).toBe('http://127.0.0.1:8010/api/search')
    expect(JSON.parse(String(init?.body))).toEqual(REQUEST)
  })

  it('encodes location text', async () => {
    const fetchMock = respond({ results: [] })
    expect(await findLocations('São Paulo & Co')).toEqual([])
    expect(fetchMock.mock.calls[0]?.[0]).toContain('q=S%C3%A3o+Paulo+%26+Co')
  })

  it('reports structured errors with their wait time', async () => {
    respond({ error: { code: 'provider_busy', message: 'Busy.', retry_after: 10 } }, { status: 503 })
    await expect(searchBusinesses(REQUEST)).rejects.toMatchObject({
      code: 'provider_busy',
      message: 'Busy.',
      retryAfter: 10,
    })
  })

  it('uses the Retry-After header when the body has no wait time', async () => {
    respond(
      { error: { code: 'rate_limited', message: 'Wait.' } },
      { status: 429, headers: { 'Retry-After': '7' } },
    )
    await expect(searchBusinesses(REQUEST)).rejects.toMatchObject({ retryAfter: 7 })
  })

  it.each([
    ['an HTML error page', '<html>Bad gateway</html>', 502, 'unavailable'],
    ['malformed JSON', '{"results": [', 200, 'invalid_response'],
    ['an unexpected shape', '{"ok": true}', 200, 'invalid_response'],
  ])('handles %s', async (_name, body, status, code) => {
    respond(body, { status })
    await expect(searchBusinesses(REQUEST)).rejects.toMatchObject({ code })
  })

  it('hides raw network errors', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('ECONNREFUSED 127.0.0.1')))
    const error = await searchBusinesses(REQUEST).catch((reason: unknown) => reason)
    expect(error).toMatchObject({ code: 'network' })
    expect(String(error)).not.toContain('ECONNREFUSED')
  })

  it('passes cancellation through unchanged', async () => {
    const controller = new AbortController()
    vi.stubGlobal(
      'fetch',
      (_url: string, { signal }: RequestInit) =>
        new Promise((_resolve, reject) => {
          signal?.addEventListener('abort', () => reject(signal.reason))
        }),
    )
    const pending = searchBusinesses(REQUEST, controller.signal)
    controller.abort()
    await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  })
})
