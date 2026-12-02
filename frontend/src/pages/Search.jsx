import { useEffect, useRef, useState } from 'react'
import { FileText, FolderSync, Search as SearchIcon } from 'lucide-react'
import { api } from '../api'
import { pending } from '../commands'
import { cx, Page, Spinner } from '../components/ui'
import { t } from '../i18n'
import { isCode } from '../code'
import { usePreview } from '../components/Preview'

function Highlighted({ text, spans }) {
  const out = []
  let last = 0
  spans.forEach(([a, b], i) => {
    if (a > last) out.push(text.slice(last, a))
    out.push(
      <mark key={i} className="rounded bg-amber-100 px-0.5 text-inherit dark:bg-amber-500/30">
        {text.slice(a, b)}
      </mark>,
    )
    last = b
  })
  out.push(text.slice(last))
  return <>{out}</>
}

export default function SearchPage() {
  const [query, setQuery] = useState(() => {
    const q = pending.searchQuery || ''
    pending.searchQuery = null
    return q
  })
  const [folderId, setFolderId] = useState('')
  const [folders, setFolders] = useState([])
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const inputRef = useRef(null)
  const preview = usePreview()

  useEffect(() => {
    inputRef.current?.focus()
    api.get('/api/folders').then(setFolders).catch(() => {})
  }, [])

  useEffect(() => {
    const q = query.trim()
    if (q.length < 2) {
      setResult(null)
      return
    }
    setLoading(true)
    const t = setTimeout(() => {
      const params = new URLSearchParams({ q })
      if (folderId) params.set('folder_id', folderId)
      api
        .get(`/api/search?${params}`)
        .then(setResult)
        .finally(() => setLoading(false))
    }, 200)
    return () => clearTimeout(t)
  }, [query, folderId])

  return (
    <Page>
      <h1 className="sr-only">{t('nav.search')}</h1>
      <div className="sticky top-0 z-10 -mx-1 bg-white px-1 pb-4 pt-1 dark:bg-zinc-950">
        <div className="flex gap-2">
          <div className="relative flex-1">
            <SearchIcon className="pointer-events-none absolute left-4 top-1/2 size-5 -translate-y-1/2 text-zinc-400" aria-hidden />
            <input
              ref={inputRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={t('search.placeholder')}
              aria-label={t('palette.search_documents')}
              className="w-full rounded-xl border border-zinc-300 bg-white py-3 pl-12 pr-4 text-base focus:border-zinc-400 focus:shadow-md focus:outline-none dark:border-zinc-700 dark:bg-zinc-900 dark:focus:border-zinc-500"
            />
          </div>
          {folders.length > 0 && (
            <select
              aria-label={t('search.folder')}
              value={folderId}
              onChange={(e) => setFolderId(e.target.value)}
              className="rounded-xl border border-zinc-300 bg-white px-3 text-sm dark:border-zinc-700 dark:bg-zinc-900"
            >
              <option value="">{t('search.all_folders')}</option>
              {folders.map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
          )}
        </div>
        <p className="mt-2 h-4 text-xs text-zinc-500" aria-live="polite">
          {loading ? t('search.searching') : result ? t('search.found', { count: result.total }) : ''}
        </p>
      </div>

      {!result && !loading && (
        <div className="py-16 text-center text-sm text-zinc-500">
          {t('search.empty_1')}
          <br />
          {t('search.empty_2')}
        </div>
      )}

      {loading && !result && <Spinner />}

      <ul className="space-y-3">
        {result?.results.map((g) => (
          <li key={g.document_id} className="rounded-xl border border-zinc-200 dark:border-zinc-800">
            <div className="flex items-center gap-2 border-b border-zinc-100 px-4 py-2.5 dark:border-zinc-800">
              {g.synced ? <FolderSync className="size-4 text-brand-500" aria-hidden /> : <FileText className="size-4 text-zinc-400" aria-hidden />}
              <span className="truncate text-sm font-medium">{g.document}</span>
              {g.folder && <span className="truncate text-xs text-zinc-400">{g.folder}</span>}
            </div>
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {g.matches.map((m) => (
                <li key={m.chunk_id}>
                  <button
                    onClick={() => preview.open({ documentId: g.document_id, chunkId: m.chunk_id, page: m.page, name: g.document, query })}
                    className="block w-full px-4 py-3 text-left text-sm leading-relaxed text-zinc-700 hover:bg-zinc-50 dark:text-zinc-300 dark:hover:bg-zinc-900"
                  >
                    <span className={cx('mb-1 block text-xs text-zinc-400')}>{m.page && isCode(g.extension)
                        ? [m.section, t('chat.line_short', { n: m.page })].filter(Boolean).join(' · ')
                        : m.page
                          ? t('search.page', { n: m.page })
                          : m.section || t('search.excerpt')}</span>
                    {isCode(g.extension) ? (
                      <pre className="overflow-x-auto whitespace-pre font-mono text-[0.78rem] leading-relaxed">
                        <Highlighted text={m.snippet} spans={m.highlights} />
                      </pre>
                    ) : (
                      <Highlighted text={m.snippet} spans={m.highlights} />
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </Page>
  )
}
