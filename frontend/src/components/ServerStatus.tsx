import { useEffect, useState } from "react"
import { API_BASE_URL, checkHealth } from "../lib/api"

type Status = "checking" | "online" | "offline"

const DOT: Record<Status, string> = {
  checking: "bg-amber-400",
  online: "bg-emerald-500",
  offline: "bg-red-500",
}
const LABEL: Record<Status, string> = {
  checking: "Checking…",
  online: "Server online",
  offline: "Server offline",
}

/** Small live indicator of backend connectivity. Re-checks every 30s. */
export default function ServerStatus() {
  const [status, setStatus] = useState<Status>("checking")

  useEffect(() => {
    let active = true
    const ping = async () => {
      const ok = await checkHealth()
      if (active) setStatus(ok ? "online" : "offline")
    }
    ping()
    const id = setInterval(ping, 30_000)
    return () => {
      active = false
      clearInterval(id)
    }
  }, [])

  return (
    <span
      // Matches ClearDataButton's pill (same border/bg/shadow/padding/
      // font-size/weight) so the two header controls read as one family
      // instead of two different sizes/fonts sitting side by side.
      className="flex items-center gap-1.5 whitespace-nowrap rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium text-ink-muted shadow-sm"
      title={`${LABEL[status]} · ${API_BASE_URL}`}
    >
      <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[status]}`} aria-hidden="true" />
      <span className="hidden sm:inline">{LABEL[status]}</span>
    </span>
  )
}
