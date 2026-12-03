import { useEffect, useRef, useState, type ReactNode } from "react"

// Click-to-toggle (not hover-only) so it works on touch devices too, same
// pattern as HamburgerMenu's dropdown.
export default function HelpTip({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    document.addEventListener("mousedown", onClickOutside)
    return () => document.removeEventListener("mousedown", onClickOutside)
  }, [])

  return (
    <span ref={containerRef} className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-label={label}
        aria-expanded={open}
        className="flex h-5 w-5 items-center justify-center rounded-full border border-line bg-surface text-xs font-semibold text-ink-muted hover:text-ink"
      >
        ?
      </button>

      {open && (
        <div
          role="tooltip"
          className="absolute left-0 top-full z-50 mt-2 w-72 rounded-md border border-line bg-surface p-3 text-sm text-ink shadow-lg"
        >
          {children}
        </div>
      )}
    </span>
  )
}
