import { Loader2, Mic, MicOff } from 'lucide-react'
import type { PointerEvent } from 'react'
import { useT } from '../../lib/i18n'
import type { Phase } from './types'

const STYLES: Record<Phase, string> = {
  ready: 'bg-state-success shadow-[0_0_60px_-10px] shadow-state-success/70 hover:brightness-110',
  listening: 'bg-state-error shadow-[0_0_80px_-5px] shadow-state-error/80 scale-105',
  processing: 'bg-state-warning shadow-[0_0_60px_-10px] shadow-state-warning/70 cursor-wait',
  clarify: 'bg-state-warning shadow-[0_0_70px_-5px] shadow-state-warning/80 hover:brightness-110',
}

type Props = {
  phase: Phase
  onPress: (event: PointerEvent<HTMLButtonElement>) => void
  onRelease: (event: PointerEvent<HTMLButtonElement>) => void
  /** lg = countertop soundbox (224px); md = phone sheet (160px). */
  size?: 'lg' | 'md'
}

export function PushToTalk({ phase, onPress, onRelease, size = 'lg' }: Props) {
  const dims = size === 'lg' ? 'h-56 w-56' : 'h-40 w-40'
  const icon = size === 'lg' ? 'h-16 w-16' : 'h-12 w-12'
  const t = useT()
  const label = phase === 'listening' ? t('sb.stop') : phase === 'processing' ? t('status.processing') : t('sb.talk')
  return (
    <div className="relative flex items-center justify-center">
      {phase === 'listening' && (
        <span className={`absolute ${dims} animate-ping rounded-full bg-state-error/30`} aria-hidden />
      )}
      <button
        type="button"
        aria-label={label}
        disabled={phase === 'processing'}
        onPointerDown={onPress}
        onPointerUp={onRelease}
        onPointerLeave={(event) => phase === 'listening' && onRelease(event)}
        onContextMenu={(event) => event.preventDefault()}
        className={`relative flex ${dims} touch-none select-none items-center justify-center rounded-full text-white ring-8 ring-sb-surface transition-all duration-200 focus:outline-none focus-visible:ring-sb-text ${STYLES[phase]}`}
      >
        {phase === 'processing' ? (
          <Loader2 className={`${icon} animate-spin`} />
        ) : phase === 'listening' ? (
          <MicOff className={icon} />
        ) : (
          <Mic className={icon} />
        )}
      </button>
    </div>
  )
}
