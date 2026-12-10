import { render, screen } from '@testing-library/react'

import { clientId, streamChat, type StreamEvent } from '@/api/ai'
import { Markdown } from '@/components/ai/Markdown'
import { MOBILE_TABS, NAV_ITEMS } from '@/components/navigation/nav'

describe('AI answer Markdown', () => {
  it('renders structure without injecting HTML', () => {
    const { container } = render(<Markdown text={'## Findings\n- **Karnataka**: ₹3,00,000\n- Kerala\n\n<img src=x onerror=alert(1)> text'} />)
    expect(screen.getByRole('heading', { name: 'Findings' })).toBeInTheDocument()
    expect(container.querySelectorAll('li')).toHaveLength(2)
    expect(container.querySelector('strong')?.textContent).toBe('Karnataka')
    expect(container.querySelector('img')).toBeNull()
    expect(container.textContent).toContain('<img src=x onerror=alert(1)>')
  })
  it('only links to http(s) addresses', () => {
    render(<Markdown text={'[source](https://mospi.gov.in) and [bad](javascript:alert(1))'} />)
    expect(screen.getByRole('link', { name: 'source' })).toHaveAttribute('rel', expect.stringContaining('noopener'))
    expect(screen.queryByRole('link', { name: 'bad' })).toBeNull()
  })
  it('renders tables', () => {
    const { container } = render(<Markdown text={'| State | Value |\n|---|---|\n| Karnataka | 3,00,000 |'} />)
    expect(container.querySelectorAll('th')).toHaveLength(2)
    expect(container.querySelector('td')?.textContent).toBe('Karnataka')
  })
})

describe('AI client', () => {
  it('keeps one random client id per browser', () => {
    localStorage.removeItem('indiq-client-id')
    const a = clientId()
    expect(a).toMatch(/^[A-Za-z0-9_-]{22,64}$/)
    expect(clientId()).toBe(a)
  })
  it('parses Server-Sent Events across chunk boundaries', async () => {
    const chunks = ['event: delta\ndata: {"text":"Hel', 'lo"}\n\nevent: tool\ndata: {"name":"rank_regions","label":"Ranking","state":"running"}\n\n',
      'event: done\ndata: {"id":1}\n\n']
    const body = new ReadableStream({ start(c) { chunks.forEach((s) => c.enqueue(new TextEncoder().encode(s))); c.close() } })
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } }))
    const seen: StreamEvent[] = []
    await streamChat({ message: 'hi' }, (e) => seen.push(e))
    expect(seen.map((e) => e.event)).toEqual(['delta', 'tool', 'done'])
    expect((seen[0].data as { text: string }).text).toBe('Hello')
    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect((init.headers as Record<string, string>)['X-INDIQ-Client']).toBe(clientId())
    fetchMock.mockRestore()
  })
})

describe('navigation', () => {
  it('lists INDIQ Intelligence and Report Studio', () => {
    expect(NAV_ITEMS.map((n) => n.to)).toEqual(expect.arrayContaining(['/intelligence', '/reports']))
    expect(MOBILE_TABS.map((n) => n.to)).toContain('/intelligence')
  })
})
