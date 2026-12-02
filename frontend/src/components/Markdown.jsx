/**
 * Safe Markdown rendering (no HTML is ever injected), for answers and for .md documents in the preview:
 * headings, paragraphs, nested and task lists, quotes, code blocks, tables, rules, **bold**, *italic*,
 * ~~strike~~, `code`, links, and source references [n] rendered as clickable badges.
 * Lines starting with "→ " are suggestions: buttons that ask the question (onAsk).
 */
import { useEffect, useRef } from 'react'
import { t } from '../i18n'
import { highlight } from '../code'

const TRAILING_REFERENCES = /^\**(sources?|r[ée]f[ée]rences?)\**\s*:?\s*(\[\d+\][\s,]*)+\.?$/i
const FENCE = /^\s{0,3}(`{3,}|~{3,})\s*([\w+-]*)/
const HEADING = /^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$/
const RULE = /^\s{0,3}([-*_])(\s*\1){2,}\s*$/
const QUOTE = /^\s{0,3}>\s?(.*)$/
const ITEM = /^(\s*)([-*+•]|\d{1,9}[.)])\s+(.*)$/
const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/
const SUGGESTION = /^\s*→\s+(.*)$/

const indentOf = (line) => line.match(/^\s*/)[0].replace(/\t/g, '    ').length
const isBlank = (line) => !line.trim()

function startsBlock(line, next) {
  return (
    FENCE.test(line) || HEADING.test(line) || RULE.test(line) || QUOTE.test(line) || ITEM.test(line) ||
    SUGGESTION.test(line) || (line.includes('|') && next !== undefined && TABLE_SEPARATOR.test(next))
  )
}

function cells(line) {
  return line.trim().replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, '|'))
}

/** Block structure of a Markdown text. */
export function parse(src, top = true) {
  let text = src.replace(/\r\n?/g, '\n')
  if (top) text = text.replace(/^---\n[\s\S]*?\n---\n/, '') // front matter (title, tags…) is not content
  const lines = text.split('\n')
  const blocks = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (isBlank(line)) {
      i++
      continue
    }
    let m
    if ((m = line.match(FENCE))) {
      const fence = m[1]
      const code = []
      i++
      while (i < lines.length && !lines[i].trim().startsWith(fence)) code.push(lines[i++])
      i++
      blocks.push({ type: 'code', lang: m[2], text: code.join('\n') })
    } else if ((m = line.match(HEADING))) {
      blocks.push({ type: 'heading', level: m[1].length, text: m[2] })
      i++
    } else if (RULE.test(line)) {
      blocks.push({ type: 'hr' })
      i++
    } else if (line.includes('|') && TABLE_SEPARATOR.test(lines[i + 1] || '')) {
      const align = cells(lines[i + 1]).map((c) => (c.endsWith(':') ? (c.startsWith(':') ? 'center' : 'right') : 'left'))
      const head = cells(line)
      const rows = []
      i += 2
      while (i < lines.length && lines[i].includes('|') && !isBlank(lines[i])) rows.push(cells(lines[i++]))
      blocks.push({ type: 'table', align, head, rows })
    } else if (QUOTE.test(line)) {
      const inner = []
      while (i < lines.length && !isBlank(lines[i]) && (QUOTE.test(lines[i]) || !startsBlock(lines[i], lines[i + 1]))) {
        const q = lines[i].match(QUOTE)
        inner.push(q ? q[1] : lines[i])
        i++
      }
      blocks.push({ type: 'quote', blocks: parse(inner.join('\n'), false) })
    } else if (SUGGESTION.test(line)) {
      const items = []
      while (i < lines.length && (m = lines[i].match(SUGGESTION))) {
        items.push(m[1].trim())
        i++
      }
      blocks.push({ type: 'suggest', items })
    } else if ((m = line.match(ITEM))) {
      i = parseList(lines, i, blocks)
    } else {
      const text = [line.trim()]
      i++
      while (i < lines.length && !isBlank(lines[i]) && !startsBlock(lines[i], lines[i + 1])) text.push(lines[i++].trim())
      blocks.push({ type: 'p', text: text.join(' ') })
    }
  }
  return blocks
}

function parseList(lines, i, blocks) {
  const first = lines[i].match(ITEM)
  const base = indentOf(lines[i])
  const ordered = /\d/.test(first[2])
  const list = { type: 'list', ordered, start: ordered ? parseInt(first[2], 10) : 1, items: [] }
  while (i < lines.length) {
    const m = lines[i].match(ITEM)
    if (!m || indentOf(lines[i]) > base + 1 || /\d/.test(m[2]) !== ordered) break
    let text = m[3]
    let checked = null
    const task = text.match(/^\[([ xX])\]\s+(.*)$/)
    if (task) {
      checked = task[1] !== ' '
      text = task[2]
    }
    const content = []
    const width = indentOf(lines[i]) + m[2].length + 1
    i++
    while (i < lines.length) {
      const l = lines[i]
      if (isBlank(l)) {
        // A blank line ends the item unless the list (or this item) goes on after it.
        let j = i + 1
        while (j < lines.length && isBlank(lines[j])) j++
        if (j < lines.length && (indentOf(lines[j]) > base || (ITEM.test(lines[j]) && indentOf(lines[j]) <= base + 1))) {
          content.push('')
          i++
          continue
        }
        break
      }
      if (indentOf(l) > base && !(ITEM.test(l) && indentOf(l) <= base + 1)) {
        content.push(l.slice(Math.min(width, indentOf(l))))
        i++
      } else if (!content.length && !startsBlock(l, lines[i + 1])) {
        text += ` ${l.trim()}` // lazy continuation of the item's first line
        i++
      } else break
    }
    while (content.length && isBlank(content[content.length - 1])) content.pop()
    // Indented lines right after the item's first line continue its text ("- Ask your manager\n  for long trips").
    while (content.length && !isBlank(content[0]) && !startsBlock(content[0], content[1])) text += ` ${content.shift().trim()}`
    list.items.push({ text, checked, children: content.length ? parse(content.join('\n'), false) : [] })
    while (i < lines.length && isBlank(lines[i])) {
      let j = i
      while (j < lines.length && isBlank(lines[j])) j++
      if (j < lines.length && ITEM.test(lines[j]) && indentOf(lines[j]) <= base + 1) i = j
      else break
    }
  }
  blocks.push(list)
  return i
}

const INLINE =
  /(`+)([^`]|[^`][\s\S]*?[^`])\1(?!`)|!\[([^\]]*)\]\([^)]*\)|\[([^\]]+)\]\(((?:https?:|mailto:)[^)\s]+)\)|<(https?:\/\/[^>\s]+)>|(https?:\/\/[^\s<]+[^\s<.,;:!?)\]'"])|\*\*(?=\S)([\s\S]*?\S)\*\*|__(?=\S)([\s\S]*?\S)__|~~(?=\S)([\s\S]*?\S)~~|\*(?=[^\s*])([\s\S]*?[^\s*])\*|(?<![\w])_(?=\S)([\s\S]*?\S)_(?![\w])|\[(\d{1,2})\]/g

/** Inline formatting of a piece of text. */
export function inline(text, onCite, keyBase = 'i') {
  const out = []
  let last = 0
  let n = 0
  for (const m of text.matchAll(INLINE)) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const key = `${keyBase}-${n++}`
    if (m[1]) out.push(<code key={key}>{m[2]}</code>)
    else if (m[3] !== undefined) out.push(<em key={key} className="text-zinc-500">[{m[3] || t('markdown.image')}]</em>)
    else if (m[4]) out.push(<a key={key} href={m[5]} target="_blank" rel="noreferrer noopener">{inline(m[4], onCite, key)}</a>)
    else if (m[6] || m[7]) {
      const url = m[6] || m[7]
      out.push(<a key={key} href={url} target="_blank" rel="noreferrer noopener">{url}</a>)
    } else if (m[8] || m[9]) out.push(<strong key={key}>{inline(m[8] || m[9], onCite, key)}</strong>)
    else if (m[10]) out.push(<del key={key}>{inline(m[10], onCite, key)}</del>)
    else if (m[11] || m[12]) out.push(<em key={key}>{inline(m[11] || m[12], onCite, key)}</em>)
    else if (m[13]) {
      const num = Number(m[13])
      out.push(
        onCite ? (
          <button
            key={key}
            type="button"
            onClick={() => onCite(num)}
            aria-label={t('chat.see_source', { n: num })}
            className="mx-0.5 inline-flex h-[1.15rem] min-w-[1.15rem] -translate-y-0.5 items-center justify-center rounded bg-brand-50 px-1 align-middle text-[0.7rem] font-semibold text-brand-700 hover:bg-brand-100 dark:bg-brand-700/30 dark:text-brand-100"
          >
            {num}
          </button>
        ) : (
          m[0]
        ),
      )
    }
    last = m.index + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

/** Text of a block without its formatting (to find a passage in it). */
export function plain(block) {
  const strip = (s) => s.replace(/[*_~`#>|[\]()!]/g, ' ')
  switch (block.type) {
    case 'p':
    case 'heading':
      return strip(block.text)
    case 'code':
      return block.text
    case 'table':
      return strip([block.head, ...block.rows].map((r) => r.join(' ')).join(' '))
    case 'list':
      return block.items.map((it) => `${strip(it.text)} ${it.children.map(plain).join(' ')}`).join(' ')
    case 'quote':
      return block.blocks.map(plain).join(' ')
    default:
      return ''
  }
}

const squash = (s) => s.toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, ' ').trim()

/** Indices of the top-level blocks that make up a passage of the document. */
function blocksOf(blocks, passage) {
  if (!passage) return new Set()
  const text = squash(passage)
  const start = text.slice(0, 50)
  const hits = new Set()
  blocks.forEach((b, i) => {
    const p = squash(plain(b))
    if (p.length >= 3 && (text.includes(p) || p.includes(start))) hits.add(i)
  })
  return hits
}

function Block({ block: b, onCite, onAsk, k }) {
  switch (b.type) {
    case 'p':
      return <p>{inline(b.text, onCite, k)}</p>
    case 'heading': {
      const Tag = `h${Math.min(6, b.level + 1)}`
      return <Tag className={`md-h${b.level}`}>{inline(b.text, onCite, k)}</Tag>
    }
    case 'hr':
      return <hr />
    case 'code':
      return (
        <pre data-lang={b.lang || undefined}>
          {/* highlight.js escapes the code: only its own <span class="hljs-…"> tags are in this HTML. */}
          <code dangerouslySetInnerHTML={{ __html: highlight(b.text, b.lang) }} />
        </pre>
      )
    case 'quote':
      return (
        <blockquote>
          {b.blocks.map((c, i) => <Block key={i} block={c} onCite={onCite} onAsk={onAsk} k={`${k}-${i}`} />)}
        </blockquote>
      )
    case 'table':
      return (
        <div className="md-table">
          <table>
            <thead>
              <tr>{b.head.map((c, i) => <th key={i} style={{ textAlign: b.align[i] }}>{inline(c, onCite, `${k}-h${i}`)}</th>)}</tr>
            </thead>
            <tbody>
              {b.rows.map((r, j) => (
                <tr key={j}>{b.head.map((_, i) => <td key={i} style={{ textAlign: b.align[i] }}>{inline(r[i] || '', onCite, `${k}-${j}-${i}`)}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )
    case 'list': {
      const Tag = b.ordered ? 'ol' : 'ul'
      return (
        <Tag start={b.ordered && b.start !== 1 ? b.start : undefined} className={b.items.some((it) => it.checked !== null) ? 'md-tasks' : undefined}>
          {b.items.map((it, j) => (
            <li key={j}>
              {it.checked !== null && <input type="checkbox" checked={it.checked} readOnly disabled className="mr-1.5 align-middle" />}
              {inline(it.text, onCite, `${k}-${j}`)}
              {it.children.map((c, i) => <Block key={i} block={c} onCite={onCite} onAsk={onAsk} k={`${k}-${j}-${i}`} />)}
            </li>
          ))}
        </Tag>
      )
    }
    case 'suggest':
      return (
        <div className="my-2 flex flex-wrap gap-2">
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
    default:
      return null
  }
}

/**
 * text: the Markdown. highlight: a passage of the document to show (marked and scrolled into view).
 */
export default function Markdown({ text, onCite, onAsk, highlight, className = 'prose-answer' }) {
  const blocks = parse(text)
  // "References: [1] [2]" at the end of an answer repeats the sources shown under it.
  const last = blocks[blocks.length - 1]
  if (onCite && last?.type === 'p' && TRAILING_REFERENCES.test(last.text)) blocks.pop()
  const hits = blocksOf(blocks, highlight)
  const firstHit = useRef(null)
  useEffect(() => {
    if (highlight) setTimeout(() => firstHit.current?.scrollIntoView({ block: 'center' }), 50)
  }, [highlight])

  let marked = false
  return (
    <div className={className}>
      {blocks.map((b, i) => {
        const block = <Block key={i} block={b} onCite={onCite} onAsk={onAsk} k={String(i)} />
        if (!hits.has(i)) return block
        const ref = marked ? undefined : firstHit
        marked = true
        return (
          <div key={i} ref={ref} className="md-hit">
            {block}
          </div>
        )
      })}
    </div>
  )
}
