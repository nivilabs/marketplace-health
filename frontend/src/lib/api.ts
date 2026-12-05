// Not a secret — the backend has no auth, this is just where the public
// API lives. Override locally with VITE_API_BASE_URL to point at a
// backend running on localhost during development.
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  "https://planfinder-api.icyfield-2a04cd4a.eastus.azurecontainerapps.io"

/** Ping the backend's /health endpoint. Returns true if it answers OK. */
export async function checkHealth(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE_URL}/health`, {
      signal: AbortSignal.timeout(5000),
    })
    return res.ok
  } catch {
    return false
  }
}

export interface VersionInfo {
  version: string
  build_date: string
}

export async function fetchVersion(): Promise<VersionInfo> {
  const response = await fetch(`${API_BASE_URL}/version`)
  if (!response.ok) throw new Error(`/version returned ${response.status}`)
  return response.json()
}

export interface StartLinks {
  medicare: string
  medicaid: string
  state_marketplace: { name: string; url: string } | null
}

export interface County {
  name: string
  fips: string
}

export interface StartResponse {
  zip: string
  state: string
  state_name: string
  uses_healthcare_gov: boolean
  launched: boolean
  counties: County[]
  links: StartLinks
}

export type StartResult =
  | { ok: true; data: StartResponse }
  | { ok: false; reason: "invalid-zip" }
  | { ok: false; reason: "network" }

export async function fetchStart(zip: string): Promise<StartResult> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/v1/start?zip=${encodeURIComponent(zip)}`)
  } catch {
    return { ok: false, reason: "network" }
  }
  if (response.status === 404 || response.status === 422) {
    return { ok: false, reason: "invalid-zip" }
  }
  if (!response.ok) {
    return { ok: false, reason: "network" }
  }
  return { ok: true, data: await response.json() }
}

export interface LinksInfo {
  medicare: string
  medicaid: string
}

export async function fetchLinks(): Promise<LinksInfo> {
  const response = await fetch(`${API_BASE_URL}/v1/links`)
  if (!response.ok) throw new Error(`/v1/links returned ${response.status}`)
  return response.json()
}

export interface SliderConfig {
  min: number
  max: number
  step: number
}

export interface Weights {
  cost: number
  sliderFit: number
  niceToHave: number
  quality: number
}

export interface ProfilePreset {
  id: "low" | "medium" | "high"
  label: string
  blurb: string
  targets: { copay: number; deductible: number; oopMax: number }
  weights: Weights
}

export interface CareLevel {
  id: "low" | "medium" | "high"
  label: string
  blurb: string
}

export interface ProfilesInfo {
  sliders: { copay: SliderConfig; deductible: SliderConfig; oopMax: SliderConfig }
  profiles: ProfilePreset[]
  careLevels: CareLevel[]
}

export async function fetchProfiles(): Promise<ProfilesInfo> {
  const response = await fetch(`${API_BASE_URL}/v1/profiles`)
  if (!response.ok) throw new Error(`/v1/profiles returned ${response.status}`)
  return response.json()
}

export interface DoctorResult {
  npi: string
  name: string
  specialty?: string
}

export interface MedicineResult {
  rxcui: string
  name: string
  strength?: string
  route?: string
}

export interface PlanOut {
  plan_id: string
  name: string
  issuer_id: string
  issuer_name: string | null
  metal: string
  plan_type: string | null
  monthly_premium: number
  monthly_premium_full: number
  yearly_cost: number
  deductible: number | null
  // Set only when this plan tracks drug cost-sharing separately from medical
  // and the figure differs — see backend ranking.ScoredPlan.
  drug_deductible: number | null
  moop: number | null
  moop_family: number | null
  hsa_eligible: string | null
  score: number
  brochure_url: string | null
  benefits_url: string | null
  formulary_url: string | null
  network_url: string | null
  doctor_coverage: Record<string, string>
  drug_coverage: Record<string, string>
}

export interface CodedPick {
  code: string
  name: string
}

export interface Top3Pick {
  pick: "best_match" | "lowest_cost" | "best_protection"
  reason: string
  plan: PlanOut
}

export interface RecommendResponse {
  rating_area: string
  county: string
  state: string
  monthly_aptc: number
  priced: number
  removed: number
  removed_coverage: number
  enroll_url: string
  doctors: CodedPick[]
  medicines: CodedPick[]
  top3: Top3Pick[]
  top10: PlanOut[]
  all_plans: PlanOut[]
}

export interface RecommendRequest {
  zip: string
  monthly_aptc: number
  members: { age: number; tobacco: boolean }[]
  deductible_target?: number
  oop_max_target?: number
  deductible_strict?: boolean
  oop_max_strict?: boolean
  care_level?: string
  metal_levels?: string[]
  csr_level?: string | null
  weights?: { cost: number; sliderFit: number; niceToHave: number; quality: number }
  doctors?: CodedPick[]
  medicines?: CodedPick[]
  match_doctors?: boolean
  match_medicines?: boolean
}

export type RecommendResult =
  | { ok: true; data: RecommendResponse }
  | { ok: false; status: number; message: string }

export async function fetchRecommend(body: RecommendRequest): Promise<RecommendResult> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/v1/plans/recommend`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    })
  } catch {
    return { ok: false, status: 0, message: "We couldn't reach the server. Please try again." }
  }
  if (!response.ok) {
    let detail = "Something went wrong."
    try {
      detail = (await response.json()).detail ?? detail
    } catch {
      /* ignore */
    }
    return { ok: false, status: response.status, message: detail }
  }
  return { ok: true, data: await response.json() }
}

export interface BenefitRow {
  name: string
  label: string
}

export interface PlanCompare {
  plan_id: string
  standard_component_id: string
  name: string
  issuer_name: string | null
  metal: string
  plan_type: string | null
  deductible: number | null
  drug_deductible: number | null
  moop: number | null
  moop_family: number | null
  cells: Record<string, string>
}

export interface CompareResponse {
  benefits: BenefitRow[]
  plans: PlanCompare[]
}

export type CompareResult =
  | { ok: true; data: CompareResponse }
  | { ok: false; status: number; message: string }

export async function fetchCompare(planIds: string[], state: string): Promise<CompareResult> {
  let response: Response
  try {
    response = await fetch(`${API_BASE_URL}/v1/plans/compare`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan_ids: planIds, state }),
    })
  } catch {
    return { ok: false, status: 0, message: "We couldn't reach the server. Please try again." }
  }
  if (!response.ok) {
    let detail = "Something went wrong."
    try {
      detail = (await response.json()).detail ?? detail
    } catch {
      /* ignore */
    }
    return { ok: false, status: response.status, message: detail }
  }
  return { ok: true, data: await response.json() }
}

export async function fetchDoctors(q: string, zip: string): Promise<DoctorResult[]> {
  const url = `${API_BASE_URL}/v1/doctors?q=${encodeURIComponent(q)}&zip=${encodeURIComponent(zip)}`
  const response = await fetch(url)
  if (!response.ok) throw new Error(`/v1/doctors returned ${response.status}`)
  return response.json()
}

export async function fetchMedicines(q: string): Promise<MedicineResult[]> {
  const response = await fetch(`${API_BASE_URL}/v1/medicines?q=${encodeURIComponent(q)}`)
  if (!response.ok) throw new Error(`/v1/medicines returned ${response.status}`)
  return response.json()
}
