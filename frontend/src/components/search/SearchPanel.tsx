import { ChevronDown, LoaderCircle, MapPin, Search } from 'lucide-react'
import type { ReactNode, RefObject } from 'react'
import { Button } from '@/components/ui/Button'
import { type Discovery, RADIUS_OPTIONS } from '@/hooks/useDiscovery'
import { cn, formatDistance } from '@/lib/format'

interface Props {
  discovery: Discovery
  locationInputRef: RefObject<HTMLInputElement | null>
}

const FIELD =
  'h-12 w-full rounded-xl border bg-surface text-base text-ink placeholder:text-muted focus-visible:outline-offset-0 md:text-sm'

export function SearchPanel({ discovery, locationInputRef }: Props) {
  const { queryError, locationError, locationStatus, hasNewLocation } = discovery
  const isFinding = locationStatus === 'finding'

  return (
    <search className="block bg-surface px-4 pt-3 pb-2 md:px-6">
      <form
        noValidate
        className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-2.5 md:grid-cols-[minmax(0,1fr)_8.5rem_auto] lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_8.5rem_auto]"
        onSubmit={(event) => {
          event.preventDefault()
          discovery.submit()
        }}
      >
        <Field
          id="query"
          label="What are you looking for?"
          error={queryError}
          className="col-span-2 md:col-span-3 lg:col-span-1"
        >
          <Search
            className="pointer-events-none absolute top-4 left-3.5 size-4 text-leaf"
            aria-hidden
          />
          <input
            id="query"
            type="text"
            enterKeyHint="search"
            autoComplete="off"
            maxLength={120}
            placeholder="Service, category or name"
            value={discovery.queryText}
            onChange={(event) => discovery.setQueryText(event.target.value)}
            aria-invalid={queryError !== null}
            aria-describedby={queryError ? 'query-error' : undefined}
            className={cn(FIELD, 'pr-3 pl-10', queryError ? 'border-red-600' : 'border-line')}
          />
        </Field>

        <Field
          id="location"
          label="Location"
          error={locationError}
          className="col-span-2 md:col-span-1"
        >
          <MapPin
            className="pointer-events-none absolute top-4 left-3.5 size-4 text-leaf"
            aria-hidden
          />
          <input
            ref={locationInputRef}
            id="location"
            type="text"
            autoComplete="off"
            maxLength={200}
            placeholder="City, neighbourhood or address"
            value={discovery.locationText}
            onChange={(event) => discovery.setLocationText(event.target.value)}
            onFocus={(event) => event.target.select()}
            aria-invalid={locationError !== null}
            aria-describedby={locationError ? 'location-error' : undefined}
            className={cn(
              FIELD,
              'pl-10',
              hasNewLocation ? 'pr-16' : 'pr-3',
              locationError ? 'border-red-600' : 'border-line',
            )}
          />
          {hasNewLocation && (
            <button
              type="button"
              onClick={discovery.submitLocation}
              disabled={isFinding}
              aria-label="Set location"
              className="absolute top-0.5 right-0.5 h-11 rounded-lg px-3 text-sm font-semibold text-leaf hover:text-leaf-dark"
            >
              Set
            </button>
          )}
        </Field>

        <Field id="radius" label="Search radius">
          <select
            id="radius"
            value={discovery.radius}
            onChange={(event) => discovery.changeRadius(Number(event.target.value))}
            className={cn(FIELD, 'appearance-none border-line pr-9 pl-3.5')}
          >
            {RADIUS_OPTIONS.map((metres) => (
              <option key={metres} value={metres}>
                Within {formatDistance(metres)}
              </option>
            ))}
          </select>
          <ChevronDown
            className="pointer-events-none absolute top-4 right-3 size-4 text-muted"
            aria-hidden
          />
        </Field>

        <Button type="submit" variant="primary" disabled={isFinding} className="h-12 px-6 md:px-7">
          {isFinding ? (
            <LoaderCircle className="size-4 animate-spin" aria-hidden />
          ) : (
            <Search className="size-4" aria-hidden />
          )}
          Search
        </Button>
      </form>
      <p role="status" className="sr-only">
        {locationStatus === 'finding' && 'Looking up the location'}
        {locationStatus === 'detecting' && 'Detecting your location'}
      </p>
    </search>
  )
}

interface FieldProps {
  id: string
  label: string
  error?: string | null
  className?: string
  children: ReactNode
}

function Field({ id, label, error, className, children }: FieldProps) {
  return (
    <div className={cn('min-w-0', className)}>
      <label htmlFor={id} className="sr-only">
        {label}
      </label>
      <div className="relative">{children}</div>
      {error && (
        <p id={`${id}-error`} role="alert" className="mt-1.5 text-[13px] text-red-700">
          {error}
        </p>
      )}
    </div>
  )
}
