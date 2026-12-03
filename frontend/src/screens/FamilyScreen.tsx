import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { loadHousehold, saveHousehold, type NamedPick, type Person } from "../lib/household"

function makePerson(role: Person["role"]): Person {
  return { id: crypto.randomUUID(), role, doctors: [], medicines: [] }
}

function personLabel(people: Person[], person: Person): string {
  const sameRole = people.filter((p) => p.role === person.role)
  const index = sameRole.findIndex((p) => p.id === person.id)
  return person.role === "parent" ? `Parent ${index + 1}` : `Child ${index + 1}`
}

export default function FamilyScreen() {
  const navigate = useNavigate()
  const stored = loadHousehold()

  const [people, setPeople] = useState<Person[]>(
    () => stored.people ?? [makePerson("parent"), makePerson("parent")],
  )
  const [everyoneOnApplication, setEveryoneOnApplication] = useState(
    stored.everyoneOnApplication ?? false,
  )
  const [doctorInput, setDoctorInput] = useState<Record<string, string>>({})
  const [medicineInput, setMedicineInput] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const parentCount = people.filter((p) => p.role === "parent").length

  function updatePerson(id: string, patch: Partial<Person>) {
    setPeople((prev) => prev.map((p) => (p.id === id ? { ...p, ...patch } : p)))
    setError(null)
    setSaved(false)
  }

  function removePerson(id: string) {
    if (people.length <= 1) return
    setPeople((prev) => prev.filter((p) => p.id !== id))
    setError(null)
    setSaved(false)
  }

  function addPick(personId: string, field: "doctors" | "medicines", name: string) {
    const trimmed = name.trim()
    if (!trimmed) return
    setPeople((prev) =>
      prev.map((p) =>
        p.id === personId ? { ...p, [field]: [...p[field], { name: trimmed, mustKeep: true }] } : p,
      ),
    )
    setError(null)
    setSaved(false)
  }

  function togglePick(personId: string, field: "doctors" | "medicines", index: number) {
    setPeople((prev) =>
      prev.map((p) => {
        if (p.id !== personId) return p
        const next = [...p[field]]
        next[index] = { ...next[index], mustKeep: !next[index].mustKeep }
        return { ...p, [field]: next }
      }),
    )
    setSaved(false)
  }

  function removePick(personId: string, field: "doctors" | "medicines", index: number) {
    setPeople((prev) =>
      prev.map((p) => (p.id === personId ? { ...p, [field]: p[field].filter((_, i) => i !== index) } : p)),
    )
    setSaved(false)
  }

  function handleContinue() {
    setSaved(false)

    for (const person of people) {
      const label = personLabel(people, person)
      if (person.age === undefined || Number.isNaN(person.age) || person.age < 0 || person.age > 120) {
        setError(`Enter a valid age for ${label}.`)
        return
      }
      if (person.tobacco === undefined) {
        setError(`Let us know whether ${label} uses tobacco.`)
        return
      }
    }

    if (!everyoneOnApplication) {
      setError("Please confirm everyone listed is on your HealthCare.gov application.")
      return
    }

    setError(null)
    saveHousehold({ people, everyoneOnApplication })
    setSaved(true)
  }

  function pickChips(person: Person, field: "doctors" | "medicines") {
    return (
      <div className="flex flex-wrap gap-2">
        {person[field].map((pick: NamedPick, i: number) => (
          <span
            key={`${pick.name}-${i}`}
            className="inline-flex items-center gap-2 rounded-full border border-line bg-canvas px-3 py-1 text-sm text-ink"
          >
            {pick.name}
            <button
              type="button"
              onClick={() => togglePick(person.id, field, i)}
              className={`rounded-full px-2 py-0.5 text-xs font-medium ${
                pick.mustKeep ? "bg-accent text-accent-ink" : "bg-line text-ink-muted"
              }`}
            >
              {pick.mustKeep ? "Must keep" : "Nice to have"}
            </button>
            <button
              type="button"
              onClick={() => removePick(person.id, field, i)}
              aria-label={`Remove ${pick.name}`}
              className="text-ink-muted hover:text-ink"
            >
              &times;
            </button>
          </span>
        ))}
      </div>
    )
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 px-4 py-10">
      <button onClick={() => navigate("/tax-credit")} className="w-fit text-sm text-accent hover:underline">
        &larr; Back
      </button>

      <header className="space-y-2">
        <h1 className="font-display text-3xl font-semibold tracking-tight text-ink">Family</h1>
        <p className="text-sm text-ink-muted">
          One row per person. No names, income, or other personal details — just age, tobacco use,
          and anyone's doctors or medicines you want to keep.
        </p>
      </header>

      <div className="grid gap-4">
        {people.map((person) => {
          const label = personLabel(people, person)
          const canRemove = people.length > 1
          return (
            <div key={person.id} className="grid gap-3 rounded-lg border border-line bg-surface p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="font-medium text-ink">{label}</h2>
                {canRemove && (
                  <button
                    type="button"
                    onClick={() => removePerson(person.id)}
                    className="text-sm text-ink-muted hover:text-ink"
                  >
                    Remove
                  </button>
                )}
              </div>

              <div className="flex flex-wrap items-end gap-4">
                <div className="grid gap-1">
                  <label htmlFor={`age-${person.id}`} className="text-sm font-medium text-ink">
                    Age
                  </label>
                  <input
                    id={`age-${person.id}`}
                    inputMode="numeric"
                    maxLength={3}
                    value={person.age ?? ""}
                    onChange={(e) => {
                      const digits = e.target.value.replace(/\D/g, "")
                      updatePerson(person.id, { age: digits === "" ? undefined : Number(digits) })
                    }}
                    placeholder="0"
                    className="w-20 rounded-md border border-line bg-surface px-3 py-2 text-ink"
                  />
                </div>

                <fieldset className="grid gap-1">
                  <legend className="text-sm font-medium text-ink">Uses tobacco?</legend>
                  <div className="flex gap-2">
                    {[
                      { id: true, label: "Yes" },
                      { id: false, label: "No" },
                    ].map((o) => (
                      <label
                        key={String(o.id)}
                        className={`cursor-pointer rounded-md border px-3 py-2 text-sm shadow-sm transition-colors ${
                          person.tobacco === o.id
                            ? "border-accent bg-accent-soft text-ink"
                            : "border-line bg-surface text-ink"
                        }`}
                      >
                        <input
                          type="radio"
                          name={`tobacco-${person.id}`}
                          className="sr-only"
                          checked={person.tobacco === o.id}
                          onChange={() => updatePerson(person.id, { tobacco: o.id })}
                        />
                        {o.label}
                      </label>
                    ))}
                  </div>
                </fieldset>
              </div>

              <div className="grid gap-1">
                <label htmlFor={`doctor-${person.id}`} className="text-sm font-medium text-ink">
                  Doctors (optional)
                </label>
                {pickChips(person, "doctors")}
                <div className="flex gap-2">
                  <input
                    id={`doctor-${person.id}`}
                    value={doctorInput[person.id] ?? ""}
                    onChange={(e) => setDoctorInput((prev) => ({ ...prev, [person.id]: e.target.value }))}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault()
                        addPick(person.id, "doctors", doctorInput[person.id] ?? "")
                        setDoctorInput((prev) => ({ ...prev, [person.id]: "" }))
                      }
                    }}
                    placeholder="Type a doctor's name"
                    className="flex-1 rounded-md border border-line bg-surface px-3 py-2 text-ink"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      addPick(person.id, "doctors", doctorInput[person.id] ?? "")
                      setDoctorInput((prev) => ({ ...prev, [person.id]: "" }))
                    }}
                    className="rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-accent-soft"
                  >
                    Add
                  </button>
                </div>
              </div>

              <div className="grid gap-1">
                <label htmlFor={`medicine-${person.id}`} className="text-sm font-medium text-ink">
                  Medicines (optional)
                </label>
                {pickChips(person, "medicines")}
                <div className="flex gap-2">
                  <input
                    id={`medicine-${person.id}`}
                    value={medicineInput[person.id] ?? ""}
                    onChange={(e) => setMedicineInput((prev) => ({ ...prev, [person.id]: e.target.value }))}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault()
                        addPick(person.id, "medicines", medicineInput[person.id] ?? "")
                        setMedicineInput((prev) => ({ ...prev, [person.id]: "" }))
                      }
                    }}
                    placeholder="Type a medicine's name"
                    className="flex-1 rounded-md border border-line bg-surface px-3 py-2 text-ink"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      addPick(person.id, "medicines", medicineInput[person.id] ?? "")
                      setMedicineInput((prev) => ({ ...prev, [person.id]: "" }))
                    }}
                    className="rounded-md border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-accent-soft"
                  >
                    Add
                  </button>
                </div>
              </div>
            </div>
          )
        })}
      </div>

      <div className="flex flex-wrap gap-3">
        {parentCount < 2 && (
          <button
            type="button"
            onClick={() => setPeople((prev) => [...prev, makePerson("parent")])}
            className="rounded-md border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-accent-soft"
          >
            Add second adult
          </button>
        )}
        <button
          type="button"
          onClick={() => setPeople((prev) => [...prev, makePerson("child")])}
          className="rounded-md border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-accent-soft"
        >
          Add child
        </button>
      </div>

      <label className="flex cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          className="mt-1 accent-[var(--color-accent)]"
          checked={everyoneOnApplication}
          onChange={(e) => {
            setEveryoneOnApplication(e.target.checked)
            setError(null)
            setSaved(false)
          }}
        />
        <span className="text-sm text-ink">
          Everyone listed here is on my HealthCare.gov application.
        </span>
      </label>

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
          Saved.{" "}
          <Link to="/preferences" className="underline">
            Continue to preferences
          </Link>
          .
        </p>
      )}
    </main>
  )
}
