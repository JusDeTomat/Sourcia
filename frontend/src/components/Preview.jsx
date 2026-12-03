import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import {
  ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Code2, Crosshair, ExternalLink, FileImage, FileText, Maximize2,
  Minimize2, Search, X, ZoomIn, ZoomOut,
} from 'lucide-react'
import { api } from '../api'
import { openDocument, platform } from '../native'
import { t } from '../i18n'
import { MOD } from '../commands'
import Markdown from './Markdown'
import { highlightLines, isCode, languageName } from '../code'
import { cx, formatSize, IconButton, Spinner } from './ui'

const PreviewContext = createContext({ open: () => {}, close: () => {} })
export const usePreview = () => useContext(PreviewContext)

const WIDTH_KEY = 'sourcia-preview-width'
const MIN_WIDTH = 360

function savedWidth() {
  try {
    return Number(localStorage.getItem(WIDTH_KEY)) || 560
  } catch {
    return 560
  }
}

/**
 * Side preview panel: the cited passage (or the searched words) is highlighted in the document.
 * target = { documentId, chunkId?, page?, query?, name? }
 */
export function PreviewProvider({ children }) {
  const [target, setTarget] = useState(null)
  const open = useCallback((t) => setTarget(t), [])
  const close = useCallback(() => setTarget(null), [])
  return (
    <PreviewContext.Provider value={{ open, close }}>
      <div className="flex h-full">
        <div className="min-w-0 flex-1">{children}</div>
        {target && <PreviewPanel key={`${target.documentId}-${target.chunkId}-${target.focus || ''}`} target={target} onClose={close} />}
      </div>
    </PreviewContext.Provider>
  )
}

const KIND_ICON = { image: FileImage, code: Code2, plain: FileText, markdown: FileText, pdf: FileText, text: FileText }

/* --- Find in the document (text kinds): CSS Custom Highlight API, no change to the DOM ------------------- */

const supportsHighlights = typeof CSS !== 'undefined' && 'highlights' in CSS && typeof Highlight !== 'undefined'

function textRanges(root, needle) {
  const ranges = []
  if (!root || !needle) return ranges
  const q = needle.toLocaleLowerCase()
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.nodeValue.toLocaleLowerCase()
    for (let i = text.indexOf(q); i !== -1; i = text.indexOf(q, i + q.length)) {
      const r = new Range()
      r.setStart(node, i)
      r.setEnd(node, i + q.length)
      ranges.push(r)
    }
  }
  return ranges
}

/** A sentence in the page, even across formatting (bold, links: several text nodes), whatever the spaces. */
function findText(root, needle) {
  if (!root || !needle) return null
  const flat = []
  const where = []
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const text = node.nodeValue
    for (let i = 0; i < text.length; i++) {
      const ch = /\s/.test(text[i]) ? ' ' : text[i].toLocaleLowerCase()
      if (ch === ' ' && (flat.length === 0 || flat[flat.length - 1] === ' ')) continue
      flat.push(ch)
      where.push([node, i])
    }
  }
  const target = needle.replace(/\s+/g, ' ').trim().toLocaleLowerCase()
  // The passage may number or prefix a line differently ("1. ", "- "): try the sentence, then its main part.
  for (const candidate of [target, target.replace(/^(\d+[.)]|[-*•])\s+/, ''), target.slice(0, 80)]) {
    if (candidate.length < 8) continue
    const at = flat.join('').indexOf(candidate)
    if (at === -1) continue
    const [startNode, startOffset] = where[at]
    const [endNode, endOffset] = where[at + candidate.length - 1]
    const range = new Range()
    range.setStart(startNode, startOffset)
    range.setEnd(endNode, endOffset + 1)
    return range
  }
  return null
}

/** The whole phrase where it appears, otherwise each of its words (a search like "hotel limit"). */
function findRanges(root, query) {
  const phrase = textRanges(root, query)
  if (phrase.length || !query.includes(' ')) return phrase
  const words = [...new Set(query.split(/\s+/).filter((w) => w.length >= 3))]
  const all = words.flatMap((w) => textRanges(root, w))
  const before = (a, b) => a.compareBoundaryPoints(Range.START_TO_START, b)
  return all.sort(before)
}

function scrollToRange(range, container) {
  const rect = range.getBoundingClientRect()
  const box = container.getBoundingClientRect()
  if (rect.top < box.top + 40 || rect.bottom > box.bottom - 40) container.scrollBy({ top: rect.top - box.top - box.height / 3 })
}

function useFind(rootRef, scrollRef, query, deps) {
  const [ranges, setRanges] = useState([])
  const [current, setCurrent] = useState(0)
  useEffect(() => {
    const found = query.trim().length >= 2 ? findRanges(rootRef.current, query.trim()) : []
    setRanges(found)
    setCurrent(0)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, ...deps])
  useEffect(() => {
    if (!supportsHighlights) return
    CSS.highlights.set('preview-find', new Highlight(...ranges))
    if (ranges[current]) CSS.highlights.set('preview-find-current', new Highlight(ranges[current]))
    else CSS.highlights.delete('preview-find-current')
    if (ranges[current] && scrollRef.current) scrollToRange(ranges[current], scrollRef.current)
    return () => {
      CSS.highlights.delete('preview-find')
      CSS.highlights.delete('preview-find-current')
    }
  }, [ranges, current, scrollRef])
  const move = (step) => ranges.length && setCurrent((c) => (c + step + ranges.length) % ranges.length)
  return { count: ranges.length, current, next: () => move(1), previous: () => move(-1) }
}

/* --- Bodies by kind ---------------------------------------------------------------------------------------- */

function Passages({ doc, chunkId, hitRef, focused }) {
  return (
    <article className="space-y-3 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
      {doc.passages.map((p, i) => {
        const hit = p.chunk_id === chunkId
        const showSection = p.section && p.section !== doc.passages[i - 1]?.section
        return (
          <div key={p.chunk_id} ref={hit ? hitRef : undefined}>
            {showSection && <h3 className="mb-1 mt-3 font-semibold text-zinc-900 dark:text-zinc-100">{p.section}</h3>}
            <p className={cx('whitespace-pre-line', hit && !focused && 'md-hit')}>{p.text}</p>
          </div>
        )
      })}
    </article>
  )
}

function delimiterOf(text, extension) {
  if (extension === 'tsv') return '\t'
  const head = text.split('\n', 1)[0]
  return (head.match(/;/g) || []).length > (head.match(/,/g) || []).length ? ';' : ','
}

function parseCsv(text, sep) {
  const rows = []
  let row = []
  let cell = ''
  let quoted = false
  for (let i = 0; i < text.length && rows.length < 2000; i++) {
    const c = text[i]
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') (cell += '"'), i++
      else if (c === '"') quoted = false
      else cell += c
    } else if (c === '"') quoted = true
    else if (c === sep) row.push(cell), (cell = '')
    else if (c === '\n') row.push(cell.replace(/\r$/, '')), rows.push(row), (row = []), (cell = '')
    else cell += c
  }
  if (cell || row.length) row.push(cell), rows.push(row)
  return rows
}

function CsvTable({ doc }) {
  const rows = useMemo(() => parseCsv(doc.content, delimiterOf(doc.content, doc.extension)), [doc])
  const [head, ...body] = rows
  return (
    <div className="prose-doc">
      <div className="md-table">
        <table>
          <thead>
            <tr>{(head || []).map((c, i) => <th key={i}>{c}</th>)}</tr>
          </thead>
          <tbody>
            {body.map((r, j) => (
              <tr key={j}>{(head || r).map((_, i) => <td key={i}>{r[i]}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length >= 2000 && <p className="text-xs text-zinc-400">{t('preview.truncated')}</p>}
    </div>
  )
}

function passageText(doc, chunkId) {
  return doc.passages?.find((p) => p.chunk_id === chunkId)?.text || ''
}

/** Code and plain text: the cited passage is found in the source by its first line. */
function Source({ doc, chunkId, code, scrollRef, focused }) {
  const ref = useRef(null)
  useEffect(() => {
    if (focused) return
    const first = passageText(doc, chunkId).split('\n').find((l) => l.trim().length > 8)
    if (!first || !ref.current) return
    const [range] = textRanges(ref.current, first.trim().slice(0, 80))
    if (!range) return
    if (supportsHighlights) CSS.highlights.set('preview-passage', new Highlight(range))
    setTimeout(() => scrollRef.current && scrollToRange(range, scrollRef.current), 50)
    return () => supportsHighlights && CSS.highlights.delete('preview-passage')
  }, [doc, chunkId, scrollRef, focused])
  return (
    <pre
      ref={ref}
      className={cx(
        'whitespace-pre-wrap break-words text-[0.8rem] leading-relaxed',
        code ? 'rounded-lg bg-zinc-900 p-3 font-mono text-zinc-100 dark:bg-black' : 'font-sans text-sm text-zinc-700 dark:text-zinc-300',
      )}
    >
      {doc.content}
    </pre>
  )
}

/** Source code: coloured, with line numbers; the lines of the cited passage are highlighted. */
function CodeView({ doc, chunkId, focused }) {
  const lines = useMemo(() => highlightLines(doc.content, doc.extension), [doc])
  const passage = doc.passages?.find((p) => p.chunk_id === chunkId)
  const first = passage?.page || 0 // for code, a passage's `page` is its first line
  // Its last line: found in the source (the passage leaves out blank lines, so counting would fall short).
  const last = useMemo(() => {
    if (!first) return 0
    const end = passage.text.trimEnd().split('\n').pop().trim()
    const source = doc.content.split('\n')
    const count = passage.text.split('\n').length
    for (let i = first - 1 + count - 1; i < Math.min(source.length, first - 1 + count * 3 + 20); i++) {
      if (end && source[i]?.trim() === end) return i + 1
    }
    return first + count - 1
  }, [first, passage, doc])
  const hitRef = useRef(null)
  useEffect(() => {
    if (first) setTimeout(() => hitRef.current?.scrollIntoView({ block: 'center' }), 50)
  }, [first])
  return (
    <pre className="code-view">
      <code>
        {lines.map((html, i) => {
          const n = i + 1
          const hit = !focused && n >= first && n <= last
          return (
            <div
              key={n}
              ref={n === first ? hitRef : undefined}
              data-n={n}
              className={cx('code-line', hit && 'code-hit')}
              // highlight.js escapes the code: only its own <span class="hljs-…"> tags are in this HTML.
              dangerouslySetInnerHTML={{ __html: html || ' ' }}
            />
          )
        })}
      </code>
    </pre>
  )
}

function ImageDoc({ doc, chunkId, hitRef, focused }) {
  const [failed, setFailed] = useState(false)
  return (
    <div className="space-y-4">
      {!failed && (
        <img
          src={`/api/documents/${doc.id}/image`}
          alt={doc.name}
          onError={() => setFailed(true)}
          className="mx-auto max-h-[60vh] rounded-md bg-white shadow-sm ring-1 ring-zinc-200 dark:ring-zinc-700"
        />
      )}
      {doc.passages.length > 0 && (
        <section>
          <h3 className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-400">{t('preview.recognized_text')}</h3>
          <Passages doc={doc} chunkId={chunkId} hitRef={hitRef} focused={focused} />
        </section>
      )}
    </div>
  )
}

/* --- The panel --------------------------------------------------------------------------------------------- */

function PreviewPanel({ target, onClose }) {
  const [doc, setDoc] = useState(null)
  const [error, setError] = useState('')
  const [page, setPage] = useState(target.page || 1)
  const [pageInput, setPageInput] = useState('')
  const [zoom, setZoom] = useState(1)
  const [imgLoading, setImgLoading] = useState(true)
  const [width, setWidth] = useState(savedWidth)
  const [wide, setWide] = useState(false)
  const [finding, setFinding] = useState(Boolean(target.query))
  const [query, setQuery] = useState(target.query || '')
  const [pdfHits, setPdfHits] = useState(null)
  const [chunkId, setChunkId] = useState(target.chunkId)
  // From an answer: only the sentences of the passage the answer uses are highlighted.
  const [fragments, setFragments] = useState([])
  const [focusMissed, setFocusMissed] = useState(false)
  const hitRef = useRef(null)
  const bodyRef = useRef(null)
  const scrollRef = useRef(null)
  const findRef = useRef(null)

  useEffect(() => {
    api
      .get(`/api/documents/${target.documentId}/preview`)
      .then((d) => {
        // A citation from before the document was indexed again: find its passage by its text.
        if (target.passage && d.passages && !d.passages.some((p) => p.chunk_id === target.chunkId)) {
          const start = target.passage.slice(0, 60)
          const found = d.passages.find((p) => p.text.startsWith(start) || target.passage.startsWith(p.text.slice(0, 60)))
          if (found) setChunkId(found.chunk_id)
        }
        setDoc(d)
        if (d.kind === 'pdf' && !target.page && target.chunkId) setPage(d.chunk_pages[target.chunkId] || 1)
      })
      .catch((e) => setError(e.message))
  }, [target])

  useEffect(() => {
    if (!target.focus || !target.chunkId) return
    const params = new URLSearchParams({ chunk_id: target.chunkId, text: target.focus, passage: (target.passage || '').slice(0, 1500) })
    api.get(`/api/documents/${target.documentId}/focus?${params}`).then((r) => setFragments(r.fragments)).catch(() => {})
  }, [target])

  const pdf = doc?.kind === 'pdf'
  const focused = fragments.length > 0 && !focusMissed

  useEffect(() => {
    if (!doc || pdf || !fragments.length || !supportsHighlights) return
    const timer = setTimeout(() => {
      const ranges = fragments.map((f) => findText(bodyRef.current, f)).filter(Boolean)
      if (!ranges.length) return setFocusMissed(true) // not found as displayed: the whole passage is shown
      CSS.highlights.set('preview-focus', new Highlight(...ranges))
      if (scrollRef.current) scrollToRange(ranges[0], scrollRef.current)
    }, 80)
    return () => {
      clearTimeout(timer)
      CSS.highlights.delete('preview-focus')
    }
  }, [doc, pdf, fragments])

  const goTo = useCallback(
    (p) => {
      if (!doc || p < 1 || p > doc.pages || p === page) return
      setImgLoading(true)
      setPage(p)
    },
    [doc, page],
  )

  const showPassage = useCallback(() => {
    if (pdf && target.chunkId) goTo(doc.chunk_pages[target.chunkId] || 1)
    else hitRef.current?.scrollIntoView({ block: 'center', behavior: 'smooth' })
  }, [pdf, doc, target.chunkId, goTo])

  useEffect(() => {
    if (doc && !pdf && !target.focus) setTimeout(() => hitRef.current?.scrollIntoView({ block: 'center' }), 50)
  }, [doc, pdf, target.focus])

  // Keyboard: Esc closes, ⌘F / Ctrl+F finds in the document, ← → turn the PDF pages.
  useEffect(() => {
    const onKey = (e) => {
      const typing = ['INPUT', 'TEXTAREA'].includes(document.activeElement?.tagName)
      if (e.key === 'Escape') {
        if (finding && document.activeElement === findRef.current) setFinding(false)
        else onClose()
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'f' && doc) {
        e.preventDefault()
        e.stopPropagation()
        setFinding(true)
        setTimeout(() => findRef.current?.select(), 0)
      } else if (pdf && !typing && e.key === 'ArrowRight') goTo(page + 1)
      else if (pdf && !typing && e.key === 'ArrowLeft') goTo(page - 1)
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [onClose, doc, pdf, page, goTo, finding])

  // Find: in the text of the document, or the pages of a PDF where the words appear.
  const find = useFind(bodyRef, scrollRef, pdf ? '' : query, [doc])
  useEffect(() => {
    if (!pdf || query.trim().length < 2) return setPdfHits(null)
    const timer = setTimeout(() => {
      api.get(`/api/documents/${doc.id}/find?q=${encodeURIComponent(query.trim())}`).then((r) => {
        setPdfHits(r.pages)
        if (r.pages.length && !r.pages.some((p) => p.page === page)) goTo(r.pages[0].page)
      })
    }, 300)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pdf, query, doc])
  const pdfStep = (step) => {
    if (!pdfHits?.length) return
    const pages = pdfHits.map((p) => p.page)
    const next = step > 0 ? pages.find((p) => p > page) ?? pages[0] : [...pages].reverse().find((p) => p < page) ?? pages[pages.length - 1]
    goTo(next)
  }

  // Width: drag the left edge; remembered.
  const startResize = (e) => {
    e.preventDefault()
    const startX = e.clientX
    const startWidth = width
    const max = Math.round(window.innerWidth * 0.8)
    const move = (ev) => setWidth(Math.min(max, Math.max(MIN_WIDTH, startWidth + startX - ev.clientX)))
    const up = () => {
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      setWidth((w) => {
        try {
          localStorage.setItem(WIDTH_KEY, String(w))
        } catch {}
        return w
      })
    }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
  }

  const params = new URLSearchParams()
  if (target.chunkId) params.set('chunk_id', target.chunkId)
  if (target.focus) params.set('focus', target.focus)
  if (target.passage) params.set('passage', target.passage.slice(0, 1500))
  if (query.trim().length >= 2) params.set('q', query.trim())
  const Icon = KIND_ICON[doc?.kind] || FileText
  const meta =
    doc &&
    [
      isCode(doc.extension) ? languageName(doc.extension) : doc.extension.toUpperCase(),
      doc.size ? formatSize(doc.size) : null,
      doc.pages > 1 ? t('preview.pages', { count: doc.pages }) : null,
      doc.kind === 'code' && doc.content ? t('preview.lines', { count: doc.content.split('\n').length }) : null,
    ]
      .filter(Boolean)
      .join(' · ')

  let body
  if (error) body = <p className="text-sm text-red-600">{error}</p>
  else if (!doc) body = <Spinner />
  else if (pdf)
    body = (
      <div className="relative overflow-x-auto">
        {imgLoading && <Spinner className="absolute left-1/2 top-10" />}
        <img
          key={`${page}-${query}`}
          src={`/api/documents/${doc.id}/page/${page}.png?${params}`}
          alt={t('preview.page_of', { page, name: doc.name })}
          onLoad={() => setImgLoading(false)}
          onError={() => setImgLoading(false)}
          style={{ width: `${zoom * 100}%`, maxWidth: 'none' }}
          className={cx('rounded-md bg-white shadow-sm ring-1 ring-zinc-200 dark:ring-zinc-700', imgLoading && 'opacity-40')}
        />
      </div>
    )
  else if (doc.kind === 'markdown')
    body = <Markdown text={doc.content} highlight={focused ? '' : passageText(doc, chunkId)} className="prose-doc" />
  else if (doc.kind === 'plain' && ['csv', 'tsv'].includes(doc.extension)) body = <CsvTable doc={doc} />
  else if (doc.kind === 'code') body = <CodeView doc={doc} chunkId={chunkId} focused={focused} />
  else if (doc.kind === 'plain') body = <Source doc={doc} chunkId={chunkId} code={false} scrollRef={scrollRef} focused={focused} />
  else if (doc.kind === 'image') body = <ImageDoc doc={doc} chunkId={chunkId} hitRef={hitRef} focused={focused} />
  else body = <Passages doc={doc} chunkId={chunkId} hitRef={hitRef} focused={focused} />

  const findCount = pdf
    ? pdfHits && (pdfHits.length ? t('preview.found_pages', { count: pdfHits.length }) : t('preview.not_found'))
    : query.trim().length >= 2 && (find.count ? `${find.current + 1} / ${find.count}` : t('preview.not_found'))

  return (
    <aside
      aria-label={t('preview.title')}
      style={{ width: wide ? '75vw' : width }}
      // The conversation or the list beside it keeps room to be read (sidebar + 22rem).
      className="relative flex max-w-[max(50vw,calc(100vw-37rem))] shrink-0 flex-col border-l border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div
        role="separator"
        aria-orientation="vertical"
        aria-label={t('preview.resize')}
        onPointerDown={startResize}
        onDoubleClick={() => setWide(!wide)}
        className="absolute -left-1 top-0 z-10 h-full w-2 cursor-col-resize hover:bg-brand-500/20"
      />
      <header className="border-b border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-950">
        <div className="flex items-center gap-2 px-3 py-2.5">
          <Icon className="size-4 shrink-0 text-zinc-400" aria-hidden />
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-medium" title={doc?.name}>{doc?.name || target.name || t('preview.short')}</div>
            <div className="truncate text-xs text-zinc-400">{[doc?.folder, meta].filter(Boolean).join(' · ')}</div>
          </div>
          {target.chunkId && (
            <IconButton label={t('preview.cited_passage')} onClick={showPassage}>
              <Crosshair className="size-4" />
            </IconButton>
          )}
          <IconButton label={t('preview.find', { mod: MOD })} onClick={() => { setFinding(!finding); setTimeout(() => findRef.current?.focus(), 0) }} className={finding ? 'bg-zinc-100 dark:bg-zinc-800' : undefined}>
            <Search className="size-4" />
          </IconButton>
          <IconButton label={wide ? t('preview.narrow') : t('preview.wide')} onClick={() => setWide(!wide)}>
            {wide ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
          </IconButton>
          <IconButton label={t(platform.server ? 'preview.download' : 'preview.open_app')} onClick={() => openDocument(target.documentId)}>
            <ExternalLink className="size-4" />
          </IconButton>
          <IconButton label={t('preview.close')} onClick={onClose}>
            <X className="size-4" />
          </IconButton>
        </div>
        {(finding || (pdf && doc.pages > 1)) && (
          <div className="flex flex-wrap items-center gap-2 border-t border-zinc-100 px-3 py-1.5 dark:border-zinc-800">
            {finding && (
              <div className="flex min-w-48 flex-1 items-center gap-1.5">
                <Search className="size-3.5 shrink-0 text-zinc-400" aria-hidden />
                <input
                  ref={findRef}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault()
                      if (pdf) pdfStep(e.shiftKey ? -1 : 1)
                      else e.shiftKey ? find.previous() : find.next()
                    }
                  }}
                  placeholder={t('preview.find_placeholder')}
                  aria-label={t('preview.find', { mod: MOD })}
                  className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-zinc-400"
                />
                {findCount && <span className="shrink-0 text-xs tabular-nums text-zinc-400">{findCount}</span>}
                <IconButton label={t('preview.previous_match')} onClick={() => (pdf ? pdfStep(-1) : find.previous())}>
                  <ChevronUp className="size-4" />
                </IconButton>
                <IconButton label={t('preview.next_match')} onClick={() => (pdf ? pdfStep(1) : find.next())}>
                  <ChevronDown className="size-4" />
                </IconButton>
              </div>
            )}
            {pdf && (
              <div className="ml-auto flex items-center gap-1 text-xs text-zinc-500">
                <IconButton label={t('preview.zoom_out')} disabled={zoom <= 1} onClick={() => setZoom(Math.max(1, zoom - 0.5))} className="disabled:opacity-30">
                  <ZoomOut className="size-4" />
                </IconButton>
                <IconButton label={t('preview.zoom_in')} disabled={zoom >= 2.5} onClick={() => setZoom(Math.min(2.5, zoom + 0.5))} className="disabled:opacity-30">
                  <ZoomIn className="size-4" />
                </IconButton>
                {doc.pages > 1 && (
                  <>
                    <IconButton label={t('preview.previous')} disabled={page <= 1} onClick={() => goTo(page - 1)} className="disabled:opacity-30">
                      <ChevronLeft className="size-4" />
                    </IconButton>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        goTo(Number(pageInput))
                        setPageInput('')
                      }}
                    >
                      <input
                        value={pageInput}
                        onChange={(e) => setPageInput(e.target.value.replace(/\D/g, ''))}
                        placeholder={String(page)}
                        aria-label={t('preview.go_to_page')}
                        className="w-8 rounded border border-zinc-200 bg-transparent text-center tabular-nums placeholder:text-zinc-600 dark:border-zinc-700 dark:placeholder:text-zinc-300"
                      />
                    </form>
                    <span className="tabular-nums">/ {doc.pages}</span>
                    <IconButton label={t('preview.next')} disabled={page >= doc.pages} onClick={() => goTo(page + 1)} className="disabled:opacity-30">
                      <ChevronRight className="size-4" />
                    </IconButton>
                  </>
                )}
              </div>
            )}
          </div>
        )}
      </header>

      <div ref={scrollRef} className="min-h-0 flex-1 overflow-y-auto p-4">
        <div
          ref={bodyRef}
          className={cx(
            !pdf && doc && 'rounded-md bg-white shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-950 dark:ring-zinc-800',
            !pdf && doc && (doc.kind === 'code' ? 'overflow-hidden' : 'p-5'),
          )}
        >
          {body}
          {doc?.truncated && <p className="mt-3 text-xs text-zinc-400">{t('preview.truncated')}</p>}
        </div>
      </div>
    </aside>
  )
}

