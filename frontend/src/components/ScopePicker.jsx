import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, FileText, FolderSync, Library, X } from 'lucide-react'
import { api } from '../api'
import { t } from '../i18n'
import { cx } from './ui'

export const EMPTY_SCOPE = { folder_ids: [], document_ids: [] }

export function scopeCount(scope) {
  return (scope?.folder_ids?.length || 0) + (scope?.document_ids?.length || 0)
}

/** Picks the folders / documents a question is about. */
export default function ScopePicker({ scope, onChange }) {
  const [open, setOpen] = useState(false)
  const [options, setOptions] = useState(null)
  const [filter, setFilter] = useState('')
  const ref = useRef(null)

  useEffect(() => {
    if (scopeCount(scope) || open) api.get('/api/scope-options').then(setOptions).catch(() => {})
  }, [open, scope])

  useEffect(() => {
    if (!open) return
    const close = (e) => !ref.current?.contains(e.target) && setOpen(false)
    const esc = (e) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [open])

  const toggle = (key, id) => {
    const list = scope[key].includes(id) ? scope[key].filter((x) => x !== id) : [...scope[key], id]
    onChange({ ...scope, [key]: list })
  }

  const n = scopeCount(scope)
  const f = filter.trim().toLowerCase()
  const folders = options?.folders.filter((x) => !f || x.name.toLowerCase().includes(f)) || []
  const documents = options?.documents.filter((x) => !f || `${x.folder}/${x.name}`.toLowerCase().includes(f)).slice(0, 60) || []
  const label = n === 0 ? t('scope.all') : n === 1 ? labelFor(scope, options) : t('scope.chosen', { count: n })

  const row = (checked, onClick, icon, name, hint) => (
    <li>
      <button type="button" role="menuitemcheckbox" aria-checked={checked} onClick={onClick} className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800">
        <span className={cx('flex size-4 shrink-0 items-center justify-center rounded border', checked ? 'border-brand-600 bg-brand-600 text-white' : 'border-zinc-300 dark:border-zinc-600')}>
          {checked && <Check className="size-3" />}
        </span>
        {icon}
        <span className="min-w-0 flex-1 truncate">{name}</span>
        {hint && <span className="max-w-[40%] shrink-0 truncate text-xs text-zinc-400">{hint}</span>}
      </button>
    </li>
  )

  return (
    <div ref={ref} className="relative">
      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          className={cx(
            'inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs',
            n ? 'bg-brand-50 font-medium text-brand-700 dark:bg-brand-700/30 dark:text-brand-100' : 'text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800',
          )}
        >
          <Library className="size-3.5" aria-hidden />
          <span className="max-w-60 truncate">{label}</span>
          <ChevronDown className="size-3" aria-hidden />
        </button>
        {n > 0 && (
          <button type="button" aria-label={t('scope.clear')} onClick={() => onChange(EMPTY_SCOPE)} className="rounded p-1 text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200">
            <X className="size-3" />
          </button>
        )}
      </div>

      {open && (
        <div role="menu" className="absolute bottom-full left-0 z-30 mb-2 w-80 rounded-xl border border-zinc-200 bg-white p-2 shadow-xl dark:border-zinc-700 dark:bg-zinc-900">
          <input
            autoFocus
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder={t('scope.find')}
            aria-label={t('scope.find')}
            className="mb-2 w-full rounded-md border border-zinc-200 bg-transparent px-2.5 py-1.5 text-sm focus:border-zinc-400 dark:focus:border-zinc-500 focus:outline-none dark:border-zinc-700"
          />
          <div className="max-h-72 overflow-y-auto">
            {!options ? (
              <p className="px-2 py-3 text-sm text-zinc-500">{t('ui.loading')}…</p>
            ) : (
              <>
                {folders.length > 0 && (
                  <>
                    <p className="px-2 pb-1 pt-1 text-xs font-medium text-zinc-500">{t('documents.synced_folders')}</p>
                    <ul>{folders.map((x) => row(scope.folder_ids.includes(x.id), () => toggle('folder_ids', x.id), <FolderSync className="size-4 shrink-0 text-brand-500" />, x.name))}</ul>
                  </>
                )}
                <p className="px-2 pb-1 pt-2 text-xs font-medium text-zinc-500">{t('nav.documents')}</p>
                {documents.length ? (
                  <ul>{documents.map((x) => row(scope.document_ids.includes(x.id), () => toggle('document_ids', x.id), <FileText className="size-4 shrink-0 text-zinc-400" />, x.name, x.folder))}</ul>
                ) : (
                  <p className="px-2 py-2 text-sm text-zinc-500">{t('scope.no_documents')}</p>
                )}
              </>
            )}
          </div>
          <p className="mt-1 border-t border-zinc-100 px-2 pt-2 text-xs text-zinc-400 dark:border-zinc-800">
            {n ? t('scope.hint_some') : t('scope.hint_all')}
          </p>
        </div>
      )}
    </div>
  )
}

function labelFor(scope, options) {
  if (!options) return t('scope.chosen', { count: 1 })
  if (scope.folder_ids.length) return options.folders.find((f) => f.id === scope.folder_ids[0])?.name || t('scope.one_folder')
  return options.documents.find((d) => d.id === scope.document_ids[0])?.name || t('scope.one_document')
}
