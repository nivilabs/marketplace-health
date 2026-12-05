import { useEffect, useState } from "react"
import { useNavigate } from "react-router-dom"
import Disclaimer from "../components/Disclaimer"
import { fetchLinks, fetchStart, type LinksInfo } from "../lib/api"
import { loadHousehold, saveHousehold } from "../lib/household"

type Choice = "marketplace" | "medicare" | "medicaid" | "state-exchange"

export default function StartScreen() {
  const navigate = useNavigate()
  // Restored from storage, not just reset to "" — otherwise navigating away
  // (e.g. to /tax-credit) and back loses whatever ZIP the user already typed.
  const [zip, setZip] = useState(() => loadHousehold().zip ?? "")
  const [choice, setChoice] = useState<Choice>("marketplace")
  const [loading, setLoading] = useState(false)
  const [links, setLinks] = useState<LinksInfo | null>(null)
  const [result, setResult] = useState<
    | { kind: "not-launched"; state: string }
    | { kind: "invalid-zip" }
    | { kind: "network-error" }
    | { kind: "state-exchange"; state: string; name: string; url: string }
    | { kind: "uses-healthcare-gov"; state: string }
    | null
  >(null)

  // Prefetched on mount so clicking "Continue" for Medicare/Medicaid opens
  // the link instantly instead of waiting on a request (and a cold-start,
  // since the backend scales to zero when idle).
  useEffect(() => {
    fetchLinks()
      .then(setLinks)
      .catch(() => setLinks(null))
  }, [])

  async function handleContinue() {
    if (choice === "medicare" || choice === "medicaid") {
      setLoading(true)
      const resolved = links ?? (await fetchLinks().catch(() => null))
      setLoading(false)
      if (!resolved) {
        setResult({ kind: "network-error" })
        return
      }
      window.open(resolved[choice], "_blank", "noopener,noreferrer")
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

    const { state, state_name, links: startLinks, launched } = outcome.data

    if (choice === "state-exchange") {
      if (startLinks.state_marketplace) {
        setResult({
          kind: "state-exchange",
          state,
          name: startLinks.state_marketplace.name,
          url: startLinks.state_marketplace.url,
        })
      } else {
        setResult({ kind: "uses-healthcare-gov", state: state_name })
      }
      return
    }

    // choice === "marketplace"
    if (startLinks.state_marketplace) {
      setResult({
        kind: "state-exchange",
        state,
        name: startLinks.state_marketplace.name,
        url: startLinks.state_marketplace.url,
      })
      return
    }

    if (!launched) {
      setResult({ kind: "not-launched", state: state_name })
      return
    }

    navigate("/tax-credit")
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
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 px-4 py-10">
      <header className="space-y-2">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-ink">
          What are you shopping for?
        </h1>
        <p className="text-sm text-ink-muted">
          We don't ask for names or income. Nothing you enter is saved on our servers.
        </p>
      </header>

      <p className="rounded-md border border-line bg-surface p-3 text-sm text-ink-muted">
        This tool covers plans sold on <strong className="text-ink">HealthCare.gov</strong>, the federal
        marketplace. A number of states run their own marketplace instead (for example California, New
        York, and Washington) — if yours is one of them, we don't have that state's plan data, but we'll
        point you to the right site below.
      </p>

      <fieldset className="grid gap-3">
        <legend className="sr-only">Shopping for</legend>
        {choices.map((c) => (
          <label
            key={c.id}
            className={`cursor-pointer rounded-lg border p-4 shadow-sm transition-colors ${
              choice === c.id ? "border-accent bg-accent-soft" : "border-line bg-surface"
            }`}
          >
            <div className="flex items-start gap-3">
              <input
                type="radio"
                name="choice"
                className="mt-1 accent-[var(--color-accent)]"
                checked={choice === c.id}
                onChange={() => {
                  setChoice(c.id)
                  setResult(null)
                }}
              />
              <span>
                <span className="block font-medium text-ink">{c.label}</span>
                <span className="block text-sm text-ink-muted">{c.hint}</span>
              </span>
            </div>
          </label>
        ))}
      </fieldset>

      {(choice === "marketplace" || choice === "state-exchange") && (
        <div className="grid gap-1">
          <label htmlFor="zip" className="text-sm font-medium text-ink">
            ZIP code
          </label>
          <input
            id="zip"
            inputMode="numeric"
            maxLength={5}
            value={zip}
            onChange={(e) => {
              const digits = e.target.value.replace(/\D/g, "")
              setZip(digits)
              saveHousehold({ zip: digits })
              setResult(null)
            }}
            placeholder="78701"
            className="w-32 rounded-md border border-line bg-surface px-3 py-2 text-ink"
          />
        </div>
      )}

      <button
        onClick={handleContinue}
        disabled={loading}
        className="rounded-md bg-accent px-4 py-2 font-medium text-accent-ink hover:opacity-90 disabled:opacity-60"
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
          {result.state} uses HealthCare.gov, but we don't have its plan data loaded yet.
          More states are coming soon.
        </p>
      )}

      <Disclaimer />
    </main>
  )
}
