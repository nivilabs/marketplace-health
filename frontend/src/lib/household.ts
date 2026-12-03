// Browser-local only, per CLAUDE.md: "Recent picks and settings live only
// in browser local storage." Grows as more screens are built; a future
// "Clear my data" button just needs to clear this one key.
export interface Household {
  zip?: string
  monthlyTaxCredit?: number
  csr?: "yes" | "no" | "unsure"
  useLessThanFull?: boolean
  creditToUse?: number
}

const STORAGE_KEY = "mhph.household"

export function loadHousehold(): Household {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    return raw ? JSON.parse(raw) : {}
  } catch {
    return {}
  }
}

export function saveHousehold(patch: Partial<Household>): Household {
  const next = { ...loadHousehold(), ...patch }
  localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
  return next
}

export function clearHousehold(): void {
  localStorage.removeItem(STORAGE_KEY)
}
