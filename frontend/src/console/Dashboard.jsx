/** Console home: the fleet at a glance, what needs a look, the activity of the company. */
import { useEffect, useState } from 'react'
import { AlertTriangle, ArrowRight, CheckCircle2, FileText, Lock, MessageSquare, Monitor, Target } from 'lucide-react'
import { api } from '../api'
import { formatDate, PageHeader } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty, go, Status } from './parts'
import { DayChart, pct, Tile } from '../components/stats'
import { ActionLine } from './Journal'

const ALERT_TEXT = {
  silent: (a) => (a.since ? t('console.alert_silent', { date: formatDate(a.since) }) : t('console.alert_never')),
  errors: (a) => a.detail,
  outdated: (a) => t('console.alert_outdated', { version: a.detail }),
  policy: () => t('console.alert_policy'),
}

export default function Dashboard({ overview }) {
  const [stats, setStats] = useState(null)
  const [journal, setJournal] = useState([])
  useEffect(() => {
    api.get('/api/admin/stats').then(setStats)
    api.get('/api/admin/journal?limit=6').then(setJournal)
  }, [])
  const { devices, policy, alerts } = overview

  return (
    <>
      <PageHeader title={t('console.dashboard_title')} subtitle={t('console.dashboard_subtitle')} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tile icon={Monitor} label={t('admin.tile_apps')} value={devices.active} hint={t('admin.tile_online', { count: devices.online })} />
        <Tile icon={MessageSquare} label={t('admin.tile_questions')} value={stats?.questions ?? '…'} hint={t('admin.tile_30_days')} />
        <Tile
          icon={Target}
          label={t('stats.answered')}
          value={pct(stats?.answered_rate)}
          hint={stats?.satisfaction != null ? t('admin.tile_useful', { value: pct(stats.satisfaction) }) : null}
        />
        <Tile icon={FileText} label={t('nav.documents')} value={stats?.documents ?? '…'} hint={t('admin.tile_on_computers')} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title={t('console.alerts_title')} help={t('console.alerts_help')} className="lg:col-span-2" padded={false}>
          {alerts.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {alerts.map((a, i) => (
                <li key={i}>
                  <button onClick={() => go(`/admin/apps/${a.device}`)} className="flex w-full items-center gap-3 px-4 py-3 text-left text-sm hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
                    <AlertTriangle className="size-4 shrink-0 text-amber-500" aria-hidden />
                    <span className="min-w-0 flex-1">
                      <span className="font-medium">{a.name}</span>
                      {a.user && <span className="text-zinc-500"> · {a.user}</span>}
                      <span className="block text-xs text-zinc-500">{ALERT_TEXT[a.kind](a)}</span>
                    </span>
                    <ArrowRight className="size-4 text-zinc-300" aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="flex items-center gap-2 px-4 py-6 text-sm text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 className="size-4" /> {devices.active ? t('console.all_good') : t('admin.no_devices')}
            </p>
          )}
        </Card>

        <Card title={t('admin.policy')} actions={<a href="#/admin/policy" className="text-xs text-brand-700 hover:underline dark:text-brand-100">{t('console.edit')}</a>}>
          {policy.enabled ? (
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-zinc-500">{t('settings.answer_model')}</dt><dd className="font-medium">{policy.model || t('admin.not_imposed')}</dd></div>
              <div className="flex justify-between"><dt className="text-zinc-500">{t('console.locked')}</dt><dd className="flex items-center gap-1 font-medium">{policy.lock ? <><Lock className="size-3.5" /> {t('console.yes')}</> : t('console.no')}</dd></div>
              <div className="flex justify-between"><dt className="text-zinc-500">{t('console.applied_by')}</dt><dd className="font-medium tabular-nums">{devices.policy_applied} / {devices.active}</dd></div>
              {policy.updated_at && <p className="pt-1 text-xs text-zinc-400">{t('admin.policy_updated', { date: formatDate(policy.updated_at, true) })}</p>}
            </dl>
          ) : (
            <p className="text-sm text-zinc-500">{t('console.policy_off')}</p>
          )}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title={t('stats.per_day')} help={t('admin.tile_30_days')} className="lg:col-span-2">
          {stats ? <DayChart data={stats.timeline} /> : <div className="h-28" />}
        </Card>
        <Card title={t('console.recent_apps')} padded={false} actions={<a href="#/admin/apps" className="text-xs text-brand-700 hover:underline dark:text-brand-100">{t('console.see_all')}</a>}>
          {overview.recent.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {overview.recent.map((d) => (
                <li key={d.id}>
                  <button onClick={() => go(`/admin/apps/${d.id}`)} className="flex w-full items-center gap-2 px-4 py-2.5 text-left text-sm hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
                    <span className="min-w-0 flex-1 truncate">{d.user || d.name}</span>
                    <Status device={d} />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>{t('admin.no_devices')}</Empty>
          )}
        </Card>
      </div>

      <Card title={t('console.last_actions')} className="mt-6" padded={false} actions={<a href="#/admin/journal" className="text-xs text-brand-700 hover:underline dark:text-brand-100">{t('console.see_all')}</a>}>
        {journal.length ? (
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">{journal.map((e) => <ActionLine key={e.id} entry={e} />)}</ul>
        ) : (
          <Empty>{t('console.journal_empty')}</Empty>
        )}
      </Card>
    </>
  )
}
