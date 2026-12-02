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
