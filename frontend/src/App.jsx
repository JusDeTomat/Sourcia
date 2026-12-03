import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { platform } from './native'
import { setLanguage, t } from './i18n'
import { Spinner, ToastProvider } from './components/ui'
import { PreviewProvider, usePreview } from './components/Preview'
import CommandPalette from './components/CommandPalette'
import { onCommand, pending } from './commands'
import Sidebar from './components/Sidebar'
import ChatPage from './pages/Chat'
import Welcome from './components/Welcome'
import AccountScreen from './components/AccountScreen'
import UpdateBanner from './components/UpdateBanner'

// Loaded when first opened: the question page (the home) shows sooner.
const DocumentsPage = lazy(() => import('./pages/Documents'))
const StatsPage = lazy(() => import('./pages/Stats'))
const SettingsPage = lazy(() => import('./pages/Settings'))
const SearchPage = lazy(() => import('./pages/Search'))
const ConsoleApp = lazy(() => import('./console/ConsoleApp'))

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

const navigate = (path) => {
  window.location.hash = path
}

export default function App() {
  return (
    <ToastProvider>
      <Root />
    </ToastProvider>
  )
}

function PreviewCommands() {
  const preview = usePreview()
  useEffect(() => onCommand(({ name, ...detail }) => name === 'preview' && preview.open(detail)), [preview])
  return null
}

function Root() {
  const route = useHashRoute()
  const [config, setConfig] = useState(null)
  const [expired, setExpired] = useState(false)
  const [conversations, setConversations] = useState([])
  // A new conversation gets its id while the answer streams: keep the same chat page instance
  // ("alias" key) so the stream is not interrupted.
  const [newCount, setNewCount] = useState(0)
  const aliases = useRef({})
  const [palette, setPalette] = useState(false)

  const refreshConversations = useCallback(() => {
    api.get('/api/conversations').then(setConversations).catch(() => {})
  }, [])

  // While answers are being written in the background, the history shows it and is refreshed.
  const generating = conversations.some((c) => c.generating)
  useEffect(() => {
    if (!generating) return
    const timer = setInterval(refreshConversations, 2000)
    return () => clearInterval(timer)
  }, [generating, refreshConversations])

  const loadConfig = useCallback(
    () =>
      api
        .get('/api/app')
        .then((c) => {
          setLanguage(c.language)
          platform.server = !!c.server
          setConfig(c)
        })
        .catch(() => {}),
    [],
  )

  useEffect(() => {
    api.onUnauthorized = () => setExpired(true)
    loadConfig()
    refreshConversations()
    // A company app learns of a new version at its reports (every 5 minutes): the banner shows it then.
    const timer = setInterval(loadConfig, 5 * 60 * 1000)
    return () => clearInterval(timer)
  }, [loadConfig, refreshConversations])

  useEffect(
    () =>
      onCommand(({ name, ...detail }) => {
        if (name === 'palette') setPalette((p) => !p)
        else if (name === 'new') {
          window.location.hash === '#/' ? setNewCount((n) => n + 1) : navigate('/')
        } else if (name === 'ask') {
          pending.question = detail.question
          window.location.hash === '#/' ? setNewCount((n) => n + 1) : navigate('/')
        } else if (name === 'search') {
          pending.searchQuery = detail.query || null
          navigate(`/search?t=${Date.now()}`)
        } else if (name === 'documents') navigate('/documents')
        else if (name === 'stats') navigate('/stats')
        else if (name === 'settings') navigate('/settings')
        else if (name === 'open-conversation') navigate(`/c/${detail.id}`)
        else if (name === 'add-folder' || name === 'import') {
          pending.documentsAction = name
          if (window.location.hash === '#/documents') window.dispatchEvent(new Event('sourcia:documents-action'))
          else navigate('/documents')
        }
      }),
    [],
  )

  useEffect(() => {
    if (route === '/') setNewCount((n) => n + 1)
    for (const id of Object.keys(aliases.current)) if (route !== `/c/${id}`) delete aliases.current[id]
  }, [route])

  if (expired) {
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-sm text-zinc-600 dark:text-zinc-400">
        {t('app.session_expired')}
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

  // A company computer (configuration file from the IT department) not signed in yet: account first.
  if (config.company?.provisioning && !config.company.managed) {
    return (
      <div className="h-full" key={config.language}>
        <AccountScreen
          provisioning={config.company.provisioning}
          onDone={() => {
            navigate('/documents')
            loadConfig()
          }}
        />
      </div>
    )
  }

  if (!config.onboarded && !config.admin) {
    return (
      <div className="h-full" key={config.language}>
        <Welcome onDone={() => { navigate('/'); loadConfig() }} onCompanyFile={loadConfig} enrolled={Boolean(config.company?.account)} />
      </div>
    )
  }

  // The company console has its own interface (administrator link, server mode).
  if (config.admin && route.startsWith('/admin')) {
    return (
      <div className="h-full" key={config.language}>
        <Suspense fallback={<Spinner className="m-8" />}>
          <ConsoleApp route={route} config={config} />
        </Suspense>
      </div>
    )
  }

  let page
  const convMatch = route.match(/^\/c\/(\d+)/)
  if (route === '/documents') page = <DocumentsPage />
  else if (route === '/stats') page = <StatsPage />
  else if (route.startsWith('/search')) page = <SearchPage key={route} />
  else if (route === '/settings')
    page = (
      <SettingsPage
        onSaved={(r) => {
          setLanguage(r.language)
          setConfig((c) => ({ ...c, company_name: r.company_name, llm_enabled: r.llm_enabled, language: r.language }))
        }}
      />
    )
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
    // Re-mounted when the language changes so that every text is translated again.
    <div className="flex h-full" key={config.language}>
      <Sidebar route={route} config={config} conversations={conversations} onChanged={refreshConversations} />
      <main className="min-w-0 flex-1 overflow-hidden">
        <PreviewProvider>
          <PreviewCommands />
          <div className="flex h-full flex-col">
            <UpdateBanner update={config.company?.update} />
            <Suspense fallback={<Spinner className="m-8" />}>{page}</Suspense>
          </div>
        </PreviewProvider>
      </main>
      {palette && <CommandPalette conversations={conversations} onClose={() => setPalette(false)} />}
    </div>
  )
}
