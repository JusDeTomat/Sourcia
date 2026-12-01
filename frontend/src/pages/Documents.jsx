import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle, CheckCircle2, Cloud, FileText, FolderSync, Globe, MoreHorizontal, RefreshCw, Search, Trash2, Upload, UploadCloud, X,
} from 'lucide-react'
import { api } from '../api'
import { DocLink, pickPaths, platform } from '../native'
import RemoteSection from '../components/RemoteSection'
import { pending } from '../commands'
import { Button, cx, formatDate, formatSize, inputClass, Modal, Page, PageHeader, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'

const STATUS = {
  pending: { label: 'documents.status_pending', className: 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300' },
  processing: { label: 'documents.status_processing', className: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300' },
  ready: { label: 'documents.status_ready', className: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300' },
  error: { label: 'documents.status_error', className: 'bg-red-50 text-red-700 dark:bg-red-950 dark:text-red-300' },
}

function timeAgo(value) {
  if (!value) return t('time.never')
  const d = new Date(String(value).match(/Z|[+-]\d\d:\d\d$/) ? value : value + 'Z')
  const s = Math.round((Date.now() - d.getTime()) / 1000)
  if (s < 60) return t('time.just_now')
  if (s < 3600) return t('time.minutes_ago', { n: Math.round(s / 60) })
  if (s < 86400) return t('time.hours_ago', { n: Math.round(s / 3600) })
  return formatDate(value)
}

function summary(r) {
  const parts = []
  if (r.created?.length) parts.push(t('documents.added', { count: r.created.length }))
  if (r.replaced?.length) parts.push(t('documents.updated', { count: r.replaced.length }))
  if (r.unchanged?.length) parts.push(t('documents.unchanged', { count: r.unchanged.length }))
  if (r.skipped?.length) parts.push(t('documents.skipped', { count: r.skipped.length }))
  if (r.too_big?.length) parts.push(t('documents.too_big', { count: r.too_big.length }))
  return parts.join(' · ') || t('documents.nothing_to_import')
}

/** Files and folders dropped into the window. */
async function filesFromDrop(dataTransfer) {
  const out = []
  const walk = async (entry, prefix) => {
    if (entry.isFile) {
      const file = await new Promise((res, rej) => entry.file(res, rej))
      out.push({ file, path: prefix + file.name })
    } else if (entry.isDirectory) {
      const reader = entry.createReader()
      let batch
      do {
        batch = await new Promise((res, rej) => reader.readEntries(res, rej))
        for (const child of batch) await walk(child, `${prefix}${entry.name}/`)
      } while (batch.length)
    }
  }
  const entries = [...dataTransfer.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean)
  if (!entries.length) return [...dataTransfer.files].map((file) => ({ file, path: file.name }))
  for (const e of entries) await walk(e, '')
  return out
}

function RowMenu({ doc, onRetry, onDelete }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])
  const item = 'flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-50 dark:hover:bg-zinc-800'
  return (
    <div ref={ref} className="relative">
      <button
        aria-label={t('documents.actions_for', { name: doc.name })}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 dark:hover:bg-zinc-800 dark:hover:text-zinc-200"
      >
        <MoreHorizontal className="size-4" />
      </button>
      {open && (
        <div className="absolute right-0 z-10 mt-1 w-48 overflow-hidden rounded-lg border border-zinc-200 bg-white py-1 shadow-lg dark:border-zinc-700 dark:bg-zinc-900" onClick={() => setOpen(false)}>
          <DocLink documentId={doc.id} className={item}><FileText className="size-4" /> {t(platform.server ? 'preview.download' : 'documents.open')}</DocLink>
          {doc.status === 'error' && <button className={item} onClick={onRetry}><RefreshCw className="size-4" /> {t('documents.retry')}</button>}
          {!doc.synced && <button className={cx(item, 'text-red-700')} onClick={onDelete}><Trash2 className="size-4" /> {t('sidebar.delete')}</button>}
        </div>
      )}
    </div>
  )
}

function FolderRow({ folder, onRemove }) {
  const state = folder.error ? (
    <span className="text-red-600">{folder.error}</span>
  ) : folder.remote?.pulling ? (
    <span className="text-amber-700 dark:text-amber-400">{t('remote.copying')}</span>
  ) : folder.scanning ? (
    <span className="text-amber-700 dark:text-amber-400">{t('documents.scanning')}</span>
  ) : folder.downloading ? (
    <span className="text-amber-700 dark:text-amber-400">{t('cloud.downloading', { count: folder.downloading })}</span>
  ) : folder.pending ? (
    <span className="text-amber-700 dark:text-amber-400">{t('documents.indexing', { ready: folder.ready, total: folder.documents })}</span>
  ) : (
    <span>{t('documents.folder_state', { count: folder.documents, when: timeAgo(folder.last_sync) })}</span>
  )
  return (
    <li className="flex items-center gap-3 px-4 py-3">
      <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-700 dark:bg-brand-700/30 dark:text-brand-100">
        {folder.remote ? <Globe className="size-4" aria-hidden /> : folder.cloud ? <Cloud className="size-4" aria-hidden /> : <FolderSync className="size-4" aria-hidden />}
      </div>
      <div className="min-w-0 flex-1">
        <div className="truncate text-sm font-medium">
          {folder.name}
          {folder.cloud && folder.cloud.label !== folder.name && <span className="ml-2 text-xs font-normal text-zinc-400">{folder.cloud.label}</span>}
          {folder.remote && <span className="ml-2 text-xs font-normal text-zinc-400">{folder.remote.label} · {folder.remote.remote}</span>}
        </div>
        <div className="truncate text-xs text-zinc-500" title={folder.path}>{state}</div>
      </div>
      <button
        onClick={onRemove}
        aria-label={t('documents.stop_syncing_named', { name: folder.name })}
        title={t('documents.stop_syncing')}
        className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-red-600 dark:hover:bg-zinc-800"
      >
        <X className="size-4" />
      </button>
    </li>
  )
}

/** Cloud folders found on the computer (iCloud Drive, Google Drive, OneDrive, Dropbox, Box) not synced yet. */
function CloudSection({ clouds, busy, onSyncAll, onPick }) {
  const available = clouds.filter((c) => !c.synced)
  if (!available.length) return null
  return (
    <section className="mb-6 rounded-xl border border-zinc-200 dark:border-zinc-800">
      <div className="border-b border-zinc-100 px-4 py-2.5 dark:border-zinc-800">
        <h2 className="text-sm font-medium">{t('cloud.title')}</h2>
        <p className="mt-0.5 text-xs text-zinc-500">{t('cloud.help')}</p>
      </div>
      <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
        {available.map((c) => (
          <li key={c.path} className="flex flex-wrap items-center gap-3 px-4 py-3">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300">
              <Cloud className="size-4" aria-hidden />
            </div>
            <div className="min-w-0 flex-1">
              <div className="truncate text-sm font-medium">{c.label}</div>
              <div className="truncate text-xs text-zinc-400" title={c.path}>{c.path}</div>
            </div>
            <Button variant="secondary" className="px-2.5 py-1.5 text-xs" disabled={!!busy} onClick={() => onPick(c.path)}>
              {t('cloud.pick')}
            </Button>
            <Button className="px-2.5 py-1.5 text-xs" disabled={!!busy} onClick={() => onSyncAll(c.path)}>
              {t('cloud.sync_all')}
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function DocumentsPage() {
  const [data, setData] = useState(null)
  const [folders, setFolders] = useState([])
  const [clouds, setClouds] = useState([])
  const [query, setQuery] = useState('')
  const [onlyErrors, setOnlyErrors] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [busy, setBusy] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const toast = useToast()

  const load = useCallback(async () => {
    try {
      const [d, f, c] = await Promise.all([api.get('/api/documents'), api.get('/api/folders'), api.get('/api/folders/cloud')])
      setData(d)
      setFolders(f)
      setClouds(c)
    } catch (e) {
      toast(e.message, 'error')
    }
  }, [toast])

  useEffect(() => {
    load()
  }, [load])

  const indexing =
    data?.documents.some((d) => d.status === 'pending' || d.status === 'processing') ||
    folders.some((f) => f.scanning || f.downloading || f.remote?.pulling)
  useEffect(() => {
    const t = setInterval(load, indexing ? 1500 : 15000)
    return () => clearInterval(t)
  }, [indexing, load])

  const run = async (label, fn) => {
    setBusy(label)
    try {
      await fn()
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setBusy(null)
      load()
    }
  }

  // In a browser (server mode) there is no folder dialog: the path on the server is typed in.
  const [pathAsk, setPathAsk] = useState(null)
  const fileInput = useRef(null)
  const chooseFolders = (directory) =>
    platform.server
      ? new Promise((resolve) => setPathAsk({ value: directory || '/documents', resolve }))
      : pickPaths(true, directory)

  const addFolder = (directory = '') =>
    run(t('documents.adding_folder'), async () => {
      const paths = await chooseFolders(directory)
      for (const path of paths) {
        const f = await api.post('/api/folders', { path })
        toast(t('documents.folder_added', { name: f.name }))
      }
    })

  const syncPath = (path) =>
    run(t('documents.adding_folder'), async () => {
      const f = await api.post('/api/folders', { path })
      toast(t('documents.folder_added', { name: f.name }))
    })

  const importFiles = () =>
    platform.server ? fileInput.current?.click() : run(t('documents.importing'), async () => {
      const paths = await pickPaths(false)
      if (paths.length) toast(summary(await api.post('/api/documents/import', { paths })))
    })

  const syncNow = () =>
    run(t('documents.syncing'), async () => {
      const r = await api.post('/api/folders/sync')
      const n = r.added + r.updated + r.removed
      toast(n ? t('documents.sync_result', { added: r.added, updated: r.updated, removed: r.removed }) : t('documents.up_to_date'))
    })

  // "Sync a folder" / "Import" commands coming from the palette or the menu.
  useEffect(() => {
    const consume = () => {
      const action = pending.documentsAction
      pending.documentsAction = null
      if (action === 'add-folder') addFolder()
      else if (action === 'import') importFiles()
    }
    consume()
    window.addEventListener('sourcia:documents-action', consume)
    return () => window.removeEventListener('sourcia:documents-action', consume)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const onDrop = async (e) => {
    e.preventDefault()
    setDragging(false)
    upload(await filesFromDrop(e.dataTransfer))
  }

  const upload = (items) =>
    run(t('documents.importing'), async () => {
      for (let i = 0; i < items.length; i += 10) {
        const form = new FormData()
        for (const it of items.slice(i, i + 10)) {
          form.append('files', it.file)
          form.append('paths', it.path)
        }
        toast(summary(await api.upload('/api/documents/upload', form)))
      }
    })

  if (!data) {
    return (
      <Page>
        <Spinner />
      </Page>
    )
  }

  const docs = data.documents
  const errors = docs.filter((d) => d.status === 'error').length
  const ready = docs.filter((d) => d.status === 'ready').length
  const q = query.trim().toLowerCase()
  const shown = docs.filter((d) => (!onlyErrors || d.status === 'error') && (!q || d.path.toLowerCase().includes(q)))

  return (
    <Page>
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={(e) => e.currentTarget.contains(e.relatedTarget) || setDragging(false)}
        onDrop={onDrop}
        className="relative"
      >
        {dragging && (
          <div className="pointer-events-none absolute -inset-4 z-20 flex items-center justify-center rounded-2xl border-2 border-dashed border-brand-500 bg-brand-50/90 dark:bg-zinc-900/90">
            <p className="flex items-center gap-2 text-sm font-medium text-brand-700 dark:text-brand-100">
              <UploadCloud className="size-5" /> {t('documents.drop_here')}
            </p>
          </div>
        )}

        <PageHeader
          title={t('nav.documents')}
          subtitle={docs.length ? t('documents.ready_count', { count: ready, total: docs.length }) : t('documents.subtitle_empty')}
        >
          <Button variant="secondary" onClick={importFiles} disabled={!!busy}>
            <Upload className="size-4" /> {t('documents.import_files')}
          </Button>
          <Button onClick={() => addFolder()} disabled={!!busy}>
            <FolderSync className="size-4" /> {t('documents.follow_folder')}
          </Button>
        </PageHeader>

        <input
          ref={fileInput}
          type="file"
          multiple
          hidden
          onChange={(e) => {
            upload([...e.target.files].map((file) => ({ file, path: file.name })))
            e.target.value = ''
          }}
        />
        {pathAsk && (
          <Modal title={t('documents.server_path_title')} onClose={() => { pathAsk.resolve([]); setPathAsk(null) }}>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                pathAsk.resolve(pathAsk.value.trim() ? [pathAsk.value.trim()] : [])
                setPathAsk(null)
              }}
            >
              <p className="mb-3 text-sm text-zinc-500">{t('documents.server_path_help')}</p>
              <input autoFocus className={inputClass} value={pathAsk.value} onChange={(e) => setPathAsk({ ...pathAsk, value: e.target.value })} />
              <div className="mt-4 flex justify-end gap-2">
                <Button type="button" variant="secondary" onClick={() => { pathAsk.resolve([]); setPathAsk(null) }}>{t('ui.cancel')}</Button>
                <Button type="submit">{t('documents.follow_folder')}</Button>
              </div>
            </form>
          </Modal>
        )}

        {busy && (
          <p className="mb-4 flex items-center gap-2 text-sm text-zinc-500">
            <Spinner className="size-4" /> {busy}
          </p>
        )}

        <CloudSection clouds={clouds} busy={busy} onSyncAll={(path) => syncPath(path)} onPick={(path) => addFolder(path)} />
        <RemoteSection busy={busy} folders={folders} onFollowed={load} />
        {!clouds.length && !docs.length && !folders.length && (
          <p className="mb-4 flex items-center gap-2 text-sm text-zinc-500">
            <Cloud className="size-4 shrink-0" aria-hidden /> {t('cloud.none')}
          </p>
        )}

        {!docs.length && !folders.length ? (
          <div className="grid gap-4 sm:grid-cols-2">
            <button onClick={() => addFolder()} className="rounded-xl border border-zinc-200 p-6 text-left hover:border-brand-500 hover:bg-brand-50/40 dark:border-zinc-800 dark:hover:bg-zinc-900">
              <FolderSync className="mb-3 size-6 text-brand-600 dark:text-brand-100" />
              <div className="font-medium">{t('documents.follow_folder')}</div>
              <p className="mt-1 text-sm text-zinc-500">
                {t('documents.follow_help')}
              </p>
            </button>
            <button onClick={importFiles} className="rounded-xl border border-zinc-200 p-6 text-left hover:border-brand-500 hover:bg-brand-50/40 dark:border-zinc-800 dark:hover:bg-zinc-900">
              <Upload className="mb-3 size-6 text-brand-600 dark:text-brand-100" />
              <div className="font-medium">{t('documents.import_files')}</div>
              <p className="mt-1 text-sm text-zinc-500">
                {t('documents.import_help')}
              </p>
            </button>
          </div>
        ) : (
          <>
            {folders.length > 0 && (
              <section className="mb-6 rounded-xl border border-zinc-200 dark:border-zinc-800">
                <div className="flex items-center justify-between border-b border-zinc-100 px-4 py-2.5 dark:border-zinc-800">
                  <h2 className="text-sm font-medium">{t('documents.synced_folders')}</h2>
                  <button onClick={syncNow} disabled={!!busy} className="inline-flex items-center gap-1.5 text-xs text-brand-600 hover:underline disabled:opacity-50 dark:text-brand-100">
                    <RefreshCw className="size-3.5" /> {t('documents.sync_now')}
                  </button>
                </div>
                <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {folders.map((f) => (
                    <FolderRow key={f.id} folder={f} onRemove={() => setConfirm({ type: 'folder', item: f })} />
                  ))}
                </ul>
              </section>
            )}

            <div className="mb-3 flex flex-wrap items-center gap-2">
              <div className="relative min-w-0 flex-1 sm:max-w-xs">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-400" aria-hidden />
                <input aria-label={t('documents.filter_label')} placeholder={t('documents.filter')} value={query} onChange={(e) => setQuery(e.target.value)} className={cx(inputClass, 'pl-9')} />
              </div>
              {errors > 0 && (
                <button
                  onClick={() => setOnlyErrors(!onlyErrors)}
                  aria-pressed={onlyErrors}
                  className={cx(
                    'inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm',
                    onlyErrors ? 'border-red-300 bg-red-50 text-red-700 dark:bg-red-950' : 'border-zinc-200 text-zinc-600 hover:bg-zinc-50 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-900',
                  )}
                >
                  <AlertCircle className="size-4" /> {t('documents.unreadable', { count: errors })}
                </button>
              )}
              <span className="ml-auto text-xs text-zinc-400">{t('documents.drag_hint')}</span>
            </div>

            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800">
              <table className="w-full text-sm">
                <thead className="bg-zinc-50 text-left text-xs text-zinc-500 dark:bg-zinc-900 [&_th:first-child]:rounded-tl-xl [&_th:last-child]:rounded-tr-xl">
                  <tr>
                    <th className="w-full px-4 py-2.5 font-medium">{t('documents.col_name')}</th>
                    <th className="px-4 py-2.5 font-medium">{t('documents.col_status')}</th>
                    <th className="hidden px-4 py-2.5 font-medium sm:table-cell">{t('documents.col_size')}</th>
                    <th className="hidden px-4 py-2.5 font-medium lg:table-cell">{t('documents.col_updated')}</th>
                    <th className="w-12 px-2 py-2.5"><span className="sr-only">{t('palette.actions')}</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
                  {shown.map((d) => (
                    <tr key={d.id}>
                      <td className="max-w-0 px-4 py-3">
                        <div className="flex items-center gap-1.5">
                          {d.synced && <FolderSync className="size-3.5 shrink-0 text-brand-500" aria-label={t('documents.synced')} />}
                          <span className="truncate font-medium">{d.name}</span>
                        </div>
                        {d.folder && <div className="truncate text-xs text-zinc-400">{d.folder}</div>}
                        {d.error && <div className="mt-0.5 text-xs text-red-600">{d.error}</div>}
                      </td>
                      <td className="whitespace-nowrap px-4 py-3">
                        <span className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium', STATUS[d.status].className)}>
                          {d.status === 'ready' && <CheckCircle2 className="size-3" aria-hidden />}
                          {t(STATUS[d.status].label)}
                        </span>
                      </td>
                      <td className="hidden whitespace-nowrap px-4 py-3 text-zinc-500 sm:table-cell">{formatSize(d.size)}</td>
                      <td className="hidden whitespace-nowrap px-4 py-3 text-zinc-500 lg:table-cell">{formatDate(d.updated_at)}</td>
                      <td className="px-2 py-3">
                        <RowMenu
                          doc={d}
                          onRetry={() => run(null, () => api.post(`/api/documents/${d.id}/retry`))}
                          onDelete={() => setConfirm({ type: 'document', item: d })}
                        />
                      </td>
                    </tr>
                  ))}
                  {!shown.length && (
                    <tr>
                      <td colSpan={5} className="px-4 py-8 text-center text-sm text-zinc-500">{t('documents.no_match')}</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>

      {confirm && (
        <Modal title={confirm.type === 'folder' ? t('documents.confirm_stop_title') : t('documents.confirm_delete_title')} onClose={() => setConfirm(null)}>
          <p className="text-sm text-zinc-600 dark:text-zinc-300">
            {confirm.type === 'folder'
              ? t('documents.confirm_stop_body', { count: confirm.item.documents, name: confirm.item.name })
              : t('documents.confirm_delete_body', { name: confirm.item.name })}
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setConfirm(null)} autoFocus>{t('ui.cancel')}</Button>
            <Button
              variant="danger"
              onClick={() => {
                const { type, item } = confirm
                setConfirm(null)
                run(null, () => api.del(type === 'folder' ? `/api/folders/${item.id}` : `/api/documents/${item.id}`))
              }}
            >
              {confirm.type === 'folder' ? t('documents.stop_syncing') : t('sidebar.delete')}
            </Button>
          </div>
        </Modal>
      )}
    </Page>
  )
}
