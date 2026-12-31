import { ChevronDown, Info, MapPinned, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'
import { BusinessCard } from '@/components/business/BusinessCard'
import {
  CancelledState,
  EmptyState,
  ErrorState,
  InitialState,
  LoadingState,
  Message,
} from '@/components/business/ResultStates'
import { LocationList } from '@/components/search/LocationChoices'
import type { Discovery } from '@/hooks/useDiscovery'
import { cn, describeSearch, formatDistance, formatTimestamp } from '@/lib/format'
import type { Business, SearchResponse } from '@/types/api'

export type SortOrder = 'distance' | 'name'

interface Props {
  discovery: Discovery
  businesses: Business[]
  selectedId: string | null
  category: string | null
  sort: SortOrder
  onCategory: (key: string | null) => void
  onSort: (sort: SortOrder) => void
  onSelect: (id: string) => void
  onViewOnMap: (id: string) => void
  onChangeLocation: () => void
}

export function ResultsPanel({ discovery, onChangeLocation, ...props }: Props) {
  const { request, search } = discovery
  const { data, error, isFetching } = search

  if (!request) return <InitialState discovery={discovery} onChangeLocation={onChangeLocation} />
  if (isFetching && !data) return <LoadingState key={search.errorUpdateCount} onCancel={discovery.cancel} />
  if (error) {
    return (
      <ErrorState
        error={error}
        failedAt={search.errorUpdatedAt}
        discovery={discovery}
        onChangeLocation={onChangeLocation}
      />
    )
  }
  if (!data) return <CancelledState onRetry={discovery.retry} />
  if (data.status === 'location_ambiguous') {
    return (
      <Message
        icon={MapPinned}
        role="status"
        title={`Which ${data.interpretation.place ?? 'location'}?`}
      >
        <p>Several places have this name. Choose one to continue your search.</p>
        <div className="pt-2 text-ink">
          <LocationList
            candidates={data.location_candidates}
            onChoose={discovery.chooseLocation}
          />
        </div>
      </Message>
    )
  }
  return <Results data={data} discovery={discovery} {...props} />
}

interface ResultsProps extends Omit<Props, 'onChangeLocation'> {
  data: SearchResponse
}

function Results({ data, discovery, businesses, selectedId, ...props }: ResultsProps) {
  const subject = describeSearch(data.interpretation)
  const place = discovery.location?.label ?? 'the selected location'
  const updated = formatTimestamp(data.data_timestamp)
  const shown = data.results.length

  return (
    <div>
      <div className="pb-3">
        <h2 className="text-lg leading-snug font-bold break-words">{subject}</h2>
        <p role="status" className="mt-0.5 text-sm text-muted">
          {discovery.search.isFetching
            ? 'Refreshing these results…'
            : `${shown} ${shown === 1 ? 'place' : 'places'} within ${formatDistance(data.radius_m)} of ${place}`}
        </p>
      </div>

      <Notices data={data} discovery={discovery} />

      {shown === 0 ? (
        <EmptyState discovery={discovery} subject={subject} />
      ) : (
        <>
          <Filters data={data} {...props} />
          <ul className="space-y-3">
            {businesses.map((business) => (
              <li key={business.id}>
                <BusinessCard
                  business={business}
                  isSelected={business.id === selectedId}
                  onSelect={props.onSelect}
                  onViewOnMap={props.onViewOnMap}
                />
              </li>
            ))}
          </ul>
        </>
      )}
      <p className="pt-4 text-xs leading-relaxed text-muted">
        Distances are straight lines, not travel distances. Listings may be incomplete or out of
        date.{updated && ` Map data from ${updated}.`}
      </p>
    </div>
  )
}

type FilterProps = Pick<Props, 'category' | 'sort' | 'onCategory' | 'onSort'> & {
  data: SearchResponse
}

function Filters({ data, category, sort, onCategory, onSort }: FilterProps) {
  const options = [
    { key: null, label: 'All', count: data.results.length },
    ...data.categories.map(({ key, label, count }) => ({ key, label, count })),
  ]
  return (
    <div className="space-y-2 pb-3">
      {data.categories.length > 1 && (
        <div role="group" aria-label="Filter by category" className="flex flex-wrap gap-1.5">
          {options.map((option) => (
            <button
              key={option.key ?? 'all'}
              type="button"
              aria-pressed={category === option.key}
              onClick={() => onCategory(option.key)}
              className={cn(
                'h-11 rounded-full border px-3 text-[13px] font-medium transition-colors md:h-8',
                category === option.key
                  ? 'border-leaf bg-leaf text-white'
                  : 'border-line bg-surface hover:border-leaf',
              )}
            >
              {option.label} <span className="tabular-nums">{option.count}</span>
            </button>
          ))}
        </div>
      )}
      <label className="flex w-fit items-center gap-2 text-[13px] text-muted">
        Sort by
        <span className="relative">
          <select
            value={sort}
            onChange={(event) => onSort(event.target.value === 'name' ? 'name' : 'distance')}
            className="h-11 appearance-none rounded-lg border border-line bg-surface pr-8 pl-3 font-medium text-ink md:h-9"
          >
            <option value="distance">Nearest first</option>
            <option value="name">Name A–Z</option>
          </select>
          <ChevronDown
            className="pointer-events-none absolute top-1/2 right-2.5 size-3.5 -translate-y-1/2"
            aria-hidden
          />
        </span>
      </label>
    </div>
  )
}

function Notices({ data, discovery }: { data: SearchResponse; discovery: Discovery }) {
  const { location, overriddenLocation } = discovery
  const { interpretation, completeness, location_candidates: others } = data
  const placed = location?.detail ?? location?.label ?? ''
  const ignoredPlace =
    data.location?.source === 'request' &&
    interpretation.place &&
    !placed.toLowerCase().includes(interpretation.place.toLowerCase().split(',')[0] ?? '')
      ? interpretation.place
      : null

  return (
    <div className="space-y-2 pb-3 empty:hidden">
      {overriddenLocation && overriddenLocation.label !== location?.label && (
        <Notice>
          Showing results near {location?.label}, as named in your search.{' '}
          <NoticeAction onClick={discovery.keepSelectedLocation}>
            Search near {overriddenLocation.label} instead
          </NoticeAction>
        </Notice>
      )}
      {ignoredPlace && (
        <Notice>
          Searching near {location?.label}, not “{ignoredPlace}” from your search.
        </Notice>
      )}
      {data.location?.source === 'query' && others.length > 0 && (
        <details className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-[13px]">
          <summary className="cursor-pointer font-medium">
            Not the right {interpretation.place}?
          </summary>
          <div className="pt-3">
            <LocationList candidates={others} onChoose={discovery.chooseLocation} />
          </div>
        </details>
      )}
      {interpretation.ignored_terms.length > 0 && (
        <Notice>
          Not applied: {interpretation.ignored_terms.map((term) => `“${term}”`).join(', ')}. The
          map data can’t answer this part of your search.
        </Notice>
      )}
      {!completeness.is_complete && completeness.message && (
        <Notice isWarning>{completeness.message}</Notice>
      )}
    </div>
  )
}

function Notice({ isWarning = false, children }: { isWarning?: boolean; children: ReactNode }) {
  const Icon = isWarning ? TriangleAlert : Info
  return (
    <div
      className={cn(
        'flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-[13px] leading-relaxed',
        isWarning ? 'border-amber-300 bg-amber-50' : 'border-line bg-surface',
      )}
    >
      <Icon
        className={cn('mt-0.5 size-4 shrink-0', isWarning ? 'text-amber-700' : 'text-leaf')}
        aria-hidden
      />
      <p className="min-w-0">{children}</p>
    </div>
  )
}

function NoticeAction({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="font-semibold text-leaf-dark underline underline-offset-2"
    >
      {children}
    </button>
  )
}
