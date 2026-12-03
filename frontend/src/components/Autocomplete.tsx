import { useEffect, useRef, useState } from "react"

// Debounced typeahead. Per design.md: waits 300ms after typing stops and needs
// 3+ letters before querying CMS. Generic over the result type.
const DEBOUNCE_MS = 300
const MIN_CHARS = 3

interface AutocompleteProps<T> {
  id: string
  placeholder: string
  disabled?: boolean
  disabledNote?: string
  search: (q: string) => Promise<T[]>
  getLabel: (item: T) => string
  getSublabel?: (item: T) => string | undefined
  onPick: (item: T) => void
}

export default function Autocomplete<T>({
  id,
  placeholder,
  disabled,
  disabledNote,
  search,
  getLabel,
  getSublabel,
  onPick,
}: AutocompleteProps<T>) {
  const [query, setQuery] = useState("")
  const [results, setResults] = useState<T[]>([])
  const [open, setOpen] = useState(false)
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "empty">("idle")
  const containerRef = useRef<HTMLDivElement>(null)
  // Guards against a slow earlier request overwriting a newer one's results.
  const latest = useRef(0)

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener("mousedown", onClickOutside)
    return () => document.removeEventListener("mousedown", onClickOutside)
  }, [])

  useEffect(() => {
    const q = query.trim()
    if (q.length < MIN_CHARS) {
      setResults([])
      setStatus("idle")
      return
    }
    const seq = ++latest.current
    setStatus("loading")
    const timer = setTimeout(async () => {
      try {
        const items = await search(q)
        if (seq !== latest.current) return // a newer query superseded this one
        setResults(items)
        setStatus(items.length ? "idle" : "empty")
        setOpen(true)
      } catch {
        if (seq !== latest.current) return
        setStatus("error")
        setResults([])
        setOpen(true)
      }
    }, DEBOUNCE_MS)
    return () => clearTimeout(timer)
  }, [query, search])

  function pick(item: T) {
    onPick(item)
    setQuery("")
    setResults([])
    setStatus("idle")
    setOpen(false)
  }

  return (
    <div ref={containerRef} className="relative">
      <input
        id={id}
        value={query}
        disabled={disabled}
        onChange={(e) => setQuery(e.target.value)}
        onFocus={() => results.length && setOpen(true)}
        placeholder={disabled ? (disabledNote ?? placeholder) : placeholder}
        className="w-full rounded-md border border-line bg-surface px-3 py-2 text-ink disabled:opacity-60"
      />

      {open && !disabled && (
        <div className="absolute z-40 mt-1 max-h-64 w-full overflow-y-auto rounded-md border border-line bg-surface shadow-lg">
          {status === "loading" && <p className="px-3 py-2 text-sm text-ink-muted">Searching…</p>}
          {status === "error" && (
            <p className="px-3 py-2 text-sm text-ink-muted">Search is unavailable right now.</p>
          )}
          {status === "empty" && <p className="px-3 py-2 text-sm text-ink-muted">No matches.</p>}
          {results.map((item, i) => {
            const sub = getSublabel?.(item)
            return (
              <button
                key={i}
                type="button"
                onClick={() => pick(item)}
                className="block w-full px-3 py-2 text-left text-sm hover:bg-accent-soft"
              >
                <span className="block text-ink">{getLabel(item)}</span>
                {sub && <span className="block text-xs text-ink-muted">{sub}</span>}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
