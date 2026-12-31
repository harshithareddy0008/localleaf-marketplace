import type {
  ErrorDetail,
  LocationCandidate,
  LocationsResponse,
  SearchRequest,
  SearchResponse,
} from '@/types/api'

const BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8010' : '')
).replace(/\/+$/, '')

// The API may wait for a busy provider, retry once and look up a place before it answers.
const TIMEOUT_MS = 80_000

export class ApiError extends Error {
  readonly code: string
  readonly retryAfter: number | null

  constructor(code: string, message: string, retryAfter: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.retryAfter = retryAfter
  }
}

export async function findLocations(
  text: string,
  signal?: AbortSignal,
): Promise<LocationCandidate[]> {
  const body = await request<LocationsResponse>(
    `/api/locations?${new URLSearchParams({ q: text })}`,
    { signal },
  )
  if (!Array.isArray(body.results)) throw unreadable()
  return body.results
}

export async function searchBusinesses(
  search: SearchRequest,
  signal?: AbortSignal,
): Promise<SearchResponse> {
  const body = await request<SearchResponse>('/api/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(search),
    signal,
  })
  if (!Array.isArray(body.results) || !body.interpretation) throw unreadable()
  return body
}

async function request<T extends object>(path: string, init: RequestInit): Promise<T> {
  const timeout = AbortSignal.timeout(TIMEOUT_MS)
  const signal = init.signal ? AbortSignal.any([init.signal, timeout]) : timeout
  try {
    const response = await fetch(BASE_URL + path, { ...init, signal })
    const body: unknown = await response.json().catch((error: unknown) => {
      if (signal.aborted) throw error
      return null
    })
    if (!response.ok) throw toApiError(response, body)
    if (typeof body !== 'object' || body === null) throw unreadable()
    return body as T
  } catch (error) {
    if (error instanceof ApiError || init.signal?.aborted) throw error
    if (timeout.aborted) throw new ApiError('timeout', 'The search took too long to finish.')
    throw new ApiError('network', 'LocalLeaf could not be reached. Check your connection.')
  }
}

function toApiError(response: Response, body: unknown): ApiError {
  const detail = (body as { error?: Partial<ErrorDetail> } | null)?.error
  if (!detail?.code || !detail.message) {
    return new ApiError('unavailable', 'LocalLeaf is temporarily unavailable.')
  }
  const header = Number(response.headers.get('Retry-After'))
  return new ApiError(detail.code, detail.message, detail.retry_after ?? (header || null))
}

function unreadable(): ApiError {
  return new ApiError('invalid_response', 'LocalLeaf returned an unreadable response.')
}
