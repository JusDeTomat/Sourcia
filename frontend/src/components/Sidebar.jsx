import { useState } from 'react'
import { BarChart3, Building2, FileText, Loader2, MessageSquarePlus, Pencil, Pin, PinOff, Search, Settings, Trash2 } from 'lucide-react'
import { api } from '../api'
import { MOD, runCommand } from '../commands'
import { t } from '../i18n'
import { cx, Logo } from './ui'

function NavLink({ href, active, icon: Icon, shortcut, children }) {
  return (
    <a
      href={href}
      aria-current={active ? 'page' : undefined}
      className={cx(
        'group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm',
        active ? 'bg-zinc-200/70 font-medium text-zinc-900 dark:bg-zinc-800 dark:text-zinc-100' : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100',
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="flex-1 truncate">{children}</span>
      {shortcut && <kbd className="hidden text-[0.7rem] text-zinc-400 group-hover:inline">{shortcut}</kbd>}
    </a>
  )
}

function ConversationItem({ conv, active, onChanged }) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(conv.title)

  const save = async () => {
    setEditing(false)
    if (title.trim() && title.trim() !== conv.title) {
      await api.patch(`/api/conversations/${conv.id}`, { title: title.trim() })
      onChanged()
    } else setTitle(conv.title)
  }
  const togglePin = async () => {
    await api.patch(`/api/conversations/${conv.id}`, { pinned: !conv.pinned })
    onChanged()
  }
  const remove = async () => {
    if (!confirm(t('sidebar.confirm_delete', { title: conv.title }))) return
    await api.del(`/api/conversations/${conv.id}`)
    onChanged()
    if (active) window.location.hash = '/'
  }

  if (editing) {
    return (
      <li>
        <input
          autoFocus
          onFocus={(e) => e.target.select()}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={save}
          onKeyDown={(e) => {
            if (e.key === 'Enter') save()
            if (e.key === 'Escape') {
              setTitle(conv.title)
              setEditing(false)
            }
          }}
          aria-label={t('sidebar.title_label')}
          className="w-full rounded-lg border border-zinc-400 bg-white px-2.5 py-1.5 text-sm focus:outline-none dark:bg-zinc-950"
        />
      </li>
    )
  }

  const action = 'rounded p-1 text-zinc-400 hover:bg-zinc-200 hover:text-zinc-700 dark:hover:bg-zinc-700 dark:hover:text-zinc-200'
  return (
    <li className="group relative">
      <a
        href={`#/c/${conv.id}`}
        aria-current={active ? 'page' : undefined}
        onDoubleClick={(e) => {
          e.preventDefault()
          setEditing(true)
        }}
        className={cx(
          'flex items-center gap-1.5 rounded-lg py-2 pl-2.5 pr-2 text-sm',
          active ? 'bg-zinc-200/70 text-zinc-900 dark:bg-zinc-800 dark:text-zinc-100' : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100',
        )}
      >
        {conv.pinned && <Pin className="size-3 shrink-0 text-brand-500" aria-label={t('sidebar.pinned_one')} />}
        <span className="truncate">{conv.title}</span>
        {conv.generating && <Loader2 className="ml-auto size-3.5 shrink-0 animate-spin text-brand-500" aria-label={t('sidebar.answering')} />}
      </a>
      <div className="absolute right-1 top-1/2 hidden -translate-y-1/2 items-center gap-0.5 rounded-md bg-zinc-100 pl-1 group-focus-within:flex group-hover:flex dark:bg-zinc-800">
        <button onClick={togglePin} aria-label={conv.pinned ? t('sidebar.unpin') : t('sidebar.pin')} title={conv.pinned ? t('sidebar.unpin') : t('sidebar.pin')} className={action}>
          {conv.pinned ? <PinOff className="size-3.5" /> : <Pin className="size-3.5" />}
        </button>
        <button onClick={() => setEditing(true)} aria-label={t('sidebar.rename')} title={t('sidebar.rename')} className={action}>
          <Pencil className="size-3.5" />
        </button>
        <button onClick={remove} aria-label={t('sidebar.delete_named', { title: conv.title })} title={t('sidebar.delete')} className={cx(action, 'hover:text-red-600')}>
          <Trash2 className="size-3.5" />
        </button>
      </div>
    </li>
  )
}

export default function Sidebar({ route, config, conversations, onChanged }) {
  const activeConv = route.match(/^\/c\/(\d+)/)?.[1]
  const [filter, setFilter] = useState('')
  const f = filter.trim().toLowerCase()
  const shown = conversations.filter((c) => !f || c.title.toLowerCase().includes(f))
  const pinned = shown.filter((c) => c.pinned)
  const others = shown.filter((c) => !c.pinned)

  const group = (title, list) =>
    list.length > 0 && (
      <>
        <h2 className="px-2.5 pb-1.5 pt-3 text-xs font-medium text-zinc-500">{title}</h2>
        <ul className="space-y-0.5">
          {list.map((c) => (
            <ConversationItem key={c.id} conv={c} active={String(c.id) === activeConv} onChanged={onChanged} />
          ))}
        </ul>
      </>
    )

  return (
    <aside className="flex w-64 shrink-0 flex-col border-r border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900" aria-label={t('sidebar.navigation')}>
      <div className="px-4 pb-3 pt-4">
        <Logo company={config.company_name} />
      </div>

      <div className="space-y-2 px-3">
        <a
          href="#/"
          onClick={(e) => {
            e.preventDefault()
            runCommand('new')
          }}
          className="flex items-center justify-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm font-medium shadow-sm hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-950 dark:hover:bg-zinc-800"
        >
          <MessageSquarePlus className="size-4" aria-hidden />
          {t('sidebar.new_question')}
        </a>
        <button
          onClick={() => runCommand('palette')}
          className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800"
        >
          <Search className="size-4" aria-hidden />
          <span className="flex-1 text-left">{t('sidebar.go_to')}</span>
          <kbd className="rounded border border-zinc-200 px-1 text-[0.7rem] dark:border-zinc-700">{MOD}K</kbd>
        </button>
      </div>

      <nav className="mt-2 min-h-0 flex-1 overflow-y-auto px-3" aria-label={t('sidebar.conversations')}>
        {conversations.length > 6 && (
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder={t('sidebar.filter_history')}
            aria-label={t('sidebar.filter_history')}
            className="mt-2 w-full rounded-lg border border-zinc-200 bg-white px-2.5 py-1.5 text-sm placeholder:text-zinc-400 focus:border-zinc-400 dark:focus:border-zinc-500 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950"
          />
        )}
        {group(t('sidebar.pinned'), pinned)}
        {group(t('sidebar.history'), others)}
      </nav>

      <div className="space-y-0.5 border-t border-zinc-200 p-3 dark:border-zinc-800">
        <NavLink href="#/search" active={route.startsWith('/search')} icon={Search} shortcut={`${MOD}F`}>{t('nav.search')}</NavLink>
        <NavLink href="#/documents" active={route === '/documents'} icon={FileText} shortcut={`${MOD}D`}>{t('nav.documents')}</NavLink>
        <NavLink href="#/stats" active={route === '/stats'} icon={BarChart3}>{t('nav.stats')}</NavLink>
        <NavLink href="#/settings" active={route === '/settings'} icon={Settings} shortcut={`${MOD},`}>{t('nav.settings')}</NavLink>
        {config.admin && <NavLink href="#/admin" active={route === '/admin'} icon={Building2}>{t('nav.admin')}</NavLink>}
      </div>
    </aside>
  )
}
