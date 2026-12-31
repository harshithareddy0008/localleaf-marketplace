import { MapPin, X } from 'lucide-react'
import { Dialog } from 'radix-ui'
import type { Discovery } from '@/hooks/useDiscovery'
import type { LocationCandidate } from '@/types/api'

interface ListProps {
  candidates: LocationCandidate[]
  onChoose: (candidate: LocationCandidate) => void
}

export function LocationList({ candidates, onChoose }: ListProps) {
  return (
    <ul className="space-y-2">
      {candidates.map((candidate) => {
        const area = candidate.display_name.split(',').slice(1).join(',').trim()
        return (
          <li key={candidate.id}>
            <button
              type="button"
              onClick={() => onChoose(candidate)}
              className="flex w-full items-start gap-3 rounded-xl border border-line bg-surface p-3 text-left transition-colors hover:border-leaf hover:bg-canvas"
            >
              <MapPin className="mt-0.5 size-4 shrink-0 text-leaf" aria-hidden />
              <span className="min-w-0">
                <span className="block text-sm font-semibold">
                  {candidate.name}
                  <span className="ml-2 font-normal text-muted">
                    {candidate.type.replaceAll('_', ' ')}
                  </span>
                </span>
                {area && <span className="mt-0.5 block text-[13px] text-muted">{area}</span>}
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

/** Asks which place was meant when typed text matches several. */
export function LocationDialog({ discovery }: { discovery: Discovery }) {
  const { choice } = discovery
  return (
    <Dialog.Root
      open={choice !== null}
      onOpenChange={(isOpen) => {
        if (!isOpen) discovery.dismissChoice()
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[1100] bg-ink/40" />
        <Dialog.Content className="fixed top-1/2 left-1/2 z-[1100] flex max-h-[85dvh] w-[calc(100%-2rem)] max-w-lg -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl bg-surface p-5 shadow-raised">
          <div className="flex items-start justify-between gap-4 pb-4">
            <div>
              <Dialog.Title className="text-lg font-bold">Which location?</Dialog.Title>
              <Dialog.Description className="mt-1 text-sm text-muted">
                Several places match “{choice?.text}”.
              </Dialog.Description>
            </div>
            <Dialog.Close
              aria-label="Close"
              className="-mt-2 -mr-2 grid size-11 shrink-0 place-items-center rounded-lg text-muted hover:text-ink"
            >
              <X className="size-5" aria-hidden />
            </Dialog.Close>
          </div>
          <div className="-m-1 overflow-y-auto p-1">
            <LocationList
              candidates={choice?.candidates ?? []}
              onChoose={discovery.chooseLocation}
            />
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
