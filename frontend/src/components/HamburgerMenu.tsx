import { useEffect, useRef, useState } from "react"
import { Link } from "react-router-dom"

// The dropdown shape is here so more items (language switch, etc.) can be
// added later without restructuring. Lives inside Header.tsx, grouped with
// ThemeToggle. "Clear my data" lives as its own standalone button next to
// this menu, not inside it — it's a privacy-critical action the design.md
// hard rules call out, so it shouldn't be hidden a tap deep.
export default function HamburgerMenu() {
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
    <div ref={containerRef} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-label="Menu"
        aria-expanded={open}
        className="flex h-10 w-10 items-center justify-center rounded-md border border-line bg-surface text-ink-muted shadow-sm hover:text-ink"
      >
        <svg width="18" height="14" viewBox="0 0 18 14" fill="none" aria-hidden="true">
          <path d="M0 1H18" stroke="currentColor" strokeWidth="2" />
          <path d="M0 7H18" stroke="currentColor" strokeWidth="2" />
          <path d="M0 13H18" stroke="currentColor" strokeWidth="2" />
        </svg>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute right-0 z-50 mt-2 w-48 overflow-hidden rounded-md border border-line bg-surface shadow-lg"
        >
          <Link
            to="/about"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="block px-4 py-2 text-sm text-ink hover:bg-accent-soft"
          >
            About
          </Link>
        </div>
      )}
    </div>
  )
}
