/** Welcome assistant, at the first start: company, documents, AI, first question. */
import { useCallback, useEffect, useState } from 'react'
import { Bot, Check, Cloud, FolderSync, Loader2, MessageSquare, RefreshCw, Upload } from 'lucide-react'
import { api } from '../api'
import { isMac, runCommand } from '../commands'
import { setLanguage, t } from '../i18n'
import { pickPaths, platform } from '../native'
import { Button, cx, Field, Input, inputClass, useToast } from './ui'

const STEPS = ['company', 'documents', 'ai', 'done']

/** The three steps announced on the first screen (the last screen, "ready", fills them all). */
function Steps({ step }) {
  const steps = STEPS.slice(0, -1)
  const current = step === 'done' ? steps.length : steps.indexOf(step)
  return (
    <ol className="mb-6 flex items-center gap-2" aria-label={t('welcome.progress')}>
      {steps.map((s, i) => (
        <li key={s} className={cx('h-1.5 flex-1 rounded-full', i <= current ? 'bg-brand-600' : 'bg-zinc-200 dark:bg-zinc-800')}>
          <span className="sr-only">{t(`welcome.step_${s}`)}</span>
        </li>
      ))}
    </ol>
  )
}

function Choice({ icon: Icon, title, text, children }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
      <div className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700 dark:bg-brand-700/30 dark:text-brand-100">
        <Icon className="size-5" aria-hidden />
      </div>
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium">{title}</div>
        {text && <p className="mt-0.5 text-xs text-zinc-500">{text}</p>}
      </div>
      {children}
    </div>
  )
}

function Command({ children }) {
  return <code className="block rounded-lg bg-zinc-100 px-3 py-2 font-mono text-xs dark:bg-zinc-900">{children}</code>
}

/** "My company gave me a file": the configuration file of the IT department (account screen next). */
export async function openCompanyFile() {
  const [path] = await pickPaths(false)
  if (path) await api.post('/api/managed/provisioning', { path })
  return Boolean(path)
}

function CompanyStep({ settings, onNext, onCompanyFile }) {
  const toast = useToast()
  const [name, setName] = useState(settings.company_name || '')
  const [language, setLang] = useState(settings.language || 'en')
  const submit = async (e) => {
    e.preventDefault()
    const saved = await api.put('/api/settings', { ...settings, company_name: name.trim(), language, llm_api_key: null })
    setLanguage(saved.language)
    onNext(saved)
  }
  return (
    <form onSubmit={submit} className="space-y-4">
      <h1 className="text-xl font-semibold">{t('welcome.title')}</h1>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">{t('welcome.intro')}</p>
      <Field label={t('settings.company')}>
        <Input autoFocus required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder={t('welcome.company_placeholder')} />
      </Field>
      <Field label={t('settings.language')}>
        <select className={inputClass} value={language} onChange={(e) => setLang(e.target.value)}>
          <option value="fr">Français</option>
          <option value="en">English</option>
        </select>
      </Field>
      <div className="flex items-center justify-between gap-3">
        {!platform.server ? (
          <button
            type="button"
            className="text-left text-xs text-brand-700 hover:underline dark:text-brand-100"
            onClick={() => openCompanyFile().then((ok) => ok && onCompanyFile()).catch((e) => toast(e.message, 'error'))}
          >
            {t('welcome.company_file')}
          </button>
        ) : (
          <span />
        )}
        <Button type="submit" disabled={!name.trim()}>{t('welcome.next')}</Button>
      </div>
    </form>
  )
}

function DocumentsStep({ onNext }) {
  const [clouds, setClouds] = useState([])
  const [folders, setFolders] = useState([])
  const [imported, setImported] = useState(0)
  const [serverPath, setServerPath] = useState('/documents')
  const toast = useToast()
  const load = useCallback(() => {
    api.get('/api/folders/cloud').then(setClouds).catch(() => {})
    api.get('/api/folders').then(setFolders).catch(() => {})
  }, [])
  useEffect(load, [load])

  const follow = async (paths) => {
    for (const path of paths) {
      try {
        await api.post('/api/folders', { path })
      } catch (e) {
        toast(e.message, 'error')
      }
    }
    load()
  }
  const importFiles = async () => {
    const paths = await pickPaths(false)
    if (!paths.length) return
    const r = await api.post('/api/documents/import', { paths })
    setImported((n) => n + r.created.length + r.replaced.length)
  }

  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold">{t('welcome.documents_title')}</h1>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">{t('welcome.documents_intro')}</p>
      {platform.server ? (
        <Choice icon={FolderSync} title={t('documents.server_path_title')} text={t('documents.server_path_help')}>
          <div className="flex gap-2">
            <input className={cx(inputClass, 'w-40')} value={serverPath} onChange={(e) => setServerPath(e.target.value)} />
            <Button className="px-2.5 py-1.5 text-xs" onClick={() => follow([serverPath.trim()])}>{t('welcome.follow')}</Button>
          </div>
        </Choice>
      ) : (
        <>
          <Choice icon={FolderSync} title={t('documents.follow_folder')} text={t('welcome.folder_help')}>
            <Button className="px-2.5 py-1.5 text-xs" onClick={async () => follow(await pickPaths(true))}>{t('welcome.choose')}</Button>
          </Choice>
          {clouds.map((c) => (
            <Choice key={c.path} icon={Cloud} title={c.label} text={t('remote.on_computer')}>
              {c.synced ? (
                <span className="flex items-center gap-1 text-xs text-emerald-700 dark:text-emerald-400"><Check className="size-3.5" /> {t('remote.synced')}</span>
              ) : (
                <Button variant="secondary" className="px-2.5 py-1.5 text-xs" onClick={() => follow([c.path])}>{t('cloud.sync_all')}</Button>
              )}
            </Choice>
          ))}
          <Choice icon={Upload} title={t('documents.import_files')} text={imported ? t('welcome.imported', { count: imported }) : t('welcome.import_help')}>
            <Button variant="secondary" className="px-2.5 py-1.5 text-xs" onClick={() => importFiles().catch((e) => toast(e.message, 'error'))}>{t('welcome.choose')}</Button>
          </Choice>
        </>
      )}
      <p className="text-xs text-zinc-500">{t('welcome.online_clouds')}</p>
      {folders.length > 0 && (
        <p className="flex items-center gap-1.5 text-sm text-emerald-700 dark:text-emerald-400">
          <Check className="size-4" /> {t('welcome.followed', { count: folders.length, names: folders.map((f) => f.name).join(', ') })}
        </p>
      )}
      <div className="flex justify-end pt-2">
        <Button onClick={onNext}>{folders.length || imported ? t('welcome.next') : t('welcome.later')}</Button>
      </div>
    </div>
  )
}

function AiStep({ settings, onNext }) {
  const [ollama, setOllama] = useState(null)
  const [state, setState] = useState(null) // null, 'saving', 'ok', or an error message
  const check = useCallback(() => {
    setOllama(null)
    api.get('/api/settings/ollama').then(setOllama).catch(() => setOllama({ running: false }))
  }, [])
  useEffect(check, [check])

  const useOllama = async () => {
    setState('saving')
    try {
      await api.put('/api/settings', {
        ...settings,
        llm_base_url: ollama.base_url,
        llm_model: ollama.chat,
        embedding_model: ollama.embedding || '',
        llm_api_key: null,
      })
      await api.post('/api/settings/test')
      setState('ok')
    } catch (e) {
      setState(e.message)
    }
  }

  return (
    <div className="space-y-3">
      <h1 className="text-xl font-semibold">{t('welcome.ai_title')}</h1>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">{t('welcome.ai_intro')}</p>
      {!ollama ? (
        <p className="flex items-center gap-2 text-sm text-zinc-500"><Loader2 className="size-4 animate-spin" /> {t('welcome.ai_looking')}</p>
      ) : ollama.running && ollama.chat ? (
        <Choice
          icon={Bot}
          title={t('welcome.ai_found', { model: ollama.chat })}
          text={ollama.embedding ? t('welcome.ai_found_embedding', { model: ollama.embedding }) : t('welcome.ai_no_embedding', { model: ollama.suggested_embedding })}
        >
          {state === 'ok' ? (
            <span className="flex items-center gap-1 text-xs text-emerald-700 dark:text-emerald-400"><Check className="size-3.5" /> {t('welcome.ai_ready')}</span>
          ) : (
            <Button className="px-2.5 py-1.5 text-xs" loading={state === 'saving'} disabled={state === 'saving'} onClick={useOllama}>
              {t('welcome.ai_use')}
            </Button>
          )}
        </Choice>
      ) : (
        <div className="space-y-2 rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800">
          <p className="font-medium">{ollama.running ? t('welcome.ai_no_model') : t('welcome.ai_no_ollama')}</p>
          {!ollama.running && <Command>{isMac && !platform.server ? t('welcome.ai_install') : 'https://ollama.com/download'}</Command>}
          <Command>ollama pull {ollama.suggested_chat}</Command>
          <Command>ollama pull {ollama.suggested_embedding}</Command>
          <Button variant="secondary" className="px-2.5 py-1.5 text-xs" onClick={check}>
            <RefreshCw className="size-3.5" /> {t('welcome.ai_check')}
          </Button>
        </div>
      )}
      {state === 'saving' && <p className="text-xs text-zinc-500">{t('welcome.ai_loading')}</p>}
      {state && state !== 'saving' && state !== 'ok' && <p className="text-sm text-red-600">{state}</p>}
      <p className="text-xs text-zinc-500">{t('welcome.ai_without')}</p>
      <div className="flex justify-end pt-2">
        <Button onClick={onNext}>{state === 'ok' ? t('welcome.next') : t('welcome.later')}</Button>
      </div>
    </div>
  )
}

function DoneStep({ onFinish }) {
  const examples = [t('welcome.example_1'), t('welcome.example_2'), t('welcome.example_3')]
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t('welcome.done_title')}</h1>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">{t('welcome.done_intro')}</p>
      <ul className="space-y-2">
        {examples.map((q) => (
          <li key={q}>
            <button
              className="flex w-full items-center gap-2 rounded-lg border border-zinc-200 px-3 py-2 text-left text-sm hover:border-brand-500 hover:bg-brand-50/40 dark:border-zinc-800 dark:hover:bg-zinc-900"
              onClick={() => onFinish(q)}
            >
              <MessageSquare className="size-4 shrink-0 text-brand-600" aria-hidden /> {q}
            </button>
          </li>
        ))}
      </ul>
      <p className="text-xs text-zinc-500">{t('welcome.done_tips')}</p>
      <div className="flex justify-end">
        <Button onClick={() => onFinish(null)}>{t('welcome.start')}</Button>
      </div>
    </div>
  )
}

export default function Welcome({ onDone, onCompanyFile }) {
  const [step, setStep] = useState('company')
  const [settings, setSettings] = useState(null)
  useEffect(() => {
    api.get('/api/settings').then(setSettings).catch(() => {})
  }, [])

  const finish = async (question) => {
    await api.post('/api/settings/onboarding', { done: true }).catch(() => {})
    onDone(settings)
    if (question) setTimeout(() => runCommand('ask', { question }), 0)
  }

  return (
    <div className="flex h-full items-center justify-center overflow-y-auto bg-zinc-50 p-4 dark:bg-zinc-950">
      <div className="w-full max-w-lg rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900/60">
        <Steps step={step} />
        {!settings ? null : step === 'company' ? (
          <CompanyStep settings={settings} onNext={(s) => { setSettings({ ...settings, ...s }); setStep('documents') }} onCompanyFile={onCompanyFile} />
        ) : step === 'documents' ? (
          <DocumentsStep onNext={() => setStep('ai')} />
        ) : step === 'ai' ? (
          <AiStep settings={settings} onNext={() => setStep('done')} />
        ) : (
          <DoneStep onFinish={finish} />
        )}
        {step !== 'done' && (
          <button className="mt-4 text-xs text-zinc-400 hover:text-zinc-600" onClick={() => finish(null)}>
            {t('welcome.skip')}
          </button>
        )}
      </div>
    </div>
  )
}
