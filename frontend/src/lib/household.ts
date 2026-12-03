// Browser-local only, per CLAUDE.md: "Recent picks and settings live only
// in browser local storage." Grows as more screens are built; the
// "Clear my data" menu item just needs to clear this one key.

export interface NamedPick {
  name: string
  mustKeep: boolean
}

export interface Person {
  id: string
  role: "parent" | "child"
  age?: number
  tobacco?: boolean
  doctors: NamedPick[]
  medicines: NamedPick[]
}

export interface Household {
  zip?: string
  monthlyTaxCredit?: number
  csr?: "yes" | "no" | "unsure"
  useLessThanFull?: boolean
  creditToUse?: number
  people?: Person[]
  everyoneOnApplication?: boolean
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
