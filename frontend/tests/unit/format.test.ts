import { describe, expect, it } from 'vitest'
import {
  describeSearch,
  formatDistance,
  formatHours,
  formatTimestamp,
  formatWait,
  hasValidPosition,
  phoneHref,
  safeUrl,
} from '@/lib/format'

describe('formatDistance', () => {
  it.each([
    [0, '10 m'],
    [84, '80 m'],
    [994, '990 m'],
    [996, '1 km'],
    [1740, '1.7 km'],
    [9940, '9.9 km'],
    [9960, '10 km'],
  ])('shows %i metres as %s', (metres, text) => {
    expect(formatDistance(metres)).toBe(text)
  })
})

describe('safeUrl', () => {
  it.each(['https://example.com/a', 'http://example.com/'])('keeps %s', (url) => {
    expect(safeUrl(url)).toBe(url)
  })

  it.each([
    'javascript:alert(1)',
    'data:text/html,x',
    'ftp://example.com',
    'https://user:secret@example.com',
    '/relative',
    '',
    null,
  ])('rejects %s', (url) => {
    expect(safeUrl(url)).toBeNull()
  })
})

describe('other formatting', () => {
  it('builds phone links from digits only', () => {
    expect(phoneHref('+49 30 (240) 479-91')).toBe('tel:+493024047991')
    expect(phoneHref('040 123456')).toBe('tel:040123456')
    expect(phoneHref('n/a')).toBeNull()
    expect(phoneHref(null)).toBeNull()
  })

  it('shows long waits in minutes, then hours', () => {
    expect(formatWait(10)).toBe('10 s')
    expect(formatWait(3600)).toBe('60 min')
    expect(formatWait(6 * 3600)).toBe('6 h')
    expect(formatWait(86_400)).toBe('24 h')
  })

  it('shows hours as listed', () => {
    expect(formatHours('24/7')).toBe('24 hours, every day')
    expect(formatHours('Mo-Fr 09:00-18:00; Sa 10:00-14:00')).toBe(
      'Mo-Fr 09:00-18:00, Sa 10:00-14:00',
    )
  })

  it('ignores missing and invalid timestamps', () => {
    expect(formatTimestamp(null)).toBeNull()
    expect(formatTimestamp('unknown')).toBeNull()
    expect(formatTimestamp('2026-12-30T08:40:27Z')).toContain('2026')
  })

  it('checks coordinates', () => {
    expect(hasValidPosition({ latitude: 0, longitude: 0 })).toBe(true)
    expect(hasValidPosition({ latitude: Number.NaN, longitude: 0 })).toBe(false)
    expect(hasValidPosition({ latitude: 91, longitude: 0 })).toBe(false)
  })

  it('describes searches', () => {
    const base = { place: null, ignored_terms: [] }
    const category = { key: 'restaurants', label: 'Restaurants' }
    expect(describeSearch({ ...base, category, keyword: null })).toBe('Restaurants')
    expect(describeSearch({ ...base, category, keyword: 'Italian' })).toBe(
      'Restaurants matching “Italian”',
    )
    expect(describeSearch({ ...base, category: null, keyword: 'bicycle' })).toBe('“bicycle”')
  })
})
