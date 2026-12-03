/**
 * The company console: its own interface, opened with the administrator link (server mode).
 * Routes: #/admin (dashboard), #/admin/apps[/id], #/admin/people, #/admin/deployment, #/admin/policy, #/admin/stats,
 * #/admin/journal, #/admin/backups.
 */
import { useCallback, useEffect, useState } from 'react'
import {
  ArrowLeft, BarChart3, Building2, DatabaseBackup, LayoutDashboard, LogOut, Monitor, Rocket, ScrollText, ShieldCheck, SlidersHorizontal, Users,
} from 'lucide-react'
import { api } from '../api'
import { cx, Spinner } from '../components/ui'
import { t } from '../i18n'
import Apps, { AppDetail } from './Apps'
import Backups from './Backups'
import Dashboard from './Dashboard'
import Deployment from './Deployment'
import Journal from './Journal'
import People from './People'
import Policy from './Policy'
import Stats from './Stats'

const NAV = [
  { path: '/admin', label: 'console.nav_dashboard', icon: LayoutDashboard },
  { path: '/admin/apps', label: 'console.nav_apps', icon: Monitor, count: 'apps' },
  { path: '/admin/people', label: 'console.nav_people', icon: Users },
  { path: '/admin/deployment', label: 'console.nav_deployment', icon: Rocket },
  { path: '/admin/policy', label: 'console.nav_policy', icon: SlidersHorizontal },
  { path: '/admin/stats', label: 'console.nav_stats', icon: BarChart3 },
  { path: '/admin/journal', label: 'console.nav_journal', icon: ScrollText },
  { path: '/admin/backups', label: 'console.nav_backups', icon: DatabaseBackup },
]

function NavItem({ item, active, count, alert }) {
  const Icon = item.icon
  return (
    <a
      href={`#${item.path}`}
      aria-current={active ? 'page' : undefined}
      className={cx(
        'flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm',
        active ? 'bg-white/10 font-medium text-white' : 'text-zinc-300 hover:bg-white/5 hover:text-white',
      )}
    >
      <Icon className="size-4 shrink-0" aria-hidden />
      <span className="flex-1">{t(item.label)}</span>
      {count != null && <span className="rounded-full bg-white/10 px-1.5 text-xs tabular-nums">{count}</span>}
      {alert > 0 && <span className="size-2 rounded-full bg-amber-400" aria-label={t('console.alerts', { count: alert })} />}
    </a>
  )
}

export default function ConsoleApp({ route, config }) {
  const [overview, setOverview] = useState(null)
  const refresh = useCallback(() => api.get('/api/admin/overview').then(setOverview).catch(() => {}), [])
  useEffect(() => {
    refresh()
    const timer = setInterval(refresh, 30000)
    return () => clearInterval(timer)
  }, [refresh, route])

  const detail = route.match(/^\/admin\/apps\/(\d+)/)
  let page
  if (!overview) page = <Spinner />
  else if (detail) page = <AppDetail id={Number(detail[1])} onChanged={refresh} />
  else if (route.startsWith('/admin/apps')) page = <Apps onChanged={refresh} />
  else if (route === '/admin/people') page = <People />
  else if (route === '/admin/deployment') page = <Deployment />
  else if (route === '/admin/policy') page = <Policy overview={overview} onChanged={refresh} />
  else if (route === '/admin/stats') page = <Stats />
  else if (route === '/admin/journal') page = <Journal />
  else if (route === '/admin/backups') page = <Backups />
  else page = <Dashboard overview={overview} />

  const signOut = async () => {
    await api.post('/api/admin/logout')
    window.location.replace('/')
  }
  const current = NAV.slice().reverse().find((n) => route === n.path || route.startsWith(`${n.path}/`))?.path || '/admin'
  return (
    <div className="flex h-full bg-zinc-50 dark:bg-zinc-950">
      <aside className="flex w-60 shrink-0 flex-col bg-brand-700 text-white dark:bg-zinc-900" aria-label={t('console.navigation')}>
        <div className="flex items-center gap-2.5 px-4 pb-4 pt-5">
          <div className="flex size-9 items-center justify-center rounded-lg bg-white/15">
            <Building2 className="size-5" aria-hidden />
          </div>
          <div className="min-w-0 leading-tight">
            <div className="font-semibold">{t('console.product')}</div>
            <div className="truncate text-xs text-white/60">{overview?.policy.company_name || config.company_name || t('console.company')}</div>
          </div>
        </div>
        <div className="mx-4 mb-3 flex items-center gap-1.5 rounded-md bg-white/10 px-2 py-1 text-xs text-white/80">
          <ShieldCheck className="size-3.5" aria-hidden /> {t('console.admin_badge')}
        </div>
        <nav className="flex-1 space-y-0.5 px-2">
          {NAV.map((item) => (
            <NavItem
              key={item.path}
              item={item}
              active={current === item.path}
              count={item.count === 'apps' ? overview?.devices.active : null}
              alert={item.path === '/admin' ? overview?.alerts.length : 0}
            />
          ))}
        </nav>
        <div className="space-y-2 border-t border-white/10 p-3">
          <a href="#/" className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm text-zinc-300 hover:bg-white/5 hover:text-white">
            <ArrowLeft className="size-4" aria-hidden /> {t('console.open_sourcia')}
          </a>
          <button onClick={signOut} className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-sm text-zinc-300 hover:bg-white/5 hover:text-white">
            <LogOut className="size-4" aria-hidden /> {t('console.sign_out')}
          </button>
          <div className="px-3 text-[0.7rem] text-white/40">Sourcia {overview?.version}</div>
        </div>
      </aside>
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="mx-auto max-w-6xl px-6 py-8">{page}</div>
      </main>
    </div>
  )
}
