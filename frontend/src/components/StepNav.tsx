import { Link, useLocation } from "react-router-dom"

// Left-rail navigation. Answers persist in localStorage, so jumping between
// built steps is safe. Results is shown but disabled until it's built.
const STEPS = [
  { path: "/", label: "Start" },
  { path: "/tax-credit", label: "Tax credit" },
  { path: "/family", label: "Family" },
  { path: "/preferences", label: "Preferences" },
  { path: "/results", label: "Results" },
]

export default function StepNav() {
  const { pathname } = useLocation()

  return (
    <nav
      aria-label="Steps"
      // Sticky + its own scroll region: without this, the nav was a normal
      // block in the page's flex row, so on a long screen (e.g. Results
      // with "show all" plans) the whole page scrolled together and the
      // nav disappeared upward with it. top-[var(--header-h)] clears the
      // sticky header's actual (measured, not assumed) height — see
      // Header.tsx; max-h/overflow-y-auto lets the nav scroll on its own if
      // it ever grows past the viewport, instead of pushing the page.
      className="sticky top-[var(--header-h)] hidden h-[calc(100vh-var(--header-h))] w-52 shrink-0 self-start overflow-y-auto border-r border-line bg-surface p-4 md:block"
    >
      <ol className="space-y-1">
        {STEPS.map((s, i) => {
          const active = s.path === pathname
          return (
            <li key={s.path}>
              <Link
                to={s.path}
                aria-current={active ? "step" : undefined}
                className={`flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors ${
                  active
                    ? "bg-accent-soft font-medium text-ink"
                    : "text-ink-muted hover:bg-accent-soft hover:text-ink"
                }`}
              >
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs ${
                    active ? "bg-accent text-accent-ink" : "border border-line"
                  }`}
                >
                  {i + 1}
                </span>
                {s.label}
              </Link>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}
