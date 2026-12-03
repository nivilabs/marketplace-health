import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { fetchProfiles, type ProfilesInfo, type Weights } from "../lib/api"
import { loadHousehold, saveHousehold, type Preferences } from "../lib/household"

// "Bronze" includes CMS's "Expanded Bronze" variant. (TX 2027 has no Platinum.)
const METAL_OPTIONS = [
  { label: "Bronze", values: ["Bronze", "Expanded Bronze"] },
  { label: "Silver", values: ["Silver"] },
  { label: "Gold", values: ["Gold"] },
]

const WEIGHT_KEYS: (keyof Weights)[] = ["cost", "sliderFit", "niceToHave", "quality"]
const WEIGHT_LABELS: Record<keyof Weights, string> = {
  cost: "Cost",
  sliderFit: "Slider fit",
  niceToHave: "Nice-to-have coverage",
  quality: "Quality",
}

// Keep the four weights summing to exactly 100: set the moved one, then
// spread the remainder across the others in proportion to their current
// values, and push any rounding drift onto the last one. (docs/design.md:
// "Moving one rebalances the others so they always add up to 100.")
function rebalance(weights: Weights, changed: keyof Weights, value: number): Weights {
  const clamped = Math.max(0, Math.min(100, value))
  const others = WEIGHT_KEYS.filter((k) => k !== changed)
  const othersSum = others.reduce((s, k) => s + weights[k], 0)
  const remaining = 100 - clamped
  const next = { ...weights, [changed]: clamped }
  others.forEach((k) => {
    next[k] = othersSum === 0 ? Math.floor(remaining / others.length) : Math.round((remaining * weights[k]) / othersSum)
  })
  const drift = 100 - WEIGHT_KEYS.reduce((s, k) => s + next[k], 0)
  next[others[others.length - 1]] += drift
  return next
}

function SliderRow({
  label,
  value,
  min,
  max,
  step,
  strict,
  onValue,
  onStrict,
}: {
  label: string
  value: number
  min: number
  max: number
  step: number
  strict: boolean
  onValue: (v: number) => void
  onStrict: (b: boolean) => void
}) {
  return (
    <div className="grid gap-2">
      <div className="flex items-center justify-between">
        <label className="text-sm font-medium text-ink">{label}</label>
        <div className="flex items-center gap-2">
          <span className="text-ink-muted">$</span>
          <input
            inputMode="numeric"
            value={value}
            onChange={(e) => onValue(Number(e.target.value.replace(/\D/g, "") || 0))}
            className="w-20 rounded-md border border-line bg-surface px-2 py-1 text-right text-ink"
          />
        </div>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={Math.min(value, max)}
        onChange={(e) => onValue(Number(e.target.value))}
        className="w-full accent-[var(--color-accent)]"
      />
      <label className="flex items-center gap-2 text-sm text-ink-muted">
        <input
          type="checkbox"
          className="accent-[var(--color-accent)]"
          checked={strict}
          onChange={(e) => onStrict(e.target.checked)}
        />
        Strict — hide plans over this amount
      </label>
    </div>
  )
}

export default function PreferencesScreen() {
  const navigate = useNavigate()
  const [data, setData] = useState<ProfilesInfo | null>(null)
  const [loadError, setLoadError] = useState(false)
  const [prefs, setPrefs] = useState<Preferences | null>(null)
  const [showRanking, setShowRanking] = useState(false)

  useEffect(() => {
    fetchProfiles()
      .then((info) => {
        setData(info)
        const stored = loadHousehold().preferences
        if (stored) {
          setPrefs(stored)
          return
        }
        const medium = info.profiles.find((p) => p.id === "medium") ?? info.profiles[0]
        setPrefs({
          profile: medium.id,
          copay: medium.targets.copay,
          deductible: medium.targets.deductible,
          oopMax: medium.targets.oopMax,
          copayStrict: false,
          deductibleStrict: false,
          oopMaxStrict: false,
          careLevel: "medium",
          weights: medium.weights,
          matchDoctors: false,
          matchMedicines: false,
        })
      })
      .catch(() => setLoadError(true))
  }, [])

  function applyProfile(id: "low" | "medium" | "high") {
    if (!data || !prefs) return
    const p = data.profiles.find((x) => x.id === id)
    if (!p) return
    setPrefs({
      ...prefs,
      profile: id,
      copay: p.targets.copay,
      deductible: p.targets.deductible,
      oopMax: p.targets.oopMax,
      weights: p.weights,
    })
  }

  // Moving any slider detaches from the named profile. (design doc)
  function setSlider(key: "copay" | "deductible" | "oopMax", value: number) {
    if (!prefs) return
    setPrefs({ ...prefs, [key]: value, profile: "custom" })
  }

  function resetWeights() {
    if (!data || !prefs) return
    const base = prefs.profile === "custom" ? "medium" : prefs.profile
    const p = data.profiles.find((x) => x.id === base)
    if (p) setPrefs({ ...prefs, weights: p.weights })
  }

  if (loadError) {
    return (
      <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-4 px-4 py-10">
        <p className="rounded-md bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          We couldn't load preference options just now. Please refresh in a moment.
        </p>
        <Link to="/family" className="text-sm text-accent hover:underline">
          &larr; Back
        </Link>
      </main>
    )
  }

  if (!data || !prefs) {
    return (
      <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-4 px-4 py-10">
        <p className="text-sm text-ink-muted">Loading preferences…</p>
      </main>
    )
  }

  const weightSum = WEIGHT_KEYS.reduce((s, k) => s + prefs.weights[k], 0)

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 px-4 py-10">
      <button onClick={() => navigate("/family")} className="w-fit text-sm text-accent hover:underline">
        &larr; Back
      </button>

      <header className="space-y-2">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-ink">Preferences</h1>
        <p className="text-sm text-ink-muted">
          Pick a starting point, then fine-tune. These set how we rank the plans that keep everyone's
          must-keep doctors and medicines.
        </p>
      </header>

      {/* Profile cards */}
      <div className="grid gap-3 sm:grid-cols-3">
        {data.profiles.map((p) => (
          <button
            key={p.id}
            type="button"
            onClick={() => applyProfile(p.id)}
            className={`grid gap-1 rounded-lg border p-4 text-left shadow-sm transition-colors ${
              prefs.profile === p.id ? "border-accent bg-accent-soft" : "border-line bg-surface"
            }`}
          >
            <span className="font-medium text-ink">{p.label}</span>
            <span className="text-sm text-ink-muted">{p.blurb}</span>
          </button>
        ))}
      </div>
      {prefs.profile === "custom" && (
        <p className="-mt-3 text-sm text-ink-muted">Custom — you've adjusted a slider.</p>
      )}

      {/* Sliders */}
      <div className="grid gap-5 rounded-lg border border-line bg-surface p-4 shadow-sm">
        <SliderRow
          label="Copay per primary care visit"
          value={prefs.copay}
          min={data.sliders.copay.min}
          max={data.sliders.copay.max}
          step={data.sliders.copay.step}
          strict={prefs.copayStrict}
          onValue={(v) => setSlider("copay", v)}
          onStrict={(b) => {
            setPrefs({ ...prefs, copayStrict: b })
          }}
        />
        <SliderRow
          label="Deductible"
          value={prefs.deductible}
          min={data.sliders.deductible.min}
          max={data.sliders.deductible.max}
          step={data.sliders.deductible.step}
          strict={prefs.deductibleStrict}
          onValue={(v) => setSlider("deductible", v)}
          onStrict={(b) => {
            setPrefs({ ...prefs, deductibleStrict: b })
          }}
        />
        <SliderRow
          label="Out-of-pocket max"
          value={prefs.oopMax}
          min={data.sliders.oopMax.min}
          max={data.sliders.oopMax.max}
          step={data.sliders.oopMax.step}
          strict={prefs.oopMaxStrict}
          onValue={(v) => setSlider("oopMax", v)}
          onStrict={(b) => {
            setPrefs({ ...prefs, oopMaxStrict: b })
          }}
        />
      </div>

      {/* Must-match coverage */}
      <fieldset className="grid gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm">
        <legend className="px-1 text-sm font-medium text-ink">Keep my doctors &amp; medicines</legend>
        <p className="text-sm text-ink-muted">
          Turn these on to only see plans that cover everyone you listed. We check each plan against
          HealthCare.gov's network and drug lists.
        </p>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            className="h-4 w-4 accent-[var(--color-accent)]"
            checked={!!prefs.matchDoctors}
            onChange={(e) => setPrefs({ ...prefs, matchDoctors: e.target.checked })}
          />
          Only show plans that cover <strong>my doctors</strong>
        </label>
        <label className="flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            className="h-4 w-4 accent-[var(--color-accent)]"
            checked={!!prefs.matchMedicines}
            onChange={(e) => setPrefs({ ...prefs, matchMedicines: e.target.checked })}
          />
          Only show plans that cover <strong>my medicines</strong>
        </label>
      </fieldset>

      {/* Metal level filter */}
      <fieldset className="grid gap-2 rounded-lg border border-line bg-surface p-4 shadow-sm">
        <legend className="px-1 text-sm font-medium text-ink">Plan categories (metal)</legend>
        <p className="text-sm text-ink-muted">
          Leave all unchecked to see every category. Gold/Silver have higher premiums but lower
          deductibles — often the better value when a large tax credit covers the premium.
        </p>
        <div className="flex flex-wrap gap-2">
          {METAL_OPTIONS.map((m) => {
            const on = (prefs.metalLevels ?? []).some((v) => m.values.includes(v))
            return (
              <label
                key={m.label}
                className={`cursor-pointer rounded-md border px-3 py-1.5 text-sm shadow-sm transition-colors ${
                  on ? "border-accent bg-accent-soft text-ink" : "border-line bg-surface text-ink"
                }`}
              >
                <input
                  type="checkbox"
                  className="sr-only"
                  checked={on}
                  onChange={(e) => {
                    const cur = new Set(prefs.metalLevels ?? [])
                    m.values.forEach((v) => (e.target.checked ? cur.add(v) : cur.delete(v)))
                    setPrefs({ ...prefs, metalLevels: [...cur] })
                  }}
                />
                {m.label}
              </label>
            )
          })}
        </div>
      </fieldset>

      {/* Care level */}
      <fieldset className="grid gap-2">
        <legend className="text-sm font-medium text-ink">How much care do you expect to use?</legend>
        <div className="flex flex-wrap gap-2">
          {data.careLevels.map((c) => (
            <label
              key={c.id}
              title={c.blurb}
              className={`cursor-pointer rounded-md border px-4 py-2 text-sm shadow-sm transition-colors ${
                prefs.careLevel === c.id ? "border-accent bg-accent-soft text-ink" : "border-line bg-surface text-ink"
              }`}
            >
              <input
                type="radio"
                name="careLevel"
                className="sr-only"
                checked={prefs.careLevel === c.id}
                onChange={() => {
                  setPrefs({ ...prefs, careLevel: c.id })
                }}
              />
              {c.label}
            </label>
          ))}
        </div>
      </fieldset>

      {/* How we rank (foldable) */}
      <div className="rounded-lg border border-line bg-surface shadow-sm">
        <button
          type="button"
          onClick={() => setShowRanking((s) => !s)}
          className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-medium text-ink"
          aria-expanded={showRanking}
        >
          How we rank
          <span className="text-ink-muted">{showRanking ? "−" : "+"}</span>
        </button>
        {showRanking && (
          <div className="grid gap-4 border-t border-line p-4">
            <p className="text-sm text-ink-muted">
              Among the plans that keep every must-keep doctor and medicine, these decide what matters
              most. They always add up to 100.
            </p>
            {WEIGHT_KEYS.map((k) => (
              <div key={k} className="grid gap-1">
                <div className="flex items-center justify-between text-sm">
                  <span className="text-ink">{WEIGHT_LABELS[k]}</span>
                  <span className="text-ink-muted">{prefs.weights[k]}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={1}
                  value={prefs.weights[k]}
                  onChange={(e) => {
                    setPrefs({ ...prefs, weights: rebalance(prefs.weights, k, Number(e.target.value)) })
                  }}
                  className="w-full accent-[var(--color-accent)]"
                />
              </div>
            ))}
            <div className="flex items-center justify-between">
              <span className="text-sm text-ink-muted">Total: {weightSum}</span>
              <button type="button" onClick={resetWeights} className="text-sm text-accent hover:underline">
                Reset to profile defaults
              </button>
            </div>
          </div>
        )}
      </div>

      <button
        onClick={() => {
          saveHousehold({ preferences: prefs })
          navigate("/results")
        }}
        className="rounded-md bg-accent px-4 py-2 font-medium text-accent-ink hover:opacity-90"
      >
        See my plans
      </button>

      <p className="text-xs text-ink-muted">
        <Link to="/about" className="underline">
          Information only
        </Link>
        . Nothing you enter is saved on our servers — this stays in your browser.
      </p>
    </main>
  )
}
