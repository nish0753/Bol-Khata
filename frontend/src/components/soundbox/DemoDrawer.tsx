import { ChevronDown, ChevronUp, MessageSquareText } from 'lucide-react'
import { DEMO_PHRASES, useLang, useT } from '../../lib/i18n'


type Props = {
  open: boolean
  onToggle: () => void
  onPick: (phrase: string) => void
  disabled: boolean
}

export function DemoDrawer({ open, onToggle, onPick, disabled }: Props) {
  const t = useT()
  const lang = useLang()
  return (
    <div className="w-full rounded-2xl bg-sb-surface/70 ring-1 ring-sb-text-muted/20">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center justify-between px-4 py-3 text-sm font-medium text-sb-text-muted hover:text-sb-text"
      >
        <span className="flex items-center gap-2">
          <MessageSquareText className="h-4 w-4" /> {t('demo.title')}
        </span>
        {open ? <ChevronDown className="h-4 w-4" /> : <ChevronUp className="h-4 w-4" />}
      </button>
      {open && (
        <ul className="space-y-2 px-3 pb-3">
          {DEMO_PHRASES[lang].map((phrase) => (
            <li key={phrase}>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onPick(phrase)}
                className="w-full rounded-lg bg-sb-bg px-3 py-2 text-left text-sm text-sb-text transition-colors hover:bg-sb-bg/60 hover:ring-1 hover:ring-state-success/60 disabled:cursor-not-allowed disabled:opacity-40"
              >
                “{phrase}”
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
