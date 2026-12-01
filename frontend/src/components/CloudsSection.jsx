/** Clouds: drives kept on the computer by their app, and online clouds through rclone (connect, pick a folder, follow it). */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Check, ChevronRight, Cloud, CloudCog, Folder, Globe, Loader2, X } from 'lucide-react'
import { api } from '../api'
import { Button, Modal, Spinner, useToast } from './ui'
import { t } from '../i18n'

function FolderBrowser({ account, onFollow, onClose }) {
  const [path, setPath] = useState('')
  const [dirs, setDirs] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    setDirs(null)
    setError(null)
    api
      .get(`/api/remote/dirs?remote_name=${encodeURIComponent(account.name)}&path=${encodeURIComponent(path)}`)
      .then((r) => setDirs(r.dirs))
      .catch((e) => setError(e.message))
  }, [account.name, path])

  const parts = path ? path.split('/') : []
  return (
    <Modal title={t('remote.browse_title', { name: account.label })} onClose={onClose}>
      <nav className="mb-2 flex flex-wrap items-center gap-1 text-sm" aria-label={t('remote.location')}>
        <button className="rounded px-1 font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800" onClick={() => setPath('')}>
          {account.name}
        </button>
        {parts.map((p, i) => (
          <span key={i} className="flex items-center gap-1">
            <ChevronRight className="size-3.5 text-zinc-400" aria-hidden />
            <button className="rounded px-1 hover:bg-zinc-100 dark:hover:bg-zinc-800" onClick={() => setPath(parts.slice(0, i + 1).join('/'))}>
              {p}
            </button>
          </span>
        ))}
      </nav>
      <div className="h-64 overflow-y-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
        {error ? (
          <p className="p-3 text-sm text-red-600">{error}</p>
        ) : !dirs ? (
          <div className="flex h-full items-center justify-center"><Spinner /></div>
        ) : !dirs.length ? (
          <p className="p-3 text-sm text-zinc-500">{t('remote.no_subfolders')}</p>
        ) : (
          <ul>
            {dirs.map((d) => (
              <li key={d}>
                <button
                  className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-50 dark:hover:bg-zinc-900"
                  onClick={() => setPath(path ? `${path}/${d}` : d)}
                >
                  <Folder className="size-4 shrink-0 text-sky-600" aria-hidden />
                  <span className="truncate">{d}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
      <p className="mt-3 text-xs text-zinc-500">{t('remote.copy_help')}</p>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose}>{t('ui.cancel')}</Button>
        <Button onClick={() => onFollow(account.name, path)}>
          {path ? t('remote.follow_named', { name: parts[parts.length - 1] }) : t('remote.follow_all')}
        </Button>
      </div>
    </Modal>
  )
}

function DisconnectDialog({ account, folders, onConfirm, onClose }) {
  return (
    <Modal title={t('remote.disconnect_title', { name: account.label })} onClose={onClose}>
      <p className="text-sm text-zinc-600 dark:text-zinc-300">
        {folders.length
          ? t('remote.disconnect_folders', { count: folders.length, names: folders.map((f) => t('remote.quote', { name: f.name })).join(', ') })
          : t('remote.disconnect_no_folder')}{' '}
        {t('remote.disconnect_cloud_untouched')}
      </p>
      <p className="mt-2 text-xs text-zinc-500">
        {account.own ? t('remote.disconnect_own', { name: account.name }) : t('remote.disconnect_hidden', { name: account.name })}
      </p>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="secondary" onClick={onClose} autoFocus>{t('ui.cancel')}</Button>
        <Button variant="danger" onClick={onConfirm}>{t('remote.disconnect')}</Button>
      </div>
    </Modal>
  )
}

/** Every cloud in one place: drives kept on the computer by their app (iCloud Drive…) and rclone accounts. */
export default function CloudsSection({ busy, folders = [], clouds = [], onPickLocal, onSyncLocal, onFollowed }) {
  const [info, setInfo] = useState(null)
  const [browsing, setBrowsing] = useState(null)
  const [removing, setRemoving] = useState(null)
  const toast = useToast()

  const load = useCallback(() => api.get('/api/remote').then(setInfo).catch(() => {}), [])
  useEffect(() => {
    load()
  }, [load])

  const connecting = info?.job?.state === 'running'
  useEffect(() => {
    if (!connecting) return
    const timer = setInterval(load, 1500)
    return () => clearInterval(timer)
  }, [connecting, load])

  // Report how a sign-in started from this page ended.
  const started = useRef(false)
  useEffect(() => {
    const job = info?.job
    if (!started.current || !job || job.state === 'running') return
    started.current = false
    if (job.state === 'done') toast(t('remote.connected', { name: job.name }))
    else toast(job.error, 'error')
  }, [info, toast])

  const connect = async (type) => {
    try {
      const job = await api.post('/api/remote/connect', { type })
      started.current = true
      setInfo({ ...info, job })
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  const disconnect = async (account) => {
    setRemoving(null)
    try {
      await api.del(`/api/remote/${encodeURIComponent(account.name)}`)
      toast(t('remote.disconnected', { name: account.label }))
      load()
      onFollowed()
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  const follow = async (remoteName, path) => {
    setBrowsing(null)
    try {
      const f = await api.post('/api/remote/folders', { remote: remoteName, path })
      toast(t('remote.followed', { name: f.name }))
      onFollowed()
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  if (!info) return null
  return (
    <section className="mb-6 rounded-xl border border-zinc-200 dark:border-zinc-800">
      <div className="border-b border-zinc-100 px-4 py-2.5 dark:border-zinc-800">
        <h2 className="text-sm font-medium">{t('remote.title')}</h2>
        <p className="mt-0.5 text-xs text-zinc-500">
          {info.installed ? t('remote.help') : t('remote.install', { hint: info.install_hint })}
        </p>
      </div>
      {info.error && <p className="px-4 py-2 text-sm text-red-600">{info.error}</p>}

      {(clouds.length > 0 || info.remotes.length > 0) && (
        <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
          {clouds.map((c) => (
            <li key={c.path} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300">
                <Cloud className="size-4" aria-hidden />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium">{c.label}</div>
                <div className="truncate text-xs text-zinc-400" title={c.path}>{t('remote.on_computer')}</div>
              </div>
              {c.synced ? (
                <span className="flex items-center gap-1 text-xs text-emerald-700 dark:text-emerald-400">
                  <Check className="size-3.5" aria-hidden /> {t('remote.synced')}
                </span>
              ) : (
                <>
                  <Button variant="secondary" className="px-2.5 py-1.5 text-xs" disabled={!!busy} onClick={() => onPickLocal(c.path)}>
                    {t('cloud.pick')}
                  </Button>
                  <Button className="px-2.5 py-1.5 text-xs" disabled={!!busy} onClick={() => onSyncLocal(c.path)}>
                    {t('cloud.sync_all')}
                  </Button>
                </>
              )}
            </li>
          ))}
          {info.remotes.map((r) => (
            <li key={r.name} className="flex items-center gap-3 px-4 py-3">
              <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300">
                <Globe className="size-4" aria-hidden />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-medium">{r.label}</div>
                <div className="truncate text-xs text-zinc-400">{t('remote.account', { name: r.name })}</div>
              </div>
              <Button variant="secondary" className="px-2.5 py-1.5 text-xs" disabled={!!busy} onClick={() => setBrowsing(r)}>
                {t('cloud.pick')}
              </Button>
              <button
                onClick={() => setRemoving(r)}
                disabled={!!busy}
                aria-label={t('remote.disconnect_named', { name: `${r.label} (${r.name})` })}
                title={t('remote.disconnect')}
                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-red-600 dark:hover:bg-zinc-800"
              >
                <X className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {info.hidden?.length > 0 && (
        <p className="border-t border-zinc-100 px-4 py-2 text-xs text-zinc-500 dark:border-zinc-800">
          {t('remote.hidden_accounts')}{' '}
          {info.hidden.map((name, i) => (
            <span key={name}>
              {i > 0 && ', '}
              <button
                className="text-brand-700 underline dark:text-brand-100"
                onClick={() => api.post(`/api/remote/${encodeURIComponent(name)}/show`).then(load).catch((e) => toast(e.message, 'error'))}
                title={t('remote.show_again')}
              >
                {name}
              </button>
            </span>
          ))}
        </p>
      )}

      {info.installed && (
        <div className="flex flex-wrap items-center gap-2 border-t border-zinc-100 px-4 py-3 first:border-t-0 dark:border-zinc-800">
          {connecting ? (
            <p className="flex items-center gap-2 text-sm text-zinc-600 dark:text-zinc-300">
              <Loader2 className="size-4 animate-spin" aria-hidden />
              {t('remote.signing_in')}
              {info.job.url && (
                <a className="text-brand-700 underline dark:text-brand-100" href={info.job.url} target="_blank" rel="noreferrer">
                  {t('remote.open_sign_in')}
                </a>
              )}
            </p>
          ) : info.can_connect ? (
            <>
              <span className="mr-1 flex items-center gap-1.5 text-xs text-zinc-500">
                <CloudCog className="size-4" aria-hidden /> {t('remote.connect')}
              </span>
              {info.connectable.map((c) => (
                <Button key={c.type} variant="secondary" className="px-2.5 py-1.5 text-xs" onClick={() => connect(c.type)}>
                  {c.label}
                </Button>
              ))}
              <span className="text-xs text-zinc-400">{t('remote.others')}</span>
            </>
          ) : (
            <p className="text-xs text-zinc-500">{t('remote.server_help')}</p>
          )}
        </div>
      )}

      {removing && (
        <DisconnectDialog
          account={removing}
          folders={folders.filter((f) => f.remote?.remote === removing.name)}
          onConfirm={() => disconnect(removing)}
          onClose={() => setRemoving(null)}
        />
      )}
      {browsing && <FolderBrowser account={browsing} onFollow={follow} onClose={() => setBrowsing(null)} />}
    </section>
  )
}
