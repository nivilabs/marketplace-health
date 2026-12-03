// Not a secret — the backend has no auth, this is just where the public
// API lives. Override locally with VITE_API_BASE_URL to point at a
// backend running on localhost during development.
export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  "https://planfinder-api.icyfield-2a04cd4a.eastus.azurecontainerapps.io"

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
