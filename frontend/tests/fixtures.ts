/** Simulated API responses, used only by automated tests. */
import type { Business, LocationCandidate, SearchResponse } from '@/types/api'

const CENTER = { latitude: 17.4156, longitude: 78.4347 }

export function business(id: number, overrides: Partial<Business> = {}): Business {
  const latitude = CENTER.latitude + id * 0.002
  return {
    id: `node/${id}`,
    name: `Test Place ${id}`,
    category: { key: 'pharmacies', label: 'Pharmacies' },
    latitude,
    longitude: CENTER.longitude,
    distance_m: id * 222,
    address: null,
    phone: null,
    website: null,
    opening_hours: null,
    map_url: `https://www.openstreetmap.org/node/${id}`,
    directions_url: `https://www.openstreetmap.org/directions?route=17.4156%2C78.4347%3B${latitude}%2C78.4347`,
    ...overrides,
  }
}

export function searchResponse(
  results: Business[] = [],
  overrides: Partial<SearchResponse> = {},
): SearchResponse {
  const counts = new Map<string, { key: string; label: string; count: number }>()
  for (const { category } of results) {
    const entry = counts.get(category.key) ?? { ...category, count: 0 }
    counts.set(category.key, { ...entry, count: entry.count + 1 })
  }
  return {
    status: 'ok',
    interpretation: {
      category: { key: 'pharmacies', label: 'Pharmacies' },
      keyword: null,
      place: null,
      ignored_terms: [],
    },
    location: { name: null, ...CENTER, source: 'request' },
    location_candidates: [],
    radius_m: 2000,
    total_matches: results.length,
    results,
    categories: [...counts.values()],
    completeness: { is_complete: true, reason: null, message: null },
    data_timestamp: '2026-12-30T08:40:27Z',
    attribution: {
      text: '© OpenStreetMap contributors',
      url: 'https://www.openstreetmap.org/copyright',
    },
    ...overrides,
  }
}

export function candidate(id: number, name: string, area: string): LocationCandidate {
  return {
    id: `relation/${id}`,
    name,
    display_name: `${name}, ${area}`,
    type: 'city',
    latitude: 17 + id,
    longitude: 78 + id,
  }
}
