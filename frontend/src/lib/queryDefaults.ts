const MINUTE = 60_000

/** The API already retries busy providers, so requests repeat only when the user asks. */
export const queryDefaults = {
  retry: false,
  staleTime: 5 * MINUTE,
  gcTime: 10 * MINUTE,
  refetchOnWindowFocus: false,
  refetchOnReconnect: false,
  networkMode: 'always',
} as const
