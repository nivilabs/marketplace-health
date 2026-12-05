// Shared wording so the Start screen and About page say exactly the same
// thing rather than two hand-maintained copies drifting apart. Not legal
// advice — reviewed by a lawyer before the repo goes public per CLAUDE.md
// ("Repository and open source" section).
export default function Disclaimer() {
  return (
    <p className="rounded-md border border-line bg-surface p-3 text-xs leading-relaxed text-ink-muted">
      <strong className="text-ink">Information and educational purposes only.</strong> This tool is not
      affiliated with, endorsed by, or sponsored by HealthCare.gov or the Centers for Medicare &amp;
      Medicaid Services (CMS), and it does not sell insurance, enroll anyone in a plan, or earn a
      commission. Plan data comes from CMS's own public files and may lag, be incomplete, or differ from
      what a plan actually covers for you — <strong className="text-ink">always confirm the premium,
      deductible, and whether your doctors and medicines are covered directly on HealthCare.gov</strong>{" "}
      before you enroll. We don't endorse or recommend any particular plan or insurer; the rankings shown
      reflect only the preferences you entered, applied to the data we have. Choosing a health plan is
      your decision, based on your own circumstances — we are not responsible for, and accept no
      liability for, any choice made using this tool.
    </p>
  )
}
