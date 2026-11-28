import type { Translate } from './i18n'

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })

/** ₹1,23,456 with Indian digit grouping. */
export function rupees(amount: number): string {
  return inr.format(amount)
}

/** "just now", "5m ago", "2h ago" (in the app language), or a date for older activity. */
export function timeAgo(iso: string | null, nowMs: number, t: Translate): string {
  if (!iso) return '—'
  const seconds = Math.max(0, Math.round((nowMs - Date.parse(iso)) / 1000))
  if (seconds < 10) return t('time.now')
  if (seconds < 60) return t('time.sec', { n: seconds })
  const minutes = Math.floor(seconds / 60)
  if (minutes < 60) return t('time.min', { n: minutes })
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return t('time.hour', { n: hours })
  return new Date(iso).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export function clockTime(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })
}

const UNIT_LABELS: Record<string, string> = { l: 'L', kg: 'kg', g: 'g', ml: 'ml', pc: 'pc', packet: 'packet', dozen: 'dozen' }

/** "Chini", "1 kg" style parts of an item for display. */
export function itemName(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1)
}

export function itemQuantity(quantity: number | null, unit: string | null): string | null {
  if (!quantity) return null
  const unitLabel = unit ? (UNIT_LABELS[unit] ?? unit) : ''
  return `${Number.isInteger(quantity) ? quantity : Number(quantity.toFixed(3))}${unitLabel ? ` ${unitLabel}` : ''}`
}

export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')
}
