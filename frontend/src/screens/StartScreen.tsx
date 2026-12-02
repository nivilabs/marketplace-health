import { useState } from "react"
import { Link } from "react-router-dom"
import { fetchStart } from "../lib/api"

type Choice = "marketplace" | "medicare" | "medicaid" | "state-exchange"

// Medicare/Medicaid are fixed external links with no per-ZIP decision behind
// them, unlike the state-marketplace logic below — so they stay as plain
// constants here rather than requiring a backend round trip. The backend
// also returns these same two URLs in /v1/start's response for the choices
// that do need server-side logic.
const MEDICARE_URL = "https://www.medicare.gov/plan-compare/"
const MEDICAID_CONTACTS_URL = "https://www.medicaid.gov/about-us/where-can-people-get-help-medicaid-chip"

export default function StartScreen() {
  const [zip, setZip] = useState("")
  const [choice, setChoice] = useState<Choice>("marketplace")
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState<
    | { kind: "continue" }
    | { kind: "not-launched"; state: string }
    | { kind: "invalid-zip" }
    | { kind: "network-error" }
    | { kind: "state-exchange"; state: string; name: string; url: string }
    | { kind: "uses-healthcare-gov"; state: string }
    | null
  >(null)

  async function handleContinue() {
    if (choice === "medicare") {
      window.open(MEDICARE_URL, "_blank", "noopener,noreferrer")
      return
    }
    if (choice === "medicaid") {
      window.open(MEDICAID_CONTACTS_URL, "_blank", "noopener,noreferrer")
      return
    }

    const digits = zip.trim()
    if (!/^\d{5}$/.test(digits)) {
      setResult({ kind: "invalid-zip" })
      return
    }

    setLoading(true)
    const outcome = await fetchStart(digits)
    setLoading(false)

    if (!outcome.ok) {
      setResult(outcome.reason === "invalid-zip" ? { kind: "invalid-zip" } : { kind: "network-error" })
      return
    }

    const { state, state_name, links, launched } = outcome.data

    if (choice === "state-exchange") {
      if (links.state_marketplace) {
        setResult({
          kind: "state-exchange",
          state,
          name: links.state_marketplace.name,
          url: links.state_marketplace.url,
        })
      } else {
        setResult({ kind: "uses-healthcare-gov", state: state_name })
      }
      return
    }

    // choice === "marketplace"
    if (links.state_marketplace) {
      setResult({
        kind: "state-exchange",
        state,
        name: links.state_marketplace.name,
        url: links.state_marketplace.url,
      })
      return
    }

    if (!launched) {
      setResult({ kind: "not-launched", state: state_name })
      return
    }

    setResult({ kind: "continue" })
  }

  const choices: { id: Choice; label: string; hint: string }[] = [
    {
      id: "marketplace",
      label: "I have a HealthCare.gov application with a tax credit",
      hint: "You've applied and your eligibility notice shows a monthly amount.",
    },
    { id: "medicare", label: "I'm shopping for Medicare", hint: "Opens Medicare.gov's plan finder." },
    { id: "medicaid", label: "I'm shopping for Medicaid or CHIP", hint: "Opens Medicaid.gov." },
    {
      id: "state-exchange",
      label: "My state runs its own marketplace",
      hint: "Enter your ZIP below and we'll send you to the right site.",
    },
  ]

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 px-4 py-10 text-slate-900 dark:text-slate-100">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold">What are you shopping for?</h1>
        <p className="text-sm text-slate-600 dark:text-slate-400">
          We don't ask for names or income. Nothing you enter is saved on our servers.
        </p>
      </header>

      <fieldset className="grid gap-3">
        <legend className="sr-only">Shopping for</legend>
        {choices.map((c) => (
          <label
            key={c.id}
            className={`cursor-pointer rounded-lg border p-4 transition-colors ${
              choice === c.id
                ? "border-sky-500 bg-sky-50 dark:border-sky-400 dark:bg-sky-950"
                : "border-slate-300 dark:border-slate-700"
            }`}
          >
            <div className="flex items-start gap-3">
              <input
                type="radio"
                name="choice"
                className="mt-1"
                checked={choice === c.id}
                onChange={() => {
                  setChoice(c.id)
                  setResult(null)
                }}
              />
              <span>
                <span className="block font-medium">{c.label}</span>
                <span className="block text-sm text-slate-600 dark:text-slate-400">{c.hint}</span>
              </span>
            </div>
          </label>
        ))}
      </fieldset>

      {(choice === "marketplace" || choice === "state-exchange") && (
        <div className="grid gap-1">
          <label htmlFor="zip" className="text-sm font-medium">
            ZIP code
          </label>
          <input
            id="zip"
            inputMode="numeric"
            maxLength={5}
            value={zip}
            onChange={(e) => {
              setZip(e.target.value.replace(/\D/g, ""))
              setResult(null)
            }}
            placeholder="78701"
            className="w-32 rounded-md border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-900"
          />
        </div>
      )}

      <button
        onClick={handleContinue}
        disabled={loading}
        className="rounded-md bg-sky-600 px-4 py-2 font-medium text-white hover:bg-sky-700 disabled:opacity-60"
      >
        {loading ? "Checking…" : "Continue"}
      </button>

      {result?.kind === "invalid-zip" && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          That doesn't look like a valid ZIP code. Please check it and try again.
        </p>
      )}

      {result?.kind === "network-error" && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          We couldn't reach the server just now. Please try again in a moment.
        </p>
      )}

      {result?.kind === "state-exchange" && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          Your state runs its own marketplace.{" "}
          <a href={result.url} target="_blank" rel="noopener noreferrer" className="underline">
            Continue to {result.name}
          </a>
          .
        </p>
      )}

      {result?.kind === "uses-healthcare-gov" && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          {result.state} doesn't run its own marketplace — it uses HealthCare.gov.
          Choose "I have a HealthCare.gov application with a tax credit" instead.
        </p>
      )}

      {result?.kind === "not-launched" && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          {result.state} uses HealthCare.gov, but this beta only covers Texas so far.
          More states are coming soon.
        </p>
      )}

      {result?.kind === "continue" && (
        <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">
          ZIP confirmed for Texas. The next screen (tax credit) isn't built yet — this is where it
          will go.
        </p>
      )}

      <footer className="mt-auto pt-6 text-center text-sm">
        <Link to="/about" className="text-slate-500 hover:underline dark:text-slate-400">
          About
        </Link>
      </footer>
    </main>
  )
}
