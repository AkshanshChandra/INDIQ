/**
 * INDIQ Intelligence and Report Studio client.
 *
 * There are no accounts: the browser keeps a random client id (localStorage) and sends it as X-INDIQ-Client.
 * The server stores only a hash of it, and shows each browser only its own conversations and reports.
 * Clearing site data starts a new, empty history.
 */
import { API_BASE, ApiError } from '@/api/client'

const KEY = 'indiq-client-id'

export function clientId(): string {
  try {
    const existing = localStorage.getItem(KEY)
    if (existing && /^[A-Za-z0-9_-]{22,64}$/.test(existing)) return existing
    const bytes = crypto.getRandomValues(new Uint8Array(24))
    const id = btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
    localStorage.setItem(KEY, id)
    return id
  } catch {
    return 'ephemeral-' + Math.random().toString(36).slice(2).padEnd(24, '0')
  }
}

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init, headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-INDIQ-Client': clientId(), ...(init.headers ?? {}) },
  })
  if (!res.ok) throw await toError(res)
  return (res.status === 204 ? undefined : await res.json()) as T
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json()
    return new ApiError(res.status, body?.error?.code ?? 'error', body?.error?.message ?? `Request failed (${res.status})`)
  } catch {
    return new ApiError(res.status, 'error', `Request failed (${res.status})`)
  }
}

// ------------------------------------------------------------------ types
export interface AISource {
  dataset_id: string; dataset_title: string; publisher: string; source_url: string | null; license_name: string | null
  indicator_ids: string[]; region_ids: string[]; periods: string[]; value_kinds: string[]; coverage: string | null
  last_updated: string | null; version_number: number | null
}
export type Artifact =
  | { type: 'line'; title: string; unit: string; granularity?: string; caption?: string; series: { key: string; label: string; points: { t?: string; label: string; value: number | null }[] }[] }
  | { type: 'bar'; title: string; unit: string; period?: string; caption?: string; items: { id: string; label: string; value: number }[] }
  | { type: 'map'; title: string; level: 'state' | 'district'; state_id: string | null; unit: string; higher_is: string; period?: string; caption?: string; values: Record<string, number | null> }
  | { type: 'table'; title: string; columns: string[]; rows: (string | number | null)[][] }
  | { type: 'scatter'; title: string; x_label: string; y_label: string; caption?: string; points: { label: string; x: number; y: number }[] }
export interface AIMessage {
  id: number; role: 'user' | 'assistant'; content: string; status: 'complete' | 'error'; error: string | null; created_at: string; model: string | null
  artifacts: Artifact[]; follow_ups: string[]; sources: AISource[]
  grounding: { status?: 'verified' | 'unverified' | 'none'; checked?: number; unmatched?: string[] }
  tools: { name: string; ok: boolean; error: string | null }[]
}
export interface Conversation { id: string; title: string; created_at: string; updated_at: string; message_count: number }
export interface ConversationDetail extends Conversation { messages: AIMessage[] }
export interface AIStatus { enabled: boolean; model: string | null; tools: { name: string; description: string }[]; limits: Record<string, number> }

export type StreamEvent =
  | { event: 'conversation'; data: Conversation }
  | { event: 'delta'; data: { text: string } }
  | { event: 'reset'; data: Record<string, never> }
  | { event: 'tool'; data: { name: string; label: string; state: 'running' | 'done' | 'error'; error?: string } }
  | { event: 'done'; data: AIMessage }
  | { event: 'error'; data: { code: string; message: string } }

// ------------------------------------------------------------------ analyst
export const ai = {
  status: () => call<AIStatus>('/ai/status'),
  conversations: (q?: string) => call<{ items: Conversation[]; total: number }>(`/ai/conversations?page_size=50${q ? `&q=${encodeURIComponent(q)}` : ''}`),
  conversation: (id: string) => call<ConversationDetail>(`/ai/conversations/${encodeURIComponent(id)}`),
  remove: (id: string) => call<void>(`/ai/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  clear: (id: string) => call<void>(`/ai/conversations/${encodeURIComponent(id)}/messages`, { method: 'DELETE' }),
}

/** POST a question and read the Server-Sent Events as they arrive. */
export async function streamChat(body: { conversation_id?: string | null; message?: string; regenerate?: boolean }, onEvent: (e: StreamEvent) => void,
  signal?: AbortSignal): Promise<void> {
  const res = await fetch(`${API_BASE}/ai/chat/stream`, {
    method: 'POST', signal, body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream', 'X-INDIQ-Client': clientId() },
  })
  if (!res.ok || !res.body) throw await toError(res)
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    let cut: number
    while ((cut = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, cut)
      buffer = buffer.slice(cut + 2)
      const name = /^event: (.+)$/m.exec(block)?.[1]
      const data = /^data: (.*)$/m.exec(block)?.[1]
      if (name && data) onEvent({ event: name, data: JSON.parse(data) } as StreamEvent)
    }
  }
}

// ------------------------------------------------------------------ reports
export interface ReportPlan {
  title: string; report_type: string; template: string; depth: 'summary' | 'standard' | 'detailed'; category: string
  regions: { id: string; name: string; level: string }[]; district_breakdown: boolean; comparison: boolean
  start_year: number | null; end_year: number | null; period_label: string; scope_label: string
  indicators: { id: string; name: string; unit: string; dataset_id: string; publisher: string; value_kind: string; levels: string[]; status: string; note: string | null }[]
  missing: { indicator: string; reason: string }[]; datasets: { id: string; publisher: string }[]; sections: { id: string; label: string }[]
  warnings: string[]; interpreter: 'gemini' | 'rules' | 'form'; narrative: 'gemini' | 'data_only'; ready: boolean
}
export interface ReportOptions {
  request?: string; title?: string | null; report_type?: string | null; depth?: string | null; region_ids?: string[]; district_breakdown?: boolean | null
  indicator_ids?: string[]; start_year?: number | null; end_year?: number | null; sections?: string[]
}
export interface ReportStage { stage: string; label: string; at: string; detail?: string }
export interface ReportItem {
  id: string; title: string; request: string; report_type: string; type_label: string; depth: string; category: string; scope: string; period: string | null
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'expired'; stage: string | null; stages: ReportStage[]; narrative: string | null
  error: string | null; file_bytes: number | null; page_count: number | null; created_at: string; finished_at: string | null; expires_at: string | null; downloadable: boolean
}
export interface ReportMeta {
  report_types: { id: string; label: string; template: string; default_depth: string }[]; depths: { id: string; label: string }[]
  stages: { id: string; label: string }[]; retention_days: number
}

export const reports = {
  options: () => call<ReportMeta>('/reports/options'),
  plan: (opts: ReportOptions) => call<{ plan: ReportPlan; options: ReportOptions }>('/reports/plan', { method: 'POST', body: JSON.stringify(opts) }),
  generate: (plan: ReportPlan, request: string) => call<ReportItem>('/reports', { method: 'POST', body: JSON.stringify({ plan, options: { request } }) }),
  list: () => call<{ items: ReportItem[]; total: number }>('/reports?page_size=50'),
  get: (id: string) => call<ReportItem & { plan: ReportPlan }>(`/reports/${encodeURIComponent(id)}`),
  cancel: (id: string) => call<ReportItem>(`/reports/${encodeURIComponent(id)}/cancel`, { method: 'POST' }),
  remove: (id: string) => call<void>(`/reports/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  /** PDFs need the client header, so they are fetched as blobs (for download or preview). */
  pdf: async (id: string, inline = false): Promise<Blob> => {
    const res = await fetch(`${API_BASE}/reports/${encodeURIComponent(id)}/download${inline ? '?inline=true' : ''}`, { headers: { 'X-INDIQ-Client': clientId() } })
    if (!res.ok) throw await toError(res)
    return res.blob()
  },
}

export async function downloadReport(id: string, title: string): Promise<void> {
  const blob = await reports.pdf(id)
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `INDIQ-${title.replace(/[^\w -]+/g, '').trim().replace(/\s+/g, '-').slice(0, 80) || 'report'}.pdf`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}
