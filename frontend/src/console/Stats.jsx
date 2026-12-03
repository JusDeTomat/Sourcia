/** Statistics of the whole company: activity, answer rate per app, questions left without an answer. */
import { useEffect, useState } from 'react'
import { FileText, MessageSquare, Search, Smile, Target } from 'lucide-react'
import { api } from '../api'
import { cx, inputClass, PageHeader, Spinner } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty, go, UnansweredList } from './parts'
import { DayChart, pct, Tile, TopDocuments } from '../components/stats'

export default function Stats() {
  const [stats, setStats] = useState(null)
  const [query, setQuery] = useState('')
  useEffect(() => {
    api.get('/api/admin/stats').then(setStats)
  }, [])
  if (!stats) return <Spinner />

  const q = query.trim().toLowerCase()
  const unanswered = stats.unanswered.filter((u) => !q || `${u.question} ${u.user} ${u.device}`.toLowerCase().includes(q))
  return (
    <>
      <PageHeader title={t('admin.company_stats')} subtitle={t('admin.company_stats_help')} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Tile icon={MessageSquare} label={t('admin.tile_questions')} value={stats.questions} hint={t('admin.tile_30_days')} />
        <Tile icon={Target} label={t('stats.answered')} value={pct(stats.answered_rate)} />
        <Tile icon={Smile} label={t('stats.useful')} value={pct(stats.satisfaction)} hint={stats.rated ? t('stats.ratings', { count: stats.rated }) : t('stats.no_ratings')} />
        <Tile icon={FileText} label={t('nav.documents')} value={stats.documents} hint={t('admin.tile_on_computers')} />
      </div>

      <Card title={t('stats.per_day')} className="mt-6">
        <DayChart data={stats.timeline} height="h-36" />
      </Card>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card title={t('console.per_app')} padded={false}>
          {stats.per_device.length ? (
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-zinc-500">
                <tr>
                  <th className="px-4 py-2 font-medium">{t('admin.col_app')}</th>
                  <th className="px-4 py-2 text-right font-medium">{t('admin.tile_questions')}</th>
                  <th className="px-4 py-2 text-right font-medium">{t('stats.answered')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                {stats.per_device.map((d) => (
                  <tr key={d.id} onClick={() => go(`/admin/apps/${d.id}`)} className="cursor-pointer hover:bg-zinc-50 dark:hover:bg-zinc-800/50">
                    <td className="px-4 py-2.5">{d.user || d.name}</td>
                    <td className="px-4 py-2.5 text-right tabular-nums">{d.questions}</td>
                    <td className={cx('px-4 py-2.5 text-right tabular-nums', d.answered_rate != null && d.answered_rate < 0.6 && 'text-amber-700 dark:text-amber-400')}>{pct(d.answered_rate)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <Empty>{t('admin.no_devices')}</Empty>
          )}
        </Card>
        <Card title={t('stats.top_documents')}>
          <TopDocuments items={stats.top_documents} />
        </Card>
      </div>

      <Card
        title={t('admin.unanswered')}
        help={t('console.unanswered_help')}
        className="mt-6"
        actions={
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-zinc-400" aria-hidden />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('documents.filter')} aria-label={t('console.filter_questions')} className={cx(inputClass, 'py-1.5 pl-8 text-xs')} />
          </div>
        }
      >
        <UnansweredList items={unanswered} />
      </Card>
    </>
  )
}
