import { CheckCheck, ExternalLink } from 'lucide-react'
import type { FeedItem } from '../../lib/api'
import { clockTime } from '../../lib/format'
import { useT } from '../../lib/i18n'

/** Simulated WhatsApp confirmations: what each customer received after a saved entry. */
export function Receipts({ items }: { items: FeedItem[] }) {
  const t = useT()
  const receipts = items.filter((item) => item.receipt)
  if (receipts.length === 0) {
    return <p className="p-6 text-center text-sm text-text-muted">{t('receipts.empty')}</p>
  }
  return (
    <div className="min-h-full space-y-4 bg-whatsapp-bg p-4">
      {receipts.map((item) => (
        <div key={item.id} className="flex flex-col items-end">
          <span className="mb-1 text-xs font-medium text-text-muted">{t('receipts.to', { name: item.customer_name ?? '' })}</span>
          <div className="relative max-w-md rounded-2xl rounded-tr-sm bg-whatsapp-bubble px-3 py-2 text-sm text-text-primary shadow-sm">
            <p className="whitespace-pre-line">{item.receipt}</p>
            <div className="mt-1 flex items-center justify-end gap-1 text-[11px] text-text-muted">
              {clockTime(item.updated_at)}
              <CheckCheck className="h-4 w-4 text-accent-primary" />
            </div>
          </div>
          {item.receipt_url && (
            <a
              href={item.receipt_url}
              target="_blank"
              rel="noreferrer"
              className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-state-success hover:underline"
            >
              {t('receipts.send')} <ExternalLink className="h-3 w-3" />
            </a>
          )}
        </div>
      ))}
    </div>
  )
}
