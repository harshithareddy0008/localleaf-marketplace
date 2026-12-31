import { CloudOff, Clock, LocateFixed, type LucideIcon, MapPinned, SearchX } from 'lucide-react'
import type { ReactNode } from 'react'
import { Button } from '@/components/ui/Button'
import type { Discovery } from '@/hooks/useDiscovery'
import { useElapsedSeconds } from '@/hooks/useElapsedSeconds'
import { formatDistance, formatWait } from '@/lib/format'
import { ApiError } from '@/services/api'

interface MessageProps {
  icon: LucideIcon
  title: string
  children: ReactNode
  actions?: ReactNode
  role?: 'alert' | 'status'
}

export function Message({ icon: Icon, title, children, actions, role }: MessageProps) {
  return (
    <section role={role} className="rounded-2xl border border-line bg-surface p-6 shadow-card">
      <span className="grid size-11 place-items-center rounded-xl bg-leaf-soft text-leaf-dark">
        <Icon className="size-5" aria-hidden />
      </span>
      <h2 className="mt-4 text-lg font-bold">{title}</h2>
      <div className="mt-1.5 space-y-2 text-sm leading-relaxed text-muted">{children}</div>
      {actions && <div className="mt-5 flex flex-wrap gap-2">{actions}</div>}
    </section>
  )
}

interface LocationActionProps {
  discovery: Discovery
  onChangeLocation: () => void
}

function LocationActions({ discovery, onChangeLocation }: LocationActionProps) {
  return (
    <>
      <Button
        variant="primary"
        onClick={() => void discovery.detectLocation()}
        disabled={discovery.locationStatus === 'detecting'}
      >
        <LocateFixed className="size-4" aria-hidden />
        Share my location
      </Button>
      <Button onClick={onChangeLocation}>Enter a location</Button>
    </>
  )
}

export function InitialState(props: LocationActionProps) {
  const { location } = props.discovery
  if (location) {
    return (
      <Message icon={MapPinned} title={`Ready to search near ${location.label}`}>
        <p>Pick a category above, or search for a service or business by name.</p>
      </Message>
    )
  }
  return (
    <Message icon={MapPinned} title="Where are you looking?" actions={<LocationActions {...props} />}>
      <p>
        Choose a location, then pick a category or search in your own words. You can also name the
        place in your search, such as “coffee shops in Banjara Hills”.
      </p>
      <p>Your location is used only to search nearby and is not saved.</p>
    </Message>
  )
}

export function LoadingState({ onCancel }: { onCancel: () => void }) {
  const seconds = useElapsedSeconds()
  return (
    <div>
      <div className="flex items-center justify-between gap-4 pb-3">
        <p role="status" className="text-sm font-medium">
          {seconds < 5
            ? 'Searching nearby…'
            : seconds < 20
              ? 'The business data service is responding slowly. Still searching…'
              : 'Still waiting for the business data service. This can take up to a minute.'}
        </p>
        <Button size="sm" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      <div aria-hidden className="space-y-3">
        {[0, 1, 2, 3].map((key) => (
          <div
            key={key}
            data-testid="skeleton"
            className="animate-pulse rounded-2xl border border-line bg-surface p-4"
          >
            <div className="flex gap-3">
              <div className="size-11 rounded-xl bg-line" />
              <div className="flex-1 space-y-2 pt-1">
                <div className="h-3.5 w-3/5 rounded bg-line" />
                <div className="h-3 w-1/4 rounded bg-line" />
              </div>
              <div className="h-6 w-14 rounded-full bg-line" />
            </div>
            <div className="mt-4 h-3 w-4/5 rounded bg-line" />
            <div className="mt-4 flex gap-2">
              <div className="h-9 w-28 rounded-lg bg-line" />
              <div className="h-9 w-28 rounded-lg bg-line" />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

const RADII = [1000, 2000, 5000, 10_000]

export function EmptyState({ discovery, subject }: { discovery: Discovery; subject: string }) {
  const wider = RADII.find((radius) => radius > discovery.radius)
  return (
    <Message
      icon={SearchX}
      role="status"
      title={`No mapped results for ${subject}`}
      actions={
        wider && (
          <Button variant="primary" onClick={() => discovery.changeRadius(wider)}>
            Search within {formatDistance(wider)}
          </Button>
        )
      }
    >
      <p>
        OpenStreetMap has no matching places within {formatDistance(discovery.radius)}. Some
        businesses may not be mapped yet.
      </p>
      <p>Try a broader word, a different spelling or a wider radius.</p>
    </Message>
  )
}

export function CancelledState({ onRetry }: { onRetry: () => void }) {
  return (
    <Message
      icon={SearchX}
      role="status"
      title="Search cancelled"
      actions={
        <Button variant="primary" onClick={onRetry}>
          Search again
        </Button>
      }
    >
      <p>No results were loaded for this search.</p>
    </Message>
  )
}

const ERROR_TITLES: Record<string, string> = {
  provider_busy: 'The business data service is busy',
  rate_limited: 'Too many searches right now',
  visitor_rate_limited: 'Let’s slow down for a moment',
  daily_limit_reached: 'No more searches available today',
  provider_timeout: 'The search took too long',
  timeout: 'The search took too long',
  provider_unreachable: 'Business data is unavailable',
  provider_rejected: 'Business data is unavailable',
  provider_invalid_response: 'Business data could not be read',
  invalid_response: 'Business data could not be read',
  network: 'Can’t reach LocalLeaf',
  query_not_understood: 'What are you looking for?',
  location_not_found: 'Location not found',
  invalid_request: 'Check your search',
}

const INPUT_ERRORS = new Set(['query_not_understood', 'location_not_found', 'invalid_request'])

interface ErrorStateProps extends LocationActionProps {
  error: Error
  failedAt: number
}

export function ErrorState({ error, failedAt, ...props }: ErrorStateProps) {
  const code = error instanceof ApiError ? error.code : 'unknown'

  if (code === 'location_required') {
    return (
      <Message
        icon={MapPinned}
        role="alert"
        title="Choose a location to see results"
        actions={<LocationActions {...props} />}
      >
        <p>Your search will run as soon as a location is set.</p>
      </Message>
    )
  }

  const isInput = INPUT_ERRORS.has(code)
  const retryAfter = error instanceof ApiError ? error.retryAfter : null
  return (
    <Message
      icon={isInput ? SearchX : retryAfter ? Clock : CloudOff}
      role="alert"
      title={ERROR_TITLES[code] ?? 'Something went wrong'}
      actions={
        !isInput && (
          <RetryButton key={failedAt} wait={retryAfter ?? 0} onRetry={props.discovery.retry} />
        )
      }
    >
      <p>{error instanceof ApiError ? error.message : 'The search could not be completed.'}</p>
    </Message>
  )
}

/** Honours the wait that the service asked for before allowing another attempt. */
function RetryButton({ wait, onRetry }: { wait: number; onRetry: () => void }) {
  const remaining = Math.max(0, wait - useElapsedSeconds())
  return (
    <Button variant="primary" onClick={onRetry} disabled={remaining > 0}>
      {remaining > 0 ? `Try again in ${formatWait(remaining)}` : 'Try again'}
    </Button>
  )
}
