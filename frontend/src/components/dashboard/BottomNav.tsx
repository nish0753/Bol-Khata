import { House, ListOrdered, Loader2, MessageCircle, Mic, MicOff, UserPlus } from 'lucide-react'
import { useT, type TKey } from '../../lib/i18n'
import type { Phase } from '../soundbox/types'

export type Screen = 'home' | 'feed' | 'receipts'

const ITEMS: { id: Screen; label: TKey; Icon: typeof House }[] = [
  { id: 'home', label: 'nav.home', Icon: House },
  { id: 'feed', label: 'nav.feed', Icon: ListOrdered },
  { id: 'receipts', label: 'nav.receipts', Icon: MessageCircle },
]

const MIC_STYLE: Record<Phase, string> = {
  ready: 'bg-state-success shadow-state-success/60',
  listening: 'bg-state-error shadow-state-error/60 scale-110',
  processing: 'bg-state-warning shadow-state-warning/60',
  clarify: 'bg-state-warning shadow-state-warning/60',
}

type Props = {
  screen: Screen
  onChange: (s: Screen) => void
  /** Phones only: the big centre mic button, and "new customer" in the bar. */
  onMic?: () => void
  micPhase?: Phase
  onNewCustomer?: () => void
}

/** Material-style bottom navigation bar; on phones it carries the mic button in the centre. */
export function BottomNav({ screen, onChange, onMic, micPhase = 'ready', onNewCustomer }: Props) {
  const t = useT()
  const tab = ({ id, label, Icon }: (typeof ITEMS)[number]) => {
    const active = screen === id
    return (
      <button
        key={id}
        type="button"
        aria-current={active ? 'page' : undefined}
        onClick={() => onChange(id)}
        className="flex flex-col items-center gap-1 py-1"
      >
        <span
          className={`flex h-8 w-14 items-center justify-center rounded-full transition-colors ${
            active ? 'bg-accent-primary/15 text-accent-primary' : 'text-text-muted'
          }`}
        >
          <Icon className="h-5 w-5" />
        </span>
        <span className={`text-xs ${active ? 'font-semibold text-text-primary' : 'text-text-muted'}`}>{t(label)}</span>
      </button>
    )
  }

  if (!onMic) {
    return (
      <nav className="grid grid-cols-3 border-t border-border-default bg-bg-surface pt-2 pb-1" aria-label="App sections">
        {ITEMS.map(tab)}
      </nav>
    )
  }

  const MicIcon = micPhase === 'processing' ? Loader2 : micPhase === 'listening' ? MicOff : Mic
  return (
    <nav
      className="grid grid-cols-5 items-end border-t border-border-default bg-bg-surface pt-2 pb-[max(0.25rem,env(safe-area-inset-bottom))]"
      aria-label="App sections"
    >
      {tab(ITEMS[0])}
      {tab(ITEMS[1])}
      <div className="flex justify-center">
        <button
          type="button"
          onClick={onMic}
          aria-label={micPhase === 'listening' ? t('sb.stop') : t('sb.talk')}
          className={`relative -mt-8 mb-1 flex h-16 w-16 touch-manipulation items-center justify-center rounded-full text-white shadow-lg ring-4 ring-bg-surface transition-all ${MIC_STYLE[micPhase]}`}
        >
          {micPhase === 'listening' && <span className="absolute h-16 w-16 animate-ping rounded-full bg-state-error/40" aria-hidden />}
          <MicIcon className={`relative h-7 w-7 ${micPhase === 'processing' ? 'animate-spin' : ''}`} />
        </button>
      </div>
      {tab(ITEMS[2])}
      <button type="button" onClick={onNewCustomer} className="flex flex-col items-center gap-1 py-1">
        <span className="flex h-8 w-14 items-center justify-center rounded-full text-text-muted">
          <UserPlus className="h-5 w-5" />
        </span>
        <span className="text-xs text-text-muted">{t('nav.newCustomer')}</span>
      </button>
    </nav>
  )
}
