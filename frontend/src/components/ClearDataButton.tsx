import { useNavigate } from "react-router-dom"
import { clearHousehold } from "../lib/household"

// Standalone, not tucked in the hamburger menu — "no personal data on the
// server, clear-my-data always available" is a design.md hard rule, so this
// stays one visible tap/click away rather than a menu item deep.
export default function ClearDataButton() {
  const navigate = useNavigate()

  function handleClearData() {
    if (!window.confirm("Clear everything you've entered on this device? This can't be undone.")) {
      return
    }
    clearHousehold()
    navigate("/")
    // Full reload so every screen's in-memory state (not just storage)
    // resets cleanly, rather than trying to sync it across components.
    window.location.reload()
  }

  return (
    <button
      onClick={handleClearData}
      className="whitespace-nowrap rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium text-ink-muted shadow-sm hover:text-ink"
    >
      <span className="sm:hidden">Clear data</span>
      <span className="hidden sm:inline">Clear my data</span>
    </button>
  )
}
