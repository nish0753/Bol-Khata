import { TriangleAlert, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { CustomerResponse } from '../../lib/api'
import { rupees } from '../../lib/format'
import { useT } from '../../lib/i18n'

export type CustomerFormValues = {
  name: string
  phone: string | null
  aliases: string[]
  opening_balance: number
}

type Props = {
  /** Present when editing an existing customer (no opening balance then). */
  initial?: { name: string; phone: string | null; aliases: string[] }
  busy: boolean
  /** Resolves with the server response; 'similar' / 'needs_confirmation' keep the sheet open to ask. */
  onSubmit: (values: CustomerFormValues, flags: { force: boolean; confirmed: boolean }) => Promise<CustomerResponse | null>
  onClose: () => void
}

/** Same rule as the backend: optional +91 / leading 0, then a 10-digit mobile starting 6–9. */
function normalizePhone(raw: string): string | null | undefined {
  const digits = raw.replace(/\D/g, '').replace(/^91(?=\d{10}$)/, '').replace(/^0(?=\d{10}$)/, '')
  if (!digits) return null
  return /^[6-9]\d{9}$/.test(digits) ? digits : undefined
}

/** Bottom sheet to open a new khata or edit a customer's name, phone and nicknames. */
export function CustomerForm({ initial, busy, onSubmit, onClose }: Props) {
  const t = useT()
  const editing = Boolean(initial)
  const [name, setName] = useState(initial?.name ?? '')
  const [phone, setPhone] = useState(initial?.phone ?? '')
  const [aliases, setAliases] = useState((initial?.aliases ?? []).filter((a) => a !== initial?.name).join(', '))
  const [opening, setOpening] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [warning, setWarning] = useState<{ text: string; kind: 'similar' | 'confirm' } | null>(null)

  const values = (): CustomerFormValues | null => {
    if (!name.trim()) {
      setError(t('cust.nameRequired'))
      return null
    }
    const normalized = normalizePhone(phone)
    if (normalized === undefined) {
      setError(t('cust.phoneInvalid'))
      return null
    }
    setError(null)
    return {
      name: name.trim(),
      phone: normalized,
      aliases: aliases.split(',').map((a) => a.trim()).filter(Boolean),
      opening_balance: Number(opening || '0'),
    }
  }

  const send = async (flags: { force: boolean; confirmed: boolean }) => {
    const v = values()
    if (!v) return
    const response = await onSubmit(v, flags)
    if (response?.status === 'similar') setWarning({ text: response.reply, kind: 'similar' })
    else if (response?.status === 'needs_confirmation') setWarning({ text: response.reply, kind: 'confirm' })
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setWarning(null)
    void send({ force: false, confirmed: false })
  }

  const field = 'mt-1 w-full rounded-xl border border-border-default bg-bg-base px-3 py-3 text-base outline-none focus:border-accent-primary'

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-text-primary/40" onClick={onClose}>
      <form
        onSubmit={submit}
        onClick={(event) => event.stopPropagation()}
        className="max-h-[92%] w-full max-w-md animate-[sheet-up_220ms_ease-out] space-y-4 overflow-y-auto rounded-t-3xl bg-bg-surface px-5 pt-3 pb-6 shadow-2xl"
      >
        <div className="mx-auto h-1 w-10 rounded-full bg-border-default" aria-hidden />
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold">{editing ? t('cust.editTitle') : t('cust.newTitle')}</h3>
          <button type="button" onClick={onClose} aria-label={t('common.close')} className="text-text-muted hover:text-text-primary">
            <X className="h-6 w-6" />
          </button>
        </div>

        <label className="block text-sm">
          <span className="font-medium">{t('cust.name')}</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoFocus className={field} />
        </label>

        <label className="block text-sm">
          <span className="font-medium">{t('cust.phone')}</span>
          <input
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            inputMode="tel"
            maxLength={16}
            placeholder="98765 43210"
            className={`${field} font-mono tracking-wide`}
          />
        </label>

        <label className="block text-sm">
          <span className="font-medium">{t('cust.aliases')}</span>
          <input value={aliases} onChange={(e) => setAliases(e.target.value)} placeholder={t('cust.aliasesHint')} className={field} />
        </label>

        {!editing && (
          <label className="block text-sm">
            <span className="font-medium">{t('cust.opening')}</span>
            <div className={`${field} flex items-center gap-1 py-2`}>
              <span className="text-text-muted">₹</span>
              <input
                value={opening}
                onChange={(e) => setOpening(e.target.value.replace(/\D/g, '').slice(0, 7))}
                inputMode="numeric"
                placeholder="0"
                className="w-full bg-transparent py-1 font-mono text-xl outline-none"
              />
            </div>
          </label>
        )}

        {error && <p className="text-sm font-medium text-state-error">{error}</p>}

        {warning ? (
          <div className="space-y-3 rounded-2xl bg-state-warning/10 p-4 ring-1 ring-state-warning/40">
            <p className="flex items-start gap-2 text-sm font-medium">
              <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0 text-state-warning" /> {warning.text}
            </p>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                disabled={busy}
                onClick={() => void send({ force: true, confirmed: warning.kind === 'confirm' })}
                className="rounded-xl bg-state-warning py-3 text-sm font-bold text-sb-bg disabled:opacity-50"
              >
                {warning.kind === 'confirm' ? t('common.yes') : editing ? t('cust.forceSave') : t('cust.forceNew')}
              </button>
              <button
                type="button"
                onClick={() => setWarning(null)}
                className="rounded-xl bg-bg-base py-3 text-sm font-bold ring-1 ring-border-default"
              >
                {t('cust.goBack')}
              </button>
            </div>
          </div>
        ) : (
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-accent-primary py-4 text-base font-bold text-white disabled:opacity-50"
          >
            {editing ? t('common.save') : t('cust.create')}
            {!editing && Number(opening) > 0 && ` · ${rupees(Number(opening))}`}
          </button>
        )}
      </form>
    </div>
  )
}
