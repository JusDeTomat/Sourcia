import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import { api } from '../api'
import { ExportLink } from '../native'
import { cx, formatDate, Page, PageHeader, Spinner } from '../components/ui'
import { locale, t } from '../i18n'

const pct = (v) => (v == null ? '—' : v.toLocaleString(locale(), { style: 'percent' }))

function Tile({ label, value, hint }) {
  return (
    <div className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <div className="text-xs text-zinc-500">{label}</div>
      <div className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-zinc-400">{hint}</div>}
    </div>
  )
}

function Timeline({ data }) {
  const max = Math.max(1, ...data.map((d) => d.count))
  return (
    <div className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="mb-4 text-sm font-medium">{t('stats.per_day')}</h2>
      <div className="flex h-32 items-end gap-[2px]" role="img" aria-label={t('stats.per_day')}>
        {data.map((d) => (
          <div key={d.date} className="group relative flex h-full flex-1 items-end">
            <div
              className={cx('w-full rounded-t-sm', d.count ? 'bg-brand-500' : 'bg-zinc-100 dark:bg-zinc-800')}
              style={{ height: d.count ? `${Math.max(4, (d.count / max) * 100)}%` : '2px' }}
            />
            <div className="pointer-events-none absolute bottom-full left-1/2 mb-1 hidden -translate-x-1/2 whitespace-nowrap rounded bg-zinc-900 px-2 py-1 text-xs text-white group-hover:block">
              {new Date(d.date).toLocaleDateString(locale(), { day: 'numeric', month: 'short' })}: {d.count}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export default function StatsPage() {
  const [days, setDays] = useState(30)
  const [s, setS] = useState(null)

  useEffect(() => {
    setS(null)
    api.get(`/api/stats?days=${days}`).then(setS)
  }, [days])

  return (
    <Page>
      <PageHeader title={t('nav.stats')} subtitle={t('stats.subtitle')}>
        <select
          aria-label={t('stats.period')}
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-lg border border-zinc-200 bg-white px-3 py-2 text-sm dark:border-zinc-800 dark:bg-zinc-950"
        >
          <option value={7}>{t('stats.last_days', { n: 7 })}</option>
          <option value={30}>{t('stats.last_days', { n: 30 })}</option>
          <option value={90}>{t('stats.last_days', { n: 90 })}</option>
        </select>
        <ExportLink
          href={`/api/stats/export/questions.csv?days=${days}`}
          filename="sourcia-questions.csv"
          className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 px-3.5 py-2 text-sm font-medium hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900"
        >
          <Download className="size-4" /> {t('stats.export_csv')}
        </ExportLink>
      </PageHeader>

      {!s ? (
        <Spinner />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
            <Tile label={t('stats.questions')} value={s.questions} />
            <Tile label={t('stats.answered')} value={pct(s.answered_rate)} />
            <Tile label={t('stats.useful')} value={pct(s.satisfaction)} hint={s.rated ? t('stats.ratings', { count: s.rated }) : t('stats.no_ratings')} />
          </div>

          <Timeline data={s.timeline} />

          <div className="grid gap-6 lg:grid-cols-5">
            <section className="rounded-xl border border-zinc-200 lg:col-span-3 dark:border-zinc-800">
              <div className="flex items-center justify-between border-b border-zinc-100 px-4 py-3 dark:border-zinc-800">
                <h2 className="text-sm font-medium">{t('stats.unanswered')}</h2>
                <ExportLink
                  href={`/api/stats/export/unanswered.csv?days=${days}`}
                  filename="sourcia-unanswered-questions.csv"
                  className="inline-flex items-center gap-1 text-xs text-brand-600 hover:underline dark:text-brand-100"
                >
                  <Download className="size-3.5" /> CSV
                </ExportLink>
              </div>
              {s.unanswered.length ? (
                <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {s.unanswered.map((u, i) => (
                    <li key={i} className="px-4 py-3">
                      <p className="text-sm text-zinc-800 dark:text-zinc-200">{u.question}</p>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {t(`stats.reason_${u.reason}`)} · {formatDate(u.date)}
                        {u.comment && <span className="text-zinc-600 dark:text-zinc-400"> · {t('stats.quote', { text: u.comment })}</span>}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="px-4 py-8 text-center text-sm text-zinc-500">{t('stats.nothing')}</p>
              )}
              <p className="border-t border-zinc-100 px-4 py-2.5 text-xs text-zinc-400 dark:border-zinc-800">
                {t('stats.improve_hint')}
              </p>
            </section>

            <section className="rounded-xl border border-zinc-200 lg:col-span-2 dark:border-zinc-800">
              <h2 className="border-b border-zinc-100 px-4 py-3 text-sm font-medium dark:border-zinc-800">{t('stats.top_documents')}</h2>
              {s.top_documents.length ? (
                <ol className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {s.top_documents.map((d) => (
                    <li key={d.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                      <span className="truncate">{d.name}</span>
                      <span className="shrink-0 tabular-nums text-zinc-500">{d.count}</span>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="px-4 py-8 text-center text-sm text-zinc-500">{t('stats.no_data')}</p>
              )}
            </section>
          </div>

          <p className="text-xs text-zinc-400">
            {t('stats.footer', {
              latency: s.p95_latency_ms ? (s.p95_latency_ms / 1000).toLocaleString(locale(), { maximumFractionDigits: 1 }) + ' s' : '—',
              tokens: s.tokens.toLocaleString(locale()),
              documents: s.documents,
            })}
            {s.documents_error > 0 && ` (${t('documents.unreadable', { count: s.documents_error })})`}
          </p>
        </div>
      )}
    </Page>
  )
}
