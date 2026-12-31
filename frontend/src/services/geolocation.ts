/** Ask the browser for the device position. Call only after an explicit user action. */

export interface DevicePosition {
  latitude: number
  longitude: number
}

const MESSAGES = {
  insecure: 'Location detection needs a secure (HTTPS) connection. Enter a location instead.',
  unsupported: 'This browser cannot detect your location. Enter a location instead.',
  denied:
    'Location access is blocked. Allow it in your browser settings, or enter a location instead.',
  unavailable: 'Your location is not available right now. Enter a location instead.',
  timeout: 'Finding your location took too long. Try again, or enter a location instead.',
} as const

// Some browsers never answer when the permission prompt is ignored or dismissed.
const PROMPT_LIMIT_MS = 30_000

export class GeolocationProblem extends Error {
  constructor(reason: keyof typeof MESSAGES) {
    super(MESSAGES[reason])
    this.name = 'GeolocationProblem'
  }
}

export function detectPosition(): Promise<DevicePosition> {
  return new Promise((resolve, reject) => {
    if (!window.isSecureContext) {
      reject(new GeolocationProblem('insecure'))
      return
    }
    if (!('geolocation' in navigator) || !navigator.geolocation) {
      reject(new GeolocationProblem('unsupported'))
      return
    }
    const limit = setTimeout(() => reject(new GeolocationProblem('timeout')), PROMPT_LIMIT_MS)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        clearTimeout(limit)
        resolve({ latitude: coords.latitude, longitude: coords.longitude })
      },
      (error) => {
        clearTimeout(limit)
        const reason = ({ 1: 'denied', 3: 'timeout' } as const)[error.code] ?? 'unavailable'
        reject(new GeolocationProblem(reason))
      },
      { timeout: 12_000, maximumAge: 60_000 },
    )
  })
}
