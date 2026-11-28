import { useT } from '../../lib/i18n'

/** Tappable answers to the open question, e.g. "Raju Verma" / "Raju Kumar", "₹230" / "₹250", "Haan" / "Nahi". */
export function SuggestionChips({ chips, onPick }: { chips: string[]; onPick: (chip: string) => void }) {
  const t = useT()
  return (
    <div className="flex flex-wrap justify-center gap-2" role="group" aria-label={t('chips.label')}>
      {chips.map((chip) => (
        <button
          key={chip}
          type="button"
          onClick={() => onPick(chip)}
          className="rounded-full border-2 border-state-warning bg-state-warning/10 px-4 py-2 text-base font-semibold text-state-warning transition-colors hover:bg-state-warning hover:text-sb-bg"
        >
          {chip}
        </button>
      ))}
    </div>
  )
}
