export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <img src="/favicon.svg" alt="" width={34} height={34} />
      <span className="text-xl font-bold tracking-tight text-ink">
        Local<span className="text-leaf">Leaf</span>
      </span>
    </span>
  )
}
