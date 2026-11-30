import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertCircle, CheckCircle2, FolderUp, MoreHorizontal, RefreshCw, Search, Trash2, Upload, UploadCloud } from 'lucide-react'
import { api } from '../api'
import { desktop, DocLink, pickPaths } from '../desktop'
import { Button, cx, formatDate, formatSize, inputClass, Modal, Page, PageHeader, Spinner, useToast } from '../components/ui'

const STATUS = {
  pending: { label: 'En attente', className: 'bg-zinc-100 text-zinc-600' },
  processing: { label: 'Indexation…', className: 'bg-amber-50 text-amber-700' },
  ready: { label: 'Prêt', className: 'bg-emerald-50 text-emerald-700' },
  error: { label: 'Erreur', className: 'bg-red-50 text-red-700' },
}

/** Parcourt récursivement les dossiers déposés par glisser-déposer. */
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

function RowMenu({ doc, onReplace, onRetry, onDelete }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    if (!open) return
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])
  const item = 'flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-zinc-50'
  return (
    <div ref={ref} className="relative">
      <button
        aria-label={`Actions pour ${doc.name}`}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700"
      >
        <MoreHorizontal className="size-4" />
      </button>
      {open && (
        <div className="absolute right-0 z-10 mt-1 w-44 overflow-hidden rounded-lg border border-zinc-200 bg-white py-1 shadow-lg" onClick={() => setOpen(false)}>
          <DocLink documentId={doc.id} extension={doc.extension} className={item}>Ouvrir</DocLink>
          <button className={item} onClick={onReplace}><Upload className="size-4" /> Remplacer</button>
          {doc.status === 'error' && <button className={item} onClick={onRetry}><RefreshCw className="size-4" /> Réessayer</button>}
          <button className={cx(item, 'text-red-700')} onClick={onDelete}><Trash2 className="size-4" /> Supprimer</button>
        </div>
      )}
    </div>
  )
}

export default function DocumentsPage() {
  const [data, setData] = useState(null)
  const [query, setQuery] = useState('')
  const [onlyErrors, setOnlyErrors] = useState(false)
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(null)
  const [toDelete, setToDelete] = useState(null)
  const fileInput = useRef(null)
  const folderInput = useRef(null)
  const replaceInput = useRef(null)
  const replaceTarget = useRef(null)
  const toast = useToast()

  const load = useCallback(() => api.get('/api/documents').then(setData).catch((e) => toast(e.message, 'error')), [toast])
  useEffect(() => {
    load()
  }, [load])

  const busy = data?.documents.some((d) => d.status === 'pending' || d.status === 'processing')
  useEffect(() => {
    if (!busy) return
    const t = setInterval(load, 2000)
    return () => clearInterval(t)
  }, [busy, load])

  const upload = async (items) => {
    if (!items.length) return
    const max = (data?.max_upload_mb ?? 50) * 1024 * 1024
    const tooBig = items.filter((i) => i.file.size > max)
    const ok = items.filter((i) => i.file.size <= max)
    if (tooBig.length) toast(`${tooBig.length} fichier(s) ignoré(s) : plus de ${data?.max_upload_mb} Mo.`, 'error')
    const totals = { created: 0, replaced: 0, unchanged: 0, skipped: 0 }
    try {
      for (let i = 0; i < ok.length; i += 10) {
        setUploading({ done: i, total: ok.length })
        const form = new FormData()
        for (const it of ok.slice(i, i + 10)) {
          form.append('files', it.file)
          form.append('paths', it.path)
        }
        const r = await api.upload('/api/documents', form)
        for (const k of Object.keys(totals)) totals[k] += r[k].length
      }
      const parts = []
      if (totals.created) parts.push(`${totals.created} ajouté(s)`)
      if (totals.replaced) parts.push(`${totals.replaced} mis à jour`)
      if (totals.unchanged) parts.push(`${totals.unchanged} inchangé(s)`)
      if (totals.skipped) parts.push(`${totals.skipped} ignoré(s) (format non pris en charge)`)
      if (parts.length) toast(parts.join(' · '))
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setUploading(null)
      load()
    }
  }

  // Logiciel de bureau : boîte de dialogue native, import direct depuis le disque.
  const importLocal = async (folder) => {
    const paths = await pickPaths(folder)
    if (!paths.length) return
    setUploading({ done: 0, total: null })
    try {
      const r = await api.post('/api/documents/import-local', { paths })
      const parts = []
      if (r.created.length) parts.push(`${r.created.length} ajouté(s)`)
      if (r.replaced.length) parts.push(`${r.replaced.length} mis à jour`)
      if (r.unchanged.length) parts.push(`${r.unchanged.length} inchangé(s)`)
      if (r.skipped.length) parts.push(`${r.skipped.length} ignoré(s) (format non pris en charge)`)
      if (r.too_big.length) parts.push(`${r.too_big.length} trop volumineux`)
      toast(parts.join(' · ') || 'Aucun fichier trouvé.')
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setUploading(null)
      load()
    }
  }

  const fromInput = (e) => {
    const items = [...e.target.files].map((file) => ({ file, path: file.webkitRelativePath || file.name }))
    e.target.value = ''
    upload(items)
  }

  const onDrop = async (e) => {
    e.preventDefault()
    setDragging(false)
    upload(await filesFromDrop(e.dataTransfer))
  }

  const replace = async (e) => {
    const file = e.target.files[0]
    e.target.value = ''
    if (!file || !replaceTarget.current) return
    const form = new FormData()
    form.append('file', file)
    try {
      await api.upload(`/api/documents/${replaceTarget.current.id}`, form, 'PUT')
      toast('Document remplacé, réindexation en cours.')
      load()
    } catch (err) {
      toast(err.message, 'error')
    }
  }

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
  const accept = data.supported.map((e) => '.' + e).join(',')

  return (
    <Page>
      <PageHeader
        title="Documents"
        subtitle={docs.length ? `${ready} document${ready > 1 ? 's' : ''} prêt${ready > 1 ? 's' : ''} sur ${docs.length}` : 'Ajoutez les documents sur lesquels l’assistant pourra répondre.'}
      >
        <Button variant="secondary" onClick={() => (desktop.enabled ? importLocal(true) : folderInput.current.click())}>
          <FolderUp className="size-4" /> Ajouter un dossier
        </Button>
        <Button onClick={() => (desktop.enabled ? importLocal(false) : fileInput.current.click())}>
          <Upload className="size-4" /> Ajouter des fichiers
        </Button>
      </PageHeader>

      <input ref={fileInput} type="file" multiple accept={accept} className="hidden" onChange={fromInput} />
      <input ref={folderInput} type="file" webkitdirectory="" directory="" multiple className="hidden" onChange={fromInput} />
      <input ref={replaceInput} type="file" accept={accept} className="hidden" onChange={replace} />

      <div
        onDragOver={(e) => {
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={cx(
          'flex flex-col items-center justify-center rounded-xl border-2 border-dashed text-center transition-colors',
          docs.length ? 'mb-6 px-4 py-6' : 'px-4 py-16',
          dragging ? 'border-brand-500 bg-brand-50' : 'border-zinc-200 bg-zinc-50/50',
        )}
      >
        {uploading ? (
          <p className="flex items-center gap-2 text-sm text-zinc-600">
            <Spinner className="size-4" /> Import en cours…{uploading.total ? ` ${uploading.done}/${uploading.total}` : ''}
          </p>
        ) : (
          <>
            <UploadCloud className={cx('text-zinc-400', docs.length ? 'mb-1 size-6' : 'mb-3 size-10')} aria-hidden />
            <p className="text-sm text-zinc-600">
              Glissez-déposez vos fichiers ou dossiers ici
            </p>
            <p className="mt-1 text-xs text-zinc-400">
              {data.supported.map((e) => e.toUpperCase()).join(', ')} · {data.max_upload_mb} Mo max par fichier · un fichier du même nom est remplacé
            </p>
          </>
        )}
      </div>

      {docs.length > 0 && (
        <>
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <div className="relative min-w-0 flex-1 sm:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-400" aria-hidden />
              <input
                aria-label="Filtrer les documents"
                placeholder="Filtrer…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                className={cx(inputClass, 'pl-9')}
              />
            </div>
            {errors > 0 && (
              <button
                onClick={() => setOnlyErrors(!onlyErrors)}
                aria-pressed={onlyErrors}
                className={cx(
                  'inline-flex items-center gap-1.5 rounded-lg border px-3 py-2 text-sm',
                  onlyErrors ? 'border-red-300 bg-red-50 text-red-700' : 'border-zinc-200 text-zinc-600 hover:bg-zinc-50',
                )}
              >
                <AlertCircle className="size-4" /> {errors} illisible{errors > 1 ? 's' : ''}
              </button>
            )}
          </div>

          <div className="rounded-xl border border-zinc-200">
            <table className="w-full text-sm">
              <thead className="bg-zinc-50 text-left text-xs text-zinc-500 [&_th:first-child]:rounded-tl-xl [&_th:last-child]:rounded-tr-xl">
                <tr>
                  <th className="w-full px-4 py-2.5 font-medium">Nom</th>
                  <th className="px-4 py-2.5 font-medium">Statut</th>
                  <th className="hidden px-4 py-2.5 font-medium sm:table-cell">Taille</th>
                  <th className="hidden px-4 py-2.5 font-medium md:table-cell">Mis à jour</th>
                  <th className="w-12 px-2 py-2.5"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-100">
                {shown.map((d) => (
                  <tr key={d.id} className="hover:bg-zinc-50/60">
                    <td className="max-w-0 px-4 py-3">
                      <div className="truncate font-medium text-zinc-800">{d.name}</div>
                      {d.folder && <div className="truncate text-xs text-zinc-400">{d.folder}</div>}
                      {d.error && <div className="mt-0.5 text-xs text-red-600">{d.error}</div>}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium', STATUS[d.status].className)}>
                        {d.status === 'ready' && <CheckCircle2 className="size-3" aria-hidden />}
                        {STATUS[d.status].label}
                      </span>
                    </td>
                    <td className="hidden whitespace-nowrap px-4 py-3 text-zinc-500 sm:table-cell">{formatSize(d.size)}</td>
                    <td className="hidden whitespace-nowrap px-4 py-3 text-zinc-500 md:table-cell">{formatDate(d.updated_at)}</td>
                    <td className="px-2 py-3">
                      <RowMenu
                        doc={d}
                        onReplace={() => {
                          replaceTarget.current = d
                          replaceInput.current.click()
                        }}
                        onRetry={() => api.post(`/api/documents/${d.id}/retry`).then(load)}
                        onDelete={() => setToDelete(d)}
                      />
                    </td>
                  </tr>
                ))}
                {!shown.length && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-sm text-zinc-500">Aucun document ne correspond.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}

      {toDelete && (
        <Modal title="Supprimer ce document ?" onClose={() => setToDelete(null)}>
          <p className="text-sm text-zinc-600">
            « {toDelete.name} » sera retiré de l’assistant et supprimé définitivement.
          </p>
          <div className="mt-5 flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setToDelete(null)} autoFocus>Annuler</Button>
            <Button
              variant="danger"
              onClick={async () => {
                await api.del(`/api/documents/${toDelete.id}`)
                setToDelete(null)
                load()
              }}
            >
              Supprimer
            </Button>
          </div>
        </Modal>
      )}
    </Page>
  )
}
