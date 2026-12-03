/** The people with an account: their computers, resetting a password, and deactivating someone who left. */
import { useCallback, useEffect, useState } from 'react'
import { KeyRound, Monitor, Search, UserCheck, UserX } from 'lucide-react'
import { api } from '../api'
import { Button, cx, formatDate, inputClass, PageHeader, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty, go } from './parts'

export default function People() {
  const [people, setPeople] = useState(null)
  const [query, setQuery] = useState('')
  const toast = useToast()
  const load = useCallback(() => api.get('/api/admin/accounts').then(setPeople), [])
  useEffect(() => {
    load()
  }, [load])
  if (!people) return <Spinner />

  const act = async (p, action) => {
    if (['disable', 'reset'].includes(action) && !window.confirm(t(`people.${action}_confirm`, { name: p.name, email: p.email }))) return
    try {
      await api.post(`/api/admin/accounts/${p.id}/${action}`)
      toast(t(`people.done_${action}`, { name: p.name }))
      load()
    } catch (e) {
      toast(e.message, 'error')
    }
  }
  const q = query.trim().toLowerCase()
  const shown = people.filter((p) => !q || `${p.name} ${p.email}`.toLowerCase().includes(q))

  return (
    <>
      <PageHeader title={t('people.title')} subtitle={t('people.subtitle')}>
        <div className="relative w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-400" aria-hidden />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t('people.search')} aria-label={t('people.search')} className={cx(inputClass, 'pl-9')} />
        </div>
      </PageHeader>
      <Card padded={false}>
        {shown.length ? (
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
            {shown.map((p) => (
              <li key={p.id} className={cx('flex items-start gap-4 px-4 py-3', p.disabled && 'opacity-60')}>
                <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-50 text-sm font-semibold text-brand-700 dark:bg-brand-700/30 dark:text-brand-100">
                  {p.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase()}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="font-medium">
                    {p.name}
                    {p.reset && !p.disabled && <span className="ml-2 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700 dark:bg-amber-950 dark:text-amber-300">{t('people.reset_pending')}</span>}
                    {p.disabled && <span className="ml-2 rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-700 dark:bg-red-950 dark:text-red-300">{t('people.disabled')}</span>}
                  </div>
                  <div className="truncate text-xs text-zinc-500">
                    {p.email} ·{' '}
                    {p.last_seen ? t('people.last_seen', { date: formatDate(p.last_seen, true) }) : t('people.created', { date: formatDate(p.created_at) })}
                  </div>
                  {p.devices.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {p.devices.map((d) => (
                        <button
                          key={d.id}
                          onClick={() => go(`/admin/apps/${d.id}`)}
                          className="flex items-center gap-1.5 rounded-full bg-zinc-100 px-2.5 py-1 text-xs hover:bg-zinc-200 dark:bg-zinc-800 dark:hover:bg-zinc-700"
                          title={t('people.open_device')}
                        >
                          <span className={cx('size-1.5 rounded-full', d.revoked ? 'bg-red-500' : d.online ? 'bg-emerald-500' : 'bg-amber-500')} />
                          <Monitor className="size-3" aria-hidden /> {d.name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <div className="flex shrink-0 gap-1.5">
                  {p.disabled ? (
                    <Button variant="secondary" className="px-2.5 py-1 text-xs" onClick={() => act(p, 'enable')}>
                      <UserCheck className="size-3.5" /> {t('people.enable')}
                    </Button>
                  ) : (
                    <>
                      {!p.reset && (
                        <Button variant="secondary" className="px-2.5 py-1 text-xs" onClick={() => act(p, 'reset')}>
                          <KeyRound className="size-3.5" /> {t('people.reset')}
                        </Button>
                      )}
                      <Button variant="danger" className="px-2.5 py-1 text-xs" onClick={() => act(p, 'disable')}>
                        <UserX className="size-3.5" /> {t('people.disable')}
                      </Button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <Empty>{people.length ? t('documents.no_match') : t('people.none')}</Empty>
        )}
      </Card>
    </>
  )
}
