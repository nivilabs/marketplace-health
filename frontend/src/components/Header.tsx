import { Link } from "react-router-dom"
import nivilabsLogo from "../assets/brand/nivilabs-logo-badge.svg"
import ClearDataButton from "./ClearDataButton"
import HamburgerMenu from "./HamburgerMenu"
import ServerStatus from "./ServerStatus"
import ThemeToggle from "./ThemeToggle"

export default function Header() {
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-surface">
      <div className="mx-auto flex max-w-2xl items-center justify-between px-4 py-4">
        <Link to="/" className="flex items-baseline gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-accent" aria-hidden="true" />
          <span className="font-display text-lg font-semibold text-ink">Marketplace Health</span>
          <span className="hidden text-sm text-ink-muted sm:inline">Plan Finder</span>
        </Link>

        <div className="flex items-center gap-2">
          <ServerStatus />
          <ClearDataButton />
          <ThemeToggle />
          <HamburgerMenu />
        </div>
      </div>
      <div className="mx-auto flex max-w-2xl items-center gap-1.5 px-4 pb-2 text-xs text-ink-muted">
        <span>Powered by</span>
        <a
          href="https://nivilabs.ai"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center hover:opacity-80"
        >
          <img src={nivilabsLogo} alt="Nivi Labs" className="h-4 w-auto rounded-sm" />
        </a>
      </div>
    </header>
  )
}
