/** First launch on a company computer: create one's account (company e-mail) or sign in. The company's
 *  settings are applied at once. */
import { useState } from 'react'
import { Building2, Eye, EyeOff } from 'lucide-react'
import { api } from '../api'
import { t } from '../i18n'
import { Button, cx, ErrorText, Field, Input } from './ui'

export default function AccountScreen({ provisioning, onDone }) {
  const [mode, setMode] = useState('signup')
  const [form, setForm] = useState({ name: '', email: '', password: '', confirm: '' })
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const domains = provisioning.domains || []
  const company = provisioning.company || t('account.your_company')

  const submit = async (e) => {
    e.preventDefault()
    setError('')
    if (mode === 'signup' && form.password !== form.confirm) return setError(t('account.mismatch'))
    setBusy(true)
    try {
      if (mode === 'signup') await api.post('/api/managed/signup', { name: form.name, email: form.email, password: form.password })
      else await api.post('/api/managed/login', { email: form.email, password: form.password })
      onDone()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const tab = (id) => (
    <button
      type="button"
      onClick={() => { setMode(id); setError('') }}
      aria-pressed={mode === id}
      className={cx('flex-1 rounded-md py-1.5 text-sm font-medium', mode === id ? 'bg-white shadow-sm dark:bg-zinc-700' : 'text-zinc-500')}
    >
      {t(`account.${id}`)}
    </button>
  )

  return (
    <div className="flex h-full items-center justify-center overflow-y-auto bg-zinc-50 p-4 dark:bg-zinc-950">
      <div className="w-full max-w-md">
        <div className="mb-6 flex flex-col items-center text-center">
          <div className="mb-3 flex size-12 items-center justify-center rounded-xl bg-brand-700 text-white">
            <Building2 className="size-6" aria-hidden />
          </div>
          <h1 className="text-xl font-semibold">{t('account.welcome', { company })}</h1>
          <p className="mt-1 text-sm text-zinc-500">{t('account.intro')}</p>
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/60">
          <div className="mb-5 flex gap-1 rounded-lg bg-zinc-100 p-1 dark:bg-zinc-800">
            {tab('signup')}
            {tab('login')}
          </div>
          <form onSubmit={submit} className="space-y-4">
            {mode === 'signup' && (
              <Field label={t('account.name')}>
                <Input autoFocus required value={form.name} onChange={set('name')} autoComplete="name" maxLength={120} />
              </Field>
            )}
            <Field label={t('account.email')} hint={domains.length ? t('account.domains', { domains: domains.map((d) => `@${d}`).join(', ') }) : null}>
              <Input
                required
                type="email"
                autoFocus={mode === 'login'}
                value={form.email}
                onChange={set('email')}
                autoComplete="email"
                placeholder={domains[0] ? `prenom.nom@${domains[0]}` : ''}
              />
            </Field>
            <Field label={t('account.password')} hint={mode === 'signup' ? t('account.password_hint') : null}>
              <div className="relative">
                <Input
                  required
                  type={show ? 'text' : 'password'}
                  value={form.password}
                  onChange={set('password')}
                  autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
                  minLength={mode === 'signup' ? 8 : undefined}
                  className="pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShow(!show)}
                  aria-label={show ? t('account.hide') : t('account.show')}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1 text-zinc-400 hover:text-zinc-700"
                >
                  {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </Field>
            {mode === 'signup' && (
              <Field label={t('account.confirm')}>
                <Input required type={show ? 'text' : 'password'} value={form.confirm} onChange={set('confirm')} autoComplete="new-password" />
              </Field>
            )}
            <ErrorText>{error}</ErrorText>
            <Button type="submit" loading={busy} className="w-full">
              {mode === 'signup' ? t('account.create') : t('account.sign_in')}
            </Button>
          </form>
        </div>
        <p className="mt-4 text-center text-xs text-zinc-400">{t('account.privacy', { company })}</p>
      </div>
    </div>
  )
}
