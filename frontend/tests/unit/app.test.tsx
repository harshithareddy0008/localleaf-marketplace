import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from '@/App'
import { queryDefaults } from '@/lib/queryDefaults'
import { ApiError, findLocations, searchBusinesses } from '@/services/api'
import type { SearchResponse } from '@/types/api'
import { business, candidate, searchResponse } from '../fixtures'

vi.mock('@/services/api', async (original) => ({
  ...(await original<typeof import('@/services/api')>()),
  findLocations: vi.fn(),
  searchBusinesses: vi.fn(),
}))

const search = vi.mocked(searchBusinesses)
const locate = vi.mocked(findLocations)
const HYDERABAD = candidate(1, 'Hyderabad', 'Telangana, India')

function start() {
  const client = new QueryClient({ defaultOptions: { queries: queryDefaults } })
  render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

const queryInput = () => screen.getByLabelText('What are you looking for?')
const locationInput = () => screen.getByLabelText('Location')
const submit = () => screen.getByRole('button', { name: 'Search' })
const lastRequest = () => search.mock.lastCall?.[0]

async function chooseHyderabad(user: ReturnType<typeof userEvent.setup>) {
  locate.mockResolvedValueOnce([HYDERABAD])
  await user.type(locationInput(), 'Hyderabad')
  await user.click(screen.getByRole('button', { name: 'Set location' }))
  await screen.findByText('Ready to search near Hyderabad')
}

function stubGeolocation(result: { latitude: number; longitude: number } | { code: number }) {
  const getCurrentPosition = vi.fn((success: (value: unknown) => void, failure: (value: unknown) => void) =>
    'code' in result ? failure(result) : success({ coords: result }),
  )
  Object.defineProperty(navigator, 'geolocation', {
    value: { getCurrentPosition },
    configurable: true,
  })
  return getCurrentPosition
}

beforeEach(() => {
  search.mockReset().mockResolvedValue(searchResponse([business(1), business(2)]))
  locate.mockReset()
})

describe('starting out', () => {
  it('guides the user without searching or asking for permission', () => {
    const getCurrentPosition = stubGeolocation({ code: 1 })
    start()
    expect(screen.getByText('Where are you looking?')).toBeVisible()
    expect(screen.queryAllByRole('article')).toHaveLength(0)
    expect(search).not.toHaveBeenCalled()
    expect(getCurrentPosition).not.toHaveBeenCalled()
  })

  it('rejects an empty search and does not send requests while typing', async () => {
    const user = start()
    await user.click(submit())
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a type of business')
    expect(queryInput()).toBeInvalid()
    await user.type(queryInput(), 'pharmacies')
    await user.type(locationInput(), 'Hyderabad')
    expect(queryInput()).toBeValid()
    expect(search).not.toHaveBeenCalled()
    expect(locate).not.toHaveBeenCalled()
  })
})

describe('locations', () => {
  it('looks up a typed location, then searches there', async () => {
    locate.mockResolvedValue([HYDERABAD])
    const user = start()
    await user.type(queryInput(), 'Pharmacies near me')
    await user.type(locationInput(), 'Hyderabad{Enter}')
    expect(await screen.findAllByRole('article')).toHaveLength(2)
    expect(search).toHaveBeenCalledExactlyOnceWith(
      {
        query: 'Pharmacies near me',
        latitude: 18,
        longitude: 79,
        radius_m: 2000,
        use_query_location: true,
      },
      expect.any(AbortSignal),
    )
    expect(screen.getByText('2 places within 2 km of Hyderabad')).toBeVisible()
  })

  it('asks when several locations match', async () => {
    locate.mockResolvedValue([
      candidate(1, 'Springfield', 'Illinois, United States'),
      candidate(2, 'Springfield', 'Missouri, United States'),
    ])
    const user = start()
    await user.type(queryInput(), 'cafes')
    await user.type(locationInput(), 'Springfield{Enter}')
    const dialog = await screen.findByRole('dialog', { name: 'Which location?' })
    expect(search).not.toHaveBeenCalled()
    await user.click(within(dialog).getByRole('button', { name: /Missouri/ }))
    await screen.findAllByRole('article')
    expect(lastRequest()).toMatchObject({ query: 'cafes', latitude: 19 })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('allows another place with the same name as the current one', async () => {
    locate.mockResolvedValueOnce([HYDERABAD])
    const user = start()
    await user.type(locationInput(), 'Hyderabad India{Enter}')
    await screen.findByText('Ready to search near Hyderabad')
    locate.mockResolvedValueOnce([HYDERABAD, candidate(2, 'Hyderabad', 'Sindh, Pakistan')])
    await user.clear(locationInput())
    await user.type(locationInput(), 'Hyderabad{Enter}')
    expect(await screen.findByRole('dialog', { name: 'Which location?' })).toBeVisible()
  })

  it('reports unknown locations and lookup failures beside the field', async () => {
    locate.mockResolvedValueOnce([])
    const user = start()
    await user.type(locationInput(), 'Nowhereville{Enter}')
    expect(await screen.findByText(/No location found for “Nowhereville”/)).toBeVisible()
    locate.mockRejectedValueOnce(new ApiError('provider_busy', 'The location service is busy.'))
    await user.type(locationInput(), ' x{Enter}')
    expect(await screen.findByText('The location service is busy.')).toBeVisible()
    expect(search).not.toHaveBeenCalled()
  })

  it('uses the device location after the user asks', async () => {
    stubGeolocation({ latitude: 17.4, longitude: 78.4 })
    const user = start()
    await user.click(screen.getByRole('button', { name: 'Use my location' }))
    expect(await screen.findByText('Ready to search near Your location')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    await screen.findAllByRole('article')
    expect(lastRequest()).toMatchObject({ query: 'Cafes', latitude: 17.4, longitude: 78.4 })
  })

  it.each([
    [1, /Location access is blocked/],
    [2, /not available right now/],
    [3, /took too long/],
  ])('explains geolocation error %i and allows manual entry', async (code, message) => {
    stubGeolocation({ code })
    const user = start()
    await user.click(screen.getByRole('button', { name: 'Use my location' }))
    expect(await screen.findByText(message)).toBeVisible()
    await chooseHyderabad(user)
    expect(screen.queryByText(message)).not.toBeInTheDocument()
  })

  it('stops waiting when the permission prompt is ignored', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      Object.defineProperty(navigator, 'geolocation', {
        value: { getCurrentPosition: vi.fn() },
        configurable: true,
      })
      const user = start()
      const button = screen.getByRole('button', { name: 'Use my location' })
      await user.click(button)
      expect(button).toBeDisabled()
      await act(() => vi.advanceTimersByTimeAsync(30_000))
      expect(screen.getByText(/took too long/)).toBeVisible()
      expect(button).toBeEnabled()
    } finally {
      vi.useRealTimers()
    }
  })

  it('explains when detection is unsupported or insecure', async () => {
    Object.defineProperty(navigator, 'geolocation', { value: undefined, configurable: true })
    const user = start()
    await user.click(screen.getByRole('button', { name: 'Use my location' }))
    expect(await screen.findByText(/This browser cannot detect/)).toBeVisible()
    Object.defineProperty(window, 'isSecureContext', { value: false, configurable: true })
    await user.click(screen.getByRole('button', { name: 'Use my location' }))
    expect(await screen.findByText(/needs a secure \(HTTPS\) connection/)).toBeVisible()
  })

  it('repeats the search when the location changes', async () => {
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    await screen.findAllByRole('article')
    locate.mockResolvedValueOnce([candidate(3, 'Pune', 'Maharashtra, India')])
    await user.clear(locationInput())
    await user.type(locationInput(), 'Pune')
    await user.click(screen.getByRole('button', { name: 'Set location' }))
    await screen.findByText('2 places within 2 km of Pune')
    expect(lastRequest()).toMatchObject({ query: 'Cafes', latitude: 20, use_query_location: false })
  })
})

describe('a place named in the search', () => {
  const inBerlin = searchResponse([business(1)], {
    location: { name: 'Berlin, Germany', latitude: 52.5, longitude: 13.4, source: 'query' },
    interpretation: {
      category: { key: 'cafes', label: 'Cafes' },
      keyword: null,
      place: 'Berlin',
      ignored_terms: ['best'],
    },
    location_candidates: [candidate(5, 'Berlin', 'New Hampshire, United States')],
  })

  it('is shown clearly and can be replaced by the selected location', async () => {
    const user = start()
    await chooseHyderabad(user)
    search.mockResolvedValueOnce(inBerlin)
    await user.type(queryInput(), 'best cafes in Berlin{Enter}')
    expect(await screen.findByText('1 place within 2 km of Berlin')).toBeVisible()
    expect(screen.getByText(/Not applied: “best”/)).toBeVisible()
    expect(screen.getByText('Not the right Berlin?')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Search near Hyderabad instead' }))
    expect(await screen.findByText(/within 2 km of Hyderabad/)).toBeVisible()
    expect(lastRequest()).toMatchObject({ latitude: 18, use_query_location: false })
  })

  it('stays in effect for later category searches', async () => {
    search.mockResolvedValueOnce(inBerlin)
    const user = start()
    await user.type(queryInput(), 'cafes in Berlin{Enter}')
    await screen.findByText('1 place within 2 km of Berlin')
    await user.click(screen.getByRole('button', { name: 'Hotels' }))
    await waitFor(() => expect(lastRequest()).toMatchObject({ query: 'Hotels', latitude: 52.5 }))
  })

  it('asks when the place is ambiguous', async () => {
    search.mockResolvedValueOnce(
      searchResponse([], {
        status: 'location_ambiguous',
        location: null,
        interpretation: { ...inBerlin.interpretation, place: 'Springfield' },
        location_candidates: [candidate(1, 'Springfield', 'Illinois'), candidate(2, 'Springfield', 'Missouri')],
      }),
    )
    const user = start()
    await user.type(queryInput(), 'cafes in Springfield{Enter}')
    expect(await screen.findByText('Which Springfield?')).toBeVisible()
    await user.click(screen.getByRole('button', { name: /Missouri/ }))
    await screen.findAllByRole('article')
    expect(lastRequest()).toMatchObject({
      query: 'cafes in Springfield',
      latitude: 19,
      use_query_location: false,
    })
  })
})

describe('results', () => {
  it('shows available details and hides missing ones', async () => {
    search.mockResolvedValue(
      searchResponse([
        business(1, {
          name: 'Care Pharmacy',
          address: '12 Main Road',
          phone: '+91 40 1234 5678',
          website: 'https://care.example.com/',
          opening_hours: '24/7',
          distance_m: 840,
        }),
        business(2, { name: null, website: 'javascript:alert(1)' }),
      ]),
    )
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Pharmacies' }))
    const full = await screen.findByRole('article', { name: 'Care Pharmacy' })
    expect(within(full).getByText('12 Main Road')).toBeVisible()
    expect(within(full).getByText('24 hours, every day')).toBeVisible()
    expect(full).toHaveTextContent('840 m away in a straight line')
    expect(within(full).getByRole('link', { name: /^Call/ })).toHaveAttribute('href', 'tel:+914012345678')
    const website = within(full).getByRole('link', { name: /^Website/ })
    expect(website).toHaveAttribute('href', 'https://care.example.com/')
    expect(website).toHaveAttribute('rel', 'noopener noreferrer')

    const bare = screen.getByRole('article', { name: 'Unnamed place (pharmacies)' })
    expect(within(bare).queryByRole('link', { name: /^(Call|Website)/ })).not.toBeInTheDocument()
    expect(within(bare).getByRole('link', { name: /^Get directions/ })).toBeVisible()
    expect(document.body).not.toHaveTextContent(/open now|rating|review/i)
  })

  it('filters by category and sorts', async () => {
    search.mockResolvedValue(
      searchResponse([
        business(1, { name: 'Zed' }),
        business(2, { name: 'Alpha', category: { key: 'clinics', label: 'Clinics' } }),
        business(3, { name: 'Mid' }),
      ]),
    )
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Healthcare' }))
    await screen.findAllByRole('article')
    const names = () => screen.getAllByRole('article').map((card) => card.getAttribute('aria-label'))
    expect(names()).toEqual(['Zed', 'Alpha', 'Mid'])
    await user.selectOptions(screen.getByLabelText('Sort by'), 'Name A–Z')
    expect(names()).toEqual(['Alpha', 'Mid', 'Zed'])
    await user.click(screen.getByRole('button', { name: 'Clinics 1' }))
    expect(names()).toEqual(['Alpha'])
    expect(search).toHaveBeenCalledTimes(1)
  })

  it('discloses incomplete results', async () => {
    search.mockResolvedValue(
      searchResponse([business(1)], {
        completeness: { is_complete: false, reason: 'response_limit', message: 'Showing the nearest 200 of 996 matches.' },
      }),
    )
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Restaurants' }))
    expect(await screen.findByText('Showing the nearest 200 of 996 matches.')).toBeVisible()
  })

  it('offers a wider radius when nothing matches', async () => {
    search.mockResolvedValue(searchResponse([]))
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Hardware' }))
    expect(await screen.findByText(/No mapped results/)).toBeVisible()
    expect(screen.getByText(/may not be mapped yet/)).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Search within 5 km' }))
    await waitFor(() => expect(lastRequest()?.radius_m).toBe(5000))
  })

  it('links cards and map markers in both directions', async () => {
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Pharmacies' }))
    const card = await screen.findByRole('article', { name: 'Test Place 1' })
    const select = (scope: HTMLElement) => within(scope).getAllByRole('button')[0]
    const marker = await screen.findByTitle('Test Place 2')
    marker.click()
    const other = screen.getByRole('article', { name: 'Test Place 2' })
    await waitFor(() => expect(select(other)).toHaveAttribute('aria-pressed', 'true'))

    await user.click(within(card).getByRole('button', { name: /^View Test Place 1/ }))
    expect(select(card)).toHaveAttribute('aria-pressed', 'true')
    expect(select(other)).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByTitle('Test Place 1')).toHaveStyle({ width: '38px' })
    expect(search).toHaveBeenCalledTimes(1)
  })
})

describe('request handling', () => {
  function deferred() {
    let resolve!: (value: SearchResponse) => void
    let signal: AbortSignal | undefined
    search.mockImplementationOnce((_request, given) => {
      signal = given
      return new Promise((done, fail) => {
        resolve = done
        given?.addEventListener('abort', () => fail(given.reason))
      })
    })
    return { resolve: (value: SearchResponse) => resolve(value), signal: () => signal }
  }

  it('shows loading feedback, then a slow notice, and can be cancelled', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const slow = deferred()
      const user = start()
      await chooseHyderabad(user)
      await user.click(screen.getByRole('button', { name: 'Cafes' }))
      expect(await screen.findByText('Searching nearby…')).toBeVisible()
      expect(screen.getAllByTestId('skeleton').length).toBeGreaterThan(0)
      await act(() => vi.advanceTimersByTimeAsync(6000))
      expect(screen.getByText(/responding slowly/)).toBeVisible()
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      expect(await screen.findByText('Search cancelled')).toBeVisible()
      expect(slow.signal()?.aborted).toBe(true)
      await user.click(screen.getByRole('button', { name: 'Search again' }))
      expect(await screen.findAllByRole('article')).toHaveLength(2)
    } finally {
      vi.useRealTimers()
    }
  })

  it('never lets an older response replace a newer search', async () => {
    const older = deferred()
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    search.mockResolvedValueOnce(searchResponse([business(9, { name: 'Newer' })]))
    await user.click(screen.getByRole('button', { name: 'Hotels' }))
    expect(await screen.findByRole('article', { name: 'Newer' })).toBeVisible()
    expect(older.signal()?.aborted).toBe(true)
    await act(async () => older.resolve(searchResponse([business(8, { name: 'Older' })])))
    expect(screen.getByRole('article', { name: 'Newer' })).toBeVisible()
    expect(screen.queryByRole('article', { name: 'Older' })).not.toBeInTheDocument()
  })

  it('does not present earlier results while a new search loads', async () => {
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    await screen.findAllByRole('article')
    deferred()
    await user.selectOptions(screen.getByLabelText('Search radius'), '5000')
    expect(await screen.findByText('Searching nearby…')).toBeVisible()
    expect(screen.queryAllByRole('article')).toHaveLength(0)
    expect(lastRequest()).toMatchObject({ query: 'Cafes', radius_m: 5000 })
  })

  it('keeps the place in a search when the radius changes before it is resolved', async () => {
    deferred()
    const user = start()
    await chooseHyderabad(user)
    await user.type(queryInput(), 'cafes in Paris{Enter}')
    await user.selectOptions(screen.getByLabelText('Search radius'), '1000')
    await waitFor(() =>
      expect(lastRequest()).toMatchObject({ radius_m: 1000, use_query_location: true }),
    )
  })

  it.each([
    ['provider_busy', 'The business data service is busy'],
    ['provider_timeout', 'The search took too long'],
    ['provider_unreachable', 'Business data is unavailable'],
    ['provider_invalid_response', 'Business data could not be read'],
    ['rate_limited', 'Too many searches right now'],
    ['network', 'Can’t reach LocalLeaf'],
    ['something_new', 'Something went wrong'],
  ])('explains %s and retries only on request', async (code, title) => {
    search.mockRejectedValueOnce(new ApiError(code, 'Details.'))
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    expect(await screen.findByRole('heading', { name: title })).toBeVisible()
    expect(search).toHaveBeenCalledTimes(1)
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findAllByRole('article')).toHaveLength(2)
  })

  it('waits as long as the service asks before a retry', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      search.mockRejectedValueOnce(new ApiError('provider_busy', 'Busy.', 10))
      const user = start()
      await chooseHyderabad(user)
      await user.click(screen.getByRole('button', { name: 'Cafes' }))
      expect(await screen.findByRole('button', { name: /Try again in \d+ s/ })).toBeDisabled()
      await act(() => vi.advanceTimersByTimeAsync(11_000))
      expect(screen.getByRole('button', { name: 'Try again' })).toBeEnabled()
    } finally {
      vi.useRealTimers()
    }
  })

  it.each([
    ['visitor_rate_limited', 'Let’s slow down for a moment', 40, /Try again in \d+ s/],
    ['daily_limit_reached', 'No more searches available today', 20_000, 'Try again in 6 h'],
  ])('explains %s and blocks an early retry', async (code, title, wait, label) => {
    search.mockRejectedValueOnce(new ApiError(code, 'Explained by the service.', wait))
    const user = start()
    await chooseHyderabad(user)
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    expect(await screen.findByRole('heading', { name: title })).toBeVisible()
    expect(screen.getByText('Explained by the service.')).toBeVisible()
    expect(screen.getByRole('button', { name: label })).toBeDisabled()
    expect(search).toHaveBeenCalledTimes(1)
  })

  it('asks for a location when the search needs one, then continues', async () => {
    search.mockRejectedValueOnce(new ApiError('location_required', 'Choose a location.'))
    stubGeolocation({ latitude: 17.4, longitude: 78.4 })
    const user = start()
    await user.click(screen.getByRole('button', { name: 'Cafes' }))
    await screen.findByText('Choose a location to see results')
    await user.click(screen.getByRole('button', { name: 'Share my location' }))
    expect(await screen.findAllByRole('article')).toHaveLength(2)
    expect(lastRequest()).toMatchObject({ query: 'Cafes', latitude: 17.4 })
  })
})
