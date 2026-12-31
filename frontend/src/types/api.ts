/** Models of the LocalLeaf API, matching its OpenAPI schema. */

export interface Attribution {
  text: string
  url: string
}

export interface LocationCandidate {
  id: string
  name: string
  display_name: string
  type: string
  latitude: number
  longitude: number
}

export interface LocationsResponse {
  results: LocationCandidate[]
  attribution: Attribution
}

export interface SearchRequest {
  query: string
  latitude: number | null
  longitude: number | null
  radius_m: number
  use_query_location: boolean
}

export interface Category {
  key: string
  label: string
}

export interface CategoryCount extends Category {
  count: number
}

export interface Interpretation {
  category: Category | null
  keyword: string | null
  place: string | null
  ignored_terms: string[]
}

export interface SearchLocation {
  name: string | null
  latitude: number
  longitude: number
  source: 'request' | 'query'
}

export interface Business {
  id: string
  name: string | null
  category: Category
  latitude: number
  longitude: number
  /** Straight-line distance, not travel distance. */
  distance_m: number
  address: string | null
  phone: string | null
  website: string | null
  opening_hours: string | null
  map_url: string
  directions_url: string
}

export interface Completeness {
  is_complete: boolean
  reason: 'provider_limit' | 'provider_partial' | 'response_limit' | null
  message: string | null
}

export interface SearchResponse {
  status: 'ok' | 'location_ambiguous'
  interpretation: Interpretation
  location: SearchLocation | null
  location_candidates: LocationCandidate[]
  radius_m: number
  total_matches: number
  results: Business[]
  categories: CategoryCount[]
  completeness: Completeness
  data_timestamp: string | null
  attribution: Attribution
}

export interface ErrorDetail {
  code: string
  message: string
  retry_after: number | null
  fields: Record<string, string> | null
}
