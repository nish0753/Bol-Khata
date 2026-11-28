import { ChevronRight, MessageCircle, Search, X } from 'lucide-react'
import { useState } from 'react'
import type { CustomerRow } from '../../lib/api'
import { initials, rupees, timeAgo } from '../../lib/format'
import { useT } from '../../lib/i18n'
import type { Flash } from './types'

type Props = { customers: CustomerRow[]; flash: Flash | null; now: number; onOpen: (id: number) => void }

/** Android-style list of customers; tap a row to open their khata. */
export function CustomerList({ customers, flash, now, onOpen }: Props) {
  const t = useT()
  const [query, setQuery] = useState('')
  const q = query.trim().toLowerCase()
  const rows = q ? customers.filter((c) => c.name.toLowerCase().includes(q) || (c.phone ?? '').includes(q)) : customers

  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between px-1">
        <h2 className="text-base font-semibold">{t('home.customers')}</h2>
        <span className="text-xs text-text-muted">{customers.length}</span>
      </div>

      <label className="relative mb-3 block">
        <Search className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-text-muted" />
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t('home.search')}
          className="w-full rounded-full bg-bg-surface py-3 pr-10 pl-11 text-base shadow-sm lg:text-sm ring-1 ring-border-default outline-none focus:ring-2 focus:ring-accent-primary [&::-webkit-search-cancel-button]:hidden"
        />
        {query && (
          <button type="button" aria-label={t('home.clearSearch')} onClick={() => setQuery('')} className="absolute top-1/2 right-3 -translate-y-1/2 rounded-full p-1 text-text-muted">
            <X className="h-4 w-4" />
          </button>
        )}
      </label>

      <ul className="overflow-hidden rounded-2xl bg-bg-surface shadow-sm ring-1 ring-border-default">
        {rows.map((c, index) => {
          const flashing = flash?.customerId === c.id ? flash : null
          return (
            <li
              // A new flash changes the key so the animation replays.
              key={flashing ? `${c.id}-${flashing.nonce}` : c.id}
              className={`${index > 0 ? 'border-t border-border-default' : ''} ${flashing ? `flash-${flashing.change}` : ''}`}
            >
              <div className="flex items-center gap-3 px-4 py-3">
                <button type="button" onClick={() => onOpen(c.id)} className="flex min-w-0 flex-1 items-center gap-3 text-left">
                  <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-accent-primary/10 text-sm font-bold text-accent-primary">
                    {initials(c.name)}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{c.name}</span>
                    <span className="block truncate text-xs text-text-muted">
                      {c.last_activity ? timeAgo(c.last_activity, now, t) : (c.phone ?? t('home.noPhone'))}
                    </span>
                  </span>
                  <span className="text-right">
                    <span className={`block font-mono text-base font-bold ${c.balance > 0 ? 'text-state-error' : 'text-state-success'}`}>
                      {rupees(c.balance)}
                    </span>
                    <span className="block text-[11px] text-text-muted">{c.balance > 0 ? t('home.due') : t('home.clear')}</span>
                  </span>
                  <ChevronRight className="h-4 w-4 shrink-0 text-text-muted" />
                </button>
                {c.reminder_url && (
                  <a
                    href={c.reminder_url}
                    target="_blank"
                    rel="noreferrer"
                    title={c.reminder_text}
                    aria-label={t('home.remind', { name: c.name })}
                    className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-whatsapp text-white shadow-sm hover:brightness-95"
                  >
                    <MessageCircle className="h-4 w-4" />
                  </a>
                )}
              </div>
            </li>
          )
        })}
        {rows.length === 0 && <li className="px-4 py-8 text-center text-sm text-text-muted">{t('home.notFound', { q: query })}</li>}
      </ul>
    </section>
  )
}
