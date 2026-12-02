/** Settings → Company: enroll this app in the company console, see its state, leave it. */
import { useEffect, useState } from 'react'
import { Building2, CheckCircle2, RefreshCw, ShieldAlert } from 'lucide-react'
import { api } from '../api'
import { formatDate, Button, ErrorText, Field, Input, useToast } from './ui'
import { openCompanyFile } from './Welcome'
import { t } from '../i18n'

export default function CompanySection({ onChanged }) {
  const [state, setState] = useState(null)
  const [form, setForm] = useState({ console: '', code: '', user: '' })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const toast = useToast()

  useEffect(() => {
    api.get('/api/managed').then(setState).catch(() => {})
  }, [])

  const run = async (fn) => {
    setBusy(true)
    setError('')
    try {
      const s = await fn()
      setState(s)
      onChanged?.()
      return s
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!state) return null
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  return (
    <section className="rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
      <h2 className="mb-1 flex items-center gap-2 font-medium">
        <Building2 className="size-4" aria-hidden /> {t('company.title')}
      </h2>
      {!state.managed ? (
        <form
          className="mt-3 space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            run(() => api.post('/api/managed/enroll', form)).then((s) => s && toast(t('company.enrolled')))
          }}
        >
          <p className="text-sm text-zinc-500">{t('company.help')}</p>
          <Button
            type="button"
            variant="secondary"
            onClick={() => openCompanyFile().then((ok) => ok && window.location.reload()).catch((e) => setError(e.message))}
          >
            {t('company.open_file')}
          </Button>
          <p className="text-xs text-zinc-400">{t('company.or_code')}</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={t('company.console')}>
              <Input required value={form.console} onChange={set('console')} placeholder="http://nas.local:8000" />
            </Field>
            <Field label={t('company.code')}>
              <Input required value={form.code} onChange={set('code')} placeholder="4F2A-9C1B-07DE" className="font-mono uppercase" />
            </Field>
          </div>
          <Field label={t('company.user')} hint={t('company.user_hint')}>
            <Input value={form.user} onChange={set('user')} maxLength={120} />
          </Field>
          <ErrorText>{error}</ErrorText>
          <Button type="submit" loading={busy}>{t('company.enroll')}</Button>
        </form>
      ) : (
        <div className="mt-3 space-y-3 text-sm">
          {state.revoked ? (
            <p className="flex items-center gap-2 rounded-lg bg-red-50 px-3 py-2 text-red-700 dark:bg-red-950 dark:text-red-300">
              <ShieldAlert className="size-4 shrink-0" /> {t('company.revoked')}
            </p>
          ) : (
            <p className="flex items-center gap-2 text-emerald-700 dark:text-emerald-400">
              <CheckCircle2 className="size-4 shrink-0" /> {t('company.managed', { console: state.console })}
            </p>
          )}
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-zinc-600 dark:text-zinc-400">
            {state.account ? (
              <><dt>{t('company.account')}</dt><dd>{state.account.name} · {state.account.email}</dd></>
            ) : (
              state.user && (<><dt>{t('company.user')}</dt><dd>{state.user}</dd></>)
            )}
            <dt>{t('company.last_report')}</dt>
            <dd>{state.last_report ? formatDate(state.last_report, true) : '—'}</dd>
            <dt>{t('company.imposed')}</dt>
            <dd>{state.policy ? (state.locked ? t('company.imposed_locked') : t('company.imposed_free')) : t('company.imposed_none')}</dd>
          </dl>
          {state.last_error && <p className="text-amber-700 dark:text-amber-400">{state.last_error}</p>}
          <ErrorText>{error}</ErrorText>
          <div className="flex flex-wrap gap-2">
            {!state.revoked && (
              <Button variant="secondary" loading={busy} onClick={() => run(() => api.post('/api/managed/sync'))}>
                <RefreshCw className="size-4" /> {t('company.sync')}
              </Button>
            )}
            <Button variant="danger" disabled={busy} onClick={() => window.confirm(t('company.leave_confirm')) && run(() => api.del('/api/managed'))}>
              {t('company.leave')}
            </Button>
          </div>
        </div>
      )}
    </section>
  )
}
