import { Volume2, VolumeX } from 'lucide-react'
import { useT } from '../../lib/i18n'

export function QuietToggle({ quiet, onChange }: { quiet: boolean; onChange: (quiet: boolean) => void }) {
  const t = useT()
  return (
    <label className="flex cursor-pointer items-center gap-3 text-sm text-sb-text-muted">
      {quiet ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
      <span>{t('sb.quiet')}</span>
      <button
        type="button"
        role="switch"
        aria-checked={quiet}
        onClick={() => onChange(!quiet)}
        className={`relative h-6 w-11 rounded-full transition-colors ${quiet ? 'bg-state-success' : 'bg-sb-surface ring-1 ring-sb-text-muted/40'}`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-sb-text transition-transform ${quiet ? 'translate-x-5' : 'translate-x-0.5'}`}
        />
      </button>
    </label>
  )
}
