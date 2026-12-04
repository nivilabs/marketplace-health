import { useLocation, useNavigate, Link } from "react-router-dom"
import type { CodedPick, CompareResponse, PlanOut } from "../lib/api"

const money = (n: number) => `$${Math.round(n).toLocaleString()}`

type CompareState = {
  data: CompareResponse
  allPlans: PlanOut[]
  doctors: CodedPick[]
  medicines: CodedPick[]
}

// One coverage status -> short label + tone class.
function coverageCell(status: string | undefined): { text: string; cls: string } {
  switch (status) {
    case "Covered":
      return { text: "✓ Covered", cls: "text-emerald-700 dark:text-emerald-300" }
    case "GenericCovered":
      return { text: "✓ Generic only", cls: "text-emerald-700 dark:text-emerald-300" }
    case "NotCovered":
      return { text: "✗ Not covered", cls: "text-red-700 dark:text-red-300" }
    default:
      return { text: "? Unknown", cls: "text-ink-muted" }
  }
}

export default function CompareScreen() {
  const location = useLocation()
  const navigate = useNavigate()
  const state = location.state as CompareState | null

  if (!state) {
    return (
      <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-4 px-4 py-8">
        <p className="text-sm text-ink-muted">
          No comparison selected.{" "}
          <Link to="/results" className="text-accent hover:underline">
            Back to your plans
          </Link>
          .
        </p>
      </main>
    )
  }

  const { data, allPlans, doctors, medicines } = state
  const byId = new Map(allPlans.map((p) => [p.plan_id, p]))
  const premium = (planId: string, full: boolean): number | null => {
    const p = byId.get(planId)
    if (!p) return null
    return full ? p.monthly_premium_full : p.monthly_premium
  }
  const coverageFor = (planId: string, code: string, kind: "doctor" | "medicine"): string | undefined => {
    const p = byId.get(planId)
    if (!p) return undefined
    return (kind === "doctor" ? p.doctor_coverage : p.drug_coverage)[code]
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-4 px-4 py-8">
      <button
        onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/results"))}
        className="w-fit text-sm text-accent hover:underline"
      >
        &larr; Back to your plans
      </button>

      <h1 className="font-display text-2xl font-semibold tracking-tight text-ink">Side-by-side benefits</h1>

      <div className="overflow-x-auto rounded-lg border border-line">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr>
              <th className="sticky left-0 z-10 bg-surface px-3 py-2 text-left font-medium text-ink-muted">
                Benefit
              </th>
              {data.plans.map((p) => (
                <th key={p.plan_id} className="min-w-40 bg-surface px-3 py-2 text-left align-bottom">
                  {p.issuer_name && (
                    <div className="text-xs font-semibold uppercase tracking-wide text-accent">{p.issuer_name}</div>
                  )}
                  <div className="font-semibold text-ink">{p.name}</div>
                  <div className="text-xs font-normal text-ink-muted">{p.metal}</div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <CompareSection label="Plan basics" span={data.plans.length} />
            <CompareMoneyRow
              label="Plan cost / month (full premium)"
              plans={data.plans}
              pick={(p) => premium(p.plan_id, true)}
              suffix="/mo"
            />
            <CompareMoneyRow
              label="You pay / month (after credit)"
              plans={data.plans}
              pick={(p) => premium(p.plan_id, false)}
              suffix="/mo"
            />
            <CompareMoneyRow label="Deductible" plans={data.plans} pick={(p) => p.deductible} />
            {data.plans.some((p) => p.drug_deductible !== null) && (
              <CompareMoneyRow
                label="Drug deductible (if tracked separately)"
                plans={data.plans}
                pick={(p) => p.drug_deductible}
              />
            )}
            <CompareMoneyRow label="Out-of-pocket max (individual)" plans={data.plans} pick={(p) => p.moop} />
            <CompareMoneyRow label="Out-of-pocket max (family)" plans={data.plans} pick={(p) => p.moop_family} />
            <CompareSection label="Common medical events" span={data.plans.length} />
            {data.benefits.map((b) => (
              <tr key={b.name} className="border-t border-line">
                <td className="sticky left-0 z-10 bg-canvas px-3 py-2 text-ink-muted">{b.label}</td>
                {data.plans.map((p) => {
                  const v = p.cells[b.name] ?? "—"
                  return (
                    <td
                      key={p.plan_id}
                      className={`px-3 py-2 tabular-nums ${
                        v === "Not covered" ? "text-amber-700 dark:text-amber-300" : "text-ink"
                      }`}
                    >
                      {v}
                    </td>
                  )
                })}
              </tr>
            ))}
            {doctors.length > 0 && <CompareSection label="Your doctors" span={data.plans.length} />}
            {doctors.map((d) => (
              <CompareCoverageRow
                key={d.code}
                label={d.name}
                plans={data.plans}
                status={(planId) => coverageFor(planId, d.code, "doctor")}
              />
            ))}
            {medicines.length > 0 && <CompareSection label="Your medicines" span={data.plans.length} />}
            {medicines.map((m) => (
              <CompareCoverageRow
                key={m.code}
                label={m.name}
                plans={data.plans}
                status={(planId) => coverageFor(planId, m.code, "medicine")}
              />
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-ink-muted">
        Standard in-network cost sharing from CMS public use files. A blank (—) means CMS didn’t publish
        that service for the plan. Confirm details on the plan’s official documents before enrolling.
      </p>

      <button
        onClick={() => (window.history.length > 1 ? navigate(-1) : navigate("/results"))}
        className="w-fit text-sm text-accent hover:underline"
      >
        &larr; Back to your plans
      </button>
    </main>
  )
}

function CompareCoverageRow({
  label,
  plans,
  status,
}: {
  label: string
  plans: CompareResponse["plans"]
  status: (planId: string) => string | undefined
}) {
  return (
    <tr className="border-t border-line">
      <td className="sticky left-0 z-10 bg-canvas px-3 py-2 text-ink-muted">{label}</td>
      {plans.map((p) => {
        const cell = coverageCell(status(p.plan_id))
        return (
          <td key={p.plan_id} className={`px-3 py-2 ${cell.cls}`}>
            {cell.text}
          </td>
        )
      })}
    </tr>
  )
}

function CompareSection({ label, span }: { label: string; span: number }) {
  return (
    <tr>
      <td className="sticky left-0 z-10 bg-accent-soft px-3 py-1.5 text-xs font-semibold uppercase tracking-wide text-accent">
        {label}
      </td>
      <td className="bg-accent-soft" colSpan={span} />
    </tr>
  )
}

function CompareMoneyRow({
  label,
  plans,
  pick,
  suffix,
}: {
  label: string
  plans: CompareResponse["plans"]
  pick: (p: CompareResponse["plans"][number]) => number | null
  suffix?: string
}) {
  const vals = plans.map(pick).filter((v): v is number => v !== null)
  const best = vals.length ? Math.min(...vals) : null
  return (
    <tr className="border-t border-line">
      <td className="sticky left-0 z-10 bg-canvas px-3 py-2 text-ink-muted">{label}</td>
      {plans.map((p) => {
        const v = pick(p)
        return (
          <td
            key={p.plan_id}
            className={`px-3 py-2 tabular-nums ${best !== null && v === best ? "font-semibold text-emerald-700 dark:text-emerald-300" : "text-ink"}`}
          >
            {v !== null ? `${money(v)}${suffix ?? ""}` : "—"}
          </td>
        )
      })}
    </tr>
  )
}
