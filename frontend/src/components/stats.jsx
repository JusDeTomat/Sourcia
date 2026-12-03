/** Pieces of the statistics, in the app (Statistics page) and in the company console. */
import { cx } from './ui'
import { locale, t } from '../i18n'

export const pct = (v) => (v == null ? '—' : v.toLocaleString(locale(), { style: 'percent' }))

export function Tile({ icon: Icon, label, value, hint, tone }) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-center gap-2 text-xs text-zinc-500">
        {Icon && <Icon className="size-3.5" aria-hidden />} {label}
      </div>
      <div className={cx('mt-1.5 text-2xl font-semibold tabular-nums tracking-tight', tone)}>{value}</div>
      {hint && <div className="mt-0.5 text-xs text-zinc-400">{hint}</div>}
    </div>
  )
}

/** Questions per day: one bar a day, the date and count on hover. */
export function DayChart({ data, height = 'h-28' }) {
  const max = Math.max(1, ...data.map((d) => d.count))
  const total = data.reduce((n, d) => n + d.count, 0)
  return (
    <div>
      <div className={cx('flex items-end gap-[3px]', height)} role="img" aria-label={t('console.chart_label', { count: total })}>
        {data.map((d) => (
          <div key={d.date} className="group relative flex h-full flex-1 items-end">
            <div
              className={cx('w-full rounded-t-sm', d.count ? 'bg-brand-500 group-hover:bg-brand-600' : 'bg-zinc-100 dark:bg-zinc-800')}
              style={{ height: d.count ? `${Math.max(6, (d.count / max) * 100)}%` : '3px' }}
            />
            <div className="pointer-events-none absolute bottom-full left-1/2 z-10 mb-1 hidden -translate-x-1/2 whitespace-nowrap rounded bg-zinc-900 px-1.5 py-0.5 text-[0.7rem] text-white group-hover:block dark:bg-zinc-700">
              {new Date(d.date).toLocaleDateString(locale(), { day: 'numeric', month: 'short' })} · {d.count}
            </div>
          </div>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-[0.7rem] text-zinc-400">
        <span>{data[0] && new Date(data[0].date).toLocaleDateString(locale(), { day: 'numeric', month: 'short' })}</span>
        <span>{t('console.today')}</span>
      </div>
    </div>
  )
}

/** The documents most cited in the answers. */
export function TopDocuments({ items, empty }) {
  if (!items.length) return <p className="py-6 text-center text-sm text-zinc-500">{empty || t('stats.nothing')}</p>
  const max = Math.max(...items.map((d) => d.count))
  return (
    <ul className="space-y-2 text-sm">
      {items.map((d) => (
        <li key={d.name}>
          <div className="flex justify-between gap-2">
            <span className="truncate">{d.name}</span>
            <span className="tabular-nums text-zinc-500">{d.count}</span>
          </div>
          <div className="mt-1 h-1.5 rounded-full bg-zinc-100 dark:bg-zinc-800">
            <div className="h-full rounded-full bg-brand-500" style={{ width: `${(d.count / max) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  )
}
