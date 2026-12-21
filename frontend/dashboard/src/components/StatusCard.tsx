type Props = { label: string; value: string; tone?: 'neutral' | 'good' | 'bad' | 'warn'; note?: string }
export default function StatusCard({ label, value, tone = 'neutral', note }: Props) {
  const toneClass = { neutral: 'text-ink', good: 'text-good', bad: 'text-bad', warn: 'text-warn' }[tone]
  return (
    <div className="rounded-lg border border-line bg-surface p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className={`mt-2 text-2xl font-semibold ${toneClass}`}>{value}</p>
      {note && <p className="mt-2 text-sm text-muted">{note}</p>}
    </div>
  )
}
