/** Building blocks shared by the pages of the company console. */
import { cx } from '../components/ui'
import { locale, t } from '../i18n'

export const go = (path) => {
  window.location.hash = path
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

