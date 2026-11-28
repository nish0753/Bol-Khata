import { ArrowDownLeft, ArrowUpRight, Wallet } from 'lucide-react'
import type { Dashboard } from '../../lib/api'
import { rupees } from '../../lib/format'
import { useT } from '../../lib/i18n'

/** Home hero: total pending (blue), with today's udhaar (red) and jama (green). */
export function SummaryCards({ dashboard }: { dashboard: Dashboard }) {
  const t = useT()
  const owing = dashboard.customers.filter((c) => c.balance > 0).length
  return (
    <div className="space-y-3">
      <div className="rounded-3xl bg-accent-primary p-5 text-white shadow-[0_12px_30px_-12px] shadow-accent-primary/60">
        <div className="flex items-center justify-between text-sm text-white/80">
          {t('home.totalPending')}
          <Wallet className="h-5 w-5" />
        </div>
        <div className="mt-1 font-mono text-4xl font-bold tracking-tight">{rupees(dashboard.total_pending)}</div>
        <div className="mt-1 text-xs text-white/75">{t('home.owing', { n: owing })}</div>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <Tile label={t('home.todayCredit')} value={dashboard.today.credit} color="text-state-error" chip="bg-state-error/10" Icon={ArrowUpRight} />
        <Tile label={t('home.todayCash')} value={dashboard.today.cash} color="text-state-success" chip="bg-state-success/10" Icon={ArrowDownLeft} />
      </div>
    </div>
  )
}

type TileProps = { label: string; value: number; color: string; chip: string; Icon: typeof Wallet }

function Tile({ label, value, color, chip, Icon }: TileProps) {
  return (
    <div className="rounded-2xl bg-bg-surface p-4 shadow-sm ring-1 ring-border-default">
      <div className="flex items-center gap-2 text-xs text-text-muted">
        <span className={`flex h-7 w-7 items-center justify-center rounded-full ${chip} ${color}`}>
          <Icon className="h-4 w-4" />
        </span>
        {label}
      </div>
      <div className={`mt-2 font-mono text-2xl font-bold ${color}`}>{rupees(value)}</div>
    </div>
  )
}
