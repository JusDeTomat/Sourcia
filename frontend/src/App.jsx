import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { Spinner, ToastProvider } from './components/ui'
import { PreviewProvider } from './components/Preview'
import Sidebar from './components/Sidebar'
import ChatPage from './pages/Chat'
import DocumentsPage from './pages/Documents'
import StatsPage from './pages/Stats'
import SettingsPage from './pages/Settings'
import SearchPage from './pages/Search'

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
  const [expired, setExpired] = useState(false)
  const [conversations, setConversations] = useState([])
  // Une nouvelle conversation reçoit son identifiant pendant la réponse : on garde la même instance
  // de la page de chat (clé « alias ») pour ne pas interrompre le flux.
  const [newCount, setNewCount] = useState(0)
  const aliases = useRef({})

  const refreshConversations = useCallback(() => {
    api.get('/api/conversations').then(setConversations).catch(() => {})
  }, [])

  useEffect(() => {
    api.onUnauthorized = () => setExpired(true)
    api.get('/api/app').then(setConfig).catch(() => {})
    refreshConversations()
  }, [refreshConversations])

  useEffect(() => {
    if (route === '/') setNewCount((n) => n + 1)
    for (const id of Object.keys(aliases.current)) if (route !== `/c/${id}`) delete aliases.current[id]
  }, [route])

  if (expired) {
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-sm text-zinc-600">
        Session expirée. Fermez puis relancez DocPME.
      </div>
    )
  }

  if (!config) {
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner />
      </div>
    )
  }

  let page
  const convMatch = route.match(/^\/c\/(\d+)/)
  if (route === '/documents') page = <DocumentsPage />
  else if (route === '/stats') page = <StatsPage />
  else if (route === '/search') page = <SearchPage />
  else if (route === '/settings')
    page = <SettingsPage onSaved={(r) => setConfig((c) => ({ ...c, company_name: r.company_name, llm_enabled: r.llm_enabled }))} />
  else
    page = (
      <ChatPage
        key={convMatch ? aliases.current[convMatch[1]] || `c${convMatch[1]}` : `new${newCount}`}
        conversationId={convMatch && !aliases.current[convMatch[1]] ? Number(convMatch[1]) : null}
        onCreated={(id) => {
          aliases.current[id] = `new${newCount}`
          navigate(`/c/${id}`)
        }}
        config={config}
        onConversationChange={refreshConversations}
      />
    )

  return (
    <div className="flex h-full">
      <Sidebar route={route} config={config} conversations={conversations} onChanged={refreshConversations} />
      <main className="min-w-0 flex-1 overflow-hidden">
        <PreviewProvider>
          <div className="flex h-full flex-col">{page}</div>
        </PreviewProvider>
      </main>
    </div>
  )
}
