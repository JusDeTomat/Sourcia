import { useEffect, useMemo, useRef, useState } from 'react'
import {
  BarChart3, CornerDownLeft, FileText, FolderSync, MessageSquare, MessageSquarePlus, Moon, Search, Settings, Sparkles, Sun, Upload,
} from 'lucide-react'
import { api } from '../api'
import { MOD, runCommand } from '../commands'
import { getTheme, setTheme } from '../theme'
import { cx } from './ui'

const norm = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/** Palette de commandes (⌘K) : actions, conversations, documents, question ou recherche directe. */
export default function CommandPalette({ conversations, onClose }) {
  const [query, setQuery] = useState('')
  const [docs, setDocs] = useState([])
  const [active, setActive] = useState(0)
  const listRef = useRef(null)

  useEffect(() => {
    api.get('/api/scope-options').then((o) => setDocs(o.documents)).catch(() => {})
  }, [])

  const items = useMemo(() => {
    const q = norm(query.trim())
    const match = (label) => !q || norm(label).includes(q)
    const dark = getTheme() === 'dark' || (getTheme() === 'system' && document.documentElement.classList.contains('dark'))
    const actions = [
      { icon: MessageSquarePlus, label: 'Nouvelle question', hint: `${MOD}N`, run: () => runCommand('new') },
      { icon: Search, label: 'Rechercher dans les documents', hint: `${MOD}F`, run: () => runCommand('search') },
      { icon: FileText, label: 'Documents', hint: `${MOD}D`, run: () => runCommand('documents') },
      { icon: FolderSync, label: 'Suivre un dossier…', run: () => runCommand('add-folder') },
      { icon: Upload, label: 'Importer des fichiers…', run: () => runCommand('import') },
      { icon: BarChart3, label: 'Statistiques', run: () => runCommand('stats') },
      { icon: Settings, label: 'Réglages', hint: `${MOD},`, run: () => runCommand('settings') },
      { icon: dark ? Sun : Moon, label: dark ? 'Passer en thème clair' : 'Passer en thème sombre', run: () => setTheme(dark ? 'light' : 'dark') },
    ].filter((a) => match(a.label))

    const out = []
    if (q) {
      out.push({ group: 'Demander', icon: Sparkles, label: `Poser la question : « ${query.trim()} »`, run: () => runCommand('ask', { question: query.trim() }) })
      out.push({ group: 'Demander', icon: Search, label: `Rechercher « ${query.trim()} » dans les documents`, run: () => runCommand('search', { query: query.trim() }) })
    }
    actions.forEach((a) => out.push({ group: 'Actions', ...a }))
    conversations
      .filter((c) => match(c.title))
      .slice(0, q ? 8 : 5)
      .forEach((c) => out.push({ group: 'Conversations', icon: MessageSquare, label: c.title, run: () => runCommand('open-conversation', { id: c.id }) }))
    if (q)
      docs
        .filter((d) => match(`${d.folder} ${d.name}`))
        .slice(0, 8)
        .forEach((d) => out.push({ group: 'Documents', icon: FileText, label: d.name, hint: d.folder, run: () => runCommand('preview', { documentId: d.id, name: d.name }) }))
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
        aria-label="Palette de commandes"
        className="w-full max-w-xl overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-2xl dark:border-zinc-700 dark:bg-zinc-900"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-3 border-b border-zinc-100 px-4 dark:border-zinc-800">
          <Search className="size-4 text-zinc-400" aria-hidden />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKey}
            placeholder="Une question, un document, une action…"
            aria-label="Commande"
            aria-activedescendant={`cmd-${active}`}
            className="h-12 flex-1 bg-transparent text-[0.95rem] focus:outline-none"
          />
          <kbd className="rounded border border-zinc-200 px-1.5 text-[0.7rem] text-zinc-400 dark:border-zinc-700">Échap</kbd>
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
          {!items.length && <li className="px-3 py-6 text-center text-sm text-zinc-500">Aucun résultat.</li>}
        </ul>
      </div>
    </div>
  )
}
