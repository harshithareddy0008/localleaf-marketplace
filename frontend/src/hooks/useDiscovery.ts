import { skipToken, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { ApiError, findLocations, searchBusinesses } from '@/services/api'
import { detectPosition, GeolocationProblem } from '@/services/geolocation'
import type { LocationCandidate, SearchRequest } from '@/types/api'

export interface SelectedLocation {
  label: string
  detail: string | null
  latitude: number
  longitude: number
}

interface LocationChoice {
  text: string
  candidates: LocationCandidate[]
  /** Search to run once a location is chosen. */
  query: string | null
}

const DEVICE_LABEL = 'Your location'
export const RADIUS_OPTIONS = [500, 1000, 2000, 5000, 10_000]

function toLocation(candidate: LocationCandidate): SelectedLocation {
  return {
    label: candidate.name,
    detail: candidate.display_name,
    latitude: candidate.latitude,
    longitude: candidate.longitude,
  }
}

/** Search state: what the user typed, where they are looking and the current results. */
export function useDiscovery() {
  const queryClient = useQueryClient()
  const [queryText, setQueryText] = useState('')
  const [queryError, setQueryError] = useState<string | null>(null)
  // Null means the field shows the current location rather than unsubmitted text.
  const [locationText, setLocationText] = useState<string | null>(null)
  const [locationError, setLocationError] = useState<string | null>(null)
  const [locationStatus, setLocationStatus] = useState<'idle' | 'detecting' | 'finding'>('idle')
  const [choice, setChoice] = useState<LocationChoice | null>(null)
  const [selected, setSelected] = useState<SelectedLocation | null>(null)
  const [radius, setRadius] = useState(2000)
  const [request, setRequest] = useState<SearchRequest | null>(null)
  // Identifies the newest location action, so that slower, older ones are ignored.
  const latestAction = useRef(0)

  // Results are keyed by the whole request, so an older response cannot replace a newer one.
  const searchKey = ['search', request]
  const search = useQuery({
    queryKey: searchKey,
    queryFn: request ? ({ signal }) => searchBusinesses(request, signal) : skipToken,
  })

  // A place named in the search is where the results are, so it becomes the current location.
  const found = search.data?.location
  const location: SelectedLocation | null =
    found?.source === 'query'
      ? {
          label: found.name?.split(',')[0] ?? 'Selected location',
          detail: found.name,
          latitude: found.latitude,
          longitude: found.longitude,
        }
      : selected

  function beginAction(): number {
    latestAction.current += 1
    void queryClient.cancelQueries({ queryKey: ['locations'] })
    setLocationError(null)
    setLocationStatus('idle')
    setChoice(null)
    return latestAction.current
  }

  function run(
    query: string,
    near: SelectedLocation | null,
    options: { radius?: number; useQueryLocation?: boolean } = {},
  ) {
    const next: SearchRequest = {
      query,
      latitude: near?.latitude ?? null,
      longitude: near?.longitude ?? null,
      radius_m: options.radius ?? radius,
      use_query_location: options.useQueryLocation ?? true,
    }
    setQueryError(null)
    if (request && JSON.stringify(request) === JSON.stringify(next)) {
      void search.refetch({ cancelRefetch: false })
    } else {
      setRequest(next)
    }
  }

  function applyLocation(next: SelectedLocation, query: string | null) {
    beginAction()
    setSelected(next)
    setLocationText(null)
    // Changing location moves the current search there. A new search still yields to its own place.
    if (query) run(query, next, { useQueryLocation: query !== request?.query })
  }

  /** Look up typed text, then search if a query is given. */
  async function findLocation(text: string, query: string | null) {
    const action = beginAction()
    if (text.length < 2) {
      setLocationError('Enter a city, neighbourhood or address.')
      return
    }
    setLocationStatus('finding')
    try {
      const candidates = await queryClient.fetchQuery({
        queryKey: ['locations', text.toLowerCase()],
        queryFn: ({ signal }) => findLocations(text, signal),
      })
      if (action !== latestAction.current) return
      const [first] = candidates
      setLocationStatus('idle')
      if (!first) {
        setLocationError(`No location found for “${text}”. Check the spelling or add a city.`)
      } else if (candidates.length === 1) {
        applyLocation(toLocation(first), query)
      } else {
        setChoice({ text, candidates, query })
      }
    } catch (error) {
      if (action !== latestAction.current) return
      setLocationStatus('idle')
      setLocationError(
        error instanceof ApiError ? error.message : 'The location could not be looked up.',
      )
    }
  }

  const typedLocation = locationText?.trim() ?? ''
  // Retyping the current name counts, because several places can share it.
  const hasNewLocation = typedLocation !== '' && typedLocation !== DEVICE_LABEL

  return {
    queryText,
    queryError,
    locationText: locationText ?? location?.label ?? '',
    locationError,
    locationStatus,
    hasNewLocation,
    choice,
    location,
    /** The location chosen before a place in the search took priority. */
    overriddenLocation: found?.source === 'query' ? selected : null,
    radius,
    request,
    search,

    setQueryText(text: string) {
      setQueryText(text)
      setQueryError(null)
    },

    setLocationText(text: string) {
      setLocationText(text)
      setLocationError(null)
    },

    submit() {
      const query = queryText.trim()
      if (query.length < 2 && !hasNewLocation) {
        setQueryError('Enter a type of business or a business name.')
        return
      }
      if (hasNewLocation) {
        void findLocation(typedLocation, query.length < 2 ? null : query)
        return
      }
      beginAction()
      setLocationText(null)
      setSelected(location)
      run(query, location)
    },

    submitLocation() {
      void findLocation(typedLocation, request?.query ?? null)
    },

    searchCategory(label: string) {
      setQueryText(label)
      if (hasNewLocation) {
        void findLocation(typedLocation, label)
        return
      }
      beginAction()
      setSelected(location)
      run(label, location)
    },

    changeRadius(next: number) {
      setRadius(next)
      if (!request) return
      if (found && location) {
        setSelected(location)
        run(request.query, location, { radius: next, useQueryLocation: false })
      } else {
        // The place is not resolved yet, so keep the request as it is.
        setRequest({ ...request, radius_m: next })
      }
    },

    async detectLocation() {
      const action = beginAction()
      setLocationStatus('detecting')
      try {
        const position = await detectPosition()
        if (action !== latestAction.current) return
        applyLocation(
          { label: DEVICE_LABEL, detail: null, ...position },
          request?.query ?? null,
        )
      } catch (error) {
        if (action !== latestAction.current) return
        setLocationStatus('idle')
        setLocationError(
          error instanceof GeolocationProblem
            ? error.message
            : 'Your location could not be detected. Enter a location instead.',
        )
      }
    },

    chooseLocation(candidate: LocationCandidate) {
      applyLocation(toLocation(candidate), choice ? choice.query : (request?.query ?? null))
    },

    dismissChoice: () => setChoice(null),

    /** Search the selected location instead of the place named in the search. */
    keepSelectedLocation() {
      if (selected && request) run(request.query, selected, { useQueryLocation: false })
    },

    retry: () => void search.refetch({ cancelRefetch: false }),
    cancel: () => void queryClient.cancelQueries({ queryKey: searchKey }),
  }
}

export type Discovery = ReturnType<typeof useDiscovery>
