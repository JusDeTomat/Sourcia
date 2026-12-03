/** Backups of the console: one a day by itself, one now on demand, each to download. */
import { useEffect, useState } from 'react'
import { DatabaseBackup, Download } from 'lucide-react'
import { api } from '../api'
import { Button, formatDate, formatSize, PageHeader, Spinner, useToast } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty } from './parts'

export default function Backups() {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const toast = useToast()
  useEffect(() => {
    api.get('/api/admin/backups').then(setData)
  }, [])

  const now = async () => {
    setBusy(true)
    try {
      setData(await api.post('/api/admin/backups'))
      toast(t('backups.done'))
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <PageHeader title={t('console.nav_backups')} subtitle={t('backups.subtitle', { count: data?.keep ?? 14 })}>
        <Button onClick={now} loading={busy}>
          <DatabaseBackup className="size-4" /> {t('backups.now')}
        </Button>
      </PageHeader>
      <div className="space-y-6">
        <Card padded={false}>
          {!data ? (
            <div className="p-6"><Spinner /></div>
          ) : data.backups.length ? (
            <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.backups.map((b) => (
                <li key={b.name} className="flex items-center gap-4 px-4 py-3 text-sm">
                  <div className="min-w-0 flex-1">
                    <div className="font-medium">{formatDate(b.created_at, true)}</div>
                    <div className="truncate text-xs text-zinc-500">{b.name} · {formatSize(b.size)}</div>
                  </div>
                  <a
                    href={`/api/admin/backups/${encodeURIComponent(b.name)}`}
                    download
                    className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 px-3 py-1.5 text-xs font-medium hover:bg-zinc-50 dark:border-zinc-700 dark:hover:bg-zinc-800"
                  >
                    <Download className="size-3.5" /> {t('backups.download')}
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <Empty>{t('backups.none')}</Empty>
          )}
        </Card>
        <Card title={t('backups.what_title')}>
          <p className="text-sm text-zinc-600 dark:text-zinc-300">{t('backups.what')}</p>
          <p className="mt-3 text-sm text-zinc-600 dark:text-zinc-300">{t('backups.restore')}</p>
          <pre className="mt-2 overflow-x-auto rounded-lg bg-zinc-50 p-3 text-xs dark:bg-zinc-800/60">
            uv run --directory backend python -m app.backup restore ./console-data/backups/sourcia-backup-….zip
          </pre>
          <p className="mt-3 text-xs text-zinc-500">{t('backups.elsewhere')}</p>
        </Card>
      </div>
    </>
  )
}
