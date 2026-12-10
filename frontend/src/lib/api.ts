export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    credentials: "same-origin",
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let message = `请求失败（${res.status}）`
    try {
      const data = await res.json()
      if (typeof data.detail === "string") message = data.detail
    } catch {
      /* not json */
    }
    if (res.status === 401 && path !== "/auth/login") {
      window.dispatchEvent(new Event("auth:expired"))
    }
    throw new ApiError(res.status, message)
  }
  return res.json() as Promise<T>
}

export const api = {
  get: <T>(path: string) => request<T>("GET", path),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  put: <T>(path: string, body: unknown) => request<T>("PUT", path, body),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
}

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "" || v === false) continue
    sp.set(k, v === true ? "1" : String(v))
  }
  const s = sp.toString()
  return s ? `?${s}` : ""
}

export interface Paged<T> {
  items: T[]
  total: number
}

export interface WorkerStatus {
  name: string
  label: string
  state: "running" | "idle" | "paused" | "error" | "stopped" | "disabled"
  detail: string
  last_ok_at: string | null
  last_error: string | null
  last_error_at: string | null
  counters: Record<string, number>
}

export interface StatusResponse {
  paused: boolean
  dry_run: boolean
  started_at: string
  workers: WorkerStatus[]
  today: {
    received: number
    analyzed: number
    inquiries: number
    junk: number
    valuable: number
    new_contacts: number
    ai_cost: number
    ai_calls: number
  }
  totals: { emails: number; contacts: number; companies: number; pending_tickets: number; queue: number; outbox: number }
  mailboxes: { folder: string; last_uid: number; updated_at: string }[]
  warnings: string[]
  channels: string[]
}

export interface Phone {
  number: string
  country: string
}

export interface Analysis {
  category?: string
  confidence?: string
  junk_reason?: string
  language?: string
  subject_zh?: string
  key_points?: string[]
  summary_zh?: string
  sender?: { name?: string; title?: string; company?: string; country?: string; website?: string; address?: string; phones?: Phone[] }
  company?: { name?: string; type?: string; country?: string; website?: string; main_products?: string[]; description?: string }
  products?: string[]
  other_contacts?: { name?: string; email?: string; phone?: string; title?: string; company?: string }[]
}

export interface EmailRow {
  id: number
  folder: string
  received_at: string
  sent_at: string | null
  from_name: string
  from_email: string
  subject: string
  subject_zh: string | null
  summary_zh: string | null
  category: string | null
  confidence: string | null
  status: string
  skip_reason: string | null
  is_inquiry: boolean | null
  is_valuable: boolean | null
  used_fallback: boolean
  last_error: string | null
  attachment_count: number
  country: string | null
  ticket_no: number | null
  ticket_status: string | null
}

export interface EmailDetail extends EmailRow {
  to_emails: string[]
  cc_emails: string[]
  reply_to: string
  body_text: string
  attachments: string[]
  analysis: Analysis | null
  attempts: number
  contacts: { id: number; email: string; name: string; category: string | null; role: string }[]
  ticket: { ticket_no: number; status: string } | null
  thread_ticket?: { ticket_no: number; status: string } | null
  raw_available: boolean
}

export interface TicketRow {
  id: number
  ticket_no: number
  email_id: number
  status: string
  created_at: string
  decided_at: string | null
  decided_via: string | null
  replied_at: string | null
  reply_to: string | null
  reply_cc: string | null
  last_error: string | null
  subject: string
  subject_zh: string | null
  summary_zh: string | null
  from_name: string
  from_email: string
  received_at: string
  confidence: string | null
  category: string | null
  folder: string
  country: string | null
}

export interface ContactRow {
  id: number
  email: string
  name: string
  title: string
  country: string
  phones: string[]
  category: string | null
  source: string
  notes: string
  sent_count: number
  cc_count: number
  first_seen_at: string
  last_seen_at: string
  company_id: number | null
  company_name: string | null
  company_domain: string | null
  main_products: string[] | null
}

export interface CompanyRow {
  id: number
  name: string
  domain: string | null
  country: string
  category: string | null
  main_products: string[]
  website: string
  description: string
  notes: string
  email_count: number
  contact_count: number
  first_seen_at: string
  last_seen_at: string
}

export interface Facets {
  contact_countries: string[]
  company_countries: string[]
  folders: string[]
  email_categories: Record<string, string>
  contact_categories: Record<string, string>
}

export interface SettingField {
  key: string
  label: string
  group: string
  type: "str" | "int" | "float" | "bool" | "list" | "text" | "select"
  secret: boolean
  help: string
  options: { value: string; label: string }[]
}

export interface SettingsResponse {
  groups: { key: string; label: string }[]
  fields: SettingField[]
  values: Record<string, unknown>
}

export interface TestResult {
  ok: boolean
  message: string
  folders?: string[]
}
