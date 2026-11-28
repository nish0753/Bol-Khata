// All backend calls go through this module. Shapes mirror docs/context/code-standards.md.
import type { Lang } from './i18n'

// Dev: frontend/.env points at the backend on :8000. Production build: empty = same origin.
export const API_URL = import.meta.env.VITE_API_URL ?? ''

export type CustomerRow = {
  id: number
  name: string
  phone: string | null
  balance: number
  last_activity: string | null
  reminder_text: string
  reminder_url: string | null
}

export type Item = {
  name: string
  quantity: number | null
  unit: string | null
  amount: number | null
}

export type FeedItem = {
  id: number
  customer_id: number | null
  customer_name: string | null
  type: 'credit' | 'payment' | 'mixed' | 'balance_check'
  status: 'saved' | 'info' | 'undone'
  credit_amount: number
  cash_amount: number
  items: Item[]
  transcript: string | null
  created_at: string
  updated_at: string
  balance_after: number | null
  receipt: string | null
  receipt_url: string | null
  editable: boolean
  can_undo: boolean
  undo_expires_at: string | null
}

export type FollowUpStatus =
  | 'needs_clarification'
  | 'pending_amount'
  | 'needs_confirmation'
  | 'needs_new_customer'

export type Dashboard = {
  server_time: string
  today: { credit: number; cash: number }
  total_pending: number
  customers: CustomerRow[]
  recent_transactions: FeedItem[]
  latest_confirmation: {
    transaction_id: number
    customer_name: string | null
    text: string
    whatsapp_url: string | null
  } | null
  open_follow_up: {
    transaction_id: number
    status: FollowUpStatus
    question: string | null
    suggestions: string[]
  } | null
  unclear_reply: string
  voice_ready: boolean
  language: { code: Lang; options: LanguageOption[] }
}

export type LanguageOption = { code: Lang; label: string; native: string; speech: string }

export type CommandStatus =
  | 'saved'
  | 'info'
  | FollowUpStatus
  | 'cancelled'
  | 'undone'
  | 'nothing_to_undo'
  | 'unclear'
  | 'edited'
  | 'deleted'
  | 'not_editable'
  | 'error'
  | 'created'
  | 'updated'
  | 'similar'

export type CommandResponse = {
  status: CommandStatus
  reply: string
  suggestions: string[]
  transaction_id: number | null
  changed_customer_id: number | null
  change: 'credit' | 'payment' | null
  transcript: string | null
  intent: string | null
  confidence: number | null
  dashboard: Dashboard
}

export type ProfileEntry = {
  id: number
  type: 'credit' | 'payment' | 'mixed'
  time: string
  created_at: string
  items: Item[]
  credit_amount: number
  cash_amount: number
  balance_after: number | null
  transcript: string | null
  receipt: string | null
  receipt_url: string | null
  edited: boolean
}

export type CustomerProfile = {
  customer: {
    id: number
    name: string
    phone: string | null
    aliases: string[]
    balance: number
    reminder_text: string
    reminder_url: string | null
  }
  stats: {
    total_credit: number
    total_paid: number
    entries: number
    first_entry_at: string | null
    last_entry_at: string | null
  }
  days: { date: string; label: string; credit: number; cash: number; entries: ProfileEntry[] }[]
}

export class ApiError extends Error {}

async function readCommand(response: Response): Promise<CommandResponse> {
  // 503 (AI unavailable) and 409 (not editable) still carry the full command shape.
  if (response.ok || response.status === 503 || response.status === 409) {
    return response.json()
  }
  throw new ApiError(`Request failed: ${response.status}`)
}

export async function getDashboard(): Promise<Dashboard> {
  const response = await fetch(`${API_URL}/api/dashboard`, { cache: 'no-store' })
  if (!response.ok) throw new ApiError(`Dashboard failed: ${response.status}`)
  return response.json()
}

export async function getCustomerProfile(id: number): Promise<CustomerProfile> {
  const response = await fetch(`${API_URL}/api/customers/${id}`)
  if (!response.ok) throw new ApiError(`Profile failed: ${response.status}`)
  return response.json()
}

export async function sendText(text: string): Promise<CommandResponse> {
  const form = new FormData()
  form.append('text', text)
  return readCommand(await fetch(`${API_URL}/api/voice-command`, { method: 'POST', body: form }))
}

export async function sendAudio(audio: Blob): Promise<CommandResponse> {
  const form = new FormData()
  form.append('audio', audio, 'command.wav')
  return readCommand(await fetch(`${API_URL}/api/voice-command`, { method: 'POST', body: form }))
}

export async function undoLast(): Promise<CommandResponse> {
  return readCommand(await fetch(`${API_URL}/api/undo-last`, { method: 'POST' }))
}

export type ManualEntryBody = {
  customer_id: number
  type: 'credit' | 'payment' | 'mixed'
  credit_amount?: number
  cash_amount?: number
  items?: { name: string; quantity?: number | null; unit?: string | null; amount?: number | null }[]
  confirmed?: boolean
}

/** Add udhaar / jama by hand. A 409 with status needs_confirmation means "ask pakka?" first. */
export async function createTransaction(body: ManualEntryBody): Promise<CommandResponse> {
  return readCommand(
    await fetch(`${API_URL}/api/transactions`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  )
}

export async function patchTransaction(
  id: number,
  body: { credit_amount?: number; cash_amount?: number; delete?: boolean },
): Promise<CommandResponse> {
  return readCommand(
    await fetch(`${API_URL}/api/transactions/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  )
}

export type CustomerResponse = CommandResponse & { similar: string[]; customer_id: number | null }

export type CustomerFields = { name?: string; phone?: string | null; aliases?: string[] }

async function readCustomer(response: Response): Promise<CustomerResponse> {
  // 409 = similar name/phone or big opening balance: still the full shape, the UI asks first.
  if (response.ok || response.status === 409) return response.json()
  throw new ApiError(`Request failed: ${response.status}`)
}

export async function createCustomer(
  body: CustomerFields & { name: string; opening_balance?: number; force?: boolean; confirmed?: boolean },
): Promise<CustomerResponse> {
  return readCustomer(
    await fetch(`${API_URL}/api/customers`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  )
}

export async function updateCustomer(id: number, body: CustomerFields & { force?: boolean }): Promise<CustomerResponse> {
  return readCustomer(
    await fetch(`${API_URL}/api/customers/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    }),
  )
}

export async function setLanguage(language: Lang): Promise<CommandResponse> {
  return readCommand(
    await fetch(`${API_URL}/api/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ language }),
    }),
  )
}
