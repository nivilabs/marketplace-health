import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import HelpTip from "../components/HelpTip"
import { loadHousehold, saveHousehold } from "../lib/household"

type Csr = "yes" | "no" | "unsure"

export default function TaxCreditScreen() {
  const navigate = useNavigate()
  const stored = loadHousehold()

  const [monthlyCredit, setMonthlyCredit] = useState(
    stored.monthlyTaxCredit !== undefined ? String(stored.monthlyTaxCredit) : "",
  )
  const [csr, setCsr] = useState<Csr | null>(stored.csr ?? null)
  const [useLess, setUseLess] = useState(stored.useLessThanFull ?? false)
  const [creditToUse, setCreditToUse] = useState(
    stored.creditToUse !== undefined ? String(stored.creditToUse) : "",
  )
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const csrOptions: { id: Csr; label: string }[] = [
    { id: "yes", label: "Yes" },
    { id: "no", label: "No" },
    { id: "unsure", label: "Not sure" },
  ]

  function handleContinue() {
    setSaved(false)

    const credit = Number(monthlyCredit)
    if (monthlyCredit.trim() === "" || Number.isNaN(credit) || credit < 0) {
      setError("Enter the monthly amount from your eligibility notice (0 or more).")
      return
    }

    if (!csr) {
      setError("Let us know whether your notice shows extra savings on Silver plans.")
      return
    }

    let toUse: number | undefined
    if (useLess) {
      toUse = Number(creditToUse)
      if (creditToUse.trim() === "" || Number.isNaN(toUse) || toUse < 0 || toUse > credit) {
        setError(`Enter an amount between $0 and $${credit} to use.`)
        return
      }
    }

    setError(null)
    saveHousehold({
      monthlyTaxCredit: credit,
      csr,
      useLessThanFull: useLess,
      creditToUse: useLess ? toUse : undefined,
    })
    setSaved(true)
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 px-4 py-10">
      <button
        onClick={() => navigate("/")}
        className="w-fit text-sm text-accent hover:underline"
      >
        &larr; Back
      </button>

      <header className="space-y-2">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-ink">Tax credit</h1>
        <p className="text-sm text-ink-muted">
          Enter the amount exactly as it appears on your HealthCare.gov eligibility notice.
        </p>
      </header>

      <div className="grid gap-1">
        <div className="flex items-center gap-1.5">
          <label htmlFor="monthly-credit" className="text-sm font-medium text-ink">
            Monthly tax credit
          </label>
          <HelpTip label="Where to find this on your eligibility notice">
            <p className="mb-2 text-ink-muted">
              Your HealthCare.gov eligibility notice has a "Results" section. Use the monthly
              amount shown there:
            </p>
            <div className="overflow-hidden rounded-md border border-line">
              <div className="bg-black px-3 py-1.5 text-sm font-bold text-white">Results</div>
              <div className="bg-white px-3 py-2 text-sm text-black">
                Premium tax credit available for this household:{" "}
                <span className="font-bold">$3,370/month</span>
              </div>
            </div>
            <p className="mt-2 text-xs text-ink-muted">
              Example only — enter your own household's amount, not $3,370.
            </p>
          </HelpTip>
        </div>
        <p className="text-sm text-ink-muted">
          Look for "Advance Premium Tax Credit" on your eligibility notice.
        </p>
        <div className="relative w-40">
          <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-ink-muted">
            $
          </span>
          <input
            id="monthly-credit"
            inputMode="decimal"
            value={monthlyCredit}
            onChange={(e) => {
              setMonthlyCredit(e.target.value.replace(/[^\d.]/g, ""))
              setError(null)
              setSaved(false)
            }}
            placeholder="0"
            className="w-full rounded-md border border-line bg-surface py-2 pl-7 pr-3 text-ink"
          />
        </div>
      </div>

      <fieldset className="grid gap-2">
        <legend className="text-sm font-medium text-ink">
          Does your notice show extra savings on Silver plans?
        </legend>
        <div className="flex gap-2">
          {csrOptions.map((o) => (
            <label
              key={o.id}
              className={`cursor-pointer rounded-md border px-4 py-2 text-sm shadow-sm transition-colors ${
                csr === o.id ? "border-accent bg-accent-soft text-ink" : "border-line bg-surface text-ink"
              }`}
            >
              <input
                type="radio"
                name="csr"
                className="sr-only"
                checked={csr === o.id}
                onChange={() => {
                  setCsr(o.id)
                  setError(null)
                  setSaved(false)
                }}
              />
              {o.label}
            </label>
          ))}
        </div>
      </fieldset>

      <label className="flex cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 accent-[var(--color-accent)]"
          checked={useLess}
          onChange={(e) => {
            setUseLess(e.target.checked)
            setError(null)
            setSaved(false)
          }}
        />
        <span>
          <span className="block font-medium text-ink">Use less than my full credit</span>
          <span className="block text-sm text-ink-muted">
            Applying less now can mean owing less (or getting more back) at tax time.
          </span>
        </span>
      </label>

      {useLess && (
        <div className="grid gap-1 pl-7">
          <label htmlFor="credit-to-use" className="text-sm font-medium text-ink">
            Amount to use
          </label>
          <div className="relative w-40">
            <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-ink-muted">
              $
            </span>
            <input
              id="credit-to-use"
              inputMode="decimal"
              value={creditToUse}
              onChange={(e) => {
                setCreditToUse(e.target.value.replace(/[^\d.]/g, ""))
                setError(null)
                setSaved(false)
              }}
              placeholder="0"
              className="w-full rounded-md border border-line bg-surface py-2 pl-7 pr-3 text-ink"
            />
          </div>
        </div>
      )}

      <button
        onClick={handleContinue}
        className="rounded-md bg-accent px-4 py-2 font-medium text-accent-ink hover:opacity-90"
      >
        Continue
      </button>

      {error && (
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          {error}
        </p>
      )}

      {saved && !error && (
        <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-900 dark:bg-emerald-950 dark:text-emerald-200">
          Saved. The next screen (family members) isn't built yet — this is where it will go.
        </p>
      )}

      <p className="text-xs text-ink-muted">
        <Link to="/about" className="underline">
          Information only
        </Link>
        . Nothing you enter is saved on our servers — this stays in your browser.
      </p>
    </main>
  )
}
