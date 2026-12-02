/** Company console (server mode, administrator link): fleet of desktop apps, imposed settings, enrollment
 *  codes and the statistics of the whole company. */
import { useCallback, useEffect, useState } from 'react'
import { Ban, Check, Copy, KeyRound, Lock, Monitor, Plus, Trash2, X } from 'lucide-react'
import { api } from '../api'
import { Button, cx, ErrorText, Field, formatDate, Input, inputClass, Page, PageHeader, Spinner, useToast } from '../components/ui'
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

function Section({ title, help, children, actions }) {
  return (
    <section className="rounded-xl border border-zinc-200 dark:border-zinc-800">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-100 px-4 py-3 dark:border-zinc-800">
        <div>
          <h2 className="text-sm font-medium">{title}</h2>
          {help && <p className="mt-0.5 text-xs text-zinc-500">{help}</p>}
        </div>
        {actions}
      </div>
      {children}
    </section>
  )
}

function Status({ device }) {
  const [label, cls] = device.left
    ? ['admin.status_left', 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300']
    : device.revoked
      ? ['admin.status_revoked', 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300']
      : device.online
        ? ['admin.status_online', 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300']
        : ['admin.status_offline', 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300']
  return <span className={cx('rounded-full px-2 py-0.5 text-xs font-medium', cls)}>{t(label)}</span>
}

function Devices({ devices, onChanged }) {
  const toast = useToast()
  const act = async (fn) => {
    try {
      await fn()
      onChanged()
    } catch (e) {
      toast(e.message, 'error')
    }
  }
  if (!devices.length) return <p className="px-4 py-6 text-center text-sm text-zinc-500">{t('admin.no_devices')}</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-zinc-500">
          <tr>
            <th className="px-4 py-2 font-medium">{t('admin.col_app')}</th>
            <th className="px-4 py-2 font-medium">{t('admin.col_status')}</th>
            <th className="hidden px-4 py-2 font-medium md:table-cell">{t('admin.col_documents')}</th>
            <th className="hidden px-4 py-2 font-medium lg:table-cell">{t('admin.col_ai')}</th>
            <th className="hidden px-4 py-2 font-medium md:table-cell">{t('admin.col_version')}</th>
            <th className="w-20 px-2 py-2"><span className="sr-only">{t('palette.actions')}</span></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
          {devices.map((d) => (
            <tr key={d.id} className={d.revoked ? 'opacity-60' : undefined}>
              <td className="px-4 py-3">
                <div className="flex items-center gap-2 font-medium"><Monitor className="size-4 text-zinc-400" aria-hidden /> {d.name}</div>
                <div className="text-xs text-zinc-500">{[d.user, d.platform].filter(Boolean).join(' · ')}</div>
              </td>
              <td className="px-4 py-3">
                <Status device={d} />
                <div className="mt-1 text-xs text-zinc-400">{d.last_seen ? formatDate(d.last_seen, true) : t('time.never')}</div>
                {d.errors.map((e) => <div key={e} className="text-xs text-red-600">{e}</div>)}
              </td>
              <td className="hidden px-4 py-3 tabular-nums md:table-cell">
                {d.documents.ready ?? '—'} / {d.documents.all ?? '—'}
                {d.documents.folders != null && <div className="text-xs text-zinc-400">{t('admin.folders', { count: d.documents.folders })}</div>}
              </td>
              <td className="hidden px-4 py-3 lg:table-cell">
                {d.ai.model || <span className="text-zinc-400">{t('admin.search_mode')}</span>}
                {!d.revoked && (
                  <div className={cx('text-xs', d.policy_applied ? 'text-emerald-700 dark:text-emerald-400' : 'text-zinc-400')}>
                    {d.policy_applied ? t('admin.policy_applied') : t('admin.policy_pending')}
                  </div>
                )}
              </td>
              <td className="hidden px-4 py-3 md:table-cell">
                {d.version || '—'}
                {d.outdated && <div className="text-xs text-amber-700 dark:text-amber-400">{t('admin.outdated')}</div>}
              </td>
              <td className="px-2 py-3 text-right">
                {!d.revoked ? (
                  <Button
                    variant="danger"
                    className="px-2 py-1 text-xs"
                    onClick={() => window.confirm(t('admin.revoke_confirm', { name: d.name })) && act(() => api.post(`/api/admin/devices/${d.id}/revoke`))}
                  >
                    <Ban className="size-3.5" /> {t('admin.revoke')}
                  </Button>
                ) : (
                  <button
                    className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-red-600 dark:hover:bg-zinc-800"
                    aria-label={t('admin.forget', { name: d.name })}
                    title={t('admin.forget', { name: d.name })}
                    onClick={() => act(() => api.del(`/api/admin/devices/${d.id}`))}
                  >
                    <Trash2 className="size-4" />
                  </button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Policy() {
  const [form, setForm] = useState(null)
  const [apiKey, setApiKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const toast = useToast()
  useEffect(() => {
    api.get('/api/admin/policy').then(setForm)
  }, [])
  if (!form) return <div className="p-4"><Spinner /></div>
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      setForm(await api.put('/api/admin/policy', { ...form, llm_api_key: apiKey ? apiKey : null }))
      setApiKey('')
      toast(t('admin.policy_saved'))
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }
  return (
    <form onSubmit={submit} className="space-y-4 p-4">
      <label className="flex items-center gap-2 text-sm font-medium">
        <input type="checkbox" checked={form.enabled} onChange={set('enabled')} className="size-4" /> {t('admin.policy_enabled')}
      </label>
      <fieldset disabled={!form.enabled} className="grid gap-4 disabled:opacity-50 sm:grid-cols-2">
        <Field label={t('settings.company')}>
          <Input value={form.company_name} onChange={set('company_name')} maxLength={120} placeholder={t('admin.not_imposed')} />
        </Field>
        <Field label={t('settings.language')}>
          <select className={inputClass} value={form.language} onChange={set('language')}>
            <option value="">{t('admin.not_imposed')}</option>
            <option value="fr">Français</option>
            <option value="en">English</option>
          </select>
        </Field>
        <Field label={t('settings.api_url')} hint={t('admin.url_hint')}>
          <Input value={form.llm_base_url} onChange={set('llm_base_url')} placeholder="http://localhost:11434/v1" />
        </Field>
        <Field label={t('settings.answer_model')}>
          <Input value={form.llm_model} onChange={set('llm_model')} placeholder="qwen2.5:7b" />
        </Field>
        <Field label={t('settings.embedding_model')}>
          <Input value={form.embedding_model} onChange={set('embedding_model')} placeholder="bge-m3" />
        </Field>
        <Field label={t('settings.api_key')} hint={form.has_api_key ? t('admin.key_kept') : t('admin.key_help')}>
          <Input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} autoComplete="off" placeholder={form.has_api_key ? '••••••••' : ''} />
        </Field>
        <label className="flex items-start gap-2 text-sm sm:col-span-2">
          <input type="checkbox" checked={form.lock} onChange={set('lock')} className="mt-0.5 size-4" />
          <span>
            <span className="flex items-center gap-1.5 font-medium"><Lock className="size-3.5" /> {t('admin.lock')}</span>
            <span className="text-xs text-zinc-500">{t('admin.lock_help')}</span>
          </span>
        </label>
      </fieldset>
      <ErrorText>{error}</ErrorText>
      <div className="flex items-center gap-3">
        <Button type="submit" loading={saving}>{t('admin.policy_save')}</Button>
        {form.updated_at && <span className="text-xs text-zinc-400">{t('admin.policy_updated', { date: formatDate(form.updated_at, true) })}</span>}
      </div>
    </form>
  )
}

function Enrollment() {
  const [codes, setCodes] = useState([])
  const [created, setCreated] = useState(null)
  const [label, setLabel] = useState('')
  const [days, setDays] = useState(7)
  const toast = useToast()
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
  const copy = (text) => navigator.clipboard?.writeText(text).then(() => toast(t('admin.copied')))
  return (
    <div className="space-y-4 p-4">
      <form onSubmit={create} className="flex flex-wrap items-end gap-2">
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
        <div className="space-y-2 rounded-lg border border-brand-100 bg-brand-50/60 p-4 text-sm dark:border-brand-700/50 dark:bg-brand-700/20">
          <p className="font-medium">{t('admin.code_created')}</p>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-zinc-500">{t('company.console')} :</span>
            <code className="rounded bg-white px-2 py-1 font-mono dark:bg-zinc-900">{created.console_url}</code>
            <button onClick={() => copy(created.console_url)} aria-label={t('admin.copy')}><Copy className="size-4 text-zinc-400" /></button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-zinc-500">{t('company.code')} :</span>
            <code className="rounded bg-white px-2 py-1 font-mono text-base tracking-wider dark:bg-zinc-900">{created.code}</code>
            <button onClick={() => copy(created.code)} aria-label={t('admin.copy')}><Copy className="size-4 text-zinc-400" /></button>
          </div>
          <p className="text-xs text-zinc-500">{t('admin.code_instructions', { count: created.days })}</p>
        </div>
      )}
      {codes.length > 0 && (
        <ul className="divide-y divide-zinc-100 text-sm dark:divide-zinc-800">
          {codes.map((c) => (
            <li key={c.id} className="flex items-center gap-3 py-2">
              <KeyRound className={cx('size-4', c.active ? 'text-brand-600' : 'text-zinc-300')} aria-hidden />
              <span className="font-mono text-zinc-500">…{c.hint}</span>
              <span className="flex-1 truncate">{c.label || '—'}</span>
              <span className="text-xs text-zinc-500">{t('admin.code_uses', { count: c.uses })}</span>
              <span className="text-xs text-zinc-400">{c.active ? t('admin.code_until', { date: formatDate(c.expires_at) }) : t('admin.code_inactive')}</span>
              {c.active && (
                <button className="rounded p-1 text-zinc-400 hover:text-red-600" aria-label={t('admin.code_revoke')} title={t('admin.code_revoke')} onClick={() => api.del(`/api/admin/codes/${c.id}`).then(load)}>
                  <X className="size-4" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function CompanyStats({ stats }) {
  return (
    <div className="grid gap-4 p-4 lg:grid-cols-2">
      <div>
        <h3 className="mb-2 text-sm font-medium">{t('admin.unanswered')}</h3>
        {stats.unanswered.length ? (
          <ul className="max-h-72 space-y-2 overflow-y-auto text-sm">
            {stats.unanswered.map((u, i) => (
              <li key={i} className="rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-900">
                <div>{u.question}</div>
                <div className="text-xs text-zinc-400">{[u.user || u.device, formatDate(u.date)].join(' · ')}</div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-zinc-500">{t('stats.nothing')}</p>
        )}
      </div>
      <div>
        <h3 className="mb-2 text-sm font-medium">{t('stats.top_documents')}</h3>
        {stats.top_documents.length ? (
          <ul className="space-y-1 text-sm">
            {stats.top_documents.map((d) => (
              <li key={d.name} className="flex justify-between gap-2"><span className="truncate">{d.name}</span><span className="tabular-nums text-zinc-500">{d.count}</span></li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-zinc-500">{t('stats.nothing')}</p>
        )}
      </div>
    </div>
  )
}

export default function AdminPage() {
  const [devices, setDevices] = useState(null)
  const [stats, setStats] = useState(null)
  const load = useCallback(() => {
    api.get('/api/admin/devices').then(setDevices)
    api.get('/api/admin/stats').then(setStats)
  }, [])
  useEffect(() => {
    load()
    const timer = setInterval(load, 30000)
    return () => clearInterval(timer)
  }, [load])

  if (!devices || !stats) {
    return (
      <Page>
        <Spinner />
      </Page>
    )
  }
  const active = devices.filter((d) => !d.revoked)
  return (
    <Page>
      <PageHeader title={t('admin.title')} subtitle={t('admin.subtitle')} />
      <div className="space-y-6">
        <div className="grid gap-3 sm:grid-cols-4">
          <Tile label={t('admin.tile_apps')} value={active.length} hint={t('admin.tile_online', { count: active.filter((d) => d.online).length })} />
          <Tile label={t('admin.tile_questions')} value={stats.questions} hint={t('admin.tile_30_days')} />
          <Tile label={t('stats.answered')} value={pct(stats.answered_rate)} hint={stats.satisfaction == null ? null : t('admin.tile_useful', { value: pct(stats.satisfaction) })} />
          <Tile label={t('nav.documents')} value={stats.documents} hint={t('admin.tile_on_computers')} />
        </div>
        <Section title={t('admin.devices')} help={t('admin.devices_help')}>
          <Devices devices={devices} onChanged={load} />
        </Section>
        <Section title={t('admin.enroll')} help={t('admin.enroll_help')}>
          <Enrollment />
        </Section>
        <Section title={t('admin.policy')} help={t('admin.policy_help')}>
          <Policy />
        </Section>
        <Section title={t('admin.company_stats')} help={t('admin.company_stats_help')}>
          <CompanyStats stats={stats} />
        </Section>
        <p className="flex items-center gap-1.5 text-xs text-zinc-400"><Check className="size-3.5" /> {t('admin.privacy')}</p>
      </div>
    </Page>
  )
}
