/** Deployment in three steps: the company, the software, the link to send. The employees open the link,
 *  download Sourcia already configured, and create their account. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Apple, Check, ChevronDown, Copy, Download, ExternalLink, FileJson, KeyRound, Monitor, RefreshCw, Save, Trash2, Upload } from 'lucide-react'
import { api } from '../api'
import { Button, cx, ErrorText, Field, formatDate, formatSize, Input, PageHeader, useToast } from '../components/ui'
import { t } from '../i18n'
import { Card } from './parts'

const ICONS = { macos: Apple, windows: Monitor, linux: Monitor }

/** An address only this computer reaches (the other computers of the network would not find the console). */
function thisComputerOnly(url) {
  try {
    const host = new URL(url).hostname
    return host === 'localhost' || host.startsWith('127.')
  } catch {
    return false
  }
}

function Step({ n, done, title, help, children }) {
  return (
    <section className="rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-start gap-3 border-b border-zinc-100 px-5 py-4 dark:border-zinc-800">
        <span className={cx('flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold', done ? 'bg-emerald-600 text-white' : 'bg-brand-700 text-white')}>
          {done ? <Check className="size-4" /> : n}
        </span>
        <div>
          <h2 className="font-medium">{title}</h2>
          {help && <p className="mt-0.5 text-sm text-zinc-500">{help}</p>}
        </div>
      </div>
      <div className="p-5">{children}</div>
    </section>
  )
}

/** One system's software: drop a ZIP (or choose it), with the upload progress. */
function Installer({ system, label, info, onChanged }) {
  const [progress, setProgress] = useState(null)
  const [over, setOver] = useState(false)
  const input = useRef(null)
  const toast = useToast()
  const Icon = ICONS[system]

  const upload = (file) => {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.zip')) return toast(t('deploy.zip_only'), 'error')
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', `/api/admin/installers/${system}`)
    xhr.setRequestHeader('X-Requested-With', 'sourcia')
    xhr.setRequestHeader('X-File-Name', encodeURIComponent(file.name))
    xhr.upload.onprogress = (e) => e.lengthComputable && setProgress(e.loaded / e.total)
    xhr.onload = () => {
      setProgress(null)
      if (xhr.status === 200) {
        toast(t('deploy.uploaded', { system: label }))
        onChanged()
      } else {
        let message = t('api.error')
        try {
          message = JSON.parse(xhr.responseText).detail || message
        } catch {}
        toast(message, 'error')
      }
    }
    xhr.onerror = () => {
      setProgress(null)
      toast(t('api.error'), 'error')
    }
    setProgress(0)
    xhr.send(file)
  }

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault()
        setOver(true)
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setOver(false)
        upload(e.dataTransfer.files[0])
      }}
      className={cx(
        'flex items-center gap-3 rounded-lg border px-4 py-3',
        over ? 'border-brand-500 bg-brand-50/50 dark:bg-brand-700/10' : info ? 'border-emerald-200 dark:border-emerald-900' : 'border-dashed border-zinc-300 dark:border-zinc-700',
      )}
    >
      <Icon className="size-5 shrink-0 text-zinc-400" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="text-sm font-medium">{label}</div>
        {progress != null ? (
          <div className="mt-1.5 h-1.5 rounded-full bg-zinc-100 dark:bg-zinc-800">
            <div className="h-full rounded-full bg-brand-500 transition-[width]" style={{ width: `${Math.round(progress * 100)}%` }} />
          </div>
        ) : info ? (
          <div className="truncate text-xs text-emerald-700 dark:text-emerald-400">
            {info.name} · {info.version ? `${t('deploy.version', { version: info.version })} · ` : ''}{formatSize(info.size)} · {formatDate(info.uploaded_at)}
          </div>
        ) : (
          <div className="text-xs text-zinc-500">{t('deploy.drop_here')}</div>
        )}
      </div>
      <input ref={input} type="file" accept=".zip" hidden onChange={(e) => upload(e.target.files[0])} />
      <Button variant="secondary" className="px-2.5 py-1.5 text-xs" disabled={progress != null} onClick={() => input.current.click()}>
        <Upload className="size-3.5" /> {info ? t('deploy.replace') : t('deploy.choose')}
      </Button>
      {info && (
        <button
          className="rounded p-1.5 text-zinc-400 hover:text-red-600"
          aria-label={t('deploy.remove', { system: label })}
          title={t('deploy.remove', { system: label })}
          onClick={() => api.del(`/api/admin/installers/${system}`).then(onChanged)}
        >
          <Trash2 className="size-4" />
        </button>
      )}
    </div>
  )
}

export default function Deployment() {
  const [d, setD] = useState(null)
  const [inst, setInst] = useState(null)
  const [url, setUrl] = useState('')
  const [domains, setDomains] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [advanced, setAdvanced] = useState(false)
  const [adminLink, setAdminLink] = useState('')
  const toast = useToast()

  const loadInstallers = useCallback(() => api.get('/api/admin/installers').then(setInst), [])
  useEffect(() => {
    api.get('/api/admin/deployment').then((r) => {
      setD(r)
      setUrl(r.console_url || r.suggested_url)
      setDomains(r.domains.map((x) => `@${x}`).join(', '))
    })
    loadInstallers()
  }, [loadInstallers])
  if (!d || !inst) return null

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      setD({ ...d, ...(await api.put('/api/admin/deployment', { console_url: url, domains: domains.split(/[\s,;]+/).filter(Boolean) })) })
      toast(t('deploy.saved_short'))
      loadInstallers()
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }
  const renew = async () => {
    if (!window.confirm(t('deploy.renew_confirm'))) return
    setD({ ...d, ...(await api.post('/api/admin/deployment/key')) })
    loadInstallers()
    toast(t('deploy.renewed'))
  }
  const renewAdmin = async () => {
    if (!window.confirm(t('deploy.admin_link_confirm'))) return
    try {
      setAdminLink((await api.post('/api/admin/link')).link)
    } catch (e) {
      toast(e.message, 'error')
    }
  }
  const copy = (text, message) => navigator.clipboard?.writeText(text).then(() => toast(message))

  const configured = Boolean(d.console_url)
  const hasSoftware = Object.keys(inst.available).length > 0
  const link = inst.install_url
  const mac = inst.macos_command ? `\n\n${t('deploy.message_mac', { command: inst.macos_command })}` : ''
  const message = link ? t('deploy.message', { link, mac, domains: d.domains.map((x) => `@${x}`).join(', ') || t('deploy.message_any') }) : ''

  return (
    <>
      <PageHeader title={t('deploy.title')} subtitle={t('deploy.subtitle_simple')} />
      <div className="mx-auto max-w-3xl space-y-5">
        <Step n={1} done={configured} title={t('deploy.step_company')} help={t('deploy.step_company_help')}>
          <form onSubmit={save} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t('deploy.console_url')} hint={t('deploy.console_url_hint')}>
                <Input required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="http://sourcia.durand.local:8000" />
              </Field>
              <Field label={t('deploy.domains')} hint={t('deploy.domains_hint')}>
                <Input value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="@durand.fr" />
              </Field>
            </div>
            {configured && !d.domains.length && <p className="text-xs text-amber-700 dark:text-amber-400">{t('deploy.no_domain')}</p>}
            {thisComputerOnly(url) && (
              <p className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                {t('deploy.only_this_computer')}
              </p>
            )}
            <ErrorText>{error}</ErrorText>
            <Button type="submit" loading={saving}><Save className="size-4" /> {t('deploy.save')}</Button>
          </form>
        </Step>

        <Step n={2} done={hasSoftware} title={t('deploy.step_software')} help={t('deploy.step_software_help')}>
          <div className="space-y-2">
            {Object.entries(inst.systems).map(([system, label]) => (
              <Installer key={system} system={system} label={label} info={inst.available[system]} onChanged={loadInstallers} />
            ))}
          </div>
          <p className="mt-3 text-xs text-zinc-500">{t('deploy.software_where')}</p>
        </Step>

        <Step n={3} done={false} title={t('deploy.step_link')} help={t('deploy.step_link_help')}>
          {link && hasSoftware ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <code className="min-w-0 flex-1 truncate rounded-lg bg-zinc-100 px-3 py-2.5 font-mono text-sm dark:bg-zinc-800">{link}</code>
                <Button onClick={() => copy(link, t('admin.copied'))}><Copy className="size-4" /> {t('deploy.copy_link')}</Button>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button variant="secondary" onClick={() => copy(message, t('deploy.message_copied'))}><Copy className="size-4" /> {t('deploy.copy_message')}</Button>
                <a href={link.replace(d.console_url, '')} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 px-3.5 py-2 text-sm font-medium hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900">
                  <ExternalLink className="size-4" /> {t('deploy.preview_page')}
                </a>
              </div>
              <pre className="whitespace-pre-wrap rounded-lg bg-zinc-50 p-3 text-xs text-zinc-600 dark:bg-zinc-800/60 dark:text-zinc-300">{message}</pre>
            </div>
          ) : (
            <p className="text-sm text-zinc-500">{configured ? t('deploy.link_needs_software') : t('deploy.link_needs_company')}</p>
          )}
        </Step>

        <button onClick={() => setAdvanced(!advanced)} className="flex items-center gap-1.5 text-sm text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200">
          <ChevronDown className={cx('size-4 transition-transform', advanced && 'rotate-180')} /> {t('deploy.advanced')}
        </button>
        {advanced && (
          <div className="space-y-6">
            <Card title={t('deploy.file_title')} help={t('deploy.file_help_mdm')}>
              <div className="flex flex-wrap items-center gap-3">
                <FileJson className="size-5 text-zinc-400" aria-hidden />
                <div className="min-w-0 flex-1">
                  <div className="font-mono text-sm">sourcia-entreprise.json</div>
                  <div className="text-xs text-zinc-500">{d.key_created_at ? t('deploy.key_since', { date: formatDate(d.key_created_at) }) : t('deploy.save_first')}</div>
                </div>
                {configured && d.has_key && (
                  <a href="/api/admin/deployment/file" download="sourcia-entreprise.json" className="inline-flex items-center gap-2 rounded-lg border border-zinc-200 px-3.5 py-2 text-sm font-medium hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900">
                    <Download className="size-4" /> {t('deploy.download')}
                  </a>
                )}
              </div>
              <div className="mt-3 space-y-1 rounded-lg bg-zinc-50 p-3 text-xs text-zinc-500 dark:bg-zinc-800/60">
                <div><span className="font-medium">macOS</span> · <code>/Library/Application Support/Sourcia/</code></div>
                <div><span className="font-medium">Windows</span> · <code>%ProgramData%\Sourcia\</code></div>
                <div><span className="font-medium">Linux</span> · <code>/etc/sourcia/</code></div>
              </div>
              {d.has_key && (
                <button onClick={renew} className="mt-4 inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-red-600">
                  <RefreshCw className="size-3.5" /> {t('deploy.renew_link')}
                </button>
              )}
            </Card>
            <Card title={t('deploy.admin_link_title')} help={t('deploy.admin_link_help')}>
              {adminLink ? (
                <div className="space-y-2">
                  <p className="text-sm text-zinc-600 dark:text-zinc-300">{t('deploy.admin_link_new')}</p>
                  <div className="flex gap-2">
                    <code className="min-w-0 flex-1 truncate rounded-lg bg-zinc-100 px-3 py-2.5 font-mono text-sm dark:bg-zinc-800">{adminLink}</code>
                    <Button onClick={() => copy(adminLink, t('admin.copied'))}><Copy className="size-4" /> {t('deploy.copy_link')}</Button>
                  </div>
                </div>
              ) : (
                <Button variant="secondary" onClick={renewAdmin}><KeyRound className="size-4" /> {t('deploy.admin_link_renew')}</Button>
              )}
            </Card>
          </div>
        )}
      </div>
    </>
  )
}
