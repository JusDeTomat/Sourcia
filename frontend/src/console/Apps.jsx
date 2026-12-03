/** The enrolled apps: list with search and filters, and the page of one app. */
import { useCallback, useEffect, useState } from 'react'
import { ArrowLeft, Ban, ChevronRight, FileText, MessageSquare, Monitor, Search, Smile, Target, Trash2 } from 'lucide-react'
import { api } from '../api'
import { Button, cx, formatDate, inputClass, PageHeader, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty, go, Status, statusOf, UnansweredList } from './parts'
import { DayChart, pct, Tile, TopDocuments } from '../components/stats'

// "Darwin 25.6.0" → "macOS": the system's usual name, as people know it.
function systemName(platform) {
  const [name, ...rest] = (platform || '').split(' ')
  const known = { Darwin: 'macOS', Windows: 'Windows', Linux: 'Linux' }[name]
  return known ? (name === 'Windows' ? [known, ...rest].join(' ') : known) : platform
}

const FILTERS = ['all', 'online', 'offline', 'outdated', 'revoked']

function matches(d, filter) {
  if (filter === 'all') return true
  if (filter === 'outdated') return d.outdated && !d.revoked
  if (filter === 'revoked') return d.revoked
  return statusOf(d) === filter
}

export default function Apps() {
  const [devices, setDevices] = useState(null)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  useEffect(() => {
    api.get('/api/admin/devices').then(setDevices)
  }, [])
  if (!devices) return <Spinner />

  const q = query.trim().toLowerCase()
  const shown = devices.filter((d) => matches(d, filter) && (!q || `${d.name} ${d.user} ${d.platform}`.toLowerCase().includes(q)))
  return (
    <>
      <PageHeader title={t('admin.devices')} subtitle={t('admin.devices_help')}>
        <Button onClick={() => go('/admin/deployment')}>{t('console.enroll_more')}</Button>
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-400" aria-hidden />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('console.search_apps')} aria-label={t('console.search_apps')} className={cx(inputClass, 'pl-9')} />
        </div>
        <div className="flex flex-wrap gap-1" role="group" aria-label={t('console.filter')}>
          {FILTERS.map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              aria-pressed={filter === f}
              className={cx(
                'rounded-full px-3 py-1 text-xs font-medium',
                filter === f ? 'bg-brand-700 text-white' : 'bg-white text-zinc-600 ring-1 ring-zinc-200 hover:bg-zinc-50 dark:bg-zinc-900 dark:text-zinc-300 dark:ring-zinc-700',
              )}
            >
              {t(`console.filter_${f}`)} <span className="opacity-70">{devices.filter((d) => matches(d, f)).length}</span>
            </button>
          ))}
        </div>
      </div>
      <Card padded={false}>
        {shown.length ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-zinc-500">
                <tr>
                  <th className="px-4 py-2.5 font-medium">{t('admin.col_app')}</th>
                  <th className="px-4 py-2.5 font-medium">{t('admin.col_status')}</th>
                  <th className="hidden px-4 py-2.5 font-medium md:table-cell">{t('admin.col_documents')}</th>
                  <th className="hidden px-4 py-2.5 font-medium lg:table-cell">{t('admin.col_ai')}</th>
                  <th className="hidden px-4 py-2.5 font-medium md:table-cell">{t('admin.col_version')}</th>
                  <th className="w-8" />
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                {shown.map((d) => (
                  <tr key={d.id} onClick={() => go(`/admin/apps/${d.id}`)} className={cx('cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/50', d.revoked && 'opacity-60')}>
                    <td className="px-4 py-3">
                      <div className="font-medium">{d.user || d.name}</div>
                      <div className="text-xs text-zinc-500">{[d.user && d.name, systemName(d.platform)].filter(Boolean).join(' · ')}</div>
                    </td>
                    <td className="px-4 py-3">
                      <Status device={d} />
                      <div className="mt-1 text-xs text-zinc-400">{d.last_seen ? formatDate(d.last_seen, true) : t('time.never')}</div>
                    </td>
                    <td className="hidden px-4 py-3 tabular-nums md:table-cell">
                      {d.documents.ready ?? '—'} / {d.documents.all ?? '—'}
                      {d.errors.length > 0 && <div className="text-xs text-red-600">{d.errors[0]}</div>}
                    </td>
                    <td className="hidden px-4 py-3 lg:table-cell">
                      {d.ai.model || <span className="text-zinc-400">{t('admin.search_mode')}</span>}
                      {!d.revoked && <div className={cx('text-xs', d.policy_applied ? 'text-emerald-700 dark:text-emerald-400' : 'text-zinc-400')}>{d.policy_applied ? t('admin.policy_applied') : t('admin.policy_pending')}</div>}
                    </td>
                    <td className="hidden px-4 py-3 md:table-cell">
                      {d.version || '—'}
                      {d.outdated && <div className="text-xs text-amber-700 dark:text-amber-400">{t('admin.outdated')}</div>}
                    </td>
                    <td className="pr-3 text-zinc-300"><ChevronRight className="size-4" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>{devices.length ? t('documents.no_match') : t('admin.no_devices')}</Empty>
        )}
      </Card>
    </>
  )
}

export function AppDetail({ id, onChanged }) {
  const [d, setD] = useState(null)
  const [error, setError] = useState('')
  const toast = useToast()
  const load = useCallback(() => api.get(`/api/admin/devices/${id}`).then(setD).catch((e) => setError(e.message)), [id])
  useEffect(() => {
    load()
  }, [load])

  const act = async (fn, message) => {
    try {
      await fn()
      if (message) toast(message)
      onChanged()
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!d) return <Spinner />
  const back = (
    <a href="#/admin/apps" className="mb-4 inline-flex items-center gap-1.5 text-sm text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100">
      <ArrowLeft className="size-4" /> {t('admin.devices')}
    </a>
  )
  return (
    <>
      {back}
      <PageHeader title={d.user || d.name} subtitle={[d.user && d.name, systemName(d.platform), d.version && `Sourcia ${d.version}`].filter(Boolean).join(' · ')}>
        <Status device={d} />
        {!d.revoked ? (
          <Button
            variant="danger"
            onClick={() => window.confirm(t('admin.revoke_confirm', { name: d.name })) && act(async () => { await api.post(`/api/admin/devices/${d.id}/revoke`); load() }, t('console.revoked_done'))}
          >
            <Ban className="size-4" /> {t('admin.revoke')}
          </Button>
        ) : (
          <Button variant="secondary" onClick={() => act(async () => { await api.del(`/api/admin/devices/${d.id}`); go('/admin/apps') })}>
            <Trash2 className="size-4" /> {t('console.remove')}
          </Button>
        )}
      </PageHeader>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tile icon={MessageSquare} label={t('admin.tile_questions')} value={d.stats.questions} hint={t('admin.tile_last_30_days')} />
        <Tile icon={Target} label={t('stats.answered')} value={pct(d.stats.answered_rate)} />
        <Tile icon={Smile} label={t('stats.useful')} value={pct(d.stats.satisfaction)} />
        <Tile icon={FileText} label={t('nav.documents')} value={`${d.documents.ready ?? '—'} / ${d.documents.all ?? '—'}`} hint={d.documents.folders != null ? t('admin.folders', { count: d.documents.folders }) : null} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title={t('stats.per_day')} className="lg:col-span-2">
          {d.stats.timeline.length ? <DayChart data={d.stats.timeline} /> : <Empty>{t('console.no_report')}</Empty>}
        </Card>
        <Card title={t('console.technical')}>
          <dl className="space-y-2 text-sm">
            {[
              [t('console.enrolled_at'), formatDate(d.enrolled_at, true)],
              [t('console.last_report'), d.last_seen ? formatDate(d.last_seen, true) : t('time.never')],
              [t('settings.answer_model'), d.ai.model || t('admin.search_mode')],
              [t('settings.embedding_model'), d.ai.embedding || '—'],
              [t('admin.policy'), d.policy_applied ? t('console.applied') : t('console.not_applied')],
              [t('console.response_time'), d.stats.p95_latency_ms ? `${(d.stats.p95_latency_ms / 1000).toFixed(1)} s` : '—'],
            ].map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3">
                <dt className="text-zinc-500">{k}</dt>
                <dd className="text-right font-medium">{v}</dd>
              </div>
            ))}
          </dl>
          {d.errors.length > 0 && <p className="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700 dark:bg-red-950 dark:text-red-300">{d.errors.join(' · ')}</p>}
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title={t('admin.unanswered')} help={t('console.unanswered_help')}>
          <UnansweredList items={d.stats.unanswered} showWho={false} />
        </Card>
        <Card title={t('stats.top_documents')}>
          <TopDocuments items={d.stats.top_documents} />
        </Card>
      </div>
      <p className="mt-6 flex items-center gap-1.5 text-xs text-zinc-400"><Monitor className="size-3.5" /> {t('admin.privacy')}</p>
    </>
  )
}
