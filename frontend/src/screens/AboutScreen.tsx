import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import Disclaimer from "../components/Disclaimer"
import { fetchVersion } from "../lib/api"

export default function AboutScreen() {
  const [version, setVersion] = useState<{ version: string; build_date: string } | "error" | null>(
    null,
  )

  useEffect(() => {
    fetchVersion()
      .then(setVersion)
      .catch(() => setVersion("error"))
  }, [])

  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col gap-6 px-4 py-10 text-ink">
      <Link to="/" className="text-sm text-accent hover:underline">
        &larr; Back
      </Link>

      <header className="space-y-2">
        <h1 className="font-display text-2xl font-semibold tracking-tight">About</h1>
        <p className="text-sm text-ink-muted">
          Information only. Not affiliated with HealthCare.gov or CMS.
        </p>
      </header>

      <section className="space-y-2">
        <p>
          This tool helps HealthCare.gov households compare plans that keep their doctors and
          medicines, then sends them back to HealthCare.gov to enroll. It never enrolls anyone and
          has no ads.
        </p>
        <p>
          Built by{" "}
          <a href="https://nivilabs.ai" target="_blank" rel="noopener noreferrer" className="underline">
            Nivi Labs
          </a>{" "}
          (AnalytixIO LLC), Austin, TX.
        </p>
        <p>
          Questions or feedback:{" "}
          <a href="mailto:info@nivilabs.ai" className="underline">
            info@nivilabs.ai
          </a>
        </p>
      </section>

      <section className="rounded-md border border-line bg-surface p-3 text-sm text-ink-muted">
        {version === null && "Checking backend version…"}
        {version === "error" && "Backend version unavailable right now."}
        {version && version !== "error" && (
          <>
            Backend version {version.version} (built {version.build_date})
          </>
        )}
      </section>

      <section className="space-y-2">
        <h2 className="font-display text-lg font-semibold">Disclaimer</h2>
        <Disclaimer />
      </section>
    </main>
  )
}
