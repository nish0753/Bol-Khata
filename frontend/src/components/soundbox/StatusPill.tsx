import { useT, type TKey } from '../../lib/i18n'
import type { Phase } from './types'

const LABELS: Record<Phase, { text: TKey; dot: string; ring: string }> = {
  ready: { text: 'status.ready', dot: 'bg-state-success', ring: 'ring-state-success/40' },
  listening: { text: 'status.listening', dot: 'bg-state-error animate-pulse', ring: 'ring-state-error/50' },
  processing: { text: 'status.processing', dot: 'bg-state-warning animate-pulse', ring: 'ring-state-warning/50' },
  clarify: { text: 'status.clarify', dot: 'bg-state-warning', ring: 'ring-state-warning/50' },
}

export function StatusPill({ phase }: { phase: Phase }) {
  const t = useT()
  const label = LABELS[phase]
  return (
    <div
      role="status"
      aria-live="polite"
      className={`inline-flex items-center gap-2 rounded-full bg-sb-surface px-4 py-1.5 text-sm font-medium text-sb-text ring-1 ${label.ring}`}
    >
      <span className={`h-2.5 w-2.5 rounded-full ${label.dot}`} />
      {t(label.text)}
    </div>
  )
}
