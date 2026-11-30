import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { Spinner, ToastProvider } from './components/ui'
import Sidebar from './components/Sidebar'
import AuthPage from './pages/Auth'
import ChatPage from './pages/Chat'
import DocumentsPage from './pages/Documents'
import UsersPage from './pages/Users'
import StatsPage from './pages/Stats'
import AccountPage from './pages/Account'
import SettingsPage from './pages/Settings'
import { desktop } from './desktop'

function useHashRoute() {
  const read = () => window.location.hash.replace(/^#/, '') || '/'
  const [route, setRoute] = useState(read)
  useEffect(() => {
    const onChange = () => setRoute(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}

export const navigate = (path) => {
  window.location.hash = path
}

export default function App() {
  return (
    <ToastProvider>
      <Root />
    </ToastProvider>
  )
}

function Root() {
  const route = useHashRoute()
  const [config, setConfig] = useState(null)
  const [user, setUser] = useState(undefined)
  const [conversations, setConversations] = useState([])
  const [menuOpen, setMenuOpen] = useState(false)
  // Une nouvelle conversation reçoit son identifiant pendant la réponse : on garde la même instance
  // de la page de chat (clé « alias ») pour ne pas interrompre le flux.
  const [newCount, setNewCount] = useState(0)
  const aliases = useRef({})

  const refreshConversations = useCallback(() => {
    api.get('/api/conversations').then(setConversations).catch(() => {})
  }, [])

  useEffect(() => {
    api.onUnauthorized = () => setUser(null)
    api.get('/api/setup').then((c) => {
      desktop.enabled = Boolean(c.desktop)
      if (c.desktop) document.documentElement.classList.add('desktop')
      setConfig(c)
    })
    api.get('/api/auth/me').then(setUser).catch(() => setUser(null))
  }, [])

  useEffect(() => {
    if (user) refreshConversations()
  }, [user, refreshConversations])

  useEffect(() => {
    setMenuOpen(false)
    if (route === '/') setNewCount((n) => n + 1)
    for (const id of Object.keys(aliases.current)) if (route !== `/c/${id}`) delete aliases.current[id]
  }, [route])

  if (!config || user === undefined) {
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner />
      </div>
    )
  }

  const resetToken = route.startsWith('/reset/') ? route.slice(7) : null
  if (!user && config.desktop) {
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-sm text-zinc-600">
        Session expirée. Fermez puis relancez DocPME.
      </div>
    )
  }

  if (!user || resetToken) {
    return (
      <AuthPage
        config={config}
        resetToken={resetToken}
        onLogin={(u) => {
          setConfig((c) => ({ ...c, needs_setup: false }))
          setUser(u)
          navigate('/')
        }}
      />
    )
  }

  const isAdmin = user.role === 'admin'
  let page
  const convMatch = route.match(/^\/c\/(\d+)/)
  if (route === '/documents' && isAdmin) page = <DocumentsPage />
  else if (route === '/users' && isAdmin && !config.desktop) page = <UsersPage me={user} />
  else if (route === '/settings' && isAdmin)
    page = <SettingsPage onSaved={(r) => setConfig((c) => ({ ...c, company_name: r.company_name, llm_enabled: r.llm_enabled }))} />
  else if (route === '/stats' && isAdmin) page = <StatsPage />
  else if (route === '/account' && !config.desktop) page = <AccountPage user={user} onChange={setUser} />
  else
    page = (
      <ChatPage
        key={convMatch ? aliases.current[convMatch[1]] || `c${convMatch[1]}` : `new${newCount}`}
        conversationId={convMatch && !aliases.current[convMatch[1]] ? Number(convMatch[1]) : null}
        onCreated={(id) => {
          aliases.current[id] = `new${newCount}`
          navigate(`/c/${id}`)
        }}
        user={user}
        config={config}
        onConversationChange={refreshConversations}
      />
    )

  return (
    <div className="flex h-full">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-white focus:p-2">
        Aller au contenu
      </a>
      <Sidebar
        route={route}
        user={user}
        config={config}
        conversations={conversations}
        open={menuOpen}
        onToggle={setMenuOpen}
        onDeleted={refreshConversations}
        onLogout={async () => {
          await api.post('/api/auth/logout')
          setUser(null)
          navigate('/')
        }}
      />
      <main id="main" className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {page}
      </main>
    </div>
  )
}
