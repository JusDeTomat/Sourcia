/** Enrollment codes: the address and code given to the team, and the codes already created. */
import { useCallback, useEffect, useState } from 'react'
import { Copy, KeyRound, Plus, X } from 'lucide-react'
import { api } from '../api'
import { Button, cx, Field, formatDate, Input, inputClass, PageHeader, useToast } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty } from './parts'

function Copyable({ label, value, large }) {
  const toast = useToast()
  return (
    <div>
      <div className="mb-1 text-xs text-zinc-500">{label}</div>
      <div className="flex items-center gap-2">
        <code className={cx('flex-1 rounded-lg bg-zinc-100 px-3 py-2 font-mono dark:bg-zinc-800', large ? 'text-lg tracking-widest' : 'text-sm')}>{value}</code>
        <Button variant="secondary" className="px-2.5" aria-label={t('admin.copy')} onClick={() => navigator.clipboard?.writeText(value).then(() => toast(t('admin.copied')))}>
          <Copy className="size-4" />
        </Button>
      </div>
    </div>
  )
}

export default function Enroll({ embedded = false }) {
  const [codes, setCodes] = useState([])
  const [created, setCreated] = useState(null)
  const [label, setLabel] = useState('')
  const [days, setDays] = useState(7)
  const load = useCallback(() => api.get('/api/admin/codes').then(setCodes), [])
  useEffect(() => {
    load()
  }, [load])

  const create = async (e) => {
    e.preventDefault()
    setCreated(await api.post('/api/admin/codes', { label, days: Number(days) }))
    setLabel('')
    load()
  }

  return (
    <>
      {embedded ? (
        <PageHeader title={t('deploy.codes_title')} subtitle={t('deploy.codes_help')} />
      ) : (
        <PageHeader title={t('admin.enroll')} subtitle={t('admin.enroll_help')} />
      )}
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Card title={t('admin.code_create')}>
            <form onSubmit={create} className="flex flex-wrap items-end gap-3">
              <div className="min-w-48 flex-1">
                <Field label={t('admin.code_label')}>
                  <Input value={label} onChange={(e) => setLabel(e.target.value)} placeholder={t('admin.code_label_placeholder')} maxLength={120} />
                </Field>
              </div>
              <Field label={t('admin.code_days')}>
                <select className={inputClass} value={days} onChange={(e) => setDays(e.target.value)}>
                  {[1, 7, 30, 90].map((d) => <option key={d} value={d}>{t('admin.days', { count: d })}</option>)}
                </select>
              </Field>
              <Button type="submit"><Plus className="size-4" /> {t('admin.code_create')}</Button>
            </form>
            {created && (
              <div className="mt-4 space-y-3 rounded-xl border border-brand-100 bg-brand-50/50 p-4 dark:border-brand-700/50 dark:bg-brand-700/10">
                <p className="text-sm font-medium">{t('admin.code_created')}</p>
                <Copyable label={t('company.console')} value={created.console_url} />
                <Copyable label={t('company.code')} value={created.code} large />
              </div>
            )}
          </Card>

          <Card title={t('console.codes')} padded={false}>
            {codes.length ? (
              <ul className="divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
                {codes.map((c) => (
                  <li key={c.id} className="flex items-center gap-3 px-4 py-3">
                    <KeyRound className={cx('size-4 shrink-0', c.active ? 'text-brand-600' : 'text-zinc-300')} aria-hidden />
                    <div className="min-w-0 flex-1">
                      <div className="truncate font-medium">{c.label || t('console.code_no_label')}</div>
                      <div className="text-xs text-zinc-500">
                        <span className="font-mono">…{c.hint}</span> · {t('admin.code_uses', { count: c.uses })} ·{' '}
                        {c.active ? t('admin.code_until', { date: formatDate(c.expires_at) }) : t('admin.code_inactive')}
                      </div>
                    </div>
                    {c.active && (
                      <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => api.del(`/api/admin/codes/${c.id}`).then(load)}>
                        <X className="size-3.5" /> {t('admin.code_revoke')}
                      </Button>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>{t('console.no_codes')}</Empty>
            )}
          </Card>
        </div>

        <Card title={t('console.how_title')} className="lg:col-span-2 self-start">
          <ol className="space-y-4 text-sm">
            {[1, 2, 3, 4].map((n) => (
              <li key={n} className="flex gap-3">
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-700 text-xs font-semibold text-white">{n}</span>
                <span className="pt-0.5 text-zinc-600 dark:text-zinc-300">{t(`console.how_${n}`)}</span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </>
  )
}
