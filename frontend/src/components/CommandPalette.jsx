import { useEffect, useMemo, useRef, useState } from 'react'
import {
  BarChart3, CornerDownLeft, FileText, FolderSync, MessageSquare, MessageSquarePlus, Moon, Search, Settings, Sparkles, Sun, Upload,
} from 'lucide-react'
import { api } from '../api'
import { MOD, runCommand } from '../commands'
import { getTheme, setTheme } from '../theme'
import { t } from '../i18n'
import { cx } from './ui'

const norm = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

/** Command palette (⌘K): actions, conversations, documents, direct question or search. */
export default function CommandPalette({ conversations, onClose }) {
  const [query, setQuery] = useState('')
  const [docs, setDocs] = useState([])
  const [active, setActive] = useState(0)
  const listRef = useRef(null)
  const inputRef = useRef(null)

  // Take the focus even when the palette opens from a focused text field (⌘K in the question box).
  useEffect(() => {
    const id = setTimeout(() => inputRef.current?.focus(), 0)
    return () => clearTimeout(id)
  }, [])

  useEffect(() => {
    api.get('/api/scope-options').then((o) => setDocs(o.documents)).catch(() => {})
  }, [])

  const items = useMemo(() => {
    const q = norm(query.trim())
    const match = (label) => !q || norm(label).includes(q)
    const dark = getTheme() === 'dark' || (getTheme() === 'system' && document.documentElement.classList.contains('dark'))
    const actions = [
      { icon: MessageSquarePlus, label: t('sidebar.new_question'), hint: `${MOD}N`, run: () => runCommand('new') },
      { icon: Search, label: t('palette.search_documents'), hint: `${MOD}F`, run: () => runCommand('search') },
      { icon: FileText, label: t('nav.documents'), hint: `${MOD}D`, run: () => runCommand('documents') },
      { icon: FolderSync, label: t('documents.follow_folder_dots'), run: () => runCommand('add-folder') },
      { icon: Upload, label: t('documents.import_files_dots'), run: () => runCommand('import') },
      { icon: BarChart3, label: t('nav.stats'), run: () => runCommand('stats') },
      { icon: Settings, label: t('nav.settings'), hint: `${MOD},`, run: () => runCommand('settings') },
      { icon: dark ? Sun : Moon, label: dark ? t('palette.light_theme') : t('palette.dark_theme'), run: () => setTheme(dark ? 'light' : 'dark') },
    ].filter((a) => match(a.label))

    const out = []
    const ask = q
      ? [
          { group: t('palette.ask'), icon: Sparkles, label: t('palette.ask_question', { q: query.trim() }), run: () => runCommand('ask', { question: query.trim() }) },
          { group: t('palette.ask'), icon: Search, label: t('palette.search_for', { q: query.trim() }), run: () => runCommand('search', { query: query.trim() }) },
        ]
      : []
    // One word that begins the name of an action ("stat", "réglages"): the action first, so that Enter opens it.
    const named = q && !q.includes(' ') && actions.some((a) => norm(a.label).split(/\s+/).some((w) => w.startsWith(q)))
    const listed = actions.map((a) => ({ group: t('palette.actions'), ...a }))
    out.push(...(named ? [...listed, ...ask] : [...ask, ...listed]))
    conversations
      .filter((c) => match(c.title))
      .slice(0, q ? 8 : 5)
      .forEach((c) => out.push({ group: t('sidebar.conversations'), icon: MessageSquare, label: c.title, run: () => runCommand('open-conversation', { id: c.id }) }))
    if (q)
      docs
        .filter((d) => match(`${d.folder} ${d.name}`))
        .slice(0, 8)
        .forEach((d) => out.push({ group: t('nav.documents'), icon: FileText, label: d.name, hint: d.folder, run: () => runCommand('preview', { documentId: d.id, name: d.name }) }))
    return out
  }, [query, conversations, docs])

  useEffect(() => setActive(0), [query])
  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [active])

  const choose = (item) => {
    onClose()
    item?.run()
  }

  const onKey = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActive((a) => Math.min(a + 1, items.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActive((a) => Math.max(a - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      choose(items[active])
    } else if (e.key === 'Escape') onClose()
  }

  let lastGroup = null
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-zinc-900/30 px-4 pt-[12vh] dark:bg-black/50" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={t('palette.title')}
        className="w-full max-w-xl overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xl dark:border-zinc-700 dark:bg-zinc-900"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-zinc-100 px-4 dark:border-zinc-800">
          <Search className="size-4 text-zinc-400" aria-hidden />
          <input
            ref={inputRef}
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKey}
            placeholder={t('palette.placeholder')}
            aria-label={t('palette.command')}
            aria-activedescendant={`cmd-${active}`}
            className="h-12 flex-1 bg-transparent text-[0.95rem] focus:outline-none"
          />
          <kbd className="rounded border border-zinc-200 px-1.5 text-[0.7rem] text-zinc-400 dark:border-zinc-700">{t('palette.esc')}</kbd>
        </div>
        <ul ref={listRef} role="listbox" className="max-h-[52vh] overflow-y-auto p-1.5">
          {items.map((item, i) => {
            const header = item.group !== lastGroup ? item.group : null
            lastGroup = item.group
            const Icon = item.icon
            return (
              <li key={i}>
                {header && <p className="px-2.5 pb-1 pt-2 text-xs font-medium text-zinc-400">{header}</p>}
                <button
                  id={`cmd-${i}`}
                  data-index={i}
                  role="option"
                  aria-selected={i === active}
                  onMouseMove={() => setActive(i)}
                  onClick={() => choose(item)}
                  className={cx(
                    'flex w-full items-center gap-3 rounded-lg px-2.5 py-2 text-left text-sm',
                    i === active ? 'bg-zinc-100 dark:bg-zinc-800' : '',
                  )}
                >
                  <Icon className="size-4 shrink-0 text-zinc-500" aria-hidden />
                  <span className="min-w-0 flex-1 truncate">{item.label}</span>
                  {item.hint && <span className="max-w-[35%] shrink-0 truncate text-xs text-zinc-400">{item.hint}</span>}
                  {i === active && <CornerDownLeft className="size-3.5 shrink-0 text-zinc-400" aria-hidden />}
                </button>
              </li>
            )
          })}
          {!items.length && <li className="px-3 py-6 text-center text-sm text-zinc-500">{t('palette.no_results')}</li>}
        </ul>
      </div>
    </div>
  )
}
