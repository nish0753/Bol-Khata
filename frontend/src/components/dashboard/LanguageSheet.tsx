import { Check, Languages, X } from 'lucide-react'
import type { LanguageOption } from '../../lib/api'
import { useT, type Lang } from '../../lib/i18n'

type Props = {
  current: Lang
  options: LanguageOption[]
  busy: boolean
  onPick: (code: Lang) => void
  onClose: () => void
}

/** Bottom sheet to switch the app language (screens, spoken replies, voice and WhatsApp messages). */
export function LanguageSheet({ current, options, busy, onPick, onClose }: Props) {
  const t = useT()
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-text-primary/40" onClick={onClose}>
      <div
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md animate-[sheet-up_220ms_ease-out] rounded-t-3xl bg-bg-surface px-5 pt-3 pb-6 shadow-2xl"
      >
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-border-default" aria-hidden />
        <div className="mb-3 flex items-center justify-between">
          <h3 className="flex items-center gap-2 text-lg font-bold">
            <Languages className="h-5 w-5 text-accent-primary" /> {t('app.chooseLanguage')}
          </h3>
          <button type="button" onClick={onClose} aria-label={t('common.close')} className="text-text-muted hover:text-text-primary">
            <X className="h-6 w-6" />
          </button>
        </div>
        <ul className="space-y-2" role="radiogroup" aria-label={t('app.chooseLanguage')}>
          {options.map((option) => {
            const selected = option.code === current
            return (
              <li key={option.code}>
                <button
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  disabled={busy}
                  onClick={() => onPick(option.code)}
                  className={`flex w-full items-center justify-between rounded-2xl px-4 py-4 text-left ring-1 transition-colors disabled:opacity-50 ${
                    selected ? 'bg-accent-primary/10 ring-accent-primary' : 'bg-bg-base ring-border-default hover:ring-accent-primary/50'
                  }`}
                >
                  <span>
                    <span className="block text-lg font-semibold">{option.native}</span>
                    <span className="block text-xs text-text-muted">{option.label}</span>
                  </span>
                  {selected && <Check className="h-5 w-5 text-accent-primary" />}
                </button>
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}
