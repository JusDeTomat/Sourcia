/** Building blocks shared by the pages of the company console. */
import { cx } from '../components/ui'
import { locale, t } from '../i18n'

export const pct = (v) => (v == null ? '—' : v.toLocaleString(locale(), { style: 'percent' }))

export const go = (path) => {
  window.location.hash = path
}

export function Header({ title, subtitle, children }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-zinc-500">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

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

export function Card({ title, help, actions, children, className, padded = true }) {
  return (
    <section className={cx('rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900', className)}>
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 px-4 py-3 dark:border-zinc-800">
          <div>
            {title && <h2 className="text-sm font-medium">{title}</h2>}
            {help && <p className="mt-0.5 text-xs text-zinc-500">{help}</p>}
          </div>
          {actions}
        </div>
      )}
      <div className={padded ? 'p-4' : undefined}>{children}</div>
    </section>
  )
}

export function Empty({ children }) {
  return <p className="py-6 text-center text-sm text-zinc-500">{children}</p>
}

/** Questions per day: one bar per day, the count on hover. */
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

const STATUS = {
  online: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300',
  offline: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300',
  revoked: 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300',
  left: 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300',
}

export const statusOf = (d) => (d.left ? 'left' : d.revoked ? 'revoked' : d.online ? 'online' : 'offline')

export function Status({ device }) {
  const s = statusOf(device)
  return (
    <span className={cx('inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium', STATUS[s])}>
      <span className={cx('size-1.5 rounded-full', s === 'online' ? 'bg-emerald-500' : s === 'offline' ? 'bg-amber-500' : s === 'revoked' ? 'bg-red-500' : 'bg-zinc-400')} />
      {t(`admin.status_${s}`)}
    </span>
  )
}

export function UnansweredList({ items, showWho = true }) {
  if (!items.length) return <Empty>{t('stats.nothing')}</Empty>
  return (
    <ul className="max-h-96 space-y-2 overflow-y-auto">
      {items.map((u, i) => (
        <li key={i} className="rounded-lg bg-zinc-50 px-3 py-2 text-sm dark:bg-zinc-800/60">
          <div>{u.question}</div>
          <div className="mt-0.5 text-xs text-zinc-400">
            {[showWho && (u.user || u.device), new Date(u.date).toLocaleDateString(locale()), t(`stats.reason_${u.reason}`)].filter(Boolean).join(' · ')}
          </div>
        </li>
      ))}
    </ul>
  )
}

export function TopDocuments({ items }) {
  if (!items.length) return <Empty>{t('stats.nothing')}</Empty>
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
