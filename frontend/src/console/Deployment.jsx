/** Deployment: what the IT department sets once, the configuration file distributed with the software,
 *  and (without accounts) enrollment codes. */
import { useEffect, useState } from 'react'
import { Download, FileJson, RefreshCw, Save } from 'lucide-react'
import { api } from '../api'
import { Button, ErrorText, Field, formatDate, Input, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'
import Enroll from './Enroll'
import { Card, Header } from './parts'

export default function Deployment() {
  const [d, setD] = useState(null)
  const [url, setUrl] = useState('')
  const [domains, setDomains] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const toast = useToast()
  useEffect(() => {
    api.get('/api/admin/deployment').then((r) => {
      setD(r)
      setUrl(r.console_url || r.suggested_url)
      setDomains(r.domains.map((x) => `@${x}`).join(', '))
    })
  }, [])
  if (!d) return <Spinner />

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      setD({ ...d, ...(await api.put('/api/admin/deployment', { console_url: url, domains: domains.split(/[\s,;]+/).filter(Boolean) })) })
      toast(t('deploy.saved'))
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }
  const renew = async () => {
    if (!window.confirm(t('deploy.renew_confirm'))) return
    setD({ ...d, ...(await api.post('/api/admin/deployment/key')) })
    toast(t('deploy.renewed'))
  }
  const ready = Boolean(d.console_url && d.has_key)

  return (
    <>
      <Header title={t('deploy.title')} subtitle={t('deploy.subtitle')} />
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Card title={t('deploy.step_1')}>
            <form onSubmit={save} className="space-y-4">
              <Field label={t('deploy.console_url')} hint={t('deploy.console_url_hint')}>
                <Input required value={url} onChange={(e) => setUrl(e.target.value)} placeholder="http://sourcia.durand.local:8000" />
              </Field>
              <Field label={t('deploy.domains')} hint={t('deploy.domains_hint')}>
                <Input value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="@durand.fr, @durand-industries.com" />
              </Field>
              {!d.domains.length && d.console_url && <p className="text-xs text-amber-700 dark:text-amber-400">{t('deploy.no_domain')}</p>}
              <ErrorText>{error}</ErrorText>
              <Button type="submit" loading={saving}><Save className="size-4" /> {t('deploy.save')}</Button>
            </form>
          </Card>

          <Card title={t('deploy.step_2')} help={t('deploy.file_help')}>
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex size-11 items-center justify-center rounded-lg bg-brand-50 text-brand-700 dark:bg-brand-700/30 dark:text-brand-100">
                <FileJson className="size-5" aria-hidden />
              </div>
              <div className="min-w-0 flex-1">
                <div className="font-mono text-sm">sourcia-entreprise.json</div>
                <div className="text-xs text-zinc-500">
                  {d.key_created_at ? t('deploy.key_since', { date: formatDate(d.key_created_at) }) : t('deploy.save_first')}
                </div>
              </div>
              {ready ? (
                <a
                  href="/api/admin/deployment/file"
                  download="sourcia-entreprise.json"
                  className="inline-flex items-center gap-2 rounded-lg bg-brand-700 px-3.5 py-2 text-sm font-medium text-white hover:bg-brand-600"
                >
                  <Download className="size-4" /> {t('deploy.download')}
                </a>
              ) : (
                <Button disabled><Download className="size-4" /> {t('deploy.download')}</Button>
              )}
            </div>
            {d.has_key && (
              <button onClick={renew} className="mt-4 inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-red-600">
                <RefreshCw className="size-3.5" /> {t('deploy.renew')}
              </button>
            )}
          </Card>
        </div>

        <Card title={t('deploy.how_title')} className="self-start lg:col-span-2">
          <ol className="space-y-4 text-sm">
            {[1, 2, 3, 4].map((n) => (
              <li key={n} className="flex gap-3">
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-700 text-xs font-semibold text-white">{n}</span>
                <span className="pt-0.5 text-zinc-600 dark:text-zinc-300">{t(`deploy.how_${n}`)}</span>
              </li>
            ))}
          </ol>
          <div className="mt-5 space-y-1.5 rounded-lg bg-zinc-50 p-3 text-xs text-zinc-500 dark:bg-zinc-800/60">
            <div className="font-medium text-zinc-700 dark:text-zinc-300">{t('deploy.where')}</div>
            <div><span className="font-medium">macOS</span> · <code>/Library/Application Support/Sourcia/</code> {t('deploy.or_next')}</div>
            <div><span className="font-medium">Windows</span> · <code>%ProgramData%\Sourcia\</code> {t('deploy.or_next_exe')}</div>
            <div><span className="font-medium">Linux</span> · <code>/etc/sourcia/</code></div>
          </div>
        </Card>
      </div>

      <div className="mt-10">
        <Enroll embedded />
      </div>
    </>
  )
}
