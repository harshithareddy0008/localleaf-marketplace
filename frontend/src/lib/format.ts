import type { Business, Interpretation } from '@/types/api'

/** Join the class names that apply. */
export function cn(...names: (string | false | null | undefined)[]): string {
  return names.filter(Boolean).join(' ')
}

export function formatDistance(metres: number): string {
  if (metres < 995) return `${Math.max(10, Math.round(metres / 10) * 10)} m`
  const km = metres / 1000
  return `${km < 9.95 ? km.toFixed(1).replace(/\.0$/, '') : Math.round(km)} km`
}

export function formatWait(seconds: number): string {
  if (seconds < 90) return `${seconds} s`
  const minutes = Math.ceil(seconds / 60)
  return minutes < 90 ? `${minutes} min` : `${Math.ceil(minutes / 60)} h`
}

export function formatTimestamp(value: string | null): string | null {
  const date = value ? new Date(value) : null
  if (!date || Number.isNaN(date.getTime())) return null
  return date.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function formatHours(value: string): string {
  return value === '24/7' ? '24 hours, every day' : value.replace(/\s*;\s*/g, ', ')
}

/** Return the URL only when it is an ordinary web link. */
export function safeUrl(value: string | null): string | null {
  if (!value) return null
  try {
    const url = new URL(value)
    const isWeb = url.protocol === 'https:' || url.protocol === 'http:'
    return isWeb && !url.username && !url.password ? url.href : null
  } catch {
    return null
  }
}

export function phoneHref(value: string | null): string | null {
  if (!value) return null
  const digits = value.replace(/\D/g, '')
  if (digits.length < 3) return null
  return `tel:${value.trim().startsWith('+') ? '+' : ''}${digits}`
}

export function businessName(business: Business): string {
  return business.name ?? `Unnamed place (${business.category.label.toLowerCase()})`
}

export function hasValidPosition(place: { latitude: number; longitude: number }): boolean {
  return (
    Number.isFinite(place.latitude) &&
    Number.isFinite(place.longitude) &&
    Math.abs(place.latitude) <= 90 &&
    Math.abs(place.longitude) <= 180
  )
}

/** Describe what was searched for, such as: Restaurants matching “Italian”. */
export function describeSearch({ category, keyword }: Interpretation): string {
  if (category) return keyword ? `${category.label} matching “${keyword}”` : category.label
  return `“${keyword ?? ''}”`
}
