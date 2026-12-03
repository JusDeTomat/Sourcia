import { useEffect, useState } from 'react'
import { CheckCircle2, FolderOpen, Lock, Monitor, Moon, Plug, Sparkles, Sun } from 'lucide-react'
import { getTheme, setTheme } from '../theme'
import { api } from '../api'
import CompanySection from '../components/CompanySection'
import { Button, cx, ErrorText, Field, Input, inputClass, Page, PageHeader, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'

// AI services offered: hosted in the EU or running on the computer.
const PRESETS = {
  none: { label: 'settings.preset_none', hint: 'settings.hint_none' },
  mistral: {
    label: 'settings.preset_mistral',
    url: 'https://api.mistral.ai/v1',
    model: 'mistral-small-latest',
    embedding: 'mistral-embed',
    key: true,
    hint: 'settings.hint_mistral',
  },
  scaleway: {
    label: 'settings.preset_scaleway',
    url: 'https://api.scaleway.ai/v1',
    model: 'mistral-small-3.2-24b-instruct-2506',
    embedding: 'bge-multilingual-gemma2',
    key: true,
    hint: 'settings.hint_scaleway',
  },
  ollama: {
    label: 'settings.preset_ollama',
    url: 'http://localhost:11434/v1',
    model: 'qwen2.5:7b',
    embedding: 'bge-m3',
    key: false,
    hint: 'settings.hint_ollama',
  },
  custom: { label: 'settings.preset_custom', key: true, hint: 'settings.hint_custom' },
}

const LANGUAGES = { en: 'English', fr: 'Français' }

function detect(s) {
  if (!s.llm_base_url) return 'none'
  // 127.0.0.1 and localhost are the same computer (the welcome assistant saves the former).
  const url = s.llm_base_url.replace('//127.0.0.1:', '//localhost:')
  for (const [id, p] of Object.entries(PRESETS)) if (p.url && url === p.url) return id
  return 'custom'
}

function Appearance() {
  const [theme, set] = useState(getTheme())
  const choices = [
    ['light', t('settings.theme_light'), Sun],
    ['dark', t('settings.theme_dark'), Moon],
    ['system', t('settings.theme_system'), Monitor],
  ]
  return (
    <section className="rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
      <h2 className="mb-3 text-sm font-semibold">{t('settings.appearance')}</h2>
      <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label={t('settings.theme')}>
        {choices.map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            role="radio"
            aria-checked={theme === id}
            onClick={() => {
              setTheme(id)
              set(id)
            }}
            className={cx(
              'flex flex-col items-center gap-1.5 rounded-lg border px-3 py-3 text-sm',
              theme === id ? 'border-brand-500 bg-brand-50/50 dark:bg-brand-700/20' : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-900',
            )}
          >
            <Icon className="size-4" aria-hidden />
            {label}
          </button>
        ))}
      </div>
    </section>
  )
}

function About({ info }) {
  return (
    <section className="rounded-xl border border-zinc-200 p-5 text-sm dark:border-zinc-800">
      <h2 className="mb-2 font-semibold">{t('settings.about')}</h2>
      <p className="text-zinc-500">{t('settings.about_text', { version: info.version })}</p>
      <p className="mt-2 break-all font-mono text-xs text-zinc-500">{info.data_dir}</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {!info.server && (
          <Button variant="secondary" onClick={() => api.post('/api/app/reveal-data')}>
            <FolderOpen className="size-4" /> {t('settings.show_data')}
          </Button>
        )}
        <Button
          variant="secondary"
          onClick={() => api.post('/api/settings/onboarding', { done: false }).then(() => window.location.reload())}
        >
          <Sparkles className="size-4" /> {t('settings.welcome_again')}
        </Button>
      </div>
    </section>
  )
}

export default function SettingsPage({ onSaved }) {
  const [form, setForm] = useState(null)
  const [preset, setPreset] = useState('none')
  const [apiKey, setApiKey] = useState('')
  const [savedUrl, setSavedUrl] = useState('')
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [error, setError] = useState('')
  const [tested, setTested] = useState(false)
  const [info, setInfo] = useState(null)
  const toast = useToast()

  useEffect(() => {
    api.get('/api/app').then(setInfo)
    api.get('/api/settings').then((s) => {
      setForm(s)
      setSavedUrl(s.llm_base_url)
      setPreset(detect(s))
    })
  }, [])

  if (!form) {
    return (
      <Page narrow>
        <Spinner />
      </Page>
    )
  }

  const p = PRESETS[preset]
  // The saved key is only kept for the service it was given for: another address needs its own.
  const hasKey = form.has_api_key && form.llm_base_url === savedUrl
  const set = (k) => (e) => {
    setForm({ ...form, [k]: e.target.value })
    setTested(false)
  }

  const choose = (id) => {
    setPreset(id)
    setTested(false)
    const next = PRESETS[id]
    if (id === 'none') setForm({ ...form, llm_base_url: '', embedding_model: '' })
    else if (next.url) setForm({ ...form, llm_base_url: next.url, llm_model: next.model, embedding_model: next.embedding })
    else setForm({ ...form, llm_base_url: '', llm_model: '', embedding_model: '' })
  }

  const save = async () => {
    if (preset !== 'none' && p.key !== false && !apiKey && !hasKey) {
      throw new Error(t('settings.key_required'))
    }
    const r = await api.put('/api/settings', {
      company_name: form.company_name,
      language: form.language,
      llm_base_url: preset === 'none' ? '' : form.llm_base_url,
      llm_model: form.llm_model,
      embedding_model: preset === 'none' ? '' : form.embedding_model,
      llm_api_key: apiKey ? apiKey : p.key === false ? '' : null,
    })
    setForm(r)
    setSavedUrl(r.llm_base_url)
    setApiKey('')
    onSaved(r)
    return r
  }

  const submit = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const r = await save()
      toast(r.reindexing ? t('settings.saved_reindexing') : t('settings.saved'))
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  const test = async () => {
    setTesting(true)
    setError('')
    try {
      await save()
      await api.post('/api/settings/test')
      setTested(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setTesting(false)
    }
  }

  return (
    <Page narrow>
      <PageHeader title={t('nav.settings')} />
      {form.locked && (
        <p className="mb-4 flex items-center gap-2 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-700 dark:bg-brand-700/20 dark:text-brand-100">
          <Lock className="size-4 shrink-0" aria-hidden /> {t('settings.locked')}
        </p>
      )}
      <form onSubmit={submit} className="space-y-4">
        {/* Settings imposed by the company console cannot be changed here. */}
        <fieldset disabled={form.locked} className="space-y-4 disabled:opacity-70">
        <section className="grid gap-4 rounded-xl border border-zinc-200 p-5 sm:grid-cols-2 dark:border-zinc-800">
          <Field label={t('settings.company')}>
            <Input value={form.company_name} onChange={set('company_name')} placeholder={t('settings.company_placeholder')} required maxLength={120} />
          </Field>
          <Field label={t('settings.language')} hint={t('settings.language_hint')}>
            <select className={inputClass} value={form.language} onChange={set('language')}>
              {Object.entries(LANGUAGES).map(([id, name]) => (
                <option key={id} value={id}>{name}</option>
              ))}
            </select>
          </Field>
        </section>

        <section className="space-y-4 rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
          <div>
            <h2 className="text-sm font-semibold">{t('settings.ai')}</h2>
            <p className="mt-1 text-sm text-zinc-500">{t('settings.ai_help')}</p>
          </div>

          <fieldset className="space-y-2">
            <legend className="sr-only">{t('settings.ai_service')}</legend>
            {Object.entries(PRESETS).map(([id, item]) => (
              <label
                key={id}
                className={cx(
                  'flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2.5 text-sm',
                  preset === id ? 'border-brand-500 bg-brand-50/50 dark:bg-brand-700/20' : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900',
                )}
              >
                <input type="radio" name="preset" checked={preset === id} onChange={() => choose(id)} className="accent-brand-700" />
                {t(item.label)}
              </label>
            ))}
          </fieldset>

          <p className="text-sm text-zinc-500">{t(p.hint)}</p>

          {preset !== 'none' && (
            <div className="space-y-4">
              {preset === 'custom' && (
                <Field label={t('settings.api_url')} hint={t('settings.api_url_hint')}>
                  <Input value={form.llm_base_url} onChange={set('llm_base_url')} placeholder="https://" required />
                </Field>
              )}
              {p.key !== false && (
                <Field label={t('settings.api_key')} hint={hasKey ? t('settings.api_key_saved') : t('settings.api_key_hint')}>
                  <Input
                    type="password"
                    autoComplete="off"
                    value={apiKey}
                    onChange={(e) => {
                      setApiKey(e.target.value)
                      setTested(false)
                    }}
                    placeholder={hasKey ? '••••••••••••' : ''}
                  />
                </Field>
              )}
              <details className="group" open={preset === 'custom'}>
                <summary className="cursor-pointer text-sm text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200">{t('settings.models')}</summary>
                <div className="mt-3 grid gap-4 sm:grid-cols-2">
                  <Field label={t('settings.answer_model')}>
                    <input className={inputClass} value={form.llm_model} onChange={set('llm_model')} required />
                  </Field>
                  <Field label={t('settings.embedding_model')} hint={t('settings.embedding_hint')}>
                    <input className={inputClass} value={form.embedding_model} onChange={set('embedding_model')} />
                  </Field>
                </div>
              </details>
            </div>
          )}
        </section>

        <ErrorText>{error}</ErrorText>
        {tested && (
          <p role="status" className="flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:bg-emerald-950">
            <CheckCircle2 className="size-4" /> {t('settings.connection_ok')}
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" loading={saving}>{t('settings.save')}</Button>
          {preset !== 'none' && (
            <Button type="button" variant="secondary" loading={testing} onClick={test}>
              <Plug className="size-4" /> {t('settings.test')}
            </Button>
          )}
        </div>
        </fieldset>
      </form>
      <div className="mt-4 space-y-4">
        {info && !info.server && (
          <CompanySection
            onChanged={() =>
              api.get('/api/settings').then((s) => {
                setForm(s)
                setPreset(detect(s))
                onSaved(s)
              })
            }
          />
        )}
        <Appearance />
        {info && <About info={info} />}
      </div>
    </Page>
  )
}
