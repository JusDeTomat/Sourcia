/** What happened in the console: accounts, computers, imposed settings, deployment. */
import { useEffect, useState } from 'react'
import { Ban, DatabaseBackup, KeyRound, Link2, LogIn, LogOut, Monitor, Rocket, ScrollText, SlidersHorizontal, Trash2, Upload, UserCheck, UserPlus, UserX } from 'lucide-react'
import { api } from '../api'
import { formatDate, PageHeader, Spinner } from '../components/ui'
import { t } from '../i18n'
import { Card, Empty } from './parts'

const ICONS = {
  device_enrolled: Monitor,
  device_revoked: Ban,
  device_left: LogOut,
  device_removed: Trash2,
  policy_updated: SlidersHorizontal,
  account_created: UserPlus,
  account_signed_in: LogIn,
  account_disabled: UserX,
  account_enabled: UserCheck,
  account_reset: KeyRound,
  admin_link_renewed: Link2,
  deployment_updated: Rocket,
  deployment_key_renewed: Rocket,
  installer_uploaded: Upload,
  installer_removed: Trash2,
  backup_made: DatabaseBackup,
}

export function ActionLine({ entry }) {
  const Icon = ICONS[entry.action] || ScrollText
  const known = Boolean(ICONS[entry.action])
  return (
    <li className="flex items-start gap-3 px-4 py-3 text-sm">
      <span className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-zinc-500 dark:bg-zinc-800">
        <Icon className="size-3.5" aria-hidden />
      </span>
      <div className="min-w-0 flex-1">
        <div>{known ? t(`console.action_${entry.action}`) : entry.action}</div>
        {entry.detail && <div className="truncate text-xs text-zinc-500" title={entry.detail}>{entry.detail}</div>}
      </div>
      <time className="shrink-0 text-xs text-zinc-400">{formatDate(entry.date, true)}</time>
    </li>
  )
}

export default function Journal() {
  const [everything, setEverything] = useState(false)
  const [entries, setEntries] = useState(null)
  useEffect(() => {
    setEntries(null)
    api.get(`/api/admin/journal?limit=300&everything=${everything}`).then(setEntries)
  }, [everything])

  return (
    <>
      <PageHeader title={t('console.nav_journal')} subtitle={t('console.journal_subtitle')}>
        <label className="flex items-center gap-2 text-sm text-zinc-600 dark:text-zinc-300">
          <input type="checkbox" checked={everything} onChange={(e) => setEverything(e.target.checked)} className="size-4" />
          {t('console.journal_everything')}
        </label>
      </PageHeader>
      <Card padded={false}>
        {!entries ? (
          <div className="p-6"><Spinner /></div>
        ) : entries.length ? (
          <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">{entries.map((e) => <ActionLine key={e.id} entry={e} />)}</ul>
        ) : (
          <Empty>{t('console.journal_empty')}</Empty>
        )}
      </Card>
    </>
  )
}
