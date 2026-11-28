import { Trash2, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { FeedItem } from '../../lib/api'
import { useT } from '../../lib/i18n'

/** Anything with an id, type and amounts can be edited: feed items and profile entries. */
export type EditableEntry = Pick<FeedItem, 'id' | 'type' | 'credit_amount' | 'cash_amount' | 'transcript' | 'customer_name'>

type Props = {
  item: EditableEntry
  busy: boolean
  onSave: (amounts: { credit_amount?: number; cash_amount?: number }) => void
  onDelete: () => void
  onClose: () => void
}

export function EditDialog({ item, busy, onSave, onDelete, onClose }: Props) {
  const t = useT()
  const [credit, setCredit] = useState(String(item.credit_amount))
  const [cash, setCash] = useState(String(item.cash_amount))
  const showCredit = item.type !== 'payment'
  const showCash = item.type !== 'credit'

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onSave({
      ...(showCredit ? { credit_amount: Number(credit) } : {}),
      ...(showCash ? { cash_amount: Number(cash) } : {}),
    })
  }

  const field = (label: string, value: string, set: (v: string) => void) => (
    <label className="block text-sm">
      <span className="text-text-muted">{label}</span>
      <div className="mt-1 flex items-center rounded-lg border border-border-default focus-within:border-accent-primary">
        <span className="pl-3 text-text-muted">₹</span>
        <input
          type="number"
          min={0}
          step={1}
          required
          value={value}
          onChange={(event) => set(event.target.value)}
          className="w-full bg-transparent px-2 py-3 font-mono text-2xl outline-none"
        />
      </div>
    </label>
  )

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-text-primary/40" onClick={onClose}>
      <form
        onSubmit={submit}
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md animate-[sheet-up_220ms_ease-out] space-y-4 rounded-t-3xl bg-bg-surface px-6 pt-3 pb-6 shadow-2xl"
      >
        <div className="mx-auto h-1 w-10 rounded-full bg-border-default" aria-hidden />
        <div className="flex items-start justify-between">
          <div>
            <h3 className="font-semibold">{t('edit.title')}</h3>
            <p className="text-sm text-text-muted">
              {item.customer_name} · {item.type}
            </p>
          </div>
          <button type="button" onClick={onClose} aria-label={t('common.close')} className="text-text-muted hover:text-text-primary">
            <X className="h-5 w-5" />
          </button>
        </div>
        {item.transcript && <p className="rounded-lg bg-bg-base p-3 text-sm italic">“{item.transcript}”</p>}
        {showCredit && field(t('edit.credit'), credit, setCredit)}
        {showCash && field(t('edit.cash'), cash, setCash)}
        <div className="flex items-center justify-between pt-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => window.confirm(t('edit.confirmDelete')) && onDelete()}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-state-error hover:underline disabled:opacity-50"
          >
            <Trash2 className="h-4 w-4" /> {t('edit.delete')}
          </button>
          <button
            type="submit"
            disabled={busy}
            className="rounded-lg bg-accent-primary px-4 py-2 text-sm font-semibold text-white hover:brightness-110 disabled:opacity-50"
          >
            {t('common.save')}
          </button>
        </div>
      </form>
    </div>
  )
}
