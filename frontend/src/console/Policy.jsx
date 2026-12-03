/** Settings imposed on every enrolled app. */
import { useEffect, useState } from 'react'
import { Lock, Send } from 'lucide-react'
import { api } from '../api'
import { Button, cx, ErrorText, Field, formatDate, Input, inputClass, PageHeader, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'
import { Card } from './parts'
import { PRESETS } from '../components/aiPresets'

// The services an IT department picks from in one click (the fields stay editable).
const QUICK = ['ollama', 'mistral', 'scaleway']

export default function Policy({ overview, onChanged }) {
  const [form, setForm] = useState(null)
  const [apiKey, setApiKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const toast = useToast()
  useEffect(() => {
    api.get('/api/admin/policy').then(setForm)
  }, [])
  if (!form) return <Spinner />

  const set = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      setForm(await api.put('/api/admin/policy', { ...form, llm_api_key: apiKey ? apiKey : null }))
      setApiKey('')
      toast(t('admin.policy_saved'))
      onChanged()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }
  const { devices } = overview

  return (
    <>
      <PageHeader title={t('admin.policy')} subtitle={t('admin.policy_help')} />
      <div className="grid gap-6 lg:grid-cols-3">
        <form onSubmit={submit} className="space-y-6 lg:col-span-2">
          <Card>
            <label className="flex items-start gap-3">
              <input type="checkbox" checked={form.enabled} onChange={set('enabled')} className="mt-1 size-4" />
              <span>
                <span className="block font-medium">{t('admin.policy_enabled')}</span>
                <span className="text-sm text-zinc-500">{t('console.policy_enabled_help')}</span>
              </span>
            </label>
          </Card>
          <fieldset disabled={!form.enabled} className="space-y-6 disabled:opacity-50">
            <Card title={t('console.policy_company')}>
              <div className="grid gap-4 sm:grid-cols-2">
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
              </div>
            </Card>
            <Card title={t('console.policy_ai')} help={t('admin.url_hint')}>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="flex flex-wrap gap-2 sm:col-span-2">
                  {QUICK.map((id) => {
                    const p = PRESETS[id]
                    const on = form.llm_base_url === p.url
                    return (
                      <button
                        key={id}
                        type="button"
                        aria-pressed={on}
                        onClick={() => setForm({ ...form, llm_base_url: p.url, llm_model: p.model, embedding_model: p.embedding })}
                        className={cx(
                          'rounded-full border px-3 py-1 text-xs font-medium',
                          on ? 'border-brand-600 bg-brand-50 text-brand-700 dark:bg-brand-700/30 dark:text-brand-100' : 'border-zinc-300 hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800',
                        )}
                      >
                        {t(p.label)}
                      </button>
                    )
                  })}
                </div>
                <div className="sm:col-span-2">
                  <Field label={t('settings.api_url')}>
                    <Input value={form.llm_base_url} onChange={set('llm_base_url')} placeholder="http://localhost:11434/v1" />
                  </Field>
                </div>
                <Field label={t('settings.answer_model')}>
                  <Input value={form.llm_model} onChange={set('llm_model')} placeholder="qwen2.5:7b" />
                </Field>
                <Field label={t('settings.embedding_model')}>
                  <Input value={form.embedding_model} onChange={set('embedding_model')} placeholder="bge-m3" />
                </Field>
                <div className="sm:col-span-2">
                  <Field label={t('settings.api_key')} hint={form.has_api_key ? t('admin.key_kept') : t('admin.key_help')}>
                    <Input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} autoComplete="off" placeholder={form.has_api_key ? '••••••••' : ''} />
                  </Field>
                </div>
              </div>
            </Card>
            <Card>
              <label className="flex items-start gap-3">
                <input type="checkbox" checked={form.lock} onChange={set('lock')} className="mt-1 size-4" />
                <span>
                  <span className="flex items-center gap-1.5 font-medium"><Lock className="size-4" /> {t('admin.lock')}</span>
                  <span className="text-sm text-zinc-500">{t('admin.lock_help')}</span>
                </span>
              </label>
            </Card>
          </fieldset>
          <ErrorText>{error}</ErrorText>
          <div className="flex items-center gap-3">
            <Button type="submit" loading={saving}><Send className="size-4" /> {t('admin.policy_save')}</Button>
            {form.updated_at && <span className="text-xs text-zinc-400">{t('admin.policy_updated', { date: formatDate(form.updated_at, true) })}</span>}
          </div>
        </form>

        <Card title={t('console.policy_state')} className="self-start">
          <div className="text-3xl font-semibold tabular-nums">
            {devices.policy_applied}<span className="text-lg text-zinc-400"> / {devices.active}</span>
          </div>
          <p className="mt-1 text-sm text-zinc-500">{t('console.policy_state_help')}</p>
          <div className="mt-3 h-2 rounded-full bg-zinc-100 dark:bg-zinc-800">
            <div className={cx('h-full rounded-full', devices.policy_applied === devices.active ? 'bg-emerald-500' : 'bg-brand-500')} style={{ width: `${devices.active ? (devices.policy_applied / devices.active) * 100 : 0}%` }} />
          </div>
          <p className="mt-4 text-xs text-zinc-400">{t('console.policy_empty_fields')}</p>
        </Card>
      </div>
    </>
  )
}
