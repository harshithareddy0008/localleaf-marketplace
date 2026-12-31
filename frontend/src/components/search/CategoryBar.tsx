import type { Discovery } from '@/hooks/useDiscovery'
import { QUICK_CATEGORIES } from '@/lib/categories'
import { cn } from '@/lib/format'

export function CategoryBar({ discovery }: { discovery: Discovery }) {
  return (
    <nav aria-label="Quick categories" className="border-b border-line bg-surface">
      <ul className="flex gap-2 overflow-x-auto px-4 pt-1 pb-3 [scrollbar-width:none] md:px-6">
        {QUICK_CATEGORIES.map(({ label, icon: Icon }) => {
          const isActive = discovery.request?.query === label
          return (
            <li key={label} className="shrink-0">
              <button
                type="button"
                aria-pressed={isActive}
                onClick={() => discovery.searchCategory(label)}
                className={cn(
                  'inline-flex h-11 items-center gap-2 rounded-full border px-4 text-sm font-medium transition-colors md:h-9 md:px-3.5',
                  isActive
                    ? 'border-leaf bg-leaf-soft text-leaf-dark'
                    : 'border-line bg-surface text-ink hover:border-leaf hover:text-leaf-dark',
                )}
              >
                <Icon className="size-4 text-leaf" aria-hidden />
                {label}
              </button>
            </li>
          )
        })}
      </ul>
    </nav>
  )
}
