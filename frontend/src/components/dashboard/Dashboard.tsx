import { BookOpenText, Languages, UserPlus } from 'lucide-react'
import { useState } from 'react'
import {
  createCustomer,
  createTransaction,
  patchTransaction,
  setLanguage,
  undoLast,
  updateCustomer,
  type CommandResponse,
  type CustomerProfile as Profile,
  type CustomerResponse,
  type Dashboard as DashboardData,
} from '../../lib/api'
import { useT, type Lang, type TKey } from '../../lib/i18n'
import { usePersistentState } from '../../lib/storage'
import { useNow } from '../../lib/useNow'
import { AmountDialog, type AmountMode } from './AmountDialog'
import { BottomNav, type Screen } from './BottomNav'
import { CustomerForm, type CustomerFormValues } from './CustomerForm'
import { CustomerList } from './CustomerList'
import { CustomerProfile } from './CustomerProfile'
import { EditDialog, type EditableEntry } from './EditDialog'
import { LanguageSheet } from './LanguageSheet'
import { LiveFeed } from './LiveFeed'
import { PhoneFrame } from './PhoneFrame'
import { Receipts } from './Receipts'
import { SummaryCards } from './SummaryCards'
import type { Phase } from '../soundbox/types'
import type { Flash } from './types'

type Props = {
  dashboard: DashboardData
  flash: Flash | null
  onResult: (response: CommandResponse) => void
  onError: (message: string) => void
  /** Phones only: the bottom-bar mic button opens the voice sheet. */
  onMic?: () => void
  micPhase?: Phase
}

const TITLES: Record<Screen, { title: TKey | null; subtitle: TKey }> = {
  home: { title: null, subtitle: 'screen.home.subtitle' },
  feed: { title: 'screen.feed.title', subtitle: 'screen.feed.subtitle' },
  receipts: { title: 'nav.receipts', subtitle: 'screen.receipts.subtitle' },
}

/** The shopkeeper's companion app, shown inside an Android phone. */
export function Dashboard({ dashboard, flash, onResult, onError, onMic, micPhase }: Props) {
  const [screen, setScreen] = usePersistentState<Screen>('bolkhata.screen', 'home')
  const [editing, setEditing] = useState<EditableEntry | null>(null)
  const [adding, setAdding] = useState<{ customerId: number; name: string; mode: AmountMode } | null>(null)
  const [profileId, setProfileId] = useState<number | null>(null)
  const [customerForm, setCustomerForm] = useState<{ edit?: Profile['customer'] } | null>(null)
  const [languageOpen, setLanguageOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const now = useNow()
  const t = useT()

  const run = async (action: () => Promise<CommandResponse>): Promise<CommandResponse | null> => {
    setBusy(true)
    try {
      const response = await action()
      onResult(response)
      if (!['needs_confirmation', 'not_editable', 'similar'].includes(response.status)) {
        setEditing(null)
        setAdding(null)
      }
      return response
    } catch {
      onError(t('app.serverError'))
      return null
    } finally {
      setBusy(false)
    }
  }

  const saveCustomer = async (
    values: CustomerFormValues,
    flags: { force: boolean; confirmed: boolean },
  ): Promise<CustomerResponse | null> => {
    const edit = customerForm?.edit
    const response = (await run(() =>
      edit
        ? updateCustomer(edit.id, { name: values.name, phone: values.phone, aliases: values.aliases, force: flags.force })
        : createCustomer({ ...values, ...flags }),
    )) as CustomerResponse | null
    if (response && (response.status === 'created' || response.status === 'updated')) {
      setCustomerForm(null)
      if (response.status === 'created' && response.customer_id) setProfileId(response.customer_id)
    }
    return response
  }

  const pickLanguage = async (code: Lang) => {
    const response = await run(() => setLanguage(code))
    if (response) setLanguageOpen(false)
  }

  const addManual = (amount: number, note: string, confirmed: boolean) => {
    if (!adding) return Promise.resolve(null)
    return run(() =>
      createTransaction({
        customer_id: adding.customerId,
        type: adding.mode,
        ...(adding.mode === 'credit' ? { credit_amount: amount } : { cash_amount: amount }),
        items: note ? [{ name: note.toLowerCase() }] : [],
        confirmed,
      }),
    )
  }

  const { title, subtitle } = TITLES[screen]

  return (
    <PhoneFrame>
      <header className="flex items-center gap-3 border-b border-border-default bg-bg-surface px-4 pt-[max(0.75rem,env(safe-area-inset-top))] pb-3 lg:pt-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-accent-primary text-white">
          <BookOpenText className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-lg leading-tight font-bold">{title ? t(title) : 'Bol-Khata'}</h1>
          <p className="truncate text-xs text-text-muted">{t(subtitle)}</p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-state-success/10 px-2.5 py-1 text-xs font-semibold text-state-success">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-state-success" /> {t('app.live')}
        </span>
        <button
          type="button"
          onClick={() => setLanguageOpen(true)}
          aria-label={t('app.language')}
          title={t('app.language')}
          className="rounded-full p-2 text-text-primary hover:bg-bg-base"
        >
          <Languages className="h-5 w-5" />
        </button>
      </header>

      <main className="flex-1 overflow-y-auto">
        {screen === 'home' && (
          <div className="space-y-5 p-4">
            <SummaryCards dashboard={dashboard} />
            <CustomerList customers={dashboard.customers} flash={flash} now={now} onOpen={setProfileId} />
            <div className="h-16" aria-hidden />
          </div>
        )}
        {screen === 'feed' && (
          <div className="p-4">
            <div className="overflow-hidden rounded-2xl bg-bg-surface shadow-sm ring-1 ring-border-default">
              <LiveFeed
                items={dashboard.recent_transactions}
                now={now}
                busy={busy}
                onUndo={() => void run(undoLast)}
                onEdit={setEditing}
              />
            </div>
          </div>
        )}
        {screen === 'receipts' && <Receipts items={dashboard.recent_transactions} />}
      </main>

      {screen === 'home' && profileId === null && !onMic && (
        <button
          type="button"
          onClick={() => setCustomerForm({})}
          className="absolute right-4 bottom-24 z-20 inline-flex items-center gap-2 rounded-2xl bg-accent-primary px-5 py-4 text-sm font-bold text-white shadow-[0_10px_24px_-8px] shadow-accent-primary/70 hover:brightness-110 lg:bottom-28"
        >
          <UserPlus className="h-5 w-5" /> {t('home.newCustomer')}
        </button>
      )}

      <BottomNav
        screen={screen}
        onChange={setScreen}
        onMic={onMic}
        micPhase={micPhase}
        onNewCustomer={() => setCustomerForm({})}
      />

      {profileId !== null && (
        <CustomerProfile
          customerId={profileId}
          dashboard={dashboard}
          busy={busy}
          onClose={() => setProfileId(null)}
          onAdd={(customerId, name, mode) => setAdding({ customerId, name, mode })}
          onEdit={setEditing}
          onEditDetails={(customer) => setCustomerForm({ edit: customer })}
        />
      )}

      {customerForm && (
        <CustomerForm
          initial={customerForm.edit}
          busy={busy}
          onSubmit={saveCustomer}
          onClose={() => setCustomerForm(null)}
        />
      )}

      {languageOpen && (
        <LanguageSheet
          current={dashboard.language.code}
          options={dashboard.language.options}
          busy={busy}
          onPick={(code) => void pickLanguage(code)}
          onClose={() => setLanguageOpen(false)}
        />
      )}

      {adding && (
        <AmountDialog customerName={adding.name} mode={adding.mode} busy={busy} onSubmit={addManual} onClose={() => setAdding(null)} />
      )}

      {editing && (
        <EditDialog
          item={editing}
          busy={busy}
          onClose={() => setEditing(null)}
          onSave={(amounts) => void run(() => patchTransaction(editing.id, amounts))}
          onDelete={() => void run(() => patchTransaction(editing.id, { delete: true }))}
        />
      )}
    </PhoneFrame>
  )
}
