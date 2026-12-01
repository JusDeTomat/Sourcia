/**
 * Minimal and safe Markdown rendering (no HTML injected): paragraphs, lists, headings, **bold**,
 * `code`, and source references [n] rendered as clickable badges.
 */
import { t } from '../i18n'

function inline(text, onCite, keyBase) {
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\[\d{1,2}\])/g)
  return parts.map((part, i) => {
    const key = `${keyBase}-${i}`
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={key}>{part.slice(2, -2)}</strong>
    if (/^`[^`]+`$/.test(part)) return <code key={key}>{part.slice(1, -1)}</code>
    const m = part.match(/^\[(\d{1,2})\]$/)
    if (m) {
      const n = Number(m[1])
      return (
        <button
          key={key}
          type="button"
          onClick={() => onCite?.(n)}
          aria-label={t('chat.see_source', { n })}
          className="mx-0.5 inline-flex h-[1.15rem] min-w-[1.15rem] -translate-y-0.5 items-center justify-center rounded bg-brand-50 px-1 align-middle text-[0.7rem] font-semibold text-brand-700 hover:bg-brand-100 dark:bg-brand-700/30 dark:text-brand-100"
        >
          {n}
        </button>
      )
    }
    return part
  })
}

const TRAILING_REFERENCES = /^\**(sources?|r[ée]f[ée]rences?)\**\s*:?\s*(\[\d+\][\s,]*)+\.?$/i

export default function Markdown({ text, onCite, onAsk }) {
  const lines = text.replace(/\r/g, '').split('\n')
  const blocks = []
  let list = null
  let para = []

  const flushPara = () => {
    if (para.length) blocks.push({ type: 'p', text: para.join(' ') })
    para = []
  }
  const flushList = () => {
    if (list) blocks.push(list)
    list = null
  }

  for (const raw of lines) {
    const line = raw.trimEnd()
    // "→ question": a suggestion the reader can click to ask it.
    const suggestion = line.match(/^\s*→\s+(.*)/)
    if (suggestion) {
      flushPara()
      if (!list || list.type !== 'suggest') {
        flushList()
        list = { type: 'suggest', items: [] }
      }
      list.items.push(suggestion[1])
      continue
    }
    const bullet = line.match(/^\s*[-*•]\s+(.*)/)
    const numbered = line.match(/^\s*(\d+)[.)]\s+(.*)/)
    const heading = line.match(/^#{1,4}\s+(.*)/)
    if (bullet || numbered) {
      flushPara()
      const type = bullet ? 'ul' : 'ol'
      if (!list || list.type !== type) {
        flushList()
        list = { type, items: [], start: numbered ? Number(numbered[1]) : 1 }
      }
      list.items.push(bullet ? bullet[1] : numbered[2])
    } else if (heading) {
      flushPara()
      flushList()
      blocks.push({ type: 'h3', text: heading[1] })
    } else if (!line.trim()) {
      // A blank line between two items does not end the list ("1. …", "", "2. …").
      flushPara()
    } else if (list && /^\s/.test(raw) && !para.length) {
      // Indented line: continuation of the last item.
      list.items[list.items.length - 1] += ` ${line.trim()}`
    } else {
      flushList()
      para.push(line.trim())
    }
  }
  flushPara()
  flushList()
  // "References: [1] [2]" at the end repeats the sources shown under the answer.
  const last = blocks[blocks.length - 1]
  if (last?.type === 'p' && TRAILING_REFERENCES.test(last.text)) blocks.pop()

  return (
    <div className="prose-answer">
      {blocks.map((b, i) => {
        if (b.type === 'p') return <p key={i}>{inline(b.text, onCite, i)}</p>
        if (b.type === 'h3') return <h3 key={i}>{inline(b.text, onCite, i)}</h3>
        if (b.type === 'suggest')
          return (
            <div key={i} className="not-prose my-2 flex flex-wrap gap-2">
              {b.items.map((q, j) => (
                <button
                  key={j}
                  type="button"
                  disabled={!onAsk}
                  onClick={() => onAsk?.(q)}
                  className="rounded-full border border-brand-100 bg-brand-50/60 px-3 py-1 text-sm text-brand-700 hover:border-brand-500 hover:bg-brand-50 disabled:cursor-default dark:border-brand-700/60 dark:bg-brand-700/20 dark:text-brand-100"
                >
                  {q}
                </button>
              ))}
            </div>
          )
        const Tag = b.type
        return (
          <Tag key={i} start={b.type === 'ol' && b.start !== 1 ? b.start : undefined}>
            {b.items.map((it, j) => (
              <li key={j}>{inline(it, onCite, `${i}-${j}`)}</li>
            ))}
          </Tag>
        )
      })}
    </div>
  )
}
