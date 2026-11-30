import { useEffect, useState } from 'react'
import { CheckCircle2, FolderOpen, Monitor, Moon, Plug, Sun } from 'lucide-react'
import { getTheme, setTheme } from '../theme'
import { api } from '../api'
import { Button, cx, ErrorText, Field, Input, inputClass, Page, PageHeader, Spinner, useToast } from '../components/ui'

// Services d'IA proposés : hébergés dans l'UE ou exécutés sur l'ordinateur.
const PRESETS = {
  none: { label: 'Aucun — mode recherche', hint: 'L’assistant affiche les passages pertinents de vos documents, sans IA générative. Rien ne sort de l’ordinateur.' },
  mistral: {
    label: 'Mistral AI (France)',
    url: 'https://api.mistral.ai/v1',
    model: 'mistral-small-latest',
    embedding: 'mistral-embed',
    key: true,
    hint: 'Créez une clé sur console.mistral.ai. Données traitées en Europe.',
  },
  scaleway: {
    label: 'Scaleway Generative APIs (Paris)',
    url: 'https://api.scaleway.ai/v1',
    model: 'mistral-small-3.2-24b-instruct-2506',
    embedding: 'bge-multilingual-gemma2',
    key: true,
    hint: 'Créez une clé dans la console Scaleway. Vérifiez les noms de modèles disponibles dans votre console.',
  },
  ollama: {
    label: 'Ollama (sur cet ordinateur)',
    url: 'http://localhost:11434/v1',
    model: 'mistral-small3.2',
    embedding: 'bge-m3',
    key: false,
    hint: 'Installez Ollama puis téléchargez les modèles (ollama pull mistral-small3.2 et ollama pull bge-m3). Aucune donnée ne quitte l’ordinateur.',
  },
  custom: { label: 'Autre service compatible OpenAI', key: true, hint: 'Indiquez l’adresse de l’API, le modèle et la clé fournis par votre prestataire.' },
}

function detect(s) {
  if (!s.llm_base_url) return 'none'
  for (const [id, p] of Object.entries(PRESETS)) if (p.url && s.llm_base_url === p.url) return id
  return 'custom'
}

function Appearance() {
  const [theme, set] = useState(getTheme())
  const choices = [
    ['light', 'Clair', Sun],
    ['dark', 'Sombre', Moon],
    ['system', 'Comme le système', Monitor],
  ]
  return (
    <section className="rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
      <h2 className="mb-3 text-sm font-semibold">Apparence</h2>
      <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Thème">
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
      <h2 className="mb-2 font-semibold">À propos</h2>
      <p className="text-zinc-500">DocPME {info.version} — vos documents, l’index et l’historique restent sur cet ordinateur.</p>
      <p className="mt-2 break-all font-mono text-xs text-zinc-500">{info.data_dir}</p>
      <Button variant="secondary" className="mt-3" onClick={() => api.post('/api/app/reveal-data')}>
        <FolderOpen className="size-4" /> Afficher le dossier des données
      </Button>
    </section>
  )
}

export default function SettingsPage({ onSaved }) {
  const [form, setForm] = useState(null)
  const [preset, setPreset] = useState('none')
  const [apiKey, setApiKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [testing, setTesting] = useState(false)
  const [error, setError] = useState('')
  const [tested, setTested] = useState(false)
  const toast = useToast()

  const [info, setInfo] = useState(null)
  useEffect(() => {
    api.get('/api/app').then(setInfo)
    api.get('/api/settings').then((s) => {
      setForm(s)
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
    if (preset !== 'none' && p.key !== false && !apiKey && !form.has_api_key) {
      throw new Error('Saisissez la clé API fournie par le service.')
    }
    const r = await api.put('/api/settings', {
      company_name: form.company_name,
      llm_base_url: preset === 'none' ? '' : form.llm_base_url,
      llm_model: form.llm_model,
      embedding_model: preset === 'none' ? '' : form.embedding_model,
      llm_api_key: apiKey ? apiKey : p.key === false ? '' : null,
    })
    setForm(r)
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
      toast(r.reindexing ? 'Réglages enregistrés. Vos documents sont en cours de réindexation.' : 'Réglages enregistrés.')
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
      <PageHeader title="Réglages" />
      <form onSubmit={submit} className="space-y-4">
        <section className="rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
          <Field label="Nom de l’entreprise">
            <Input value={form.company_name} onChange={set('company_name')} required maxLength={120} />
          </Field>
        </section>

        <section className="space-y-4 rounded-xl border border-zinc-200 p-5 dark:border-zinc-800">
          <div>
            <h2 className="text-sm font-semibold">Intelligence artificielle</h2>
            <p className="mt-1 text-sm text-zinc-500">Le service qui rédige les réponses à partir des passages trouvés dans vos documents.</p>
          </div>

          <fieldset className="space-y-2">
            <legend className="sr-only">Service d’IA</legend>
            {Object.entries(PRESETS).map(([id, item]) => (
              <label
                key={id}
                className={cx(
                  'flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2.5 text-sm',
                  preset === id ? 'border-brand-500 bg-brand-50/50 dark:bg-brand-700/20' : 'border-zinc-200 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900',
                )}
              >
                <input type="radio" name="preset" checked={preset === id} onChange={() => choose(id)} className="accent-brand-700" />
                {item.label}
              </label>
            ))}
          </fieldset>

          <p className="text-sm text-zinc-500">{p.hint}</p>

          {preset !== 'none' && (
            <div className="space-y-4">
              {preset === 'custom' && (
                <Field label="Adresse de l’API" hint="Par exemple https://api.exemple.eu/v1">
                  <Input value={form.llm_base_url} onChange={set('llm_base_url')} placeholder="https://" required />
                </Field>
              )}
              {p.key !== false && (
                <Field label="Clé API" hint={form.has_api_key ? 'Une clé est enregistrée. Laissez vide pour la conserver.' : 'Stockée chiffrée sur cet ordinateur.'}>
                  <Input
                    type="password"
                    autoComplete="off"
                    value={apiKey}
                    onChange={(e) => {
                      setApiKey(e.target.value)
                      setTested(false)
                    }}
                    placeholder={form.has_api_key ? '••••••••••••' : ''}
                  />
                </Field>
              )}
              <details className="group" open={preset === 'custom'}>
                <summary className="cursor-pointer text-sm text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200">Modèles</summary>
                <div className="mt-3 grid gap-4 sm:grid-cols-2">
                  <Field label="Modèle de réponse">
                    <input className={inputClass} value={form.llm_model} onChange={set('llm_model')} required />
                  </Field>
                  <Field label="Modèle d’embeddings" hint="Facultatif : recherche par le sens.">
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
            <CheckCircle2 className="size-4" /> Connexion réussie, l’IA est prête.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button type="submit" loading={saving}>Enregistrer</Button>
          {preset !== 'none' && (
            <Button type="button" variant="secondary" loading={testing} onClick={test}>
              <Plug className="size-4" /> Tester la connexion
            </Button>
          )}
        </div>
      </form>
      <div className="mt-4 space-y-4">
        <Appearance />
        {info && <About info={info} />}
      </div>
    </Page>
  )
}
