import { Monitor, Moon, Sun, Trash2 } from 'lucide-react'

import { API_BASE } from '@/api/client'
import { useHealth } from '@/api/hooks'
import { Button } from '@/components/ui/Button'
import { KeyValue, PageHeader, PanelHeader } from '@/components/ui/Section'
import { Segmented } from '@/components/ui/Segmented'
import { useTheme } from '@/contexts/ThemeContext'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import { formatDateTime } from '@/utils/format'

export default function Settings() {
  const { theme, setTheme } = useTheme()
  const { recent, clear } = useRecentRegions()
  const health = useHealth()
  const reduced = typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
  return (
    <div className="max-w-3xl space-y-6">
      <PageHeader eyebrow="Workspace" title="Settings" description="Preferences are stored in this browser only. CivicPulse has no accounts and no tracking." />
      <section className="panel">
        <PanelHeader title="Appearance" />
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div><p className="text-[13.5px] text-ink-1">Theme</p><p className="text-[12px] text-ink-3">Dark is the default. Chart colours are re-validated per theme.</p></div>
          <Segmented label="Theme" value={theme} onChange={setTheme} options={[{ value: 'dark', label: 'Dark' }, { value: 'light', label: 'Light' }]} />
        </div>
        <div className="flex items-start gap-3 border-t border-line px-4 py-4 text-[12.5px] text-ink-2">
          {reduced ? <Moon size={15} className="mt-0.5 text-accent" aria-hidden /> : <Sun size={15} className="mt-0.5 text-accent" aria-hidden />}
          <p>Motion follows your operating system's “reduce motion” setting, which is currently <strong className="text-ink-1">{reduced ? 'on' : 'off'}</strong>. With it on, transitions are instant and the live map pulses stop.</p>
        </div>
      </section>
      <section className="panel">
        <PanelHeader title="Local data" />
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div><p className="text-[13.5px] text-ink-1">Recently viewed regions</p><p className="text-[12px] text-ink-3">{recent.length} stored in localStorage</p></div>
          <Button icon={<Trash2 size={14} />} onClick={clear} disabled={!recent.length}>Clear history</Button>
        </div>
      </section>
      <section className="panel">
        <PanelHeader title="Connection" description="Status of the API this interface talks to." />
        <dl className="px-4 py-2">
          <KeyValue label="API base" mono>{API_BASE}</KeyValue>
          <KeyValue label="Status">{health.data?.status ?? (health.isError ? 'unreachable' : '…')}</KeyValue>
          <KeyValue label="Version" mono>{health.data?.version ?? '—'}</KeyValue>
          <KeyValue label="Cache backend" mono>{health.data?.cache ?? '—'}</KeyValue>
          <KeyValue label="Last ingestion">{health.data?.last_ingestion ? `${health.data.last_ingestion.adapter} · ${health.data.last_ingestion.status} · ${formatDateTime(health.data.last_ingestion.finished_at)}` : '—'}</KeyValue>
        </dl>
        <p className="flex items-center gap-2 border-t border-line px-4 py-3 text-[12px] text-ink-3"><Monitor size={13} aria-hidden /> Set <code className="num">VITE_API_BASE</code> at build time to point at another deployment.</p>
      </section>
    </div>
  )
}
