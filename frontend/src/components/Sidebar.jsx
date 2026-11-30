import { BarChart3, FileText, LogOut, Settings, Menu, MessageSquarePlus, Trash2, UserRound, Users, X } from 'lucide-react'
import { api } from '../api'
import { cx, IconButton, Logo } from './ui'

function NavLink({ href, active, icon: Icon, children }) {
  return (
    <a
      href={href}
      aria-current={active ? 'page' : undefined}
      className={cx(
        'flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm',
        active ? 'bg-zinc-200/70 font-medium text-zinc-900' : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900',
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="truncate">{children}</span>
    </a>
  )
}

export default function Sidebar({ route, user, config, conversations, open, onToggle, onDeleted, onLogout }) {
  const isAdmin = user.role === 'admin'
  const activeConv = route.match(/^\/c\/(\d+)/)?.[1]

  const remove = async (id) => {
    if (!confirm('Supprimer cette conversation ?')) return
    await api.del(`/api/conversations/${id}`)
    onDeleted()
    if (String(id) === activeConv) window.location.hash = '/'
  }

  return (
    <>
      {/* Barre mobile */}
      <div className="fixed inset-x-0 top-0 z-30 flex h-14 items-center justify-between border-b border-zinc-200 bg-white px-3 md:hidden">
        <IconButton label="Ouvrir le menu" onClick={() => onToggle(true)}>
          <Menu className="size-5" />
        </IconButton>
        <Logo />
        <a href="#/" aria-label="Nouvelle question" className="inline-flex size-8 items-center justify-center rounded-lg text-zinc-600 hover:bg-zinc-100">
          <MessageSquarePlus className="size-5" />
        </a>
      </div>
      {open && <div className="fixed inset-0 z-30 bg-zinc-900/20 md:hidden" onClick={() => onToggle(false)} />}

      <aside
        className={cx(
          'fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-zinc-200 bg-zinc-50 transition-transform md:static md:translate-x-0',
          open ? 'translate-x-0' : '-translate-x-full',
        )}
        aria-label="Navigation"
      >
        <div className="flex items-center justify-between px-4 pb-3 pt-4">
          <Logo company={config.company_name} />
          <IconButton label="Fermer le menu" className="md:hidden" onClick={() => onToggle(false)}>
            <X className="size-5" />
          </IconButton>
        </div>

        <div className="px-3">
          <a
            href="#/"
            className="flex items-center justify-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm font-medium shadow-sm hover:bg-zinc-50"
          >
            <MessageSquarePlus className="size-4" aria-hidden />
            Nouvelle question
          </a>
        </div>

        <nav className="mt-4 min-h-0 flex-1 overflow-y-auto px-3" aria-label="Conversations">
          {conversations.length > 0 && <h2 className="px-2.5 pb-1.5 text-xs font-medium text-zinc-500">Historique</h2>}
          <ul className="space-y-0.5">
            {conversations.map((c) => (
              <li key={c.id} className="group relative">
                <a
                  href={`#/c/${c.id}`}
                  aria-current={String(c.id) === activeConv ? 'page' : undefined}
                  className={cx(
                    'block truncate rounded-lg py-2 pl-2.5 pr-9 text-sm',
                    String(c.id) === activeConv ? 'bg-zinc-200/70 text-zinc-900' : 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900',
                  )}
                >
                  {c.title}
                </a>
                <button
                  onClick={() => remove(c.id)}
                  aria-label={`Supprimer « ${c.title} »`}
                  className="absolute right-1.5 top-1/2 hidden -translate-y-1/2 rounded p-1 text-zinc-400 hover:text-red-600 focus:block group-hover:block"
                >
                  <Trash2 className="size-3.5" />
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <div className="space-y-0.5 border-t border-zinc-200 p-3">
          {isAdmin && (
            <>
              <NavLink href="#/documents" active={route === '/documents'} icon={FileText}>Documents</NavLink>
              {!config.desktop && <NavLink href="#/users" active={route === '/users'} icon={Users}>Utilisateurs</NavLink>}
              <NavLink href="#/stats" active={route === '/stats'} icon={BarChart3}>Statistiques</NavLink>
              <NavLink href="#/settings" active={route === '/settings'} icon={Settings}>Réglages</NavLink>
            </>
          )}
          {!config.desktop && <NavLink href="#/account" active={route === '/account'} icon={UserRound}>{user.name || user.email}</NavLink>}
          {!config.desktop && <button
            onClick={onLogout}
            className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900"
          >
            <LogOut className="size-4" aria-hidden />
            Se déconnecter
          </button>}
        </div>
      </aside>
    </>
  )
}
