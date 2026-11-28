import { Delete, X } from 'lucide-react'
import { useState } from 'react'
import type { CommandResponse } from '../../lib/api'
import { rupees } from '../../lib/format'
import { useT } from '../../lib/i18n'

export type AmountMode = 'credit' | 'payment'

type Props = {
  customerName: string
  mode: AmountMode
  busy: boolean
  /** Sends the entry; resolves with the server response (or null on network error). */
  onSubmit: (amount: number, note: string, confirmed: boolean) => Promise<CommandResponse | null>
  onClose: () => void
}

const MODE = {
  credit: { title: 'profile.addCredit' as const, button: 'bg-state-error', text: 'text-state-error' },
  payment: { title: 'profile.addPayment' as const, button: 'bg-state-success', text: 'text-state-success' },
}
const MAX_DIGITS = 7 // up to ₹99,99,999

/** Big phone-style keypad: numbers are the only thing to read. */
export function AmountDialog({ customerName, mode, busy, onSubmit, onClose }: Props) {
  const t = useT()
  const [digits, setDigits] = useState('')
  const [note, setNote] = useState('')
  const [confirming, setConfirming] = useState(false)
  const amount = Number(digits || '0')
  const style = MODE[mode]

  const press = (key: string) => {
    if (key === 'back') return setDigits((d) => d.slice(0, -1))
    setDigits((d) => (d + key).replace(/^0+/, '').slice(0, MAX_DIGITS))
  }

  const send = async (confirmed: boolean) => {
    const response = await onSubmit(amount, note.trim(), confirmed)
    if (response?.status === 'needs_confirmation') setConfirming(true)
  }

  const keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '00', '0', 'back']

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-text-primary/40" onClick={onClose}>
      <div
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md animate-[sheet-up_220ms_ease-out] rounded-t-3xl bg-bg-surface px-5 pt-3 pb-6 shadow-2xl"
      >
        <div className="mx-auto mb-3 h-1 w-10 rounded-full bg-border-default" aria-hidden />
        <div className="flex items-start justify-between">
          <div>
            <h3 className={`text-lg font-bold ${style.text}`}>{t(style.title)}</h3>
            <p className="text-sm text-text-muted">{customerName}</p>
          </div>
          <button type="button" onClick={onClose} aria-label={t('common.close')} className="text-text-muted hover:text-text-primary">
            <X className="h-6 w-6" />
          </button>
        </div>

        <div className={`my-4 rounded-xl bg-bg-base py-4 text-center font-mono text-5xl font-bold ${style.text}`} aria-live="polite">
          {rupees(amount)}
        </div>

        {confirming ? (
          <div className="space-y-3 text-center">
            <p className="font-semibold">{t('keypad.sure', { a: rupees(amount) })}</p>
            <div className="grid grid-cols-2 gap-3">
              <button type="button" disabled={busy} onClick={() => void send(true)} className="rounded-xl bg-state-success py-4 text-xl font-bold text-white disabled:opacity-50">
                {t('common.yes')}
              </button>
              <button type="button" onClick={() => setConfirming(false)} className="rounded-xl bg-bg-base py-4 text-xl font-bold text-text-primary ring-1 ring-border-default">
                {t('common.no')}
              </button>
            </div>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-3 gap-2">
              {keys.map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => press(key)}
                  aria-label={key === 'back' ? t('keypad.deleteDigit') : key}
                  className="flex h-14 items-center justify-center rounded-xl bg-bg-base font-mono text-2xl font-semibold ring-1 ring-border-default active:scale-95 active:bg-border-default"
                >
                  {key === 'back' ? <Delete className="h-6 w-6" /> : key}
                </button>
              ))}
            </div>
            <input
              value={note}
              onChange={(event) => setNote(event.target.value)}
              placeholder={t('keypad.note')}
              maxLength={60}
              className="mt-3 w-full rounded-lg border border-border-default bg-bg-base px-3 py-2 text-base outline-none lg:text-sm focus:border-accent-primary"
            />
            <button
              type="button"
              disabled={busy || amount <= 0}
              onClick={() => void send(false)}
              className={`mt-3 w-full rounded-xl py-4 text-lg font-bold text-white disabled:opacity-40 ${style.button}`}
            >
              {t(style.title)} · {rupees(amount)}
            </button>
          </>
        )}
      </div>
    </div>
  )
}
