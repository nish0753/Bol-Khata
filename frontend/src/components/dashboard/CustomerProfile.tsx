import {
  ArrowDownLeft,
  ArrowLeft,
  ArrowUpRight,
  CalendarDays,
  ExternalLink,
  MessageCircle,
  Minus,
  Pencil,
  Phone,
  Plus,
  ReceiptText,
  ShoppingBag,
  UserPen,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { getCustomerProfile, type CustomerProfile as Profile, type Dashboard, type ProfileEntry } from '../../lib/api'
import { initials, itemName, itemQuantity, rupees } from '../../lib/format'
import { useT, type TKey, type Translate } from '../../lib/i18n'
import type { AmountMode } from './AmountDialog'
import type { EditableEntry } from './EditDialog'

type Props = {
  customerId: number
  /** Changes whenever the ledger changes, so the profile refreshes live. */
  dashboard: Dashboard
  busy: boolean
  onClose: () => void
  onAdd: (customerId: number, name: string, mode: AmountMode) => void
  onEdit: (entry: EditableEntry) => void
  onEditDetails: (customer: Profile['customer']) => void
}

const TYPE_BADGE: Record<ProfileEntry['type'], { label: TKey; className: string }> = {
  credit: { label: 'feed.credit', className: 'bg-state-error/10 text-state-error' },
  mixed: { label: 'profile.mixed', className: 'bg-state-warning/15 text-state-warning' },
  payment: { label: 'feed.payment', className: 'bg-state-success/10 text-state-success' },
}

function relativeDay(isoDate: string, t: Translate): string | null {
  const today = new Date()
  const local = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  if (isoDate === local) return t('profile.today')
  const yesterday = new Date(Date.parse(local) - 86400000).toISOString().slice(0, 10)
  return isoDate === yesterday ? t('profile.yesterday') : null
}

export function CustomerProfile({ customerId, dashboard, busy, onClose, onAdd, onEdit, onEditDetails }: Props) {
  const t = useT()
  const [profile, setProfile] = useState<Profile | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let active = true
    getCustomerProfile(customerId)
      .then((data) => {
        if (!active) return
        setProfile(data)
        setFailed(false)
      })
      .catch(() => active && setFailed(true))
    return () => {
      active = false
    }
  }, [customerId, dashboard])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const current = profile?.customer.id === customerId ? profile : null

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={current?.customer.name ?? t('profile.title')}
      className="fixed inset-0 z-30 flex animate-[slide-in_200ms_ease-out] flex-col bg-bg-base"
    >
      <div className="flex items-center gap-1 border-b border-border-default bg-bg-surface px-2 py-2">
        <button type="button" onClick={onClose} aria-label={t('profile.back')} className="rounded-full p-2 text-text-primary hover:bg-bg-base">
          <ArrowLeft className="h-5 w-5" />
        </button>
        <div className="min-w-0 flex-1 pl-1">
          <h2 className="truncate text-base leading-tight font-semibold">{current?.customer.name ?? t('profile.title')}</h2>
          <p className="text-xs text-text-muted">{t('profile.title')}</p>
        </div>
        {current && (
          <button
            type="button"
            onClick={() => onEditDetails(current.customer)}
            aria-label={t('profile.editDetails')}
            title={t('profile.editDetails')}
            className="rounded-full p-2 text-text-primary hover:bg-bg-base"
          >
            <UserPen className="h-5 w-5" />
          </button>
        )}
        {current?.customer.reminder_url && (
          <a
            href={current.customer.reminder_url}
            target="_blank"
            rel="noreferrer"
            aria-label={t('home.remind', { name: current.customer.name })}
            title={current.customer.reminder_text}
            className="mr-1 flex h-9 w-9 items-center justify-center rounded-full bg-whatsapp text-white"
          >
            <MessageCircle className="h-4 w-4" />
          </a>
        )}
      </div>

      {!current ? (
        <div className="flex flex-1 items-center justify-center text-text-muted">
          {failed ? t('profile.loadFailed') : t('app.loading')}
        </div>
      ) : (
        <div className="flex-1 overflow-y-auto">
          <ProfileHeader profile={current} busy={busy} onAdd={onAdd} />
          <div className="px-4 pb-8">
            <History profile={current} busy={busy} onEdit={(entry) => onEdit({ ...entry, customer_name: current.customer.name })} />
          </div>
        </div>
      )}
    </div>
  )
}

type HeaderProps = {
  profile: Profile
  busy: boolean
  onAdd: (customerId: number, name: string, mode: AmountMode) => void
}

function ProfileHeader({ profile, busy, onAdd }: HeaderProps) {
  const t = useT()
  const { customer, stats } = profile
  const since = stats.first_entry_at
    ? new Date(stats.first_entry_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
    : null
  const tiles = [
    { label: t('profile.totalCredit'), value: rupees(stats.total_credit), Icon: ArrowUpRight, color: 'text-state-error' },
    { label: t('profile.totalPaid'), value: rupees(stats.total_paid), Icon: ArrowDownLeft, color: 'text-state-success' },
    { label: t('profile.entries'), value: String(stats.entries), Icon: ReceiptText, color: 'text-accent-primary' },
  ]
  const nicknames = customer.aliases.filter((alias) => alias !== customer.name)
  return (
    <header className="border-b border-border-default bg-bg-surface px-4 pt-4 pb-5">
      <div className="flex items-start gap-4">
        <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-accent-primary text-lg font-bold text-white">
          {initials(customer.name)}
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="truncate text-xl font-bold">{customer.name}</h2>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-text-muted">
            {customer.phone && (
              <span className="inline-flex items-center gap-1.5 font-mono">
                <Phone className="h-4 w-4" /> {customer.phone}
              </span>
            )}
            {since && (
              <span className="inline-flex items-center gap-1.5">
                <CalendarDays className="h-4 w-4" /> {t('profile.since', { d: since })}
              </span>
            )}
          </div>
          {nicknames.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {nicknames.slice(0, 6).map((alias) => (
                <span key={alias} className="rounded-full bg-bg-base px-2 py-0.5 text-xs text-text-muted ring-1 ring-border-default">
                  {alias}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="mt-4 rounded-2xl bg-bg-base p-4 ring-1 ring-border-default">
        <div className="text-xs font-medium tracking-wide text-text-muted uppercase">{t('profile.pending')}</div>
        <div className={`font-mono text-4xl font-bold ${customer.balance > 0 ? 'text-state-error' : 'text-state-success'}`}>
          {rupees(customer.balance)}
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => onAdd(customer.id, customer.name, 'credit')}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-state-error py-3 text-base font-bold text-white shadow-sm hover:brightness-110 disabled:opacity-50"
        >
          <Plus className="h-5 w-5" /> {t('profile.addCredit')}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => onAdd(customer.id, customer.name, 'payment')}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-state-success py-3 text-base font-bold text-white shadow-sm hover:brightness-110 disabled:opacity-50"
        >
          <Minus className="h-5 w-5" /> {t('profile.addPayment')}
        </button>
      </div>

      <div className="mt-4 grid grid-cols-3 gap-3">
        {tiles.map(({ label, value, Icon, color }) => (
          <div key={label} className="rounded-xl border border-border-default bg-bg-surface p-3">
            <div className="flex items-center justify-between gap-1 text-xs text-text-muted">
              <span className="truncate">{label}</span>
              <Icon className={`h-4 w-4 shrink-0 ${color}`} />
            </div>
            <div className={`mt-1 font-mono text-lg font-semibold ${color}`}>{value}</div>
          </div>
        ))}
      </div>
    </header>
  )
}

type HistoryProps = { profile: Profile; busy: boolean; onEdit: (entry: ProfileEntry) => void }

function History({ profile, busy, onEdit }: HistoryProps) {
  const t = useT()
  if (profile.days.length === 0) {
    return (
      <div className="flex flex-col items-center gap-2 py-16 text-center text-text-muted">
        <ShoppingBag className="h-8 w-8" />
        <p>{t('profile.noEntries')}</p>
      </div>
    )
  }
  return (
    <div className="space-y-6 pt-5">
      {profile.days.map((day) => {
        const relative = relativeDay(day.date, t)
        return (
          <section key={day.date}>
            <div className="sticky top-0 z-10 -mx-4 flex items-center justify-between border-b border-border-default bg-bg-base/95 px-4 py-2 backdrop-blur">
              <h3 className="text-sm font-semibold">
                {day.label}
                {relative && <span className="ml-2 font-normal text-text-muted">· {relative}</span>}
              </h3>
              <div className="flex gap-3 font-mono text-xs">
                {day.credit > 0 && (
                  <span className="text-state-error">
                    {t('feed.credit')} {rupees(day.credit)}
                  </span>
                )}
                {day.cash > 0 && (
                  <span className="text-state-success">
                    {t('feed.payment')} {rupees(day.cash)}
                  </span>
                )}
              </div>
            </div>
            <ol className="mt-3 space-y-3">
              {day.entries.map((entry) => (
                <EntryCard key={entry.id} entry={entry} busy={busy} onEdit={() => onEdit(entry)} />
              ))}
            </ol>
          </section>
        )
      })}
    </div>
  )
}

function EntryCard({ entry, busy, onEdit }: { entry: ProfileEntry; busy: boolean; onEdit: () => void }) {
  const t = useT()
  const badge = TYPE_BADGE[entry.type]
  const total = entry.type === 'payment' ? entry.cash_amount : entry.credit_amount + entry.cash_amount
  return (
    <li className="rounded-2xl border border-border-default bg-bg-surface shadow-sm">
      <div className="flex items-center justify-between px-4 pt-3">
        <div className="flex items-center gap-2">
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${badge.className}`}>{t(badge.label)}</span>
          <span className="text-xs text-text-muted">{entry.time}</span>
          {entry.edited && <span className="text-xs text-text-muted italic">{t('profile.edited')}</span>}
        </div>
        <div className="flex items-center gap-2">
          <span className="font-mono text-base font-bold">{rupees(total)}</span>
          <button
            type="button"
            disabled={busy}
            onClick={onEdit}
            aria-label={t('feed.edit')}
            title={t('feed.edit')}
            className="rounded-full p-1.5 text-text-muted hover:bg-bg-base hover:text-text-primary disabled:opacity-50"
          >
            <Pencil className="h-4 w-4" />
          </button>
        </div>
      </div>

      {entry.items.length > 0 && (
        <table className="mt-3 w-full text-sm">
          <thead>
            <tr className="text-left text-xs text-text-muted">
              <th className="px-4 pb-1 font-medium">{t('profile.item')}</th>
              <th className="px-4 pb-1 font-medium">{t('profile.qty')}</th>
              <th className="px-4 pb-1 text-right font-medium">{t('profile.amount')}</th>
            </tr>
          </thead>
          <tbody>
            {entry.items.map((item, index) => (
              <tr key={`${item.name}-${index}`} className="border-t border-border-default">
                <td className="px-4 py-1.5">{itemName(item.name)}</td>
                <td className="px-4 py-1.5 text-text-muted">{itemQuantity(item.quantity, item.unit) ?? '—'}</td>
                <td className="px-4 py-1.5 text-right font-mono">{item.amount != null ? rupees(item.amount) : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border-default px-4 py-2.5 text-xs">
        <div className="flex flex-wrap gap-3 font-mono">
          {entry.type === 'mixed' && (
            <>
              <span className="text-state-success">
                {t('feed.cash')} {rupees(entry.cash_amount)}
              </span>
              <span className="text-state-error">
                {t('feed.credit')} {rupees(entry.credit_amount)}
              </span>
            </>
          )}
          {entry.balance_after != null && (
            <span className="text-text-muted">{t('profile.balanceAfter', { x: rupees(entry.balance_after) })}</span>
          )}
        </div>
        {entry.receipt_url && (
          <a href={entry.receipt_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-state-success hover:underline">
            {t('profile.receipt')} <ExternalLink className="h-3 w-3" />
          </a>
        )}
      </div>
      {entry.transcript && <p className="px-4 pb-3 text-xs text-text-muted italic">“{entry.transcript}”</p>}
    </li>
  )
}
