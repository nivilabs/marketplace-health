// Browser-local only, per CLAUDE.md: "Recent picks and settings live only
// in browser local storage." Grows as more screens are built; the
// "Clear my data" menu item just needs to clear this one key.

export interface NamedPick {
  name: string
  // NPI (doctors) or RxCUI (medicines) from CMS autocomplete. Optional for
  // backward-compat with picks saved before autocomplete existed.
  code?: string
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

export interface Preferences {
  profile: "low" | "medium" | "high" | "custom"
  copay: number
  deductible: number
  oopMax: number
  copayStrict: boolean
  deductibleStrict: boolean
  oopMaxStrict: boolean
  careLevel: "low" | "medium" | "high"
  weights: { cost: number; sliderFit: number; niceToHave: number; quality: number }
  // Hard-filter results to plans that cover everyone's doctors / medicines.
  matchDoctors?: boolean
  matchMedicines?: boolean
  // Metal levels to include (exact CMS values). Empty/undefined = all.
  metalLevels?: string[]
}

export interface Household {
  zip?: string
  monthlyTaxCredit?: number
  // "73"/"87"/"94" (AV-level Silver variants), "limited"/"zero" (AI/AN),
  // "none" (not eligible), or "unsure" (don't apply any CSR adjustment).
  csrLevel?: "73" | "87" | "94" | "limited" | "zero" | "none" | "unsure"
  useLessThanFull?: boolean
  creditToUse?: number
  people?: Person[]
  everyoneOnApplication?: boolean
  preferences?: Preferences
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

// "Parent 1, Parent 2, Child 1..." per CLAUDE.md's no-names labeling rule.
export function personLabel(people: Person[], person: Person): string {
  const sameRole = people.filter((p) => p.role === person.role)
  const index = sameRole.findIndex((p) => p.id === person.id)
  return person.role === "parent" ? `Parent ${index + 1}` : `Child ${index + 1}`
}
