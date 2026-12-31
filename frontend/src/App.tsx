import { List, Map as MapIcon } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { type SortOrder, ResultsPanel } from '@/components/business/ResultsPanel'
import { Header } from '@/components/layout/Header'
import type { MapFocus } from '@/components/map/BusinessMap'
import { CategoryBar } from '@/components/search/CategoryBar'
import { LocationDialog } from '@/components/search/LocationChoices'
import { SearchPanel } from '@/components/search/SearchPanel'
import { useDiscovery } from '@/hooks/useDiscovery'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import { businessName, cn } from '@/lib/format'

const BusinessMap = lazy(() => import('@/components/map/BusinessMap'))

export function App() {
  const discovery = useDiscovery()
  const { request, search, location, radius } = discovery
  const isWide = useMediaQuery('(min-width: 768px)')
  const locationInput = useRef<HTMLInputElement>(null)
  const resultsPane = useRef<HTMLDivElement>(null)
  const main = useRef<HTMLElement>(null)

  const [mobileView, setMobileView] = useState<'list' | 'map'>('list')
  const [categoryFilter, setCategoryFilter] = useState<string | null>(null)
  const [sort, setSort] = useState<SortOrder>('distance')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [focus, setFocus] = useState<MapFocus | null>(null)

  useEffect(() => {
    // Bring the whole map into view, including its attribution.
    if (!isWide && mobileView === 'map') main.current?.scrollIntoView()
  }, [isWide, mobileView])

  const results = search.data?.results ?? []
  // A filter or selection from an earlier search has no effect on new results.
  const category = search.data?.categories.some(({ key }) => key === categoryFilter)
    ? categoryFilter
    : null
  const businesses = results.filter((item) => !category || item.category.key === category)
  if (sort === 'name') {
    businesses.sort((a, b) => businessName(a).localeCompare(businessName(b)))
  }

  const searchKey = JSON.stringify([
    location?.latitude,
    location?.longitude,
    request?.query,
    radius,
    search.data?.results.length,
  ])

  function focusOnMap(id: string) {
    setSelectedId(id)
    setFocus((previous) => ({ id, request: (previous?.request ?? 0) + 1 }))
  }

  function selectFromMap(id: string) {
    setSelectedId(id)
    resultsPane.current
      ?.querySelector(`[data-business="${CSS.escape(id)}"]`)
      ?.scrollIntoView({ block: 'nearest' })
  }

  function changeLocation() {
    locationInput.current?.scrollIntoView({ block: 'center' })
    locationInput.current?.focus()
  }

  return (
    <div className="flex min-h-dvh flex-col md:h-dvh">
      <h1 className="sr-only">LocalLeaf – find local businesses nearby</h1>
      <Header discovery={discovery} onChangeLocation={changeLocation} />
      <SearchPanel discovery={discovery} locationInputRef={locationInput} />
      <CategoryBar discovery={discovery} />

      {!isWide && (
        <div className="sticky top-0 z-20 flex h-17 items-center border-b border-line bg-canvas px-4">
          <div role="group" aria-label="View" className="grid w-full grid-cols-2 rounded-xl bg-line p-1">
            {(['list', 'map'] as const).map((view) => {
              const Icon = view === 'list' ? List : MapIcon
              return (
                <button
                  key={view}
                  type="button"
                  aria-pressed={mobileView === view}
                  onClick={() => setMobileView(view)}
                  className={cn(
                    'flex h-11 items-center justify-center gap-2 rounded-lg text-sm font-semibold',
                    mobileView === view ? 'bg-surface text-leaf-dark shadow-card' : 'text-ink',
                  )}
                >
                  <Icon className="size-4" aria-hidden />
                  {view === 'list' ? 'List' : 'Map'}
                </button>
              )
            })}
          </div>
        </div>
      )}

      <main ref={main} className="flex flex-1 scroll-mt-17 md:min-h-0">
        {(isWide || mobileView === 'list') && (
          <div
            ref={resultsPane}
            className="w-full min-w-0 p-4 md:w-[22rem] md:shrink-0 md:overflow-y-auto md:border-r md:border-line lg:w-[27rem] xl:w-[31rem] xl:px-6"
          >
            <ResultsPanel
              discovery={discovery}
              businesses={businesses}
              selectedId={selectedId}
              category={category}
              sort={sort}
              onCategory={setCategoryFilter}
              onSort={setSort}
              onSelect={focusOnMap}
              onViewOnMap={(id) => {
                focusOnMap(id)
                setMobileView('map')
              }}
              onChangeLocation={changeLocation}
            />
          </div>
        )}
        {(isWide || mobileView === 'map') && (
          <div className="h-[calc(100dvh-4.25rem)] min-w-0 flex-1 md:h-auto">
            <Suspense fallback={<div className="h-full animate-pulse bg-line" />}>
              <BusinessMap
                center={location}
                centerLabel={location?.label ?? ''}
                radius={radius}
                businesses={businesses}
                searchKey={searchKey}
                selectedId={selectedId}
                focus={focus}
                onSelect={selectFromMap}
              />
            </Suspense>
          </div>
        )}
      </main>

      <footer className="flex flex-wrap justify-between gap-x-4 gap-y-1 border-t border-line bg-surface px-4 py-2 text-xs text-muted md:px-6">
        <p>
          Business and map data ©{' '}
          <FooterLink href="https://www.openstreetmap.org/copyright">
            OpenStreetMap contributors
          </FooterLink>
        </p>
        <FooterLink href="https://www.openstreetmap.org/fixthemap">Report a map issue</FooterLink>
      </footer>
      <LocationDialog discovery={discovery} />
    </div>
  )
}

function FooterLink({ href, children }: { href: string; children: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="underline hover:text-ink">
      {children}
    </a>
  )
}
