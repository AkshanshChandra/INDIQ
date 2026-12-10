import type { Artifact } from '@/api/ai'
import { ApiError, buildUrl } from '@/api/client'

export interface Category { slug: string; name: string; description: string; count?: number; has_page?: boolean }
export interface ArticleSummary {
  slug: string; title: string; description: string; excerpt: string; category: { slug: string; name: string }; tags: string[]; author: string
  image: string | null; image_alt: string; featured: boolean; published_at: string | null; updated_at: string | null; reading_minutes: number
}
export interface StatItem { indicator: string; name: string; unit: string; value: number | null; period: string; value_kind: string; rank?: { rank: number; of: number; scope?: string } | null; national?: number | null; dataset_id: string | null }
export interface DatasetCite { id: string; title: string; publisher: string; source_url: string | null; license: string | null; update_frequency: string | null; temporal_coverage: (string | null)[]; methodology: string; caveats: string[] }
export interface BlockData {
  kind: string; ok: boolean; title?: string; artifact?: Artifact; items?: StatItem[]; region?: { id: string; name: string }; dataset?: DatasetCite
  cautions?: string[]; stats?: Record<string, unknown>; sources?: { dataset_id: string; dataset_title: string; publisher: string; periods: string[] }[]
}
export type Segment =
  | { type: 'html'; html: string }
  | { type: 'callout'; kind: 'findings' | 'note'; title: string | null; html: string }
  | { type: 'block'; key: string | null; spec: Record<string, unknown> | null; data: BlockData | null; error: string | null }
export interface ArticleSource { dataset_id: string; title: string; publisher: string; source_url: string | null; license: string | null; periods: string[]; version: number | null; last_updated: string | null }
export interface ArticleView extends ArticleSummary {
  seo_title: string | null; keywords: string[]; category: Category; author_info: { name: string; role: string; url: string | null }; image_caption: string
  segments: Segment[]; toc: { id: string; text: string; level: number }[]; words: number; excerpt_html: string; sources: ArticleSource[]
  references: { title: string; url: string; publisher?: string }[]; links: { regions: { id: string; name: string; level: string; path: string }[]; datasets: { id: string; title: string; publisher: string; path: string }[] }
  related: ArticleSummary[]; ai_assisted: boolean; data_refreshed_at: string | null
}
export interface ArticleList { items: ArticleSummary[]; total: number; page: number; per_page: number; pages: number; featured: ArticleSummary | null; categories: Category[] }

async function req<T>(path: string, init: RequestInit = {}, params?: Record<string, string | number | undefined>): Promise<T> {
  const res = await fetch(buildUrl(path, params), { ...init, headers: { Accept: 'application/json', ...(init.body && !(init.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}), ...(init.headers ?? {}) } })
  if (!res.ok) {
    let code = 'error'
    let message = `Request failed (${res.status})`
    try { const b = await res.json(); code = b?.error?.code ?? code; message = b?.error?.message ?? message } catch { /* not JSON */ }
    throw new ApiError(res.status, code, message)
  }
  return (res.status === 204 ? undefined : res.json()) as Promise<T>
}

export const articles = {
  list: (p: { q?: string; category?: string; tag?: string; page?: number; per_page?: number }) => req<ArticleList>('/articles', {}, p),
  get: (slug: string) => req<ArticleView | { redirect: string }>(`/articles/${encodeURIComponent(slug)}`),
}

// ------------------------------------------------------------------ admin (X-API-Key kept for this browser tab only)
const KEY = 'indiq.adminKey'
export const adminKey = {
  get: () => sessionStorage.getItem(KEY) ?? '',
  set: (k: string) => sessionStorage.setItem(KEY, k),
  clear: () => sessionStorage.removeItem(KEY),
}
const auth = (init: RequestInit = {}): RequestInit => ({ ...init, headers: { ...(init.headers ?? {}), 'X-API-Key': adminKey.get() } })

export type ArticleState = 'draft' | 'scheduled' | 'published'
export interface Check { id: string; label: string; ok: boolean; level: 'error' | 'warning'; detail: string }
export interface Score { passed: number; total: number; errors: number }
export interface AdminRow { id: number; slug: string; title: string; category: string; state: ArticleState; featured: boolean; published_at: string | null; updated_at: string; author: string; ai_assisted: boolean; score: Score }
export interface ArticleFields {
  slug: string; title: string; seo_title: string | null; description: string; excerpt: string; body: string; category: string; tags: string[]; keywords: string[]
  image_url: string | null; image_alt: string; image_caption: string; author_name: string; author_role: string; author_url: string | null; featured: boolean
  region_ids: string[]; dataset_ids: string[]; references: { title: string; url: string; publisher?: string }[]
}
export interface AdminArticle extends ArticleFields {
  id: number; state: ArticleState; version: number; status: string; published_at: string | null; content_updated_at: string | null; created_at: string; updated_at: string
  old_slugs: string[]; data_refreshed_at: string | null; ai_assisted: boolean; reviewed_at: string | null
  ai_notes: { model?: string; generated_at?: string; unverified_figures?: string[]; skipped_blocks?: { block: string; error: string }[]; topic?: string }
  checks: Check[]; score: Score; link_suggestions: { text: string; path: string; reason: string }[]; refresh_errors?: string[]
}
export interface BacklogItem { title: string; category: string; question: string; keywords: string[]; indicators: string[]; regions: string[]; data: 'available' | 'partial'; gaps: string }
export interface AdminMeta { categories: Category[]; category_page_min: number; backlog: BacklogItem[]; blocks: { kind: string; label: string; example: string }[]; ai_enabled: boolean; author_default: string }
export interface Preview { view: ArticleView; checks: Check[]; score: Score }

const json = (method: string, body?: unknown): RequestInit => auth({ method, body: body === undefined ? undefined : JSON.stringify(body) })

export const admin = {
  meta: () => req<AdminMeta>('/admin/articles/meta', auth()),
  list: (p: { q?: string; status?: string; category?: string }) => req<AdminRow[]>('/admin/articles', auth(), p),
  get: (id: number) => req<AdminArticle>(`/admin/articles/${id}`, auth()),
  create: (f: Partial<ArticleFields>) => req<AdminArticle>('/admin/articles', json('POST', f)),
  update: (id: number, f: Partial<ArticleFields> & { version: number }) => req<AdminArticle>(`/admin/articles/${id}`, json('PUT', f)),
  preview: (f: Partial<ArticleFields> & { id?: number }) => req<Preview>('/admin/articles/preview', json('POST', f)),
  publish: (id: number, body: { publish_at?: string; confirm_reviewed?: boolean }) => req<AdminArticle>(`/admin/articles/${id}/publish`, json('POST', body)),
  unpublish: (id: number) => req<AdminArticle>(`/admin/articles/${id}/unpublish`, json('POST')),
  refresh: (id: number) => req<AdminArticle>(`/admin/articles/${id}/refresh-data`, json('POST')),
  remove: (id: number) => req<void>(`/admin/articles/${id}`, json('DELETE')),
  upload: (file: File) => { const fd = new FormData(); fd.append('file', file); return req<{ url: string; width: number; height: number }>('/admin/articles/media', auth({ method: 'POST', body: fd })) },
  aiDraft: (b: { topic: string; category: string; brief: string; indicator_ids: string[]; region_ids: string[]; level: 'state' | 'district' }) => req<AdminArticle>('/admin/articles/ai-draft', json('POST', b)),
  aiSeo: (id: number) => req<{ seo_title: string; description: string; excerpt: string; tags: string[]; keywords: string[]; unverified_figures: string[] }>(`/admin/articles/${id}/ai-seo`, json('POST')),
}
