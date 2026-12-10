import type { ReactNode } from 'react'

/**
 * Minimal, safe Markdown for AI answers: headings, paragraphs, lists, tables, bold, italic, inline code and links.
 * It builds React elements and never injects HTML, so model output cannot run script or style the page.
 * Links are allowed only to http(s) addresses and open in a new tab.
 */
function inline(text: string, key = 0): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)\s]+\)|\*[^*\s][^*]*\*|_[^_\s][^_]*_)/g
  let last = 0
  let m: RegExpExecArray | null
  let k = key
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const t = m[0]
    if (t.startsWith('**')) out.push(<strong key={k++} className="font-semibold text-ink-1">{inline(t.slice(2, -2), k * 10)}</strong>)
    else if (t.startsWith('`')) out.push(<code key={k++} className="mono rounded-[3px] bg-surface-2 px-1 text-[0.92em]">{t.slice(1, -1)}</code>)
    else if (t.startsWith('[')) {
      const [, label, href] = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(t) ?? []
      out.push(/^https?:\/\//.test(href ?? '')
        ? <a key={k++} href={href} target="_blank" rel="noopener noreferrer nofollow" className="text-accent underline-offset-2 hover:underline">{label}</a>
        : label)
    } else out.push(<em key={k++}>{t.slice(1, -1)}</em>)
    last = m.index + t.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

const isTableRow = (l: string) => /^\s*\|.*\|\s*$/.test(l)
const cells = (l: string) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim())

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r/g, '').split('\n')
  const blocks: ReactNode[] = []
  let i = 0
  let key = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) { i++; continue }
    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) {
      const size = h[1].length <= 2 ? 'text-[15px]' : 'text-[14px]'
      blocks.push(<h3 key={key++} className={`${size} mt-4 mb-1.5 font-semibold text-ink-1 first:mt-0`}>{inline(h[2])}</h3>)
      i++
      continue
    }
    if (isTableRow(line) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      const head = cells(line)
      const rows: string[][] = []
      i += 2
      while (i < lines.length && isTableRow(lines[i])) rows.push(cells(lines[i++]))
      blocks.push(
        <div key={key++} className="my-3 overflow-x-auto rounded-[6px] border border-line">
          <table className="w-full text-[12.5px]">
            <thead className="bg-surface-2 text-left text-ink-2"><tr>{head.map((c, j) => <th key={j} className="px-3 py-1.5 font-medium">{inline(c)}</th>)}</tr></thead>
            <tbody>{rows.map((r, ri) => <tr key={ri} className="border-t border-line">{r.map((c, j) => <td key={j} className="num px-3 py-1.5 text-ink-1">{inline(c)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      )
      continue
    }
    if (/^\s*([-*•]|\d+[.)])\s+/.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line)
      const items: string[] = []
      while (i < lines.length && /^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) items.push(lines[i++].replace(/^\s*([-*•]|\d+[.)])\s+/, ''))
      const List = ordered ? 'ol' : 'ul'
      blocks.push(
        <List key={key++} className={`my-2 space-y-1 pl-5 ${ordered ? 'list-decimal' : 'list-disc'} marker:text-ink-3`}>
          {items.map((it, j) => <li key={j}>{inline(it)}</li>)}
        </List>,
      )
      continue
    }
    const para: string[] = []
    while (i < lines.length && lines[i].trim() && !/^(#{1,4})\s/.test(lines[i]) && !/^\s*([-*•]|\d+[.)])\s+/.test(lines[i]) && !isTableRow(lines[i])) para.push(lines[i++])
    blocks.push(<p key={key++} className="my-2 first:mt-0">{inline(para.join(' '))}</p>)
  }
  return <div className="text-[14px] leading-[1.65] text-ink-1">{blocks}</div>
}
