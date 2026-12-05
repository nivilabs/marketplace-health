import { useEffect, useRef, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import {
  fetchCompare,
  fetchRecommend,
  type CodedPick,
  type PlanOut,
  type RecommendRequest,
  type RecommendResponse,
  type Top3Pick,
} from "../lib/api"
import { loadHousehold, personLabel, type Household } from "../lib/household"

const money = (n: number) => `$${Math.round(n).toLocaleString()}`

const COVERED = new Set(["Covered", "GenericCovered"])

// Compact per-plan coverage summary for a table cell: a "kept/total" fraction
// (never a symbol glued to a digit — "✓2" reads as "√2" at a glance) plus a
// small muted note below for anything not covered or unknown.
function covSummary(
  picks: CodedPick[],
  coverage: Record<string, string>,
): { text: string; note: string | null; cls: string } {
  if (picks.length === 0) return { text: "—", note: null, cls: "text-ink-muted" }
  const total = picks.length
  const kept = picks.filter((p) => COVERED.has(coverage[p.code] ?? "")).length
  const dropped = picks.filter((p) => (coverage[p.code] ?? "") === "NotCovered").length
  const unknown = total - kept - dropped
  const notes: string[] = []
  if (dropped) notes.push(`${dropped} not covered`)
  if (unknown) notes.push(`${unknown} unknown`)
  const cls = dropped
    ? "text-red-700 dark:text-red-300"
    : kept === total
      ? "text-emerald-700 dark:text-emerald-300"
      : kept > 0
        ? "text-amber-700 dark:text-amber-300"
        : "text-ink-muted"
  return { text: `${kept}/${total}`, note: notes.join(", ") || null, cls }
}

// Common carrier nicknames that aren't substrings of their own legal name —
// "UHC" isn't in "UnitedHealthcare Insurance Company", so a plain substring
// match alone wouldn't find it. Groups are checked both ways: typing any
// alias in a group matches any issuer_name containing any alias in that
// same group. A literal substring match (handles "United" in
// "UnitedHealthcare...", "Oscar" in "Oscar Health Plan, Inc.", etc.) is
// tried first and covers most carriers without needing a group at all.
const ISSUER_ALIAS_GROUPS: string[][] = [
  ["united", "uhc", "unitedhealthcare"],
  ["blue cross", "blue shield", "bcbs", "anthem"],
  ["ambetter", "centene"],
  ["molina"],
  ["kaiser", "kp"],
  ["cigna"],
  ["aetna"],
  ["humana"],
  ["oscar"],
  ["wellcare", "centene"],
]

function matchesProvider(issuerName: string | null, query: string): boolean {
  const q = query.trim().toLowerCase()
  if (!q) return true
  if (!issuerName) return false
  const name = issuerName.toLowerCase()
  if (name.includes(q)) return true
  return ISSUER_ALIAS_GROUPS.some(
    (group) => group.some((a) => q.includes(a)) && group.some((a) => name.includes(a)),
  )
}

// Small superscript "info" button next to a table header that opens a short
// explanation on click — keyboard accessible (button + Escape-to-close),
// closes on an outside click. Positioned so it doesn't widen the column.
function InfoTip({
  label,
  children,
  onAccent,
}: {
  label: string
  children: React.ReactNode
  // True when the trigger sits on a solid accent-colored background (e.g.
  // the Top3 pick badges) rather than the page background — the muted
  // style reads as near-invisible there, so it gets higher-contrast colors.
  onAccent?: boolean
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLSpanElement>(null)

  useEffect(() => {
    if (!open) return
    const onDocClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false)
    }
    document.addEventListener("mousedown", onDocClick)
    document.addEventListener("keydown", onKey)
    return () => {
      document.removeEventListener("mousedown", onDocClick)
      document.removeEventListener("keydown", onKey)
    }
  }, [open])

  return (
    <span ref={ref} className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label={`What does ${label} mean?`}
        className={`ml-0.5 inline-flex h-3.5 w-3.5 translate-y-[-0.3em] items-center justify-center rounded-full border text-[9px] font-semibold not-italic leading-none ${
          onAccent
            ? "border-accent-ink/60 text-accent-ink hover:border-accent-ink hover:bg-accent-ink/10"
            : "border-ink-muted/50 text-ink-muted hover:border-accent hover:text-accent"
        }`}
      >
        i
      </button>
      {open && (
        <div
          role="tooltip"
          className={`absolute top-full z-40 mt-1 w-64 rounded-md border border-line bg-canvas p-3 text-left text-xs font-normal normal-case tracking-normal text-ink shadow-lg ${
            onAccent ? "left-0" : "right-0"
          }`}
        >
          {children}
        </div>
      )}
    </span>
  )
}

const PICK_LABEL: Record<Top3Pick["pick"], string> = {
  best_match: "Best match",
  lowest_cost: "Lowest cost",
  best_protection: "Best protection",
}

const PICK_EXPLAIN: Record<Top3Pick["pick"], React.ReactNode> = {
  best_match: (
    <>
      <p className="mb-1 font-semibold">What "Best match" means</p>
      <p>
        The plan with the highest overall Match score — the best balance of cost, how closely it fits your
        deductible/OOP-max targets, and (if you listed any) how many of your nice-to-have doctors and medicines
        it keeps.
      </p>
    </>
  ),
  lowest_cost: (
    <>
      <p className="mb-1 font-semibold">What "Lowest cost" means</p>
      <p>
        The plan with the lowest monthly premium after your tax credit, full stop — regardless of its deductible,
        out-of-pocket max, or Match score. The cheapest month-to-month option, not necessarily the cheapest over a
        year of actual care.
      </p>
    </>
  ),
  best_protection: (
    <>
      <p className="mb-1 font-semibold">What "Best protection" means</p>
      <p>
        Among plans tied for the lowest premium, the one with the lowest out-of-pocket max — your worst-case
        yearly cost if you end up needing a lot of care. Picked for the smallest "what if things go wrong"
        number, not the cheapest month-to-month premium.
      </p>
    </>
  ),
}

function buildRequest(): { body: RecommendRequest | null; problem: string | null } {
  const h = loadHousehold()
  if (!h.zip) return { body: null, problem: "Start by entering your ZIP code." }
  const members = (h.people ?? [])
    .filter((p) => p.age !== undefined)
    .map((p) => ({ age: p.age as number, tobacco: !!p.tobacco }))
  if (members.length === 0) return { body: null, problem: "Add your family members first." }

  const aptc =
    h.useLessThanFull && h.creditToUse !== undefined ? h.creditToUse : h.monthlyTaxCredit ?? 0
  const prefs = h.preferences

  // Flatten everyone's picks to unique code+name lists (dedupe shared doctors).
  const pick = (key: "doctors" | "medicines") => {
    const seen = new Map<string, string>()
    for (const p of h.people ?? []) {
      for (const item of p[key] ?? []) {
        if (item.code && !seen.has(item.code)) seen.set(item.code, item.name)
      }
    }
    return [...seen].map(([code, name]) => ({ code, name }))
  }

  return {
    problem: null,
    body: {
      zip: h.zip,
      monthly_aptc: aptc,
      members,
      deductible_target: prefs?.deductible,
      oop_max_target: prefs?.oopMax,
      deductible_strict: prefs?.deductibleStrict,
      oop_max_strict: prefs?.oopMaxStrict,
      care_level: prefs?.careLevel,
      metal_levels: prefs?.metalLevels,
      // Only an actual AV-level/AI-AN value triggers the CSR swap; "none" and
      // "unsure" both mean "use the standard Silver numbers."
      csr_level: h.csrLevel && !["none", "unsure"].includes(h.csrLevel) ? h.csrLevel : null,
      weights: prefs?.weights,
      doctors: pick("doctors"),
      medicines: pick("medicines"),
      // Honor the "only show plans covering my doctors/medicines" toggles. The
      // backend now matches HealthCare.gov's checkbox semantics (one combined
      // /plans/search). Off by default → show all, cost-sorted, with ✓/✗ marks.
      match_doctors: !!prefs?.matchDoctors,
      match_medicines: !!prefs?.matchMedicines,
    },
  }
}

// Insurer's own documents (via the CMS API). These are for RESEARCH only —
// enrollment with the tax credit must go through HealthCare.gov.
function DocLinks({ p }: { p: PlanOut }) {
  const docs: { label: string; url: string | null }[] = [
    { label: "Brochure", url: p.brochure_url },
    { label: "Formulary", url: p.formulary_url },
    { label: "Network", url: p.network_url },
  ]
  const shown = docs.filter((d) => d.url)
  if (shown.length === 0) return null
  return (
    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs">
      {shown.map((d) => (
        <a
          key={d.label}
          href={d.url as string}
          target="_blank"
          rel="noopener noreferrer"
          className="text-accent hover:underline"
        >
          {d.label} ↗
        </a>
      ))}
    </div>
  )
}

function PlanCard({
  pick,
  doctors,
  medicines,
}: {
  pick: Top3Pick
  doctors: CodedPick[]
  medicines: CodedPick[]
}) {
  const p = pick.plan
  return (
    <div className="grid grid-rows-subgrid gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm sm:row-span-8">
      <span className="flex w-fit items-center self-start rounded-full bg-accent px-2 py-0.5 text-xs font-medium text-accent-ink">
        {PICK_LABEL[pick.pick]}
        <InfoTip label={PICK_LABEL[pick.pick]} onAccent>{PICK_EXPLAIN[pick.pick]}</InfoTip>
      </span>
      <div className="self-start">
        {p.issuer_name && <div className="text-xs font-semibold uppercase tracking-wide text-accent">{p.issuer_name}</div>}
        <div className="font-medium text-ink">{p.name}</div>
        <div className="text-xs text-ink-muted">
          {p.metal} · {p.plan_type}
        </div>
      </div>
      <div className="self-start">
        <span className="font-display text-2xl font-semibold text-ink">{money(p.monthly_premium)}</span>
        <span className="text-sm text-ink-muted">/mo after credit</span>
      </div>
      <p className="self-start text-sm text-ink-muted">{pick.reason}</p>
      <dl className="mt-1 grid auto-rows-min gap-1 self-start text-sm">
        <Row label="Full premium" value={`${money(p.monthly_premium_full)}/mo`} />
        <Row label="Deductible" value={p.deductible !== null ? money(p.deductible) : "—"} />
        {p.drug_deductible !== null && (
          <Row label="Drug deductible" value={money(p.drug_deductible)} />
        )}
        <Row label="OOP max (individual)" value={p.moop !== null ? money(p.moop) : "—"} />
        {p.moop_family !== null && <Row label="OOP max (family)" value={money(p.moop_family)} />}
        <Row label="HSA eligible" value={p.hsa_eligible === "Yes" ? "Yes" : "No"} />
      </dl>
      <div className="self-start">
        <KeepsRow label="doctors" picks={doctors} coverage={p.doctor_coverage} />
      </div>
      <div className="self-start">
        <KeepsRow label="medicines" picks={medicines} coverage={p.drug_coverage} />
      </div>
      <div className="self-start">
        <DocLinks p={p} />
      </div>
    </div>
  )
}

function KeepsRow({
  label,
  picks,
  coverage,
}: {
  label: string
  picks: CodedPick[]
  coverage: Record<string, string>
}) {
  if (picks.length === 0) return null
  const names = (test: (status: string) => boolean) =>
    picks.filter((d) => test(coverage[d.code] ?? "DataNotProvided")).map((d) => d.name)
  const kept = names((s) => COVERED.has(s))
  const dropped = names((s) => s === "NotCovered")
  const unknown = names((s) => !COVERED.has(s) && s !== "NotCovered")

  const total = picks.length
  const headline =
    dropped.length > 0
      ? { text: `✗ Drops ${dropped.length} of ${total} ${label}`, cls: "text-red-700 dark:text-red-300" }
      : kept.length === total
        ? { text: `✓ Keeps all ${total} ${label}`, cls: "text-emerald-700 dark:text-emerald-300" }
        : kept.length > 0
          ? { text: `✓ Keeps ${kept.length} of ${total} ${label}`, cls: "text-emerald-700 dark:text-emerald-300" }
          : { text: `? ${label} coverage not listed`, cls: "text-ink-muted" }

  return (
    <div className="grid gap-0.5 text-sm">
      <div className={`font-medium ${headline.cls}`}>{headline.text}</div>
      {kept.length > 0 && (
        <NameLine tone="text-emerald-700 dark:text-emerald-300" prefix="Keeps" names={kept} />
      )}
      {dropped.length > 0 && (
        <NameLine tone="text-red-700 dark:text-red-300" prefix="Not covered" names={dropped} />
      )}
      {unknown.length > 0 && (
        <NameLine tone="text-ink-muted" prefix="Unknown" names={unknown} />
      )}
    </div>
  )
}

function NameLine({ tone, prefix, names }: { tone: string; prefix: string; names: string[] }) {
  return (
    <div className={`text-xs ${tone}`}>
      <span className="font-medium">{prefix}:</span> {names.join(", ")}
    </div>
  )
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between">
      <dt className="text-ink-muted">{label}</dt>
      <dd className="font-medium text-ink tabular-nums">{value}</dd>
    </div>
  )
}

const MAX_COMPARE = 3

type SortMode = "premium" | "premium_doctors" | "premium_deductible" | "premium_deductible_oop" | "providers"

function SortTile({ active, onClick, label }: { active: boolean; onClick: () => void; label: string }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
        active
          ? "border-accent bg-accent text-accent-ink"
          : "border-line bg-surface text-ink-muted hover:border-accent hover:text-ink"
      }`}
    >
      {label}
    </button>
  )
}

function Top10({
  top10,
  allPlans,
  doctors,
  medicines,
  state,
}: {
  top10: PlanOut[]
  allPlans: PlanOut[]
  doctors: CodedPick[]
  medicines: CodedPick[]
  state: string
}) {
  const [selected, setSelected] = useState<string[]>([])
  const [showAll, setShowAll] = useState(false)
  const hasDoctors = doctors.length > 0
  const hasMeds = medicines.length > 0

  // "By provider" (insurance company) filter — distinct from the "providers"
  // sort mode below, which ranks by doctor/medicine coverage. Options come
  // from every plan we have, not just Top 10, so a carrier only in the
  // wider list is still findable.
  const [issuerQuery, setIssuerQuery] = useState("")
  const issuerOptions = [...new Set(allPlans.map((p) => p.issuer_name).filter((n): n is string => !!n))].sort()
  const issuerFilterActive = issuerQuery.trim().length > 0

  const [sortMode, setSortMode] = useState<SortMode>("premium")
  // Coverage-aware sorts need the full plan list — restricting to the Top 10
  // (which is cost-ranked, not coverage-ranked) can hide every plan that
  // actually keeps all your doctors. A provider filter needs it too, since
  // the matching carrier's cheapest plans might not be in the cost-ranked
  // Top 10 at all.
  const needsAllPlans = sortMode === "premium_doctors" || sortMode === "providers" || issuerFilterActive
  const base = showAll || needsAllPlans ? allPlans : top10
  const num = (v: number | null) => (v === null ? Number.POSITIVE_INFINITY : v)
  const coveredCount = (picks: CodedPick[], coverage: Record<string, string>) =>
    picks.filter((d) => COVERED.has(coverage[d.code] ?? "")).length
  const allDoctorsCovered = (p: PlanOut) =>
    hasDoctors && coveredCount(doctors, p.doctor_coverage) === doctors.length

  let rows = [...base]
  if (issuerFilterActive) {
    rows = rows.filter((p) => matchesProvider(p.issuer_name, issuerQuery))
  }
  if (sortMode === "premium_doctors" && hasDoctors) {
    const full = rows.filter(allDoctorsCovered)
    rows = full.length > 0 ? full : rows
  }
  rows.sort((a, b) => {
    // The provider filter always sorts low-to-high cost, regardless of
    // whatever sort tile is otherwise selected.
    if (issuerFilterActive) return a.monthly_premium - b.monthly_premium
    switch (sortMode) {
      case "premium_deductible":
        return a.monthly_premium - b.monthly_premium || num(a.deductible) - num(b.deductible)
      case "premium_deductible_oop":
        return (
          a.monthly_premium - b.monthly_premium ||
          num(a.deductible) - num(b.deductible) ||
          num(a.moop) - num(b.moop)
        )
      case "providers": {
        const ca = coveredCount(doctors, a.doctor_coverage) + coveredCount(medicines, a.drug_coverage)
        const cb = coveredCount(doctors, b.doctor_coverage) + coveredCount(medicines, b.drug_coverage)
        return cb - ca || a.monthly_premium - b.monthly_premium
      }
      case "premium_doctors":
      case "premium":
      default:
        return a.monthly_premium - b.monthly_premium
    }
  })
  const noFullDoctorMatch = sortMode === "premium_doctors" && hasDoctors && !base.some(allDoctorsCovered)
  const [compare, setCompare] = useState<{ kind: "idle" } | { kind: "loading" } | { kind: "error"; message: string }>({
    kind: "idle",
  })
  const navigate = useNavigate()

  const toggle = (planId: string) =>
    setSelected((cur) => {
      if (cur.includes(planId)) return cur.filter((id) => id !== planId)
      if (cur.length >= MAX_COMPARE) return cur // cap; user unticks to swap
      return [...cur, planId]
    })

  const runCompare = async () => {
    setCompare({ kind: "loading" })
    const r = await fetchCompare(selected, state)
    if (r.ok) {
      setCompare({ kind: "idle" })
      navigate("/compare", { state: { data: r.data, allPlans, doctors, medicines } })
    } else {
      setCompare({ kind: "error", message: r.message })
    }
  }

  const atCap = selected.length >= MAX_COMPARE

  const CompareBar = () => (
    <div className="flex flex-wrap items-center gap-3">
      <button
        onClick={runCompare}
        disabled={selected.length < 2 || compare.kind === "loading"}
        className="rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:opacity-90 disabled:opacity-40"
      >
        {compare.kind === "loading" ? "Comparing…" : `Compare ${selected.length || ""} plans`.trim()}
      </button>
      {selected.length === 1 && <span className="text-xs text-ink-muted">Pick one more to compare.</span>}
      {selected.length > 0 && (
        <button onClick={() => setSelected([])} className="text-xs text-accent hover:underline">
          Clear
        </button>
      )}
      {allPlans.length > top10.length && !needsAllPlans && (
        <button onClick={() => setShowAll((s) => !s)} className="ml-auto text-sm text-accent hover:underline">
          {showAll ? "Show top 10 only" : `Show all ${allPlans.length} plans`}
        </button>
      )}
    </div>
  )

  return (
    <section>
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 className="font-display text-xl font-semibold text-ink">
          {issuerFilterActive
            ? `${rows.length} plan${rows.length === 1 ? "" : "s"} from "${issuerQuery.trim()}"`
            : showAll || needsAllPlans
              ? `All ${allPlans.length} plans`
              : "Top 10"}
        </h2>
        <span className="text-xs text-ink-muted">Tick up to {MAX_COMPARE} plans to compare benefits</span>
      </div>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <label htmlFor="issuer-filter" className="text-sm font-medium text-ink">
          By provider:
        </label>
        <input
          id="issuer-filter"
          list="issuer-options"
          value={issuerQuery}
          onChange={(e) => setIssuerQuery(e.target.value)}
          placeholder="e.g. United, Blue Cross, Oscar…"
          className="w-56 rounded-md border border-line bg-canvas px-2 py-1 text-sm text-ink placeholder:text-ink-muted/60"
        />
        <datalist id="issuer-options">
          {issuerOptions.map((name) => (
            <option key={name} value={name} />
          ))}
        </datalist>
        {issuerFilterActive && (
          <button onClick={() => setIssuerQuery("")} className="text-xs text-accent hover:underline">
            Clear
          </button>
        )}
      </div>

      <div className="mb-3">
        <CompareBar />
        {compare.kind === "error" && (
          <p className="mt-2 rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            {compare.message}
          </p>
        )}
      </div>

      {!issuerFilterActive && (
        <div className="mb-3 flex flex-wrap gap-2">
          <SortTile active={sortMode === "premium"} onClick={() => setSortMode("premium")} label="Lowest premium" />
          {hasDoctors && (
            <SortTile
              active={sortMode === "premium_doctors"}
              onClick={() => setSortMode("premium_doctors")}
              label="Premium + keeps all doctors"
            />
          )}
          <SortTile
            active={sortMode === "premium_deductible"}
            onClick={() => setSortMode("premium_deductible")}
            label="Premium + deductible"
          />
          <SortTile
            active={sortMode === "premium_deductible_oop"}
            onClick={() => setSortMode("premium_deductible_oop")}
            label="Premium + deductible + OOP max"
          />
          {(hasDoctors || hasMeds) && (
            <SortTile
              active={sortMode === "providers"}
              onClick={() => setSortMode("providers")}
              label="Best doctor/medicine coverage"
            />
          )}
        </div>
      )}
      {noFullDoctorMatch && (
        <p className="mb-3 text-xs text-amber-700 dark:text-amber-300">
          No plan in this list covers all {doctors.length} of your doctors — showing by premium instead.
        </p>
      )}
      {issuerFilterActive && rows.length === 0 && (
        <p className="mb-3 text-sm text-ink-muted">
          No plans from a provider matching "{issuerQuery.trim()}". Try a shorter name, like just the carrier's
          last name.
        </p>
      )}

      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full text-sm">
          <thead className="bg-surface text-left text-ink-muted">
            <tr>
              <th className="w-10 px-3 py-2"></th>
              <th className="px-3 py-2 font-medium">Plan</th>
              <th className="px-3 py-2 font-medium">
                Metal
                <InfoTip label="Metal level">
                  <p className="mb-1 font-semibold">What metal level means</p>
                  <p>
                    The metal name is about how costs are split, not plan quality. A higher metal pays more of
                    your medical bills, so it has a higher monthly premium and usually a lower deductible.
                  </p>
                  <ul className="mt-2 space-y-1">
                    <li><strong>Bronze</strong> — lowest premium, highest deductible. Good if you rarely need care.</li>
                    <li><strong>Silver</strong> — middle ground; the only tier eligible for extra savings (cost-sharing reductions) if your income qualifies.</li>
                    <li><strong>Gold</strong> — higher premium, lower deductible. Good for regular care.</li>
                    <li><strong>Platinum</strong> — highest premium, lowest deductible. Best if you expect a lot of care.</li>
                  </ul>
                </InfoTip>
              </th>
              <th className="px-3 py-2 text-right font-medium">You pay/mo</th>
              <th className="px-3 py-2 text-right font-medium">Deductible</th>
              <th className="px-3 py-2 text-right font-medium">OOP max</th>
              {hasDoctors && <th className="px-3 py-2 text-center font-medium">Doctors</th>}
              {hasMeds && <th className="px-3 py-2 text-center font-medium">Meds</th>}
              <th className="px-3 py-2 text-right font-medium">
                Match
                <InfoTip label="Match score">
                  <p className="mb-1 font-semibold">How Match is computed</p>
                  <p>A 0–100 score blending four factors, weighted by your Preferences settings:</p>
                  <ul className="mt-2 space-y-1">
                    <li><strong>Cost</strong> — yearly premium plus expected out-of-pocket; cheapest gets full points.</li>
                    <li><strong>Slider fit</strong> — how close the deductible/OOP max are to your targets.</li>
                    <li><strong>Nice-to-have coverage</strong> — share of your optional doctors/medicines it keeps.</li>
                    <li><strong>Quality</strong> — the plan's CMS star rating, where available.</li>
                  </ul>
                  <p className="mt-2">Plans missing a <em>must-keep</em> doctor or medicine are removed before scoring, not scored down.</p>
                </InfoTip>
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p: PlanOut) => {
              const checked = selected.includes(p.plan_id)
              return (
                <tr key={p.plan_id} className={`border-t border-line ${checked ? "bg-accent-soft" : ""}`}>
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!checked && atCap}
                      onChange={() => toggle(p.plan_id)}
                      aria-label={`Compare ${p.name}`}
                      className="h-4 w-4 cursor-pointer accent-accent disabled:cursor-not-allowed disabled:opacity-40"
                    />
                  </td>
                  <td className="px-3 py-2 text-ink">
                    {p.issuer_name && (
                      <div className="text-xs font-semibold uppercase tracking-wide text-accent">
                        {p.issuer_name}
                      </div>
                    )}
                    {p.brochure_url ? (
                      <a
                        href={p.brochure_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-accent hover:underline"
                      >
                        {p.name} ↗
                      </a>
                    ) : (
                      p.name
                    )}
                  </td>
                  <td className="px-3 py-2 text-ink-muted">{p.metal}</td>
                  <td className="px-3 py-2 text-right font-medium text-ink tabular-nums">
                    <div>{money(p.monthly_premium)}</div>
                    {p.monthly_premium_full !== p.monthly_premium && (
                      <div className="text-xs font-normal text-ink-muted/70">
                        {money(p.monthly_premium_full)} full
                      </div>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right text-ink-muted tabular-nums">
                    <div>{p.deductible !== null ? money(p.deductible) : "—"}</div>
                    {p.drug_deductible !== null && (
                      <div className="text-xs text-ink-muted/70">{money(p.drug_deductible)} drugs</div>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right text-ink-muted tabular-nums">
                    <div>{p.moop !== null ? money(p.moop) : "—"}</div>
                    {p.moop_family !== null && (
                      <div className="text-xs text-ink-muted/70">{money(p.moop_family)} family</div>
                    )}
                  </td>
                  {hasDoctors &&
                    (() => {
                      const c = covSummary(doctors, p.doctor_coverage)
                      return (
                        <td className="px-3 py-2 text-center">
                          <div className={`font-medium tabular-nums ${c.cls}`}>{c.text}</div>
                          {c.note && <div className="text-xs text-ink-muted/70">{c.note}</div>}
                        </td>
                      )
                    })()}
                  {hasMeds &&
                    (() => {
                      const c = covSummary(medicines, p.drug_coverage)
                      return (
                        <td className="px-3 py-2 text-center">
                          <div className={`font-medium tabular-nums ${c.cls}`}>{c.text}</div>
                          {c.note && <div className="text-xs text-ink-muted/70">{c.note}</div>}
                        </td>
                      )
                    })()}
                  <td className="px-3 py-2 text-right text-ink-muted tabular-nums">{p.score}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-3">
        <CompareBar />
        {compare.kind === "error" && (
          <p className="mt-2 rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            {compare.message}
          </p>
        )}
      </div>
    </section>
  )
}

// A quick "what did I enter" recap at the top of Results — family size,
// ages, ZIP, doctors, medicines — so the user can sanity-check their inputs
// without paging back through every earlier screen. No names per CLAUDE.md
// (ages + Parent/Child N labels only).
function HouseholdSummary({
  household,
  county,
  state,
}: {
  household: Household
  // Resolved from the recommend response, not re-derived here — county/state
  // is per-request-ZIP context, not something stored in local household data.
  county?: string
  state?: string
}) {
  const people = household.people ?? []
  const allDoctors = new Map<string, string>()
  const allMedicines = new Map<string, string>()
  for (const p of people) {
    for (const d of p.doctors ?? []) if (d.name) allDoctors.set(d.code ?? d.name, d.name)
    for (const m of p.medicines ?? []) if (m.name) allMedicines.set(m.code ?? m.name, m.name)
  }

  // Census ZIP data only resolves to a county, not a city — "maps to" shows
  // what we actually know rather than guessing a city name.
  const zipValue = household.zip
    ? county
      ? `${household.zip} — maps to ${county}${state ? `, ${state}` : ""}`
      : household.zip
    : "—"

  const rows: { label: string; value: string }[] = [
    { label: "ZIP code", value: zipValue },
    { label: "Family size", value: `${people.length} ${people.length === 1 ? "person" : "people"}` },
    {
      label: "Ages",
      value: people.length
        ? people.map((p) => `${personLabel(people, p)}: ${p.age ?? "—"}`).join(" · ")
        : "—",
    },
    { label: "Doctors", value: allDoctors.size ? [...allDoctors.values()].join(", ") : "None entered" },
    { label: "Medicines", value: allMedicines.size ? [...allMedicines.values()].join(", ") : "None entered" },
  ]

  return (
    <section className="overflow-hidden rounded-lg border border-line">
      <table className="w-full text-sm">
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-b border-line last:border-b-0">
              <th scope="row" className="w-36 bg-accent-soft px-3 py-2 text-left font-medium text-ink">
                {r.label}
              </th>
              <td className="px-3 py-2 text-ink-muted">{r.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

export default function ResultsScreen() {
  const navigate = useNavigate()
  const [state, setState] = useState<
    | { kind: "loading" }
    | { kind: "incomplete"; message: string }
    | { kind: "error"; message: string }
    | { kind: "ok"; data: RecommendResponse }
  >({ kind: "loading" })

  useEffect(() => {
    const { body, problem } = buildRequest()
    if (!body) {
      setState({ kind: "incomplete", message: problem ?? "Please complete the earlier steps." })
      return
    }
    fetchRecommend(body).then((r) =>
      r.ok ? setState({ kind: "ok", data: r.data }) : setState({ kind: "error", message: r.message }),
    )
  }, [])

  return (
    <>
      {state.kind === "ok" && <SummaryStrip data={state.data} />}

      <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-6 px-4 py-8">
        <button onClick={() => navigate("/preferences")} className="w-fit text-sm text-accent hover:underline">
          &larr; Back to preferences
        </button>

        <header className="space-y-1">
          <h1 className="font-display text-3xl font-semibold tracking-tight text-ink">Your plans</h1>
          {state.kind === "ok" && (
            <p className="text-sm text-ink-muted">
              {state.data.priced} plans in {state.data.county}
              {state.data.removed > 0 ? ` · ${state.data.removed} removed by your strict limits` : ""}
              {state.data.removed_coverage > 0
                ? ` · ${state.data.removed_coverage} removed — didn't cover your doctors/medicines`
                : ""}
            </p>
          )}
        </header>

        {state.kind === "ok" && (
          <HouseholdSummary household={loadHousehold()} county={state.data.county} state={state.data.state} />
        )}

        {state.kind === "loading" && <p className="text-sm text-ink-muted">Finding your plans…</p>}

        {state.kind === "incomplete" && (
          <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            {state.message}{" "}
            <Link to="/" className="underline">
              Start here
            </Link>
            .
          </p>
        )}

        {state.kind === "error" && (
          <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
            {state.message}
          </p>
        )}

        {state.kind === "ok" && (
          <>
            <p className="rounded-md border border-line bg-accent-soft p-3 text-sm text-ink">
              Doctor &amp; medicine coverage checks are coming next — for now these rank on price and
              cost-sharing (deductible, out-of-pocket max). Always confirm your plan covers your
              doctors and drugs before enrolling.
            </p>

            <section className="grid gap-3 sm:grid-cols-3 sm:[grid-template-rows:repeat(8,auto)]">
              {state.data.top3.map((t) => (
                <PlanCard
                  key={t.pick}
                  pick={t}
                  doctors={state.data.doctors}
                  medicines={state.data.medicines}
                />
              ))}
            </section>

            <Top10
              top10={state.data.top10}
              allPlans={state.data.all_plans}
              doctors={state.data.doctors}
              medicines={state.data.medicines}
              state={state.data.state}
            />

            <section className="grid gap-2 rounded-lg border border-line bg-accent-soft p-4">
              <h2 className="font-display text-lg font-semibold text-ink">Ready to enroll?</h2>
              <p className="text-sm text-ink-muted">
                Pick a plan above to read its brochure, then enroll on HealthCare.gov. You must sign up
                through the Marketplace to keep your {money(state.data.monthly_aptc)}/mo tax credit —
                buying directly from an insurer can forfeit it.
              </p>
              <a
                href={state.data.enroll_url}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-1 w-fit rounded-md bg-accent px-4 py-2 text-sm font-medium text-accent-ink hover:opacity-90"
              >
                Enroll at HealthCare.gov ↗
              </a>
            </section>

            <p className="text-xs text-ink-muted">
              Information only. Not affiliated with HealthCare.gov or CMS. Plan brochures and documents
              are published by each insurer.
            </p>

            <button
              onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
              className="w-fit text-sm text-accent hover:underline"
            >
              ↑ Go to top
            </button>
          </>
        )}
      </main>
    </>
  )
}

function SummaryStrip({ data }: { data: RecommendResponse }) {
  const best = data.top3.find((t) => t.pick === "best_match")?.plan
  const youPay = best ? best.monthly_premium : null
  const covered = youPay === 0
  return (
    <div className="sticky top-16 z-30 border-b border-line bg-canvas">
      <div className="mx-auto grid max-w-3xl grid-cols-3 gap-3 px-4 py-3">
        <Tile label="Monthly tax credit" value={`${money(data.monthly_aptc)}/mo`} tone="good" />
        <Tile label="Plans found" value={String(data.priced)} />
        <Tile
          label="Best match, you pay"
          value={youPay !== null ? `${money(youPay)}/mo` : "—"}
          tone={covered ? "good" : youPay !== null && youPay > data.monthly_aptc ? "warn" : undefined}
        />
      </div>
    </div>
  )
}

function Tile({ label, value, tone }: { label: string; value: string; tone?: "good" | "warn" }) {
  const toneClass =
    tone === "good"
      ? "text-emerald-700 dark:text-emerald-300"
      : tone === "warn"
        ? "text-amber-700 dark:text-amber-300"
        : "text-ink"
  return (
    <div className="rounded-md border border-line bg-surface px-3 py-2 text-center">
      <div className="text-xs text-ink-muted">{label}</div>
      <div className={`font-display text-lg font-semibold tabular-nums ${toneClass}`}>{value}</div>
    </div>
  )
}
