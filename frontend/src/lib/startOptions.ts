// Client-side placeholder for ZIP -> state/marketplace routing.
// Approximate USPS ZIP3-prefix ranges, good enough to route a user to the
// right place on screen 1. The real backend GET /v1/start (CLAUDE.md) will
// replace this with CMS's authoritative /counties/by/zip/{zip} lookup.

interface StateZipRange {
  state: string
  ranges: [number, number][]
}

const STATE_ZIP_RANGES: StateZipRange[] = [
  { state: "AL", ranges: [[350, 369]] },
  { state: "AK", ranges: [[995, 999]] },
  { state: "AZ", ranges: [[850, 865]] },
  { state: "AR", ranges: [[716, 729]] },
  { state: "CA", ranges: [[900, 961]] },
  { state: "CO", ranges: [[800, 816]] },
  { state: "CT", ranges: [[60, 69]] },
  { state: "DE", ranges: [[197, 199]] },
  { state: "DC", ranges: [[200, 205]] },
  { state: "FL", ranges: [[320, 349]] },
  { state: "GA", ranges: [[300, 319], [398, 399]] },
  { state: "HI", ranges: [[967, 968]] },
  { state: "ID", ranges: [[832, 838]] },
  { state: "IL", ranges: [[600, 629]] },
  { state: "IN", ranges: [[460, 479]] },
  { state: "IA", ranges: [[500, 528]] },
  { state: "KS", ranges: [[660, 679]] },
  { state: "KY", ranges: [[400, 427]] },
  { state: "LA", ranges: [[700, 714]] },
  { state: "ME", ranges: [[39, 49]] },
  { state: "MD", ranges: [[206, 219]] },
  { state: "MA", ranges: [[10, 27], [55, 55]] },
  { state: "MI", ranges: [[480, 499]] },
  { state: "MN", ranges: [[550, 567]] },
  { state: "MS", ranges: [[386, 397]] },
  { state: "MO", ranges: [[630, 658]] },
  { state: "MT", ranges: [[590, 599]] },
  { state: "NE", ranges: [[680, 693]] },
  { state: "NV", ranges: [[889, 898]] },
  { state: "NH", ranges: [[30, 38]] },
  { state: "NJ", ranges: [[70, 89]] },
  { state: "NM", ranges: [[870, 884]] },
  { state: "NY", ranges: [[100, 149]] },
  { state: "NC", ranges: [[270, 289]] },
  { state: "ND", ranges: [[580, 588]] },
  { state: "OH", ranges: [[430, 459]] },
  { state: "OK", ranges: [[730, 749]] },
  { state: "OR", ranges: [[970, 979]] },
  { state: "PA", ranges: [[150, 196]] },
  { state: "RI", ranges: [[28, 29]] },
  { state: "SC", ranges: [[290, 299]] },
  { state: "SD", ranges: [[570, 577]] },
  { state: "TN", ranges: [[370, 385]] },
  { state: "TX", ranges: [[750, 799], [885, 885]] },
  { state: "UT", ranges: [[840, 847]] },
  { state: "VT", ranges: [[50, 59]] },
  { state: "VA", ranges: [[220, 246]] },
  { state: "WA", ranges: [[980, 994]] },
  { state: "WV", ranges: [[247, 268]] },
  { state: "WI", ranges: [[530, 549]] },
  { state: "WY", ranges: [[820, 831]] },
]

// States (plus DC) that run their own ACA exchange instead of HealthCare.gov.
const STATE_MARKETPLACES: Record<string, { name: string; url: string }> = {
  CA: { name: "Covered California", url: "https://www.coveredca.com" },
  CO: { name: "Connect for Health Colorado", url: "https://connectforhealthco.com" },
  CT: { name: "Access Health CT", url: "https://www.accesshealthct.com" },
  DC: { name: "DC Health Link", url: "https://www.dchealthlink.com" },
  ID: { name: "Your Health Idaho", url: "https://www.yourhealthidaho.org" },
  KY: { name: "kynect", url: "https://kynect.ky.gov" },
  ME: { name: "CoverME.gov", url: "https://www.coverme.gov" },
  MD: { name: "Maryland Health Connection", url: "https://www.marylandhealthconnection.gov" },
  MA: { name: "Massachusetts Health Connector", url: "https://www.mahealthconnector.org" },
  MN: { name: "MNsure", url: "https://www.mnsure.org" },
  NV: { name: "Nevada Health Link", url: "https://www.nevadahealthlink.com" },
  NJ: { name: "Get Covered NJ", url: "https://www.nj.gov/getcoverednj" },
  NM: { name: "beWellnm", url: "https://www.bewellnm.com" },
  NY: { name: "NY State of Health", url: "https://nystateofhealth.ny.gov" },
  PA: { name: "Pennie", url: "https://www.pennie.com" },
  RI: { name: "HealthSource RI", url: "https://healthsourceri.com" },
  VT: { name: "Vermont Health Connect", url: "https://portal.healthconnect.vermont.gov" },
  VA: { name: "Virginia's Insurance Marketplace", url: "https://www.marketplace.virginia.gov" },
  WA: { name: "Washington Healthplanfinder", url: "https://www.wahealthplanfinder.org" },
}

const STATE_NAMES: Record<string, string> = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California",
  CO: "Colorado", CT: "Connecticut", DE: "Delaware", DC: "District of Columbia",
  FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois",
  IN: "Indiana", IA: "Iowa", KS: "Kansas", KY: "Kentucky", LA: "Louisiana",
  ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan",
  MN: "Minnesota", MS: "Mississippi", MO: "Missouri", MT: "Montana",
  NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey",
  NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota",
  OH: "Ohio", OK: "Oklahoma", OR: "Oregon", PA: "Pennsylvania",
  RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota",
  TN: "Tennessee", TX: "Texas", UT: "Utah", VT: "Vermont", VA: "Virginia",
  WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
}

export function stateForZip(zip: string): string | null {
  const prefix = Number(zip.slice(0, 3))
  if (Number.isNaN(prefix)) return null
  for (const { state, ranges } of STATE_ZIP_RANGES) {
    for (const [lo, hi] of ranges) {
      if (prefix >= lo && prefix <= hi) return state
    }
  }
  return null
}

export function stateMarketplace(state: string) {
  return STATE_MARKETPLACES[state] ?? null
}

export function stateName(state: string): string {
  return STATE_NAMES[state] ?? state
}

// V1 prototype scope (CLAUDE.md): Texas first. Other HealthCare.gov (federal
// platform) states pass ZIP validation too, but plan data only exists for TX.
export const LAUNCH_STATE = "TX"
