import { LoaderCircle, LocateFixed, MapPin, Pencil } from 'lucide-react'
import { Logo } from '@/components/layout/Logo'
import { Button } from '@/components/ui/Button'
import type { Discovery } from '@/hooks/useDiscovery'

interface Props {
  discovery: Discovery
  onChangeLocation: () => void
}

export function Header({ discovery, onChangeLocation }: Props) {
  const { location, locationStatus } = discovery
  const isDetecting = locationStatus === 'detecting'

  return (
    <header className="border-b border-line bg-surface">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5 md:px-6">
        <Logo />
        <p className="hidden border-l border-line pl-4 text-sm text-muted lg:block">
          Find what you need, nearby.
        </p>
        <div className="ml-auto flex min-w-0 items-center gap-2">
          <p
            className="hidden max-w-72 min-w-0 items-center gap-1.5 text-sm md:flex"
            title={location?.detail ?? undefined}
          >
            <MapPin className="size-4 shrink-0 text-leaf" aria-hidden />
            <span className="sr-only">Selected location: </span>
            <span className={location ? 'truncate font-semibold' : 'text-muted'}>
              {location?.label ?? 'No location selected'}
            </span>
          </p>
          <Button size="sm" onClick={onChangeLocation} aria-label="Change location">
            <Pencil className="size-3.5" aria-hidden />
            <span className="max-w-24 truncate md:hidden">{location?.label ?? 'Set location'}</span>
            <span className="hidden md:inline">Change</span>
          </Button>
          <Button
            size="sm"
            variant="soft"
            onClick={() => void discovery.detectLocation()}
            disabled={isDetecting}
            aria-label="Use my location"
          >
            {isDetecting ? (
              <LoaderCircle className="size-4 animate-spin" aria-hidden />
            ) : (
              <LocateFixed className="size-4" aria-hidden />
            )}
            <span className="hidden sm:inline">{isDetecting ? 'Locating…' : 'Use my location'}</span>
          </Button>
        </div>
      </div>
    </header>
  )
}
