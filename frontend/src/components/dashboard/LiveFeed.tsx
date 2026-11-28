import { Pencil, Undo2 } from 'lucide-react'
import type { FeedItem } from '../../lib/api'
import { itemName, itemQuantity, rupees, timeAgo } from '../../lib/format'
import { useT, type Translate } from '../../lib/i18n'

type Props = {
  items: FeedItem[]
  now: number
  busy: boolean
  onUndo: () => void
  onEdit: (item: FeedItem) => void
}

function summary(item: FeedItem, t: Translate): { text: string; color: string } {
  if (item.type === 'balance_check')
    return { text: `${t('feed.balanceCheck')} · ${rupees(item.balance_after ?? 0)}`, color: 'text-accent-primary' }
  if (item.type === 'payment') return { text: `${t('feed.payment')} ${rupees(item.cash_amount)}`, color: 'text-state-success' }
  if (item.type === 'mixed')
    return {
      text: `${t('feed.credit')} ${rupees(item.credit_amount)} · ${t('feed.cash')} ${rupees(item.cash_amount)}`,
      color: 'text-state-error',
    }
  return { text: `${t('feed.credit')} ${rupees(item.credit_amount)}`, color: 'text-state-error' }
}

export function LiveFeed({ items, now, busy, onUndo, onEdit }: Props) {
  const t = useT()
  if (items.length === 0) {
    return <p className="p-6 text-center text-sm text-text-muted">{t('feed.empty')}</p>
  }
  return (
    <ul className="divide-y divide-border-default">
      {items.map((item) => {
        const { text, color } = summary(item, t)
        const undone = item.status === 'undone'
        const secondsLeft = item.undo_expires_at
          ? Math.ceil((Date.parse(item.undo_expires_at) - now) / 1000)
          : 0
        return (
          <li key={item.id} className={`flex items-start gap-4 p-4 ${undone ? 'opacity-50' : ''}`}>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-2">
                <span className="font-medium">{item.customer_name ?? t('feed.unknown')}</span>
                <span className={`font-mono text-sm font-semibold ${color} ${undone ? 'line-through' : ''}`}>{text}</span>
                {undone && <span className="text-xs text-text-muted">{t('feed.undone')}</span>}
              </div>
              {item.items.length > 0 && (
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {item.items.map((it, index) => (
                    <span key={`${it.name}-${index}`} className="rounded-md bg-bg-base px-2 py-0.5 text-xs">
                      {itemName(it.name)}
                      {itemQuantity(it.quantity, it.unit) && <span className="text-text-muted"> · {itemQuantity(it.quantity, it.unit)}</span>}
                      {it.amount != null && <span className="font-mono"> · {rupees(it.amount)}</span>}
                    </span>
                  ))}
                </div>
              )}
              {item.transcript && <p className="mt-1 truncate text-sm text-text-muted italic">“{item.transcript}”</p>}
              <p className="mt-1 text-xs text-text-muted">{timeAgo(item.created_at, now, t)}</p>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              {item.can_undo && secondsLeft > 0 && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={onUndo}
                  className="inline-flex items-center gap-1 rounded-full border border-state-warning px-3 py-1 text-xs font-semibold text-state-warning hover:bg-state-warning/10 disabled:opacity-50"
                >
                  <Undo2 className="h-4 w-4" /> {t('feed.undo', { s: secondsLeft })}
                </button>
              )}
              {item.editable && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onEdit(item)}
                  aria-label={t('feed.edit')}
                  className="rounded-full p-1.5 text-text-muted hover:bg-bg-base hover:text-text-primary disabled:opacity-50"
                >
                  <Pencil className="h-4 w-4" />
                </button>
              )}
            </div>
          </li>
        )
      })}
    </ul>
  )
}
