import { Clock, ExternalLink, Globe, MapPin, Navigation, Phone } from 'lucide-react'
import { buttonClass } from '@/components/ui/Button'
import { CategoryIcon } from '@/lib/categories'
import {
  businessName,
  cn,
  formatDistance,
  formatHours,
  hasValidPosition,
  phoneHref,
  safeUrl,
} from '@/lib/format'
import type { Business } from '@/types/api'

interface Props {
  business: Business
  isSelected: boolean
  onSelect: (id: string) => void
  onViewOnMap: (id: string) => void
}

const LINK = 'inline-flex min-h-11 items-center gap-1.5 font-medium text-leaf-dark hover:underline md:min-h-8'

export function BusinessCard({ business, isSelected, onSelect, onViewOnMap }: Props) {
  const name = businessName(business)
  const phone = phoneHref(business.phone)
  const website = safeUrl(business.website)
  const directions = safeUrl(business.directions_url)
  const source = safeUrl(business.map_url)

  return (
    <article
      aria-label={name}
      data-business={business.id}
      className={cn(
        'relative rounded-2xl border bg-surface p-4 shadow-card transition-[border-color,box-shadow]',
        isSelected ? 'border-leaf ring-1 ring-leaf' : 'border-line hover:shadow-raised',
      )}
    >
      <div className="flex items-start gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-leaf-soft text-leaf-dark">
          <CategoryIcon category={business.category.key} />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-[15px] leading-snug font-semibold break-words">
            {/* The button covers the card, so selecting works anywhere outside the links. */}
            <button
              type="button"
              aria-pressed={isSelected}
              onClick={() => onSelect(business.id)}
              className="text-left after:absolute after:inset-0 after:rounded-2xl"
            >
              {name}
            </button>
          </h3>
          <p className="mt-0.5 text-[13px] text-muted">{business.category.label}</p>
        </div>
        <p className="shrink-0 rounded-full bg-leaf-soft px-2.5 py-1 text-xs font-semibold text-leaf-dark">
          {formatDistance(business.distance_m)}
          <span className="sr-only"> away in a straight line</span>
        </p>
      </div>

      {(business.address || business.opening_hours) && (
        <dl className="mt-3 space-y-1.5 text-[13px]">
          {business.address && (
            <Detail icon={MapPin} label="Address">
              {business.address}
            </Detail>
          )}
          {business.opening_hours && (
            <Detail icon={Clock} label="Listed opening hours">
              {formatHours(business.opening_hours)}
            </Detail>
          )}
        </dl>
      )}

      {(phone || website) && (
        <div className="relative z-10 mt-2 flex w-fit flex-wrap gap-x-5 text-[13px]">
          {phone && (
            <a href={phone} className={LINK} aria-label={`Call ${name}`}>
              <Phone className="size-3.5" aria-hidden />
              {business.phone}
            </a>
          )}
          {website && (
            <a
              href={website}
              target="_blank"
              rel="noopener noreferrer"
              className={LINK}
              aria-label={`Website of ${name} (opens in a new tab)`}
            >
              <Globe className="size-3.5" aria-hidden />
              Website
            </a>
          )}
        </div>
      )}

      <div className="relative z-10 mt-3 flex w-fit flex-wrap gap-1.5">
        {hasValidPosition(business) && (
          <button
            type="button"
            onClick={() => onViewOnMap(business.id)}
            aria-label={`View ${name} on the map`}
            className={buttonClass({ variant: 'soft', size: 'sm' })}
          >
            <MapPin className="size-3.5" aria-hidden />
            View on map
          </button>
        )}
        {directions && (
          <a
            href={directions}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Get directions to ${name} (opens in a new tab)`}
            className={buttonClass({ size: 'sm' })}
          >
            <Navigation className="size-3.5" aria-hidden />
            Directions
          </a>
        )}
        {source && (
          <a
            href={source}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`${name} on OpenStreetMap (opens in a new tab)`}
            title="Open the original listing on OpenStreetMap"
            className={cn(buttonClass({ variant: 'ghost', size: 'sm' }), 'w-11 px-0 md:w-9')}
          >
            <ExternalLink className="size-3.5" aria-hidden />
          </a>
        )}
      </div>
    </article>
  )
}

interface DetailProps {
  icon: typeof MapPin
  label: string
  children: string
}

function Detail({ icon: Icon, label, children }: DetailProps) {
  return (
    <div className="flex items-start gap-2">
      <dt>
        <Icon className="mt-0.5 size-3.5 text-muted" aria-hidden />
        <span className="sr-only">{label}</span>
      </dt>
      <dd className="line-clamp-2 min-w-0 break-words" title={children}>
        {children}
      </dd>
    </div>
  )
}
