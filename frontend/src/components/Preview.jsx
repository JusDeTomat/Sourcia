import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, ExternalLink, X } from 'lucide-react'
import { api } from '../api'
import { openDocument, platform } from '../native'
import { t } from '../i18n'
import { cx, IconButton, Spinner } from './ui'

const PreviewContext = createContext({ open: () => {}, close: () => {} })
export const usePreview = () => useContext(PreviewContext)

/**
 * Side preview panel: the cited passage (or the searched words) is highlighted in the document.
 * target = { documentId, chunkId?, page?, query? }
 */
export function PreviewProvider({ children }) {
  const [target, setTarget] = useState(null)
  const open = useCallback((t) => setTarget(t), [])
  const close = useCallback(() => setTarget(null), [])
  return (
    <PreviewContext.Provider value={{ open, close }}>
      <div className="flex h-full">
        <div className="min-w-0 flex-1">{children}</div>
        {target && <PreviewPanel key={`${target.documentId}-${target.chunkId}`} target={target} onClose={close} />}
      </div>
    </PreviewContext.Provider>
  )
}

function PreviewPanel({ target, onClose }) {
  const [doc, setDoc] = useState(null)
  const [error, setError] = useState('')
  const [page, setPage] = useState(target.page || 1)
  const [imgLoading, setImgLoading] = useState(true)
  const highlightRef = useRef(null)

  useEffect(() => {
    api
      .get(`/api/documents/${target.documentId}/preview`)
      .then((d) => {
        setDoc(d)
        if (d.kind === 'pdf' && !target.page && target.chunkId) setPage(d.chunk_pages[target.chunkId] || 1)
      })
      .catch((e) => setError(e.message))
  }, [target])

  useEffect(() => {
    const esc = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [onClose])

  useEffect(() => {
    if (doc?.kind === 'text') setTimeout(() => highlightRef.current?.scrollIntoView({ block: 'center' }), 50)
  }, [doc])

  const pdfPage = doc?.kind === 'pdf'
  const params = new URLSearchParams()
  if (target.chunkId) params.set('chunk_id', target.chunkId)
  if (target.query) params.set('q', target.query)

  return (
    <aside
      aria-label={t('preview.title')}
      className="flex w-[46%] min-w-[380px] max-w-[720px] shrink-0 flex-col border-l border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900"
    >
      <header className="flex items-center gap-2 border-b border-zinc-200 bg-white px-4 py-2.5 dark:border-zinc-800 dark:bg-zinc-950">
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{doc?.name || target.name || t('preview.short')}</div>
          {doc?.folder && <div className="truncate text-xs text-zinc-400">{doc.folder}</div>}
        </div>
        {pdfPage && doc.pages > 1 && (
          <div className="flex items-center gap-1 text-xs text-zinc-500">
            <IconButton label={t('preview.previous')} disabled={page <= 1} onClick={() => { setImgLoading(true); setPage(page - 1) }} className="disabled:opacity-30">
              <ChevronLeft className="size-4" />
            </IconButton>
            <span className="tabular-nums">{page} / {doc.pages}</span>
            <IconButton label={t('preview.next')} disabled={page >= doc.pages} onClick={() => { setImgLoading(true); setPage(page + 1) }} className="disabled:opacity-30">
              <ChevronRight className="size-4" />
            </IconButton>
          </div>
        )}
        <IconButton label={t(platform.server ? 'preview.download' : 'preview.open_app')} onClick={() => openDocument(target.documentId)}>
          <ExternalLink className="size-4" />
        </IconButton>
        <IconButton label={t('preview.close')} onClick={onClose}>
          <X className="size-4" />
        </IconButton>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto p-4">
        {error ? (
          <p className="text-sm text-red-600">{error}</p>
        ) : !doc ? (
          <Spinner />
        ) : pdfPage ? (
          <div className="relative">
            {imgLoading && <Spinner className="absolute left-1/2 top-10" />}
            <img
              key={page}
              src={`/api/documents/${doc.id}/page/${page}.png?${params}`}
              alt={t('preview.page_of', { page, name: doc.name })}
              onLoad={() => setImgLoading(false)}
              onError={() => setImgLoading(false)}
              className={cx('w-full rounded-md bg-white shadow-sm ring-1 ring-zinc-200 dark:ring-zinc-700 dark:bg-zinc-950', imgLoading && 'opacity-40')}
            />
          </div>
        ) : (
          <article className="space-y-3 rounded-md bg-white p-5 text-sm leading-relaxed text-zinc-700 shadow-sm ring-1 ring-zinc-200 dark:bg-zinc-950 dark:text-zinc-300 dark:ring-zinc-800">
            {doc.passages.map((p, i) => {
              const hit = p.chunk_id === target.chunkId
              const showSection = p.section && p.section !== doc.passages[i - 1]?.section
              return (
                <div key={p.chunk_id} ref={hit ? highlightRef : undefined}>
                  {showSection && <h3 className="mb-1 mt-2 font-semibold text-zinc-900 dark:text-zinc-100">{p.section}</h3>}
                  <p className={cx('whitespace-pre-line rounded', hit && 'bg-amber-100 px-1 py-0.5 ring-4 ring-amber-100 dark:bg-amber-500/20 dark:ring-amber-500/20')}>
                    {p.text}
                  </p>
                </div>
              )
            })}
          </article>
        )}
      </div>
    </aside>
  )
}
