/** A newer version offered by the company console: installed in one click once checked (on a Mac the app
 * closes and opens again; elsewhere the ZIP goes to the Downloads folder). */
import { useState } from 'react'
import { ArrowUpCircle } from 'lucide-react'
import { api } from '../api'
import { Button, useToast } from './ui'
import { t } from '../i18n'

export default function UpdateBanner({ update }) {
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(null)
  const toast = useToast()
  if (!update) return null

  const install = async () => {
    setBusy(true)
    try {
      const { result } = await api.post('/api/managed/update')
      setDone(result)
    } catch (e) {
      toast(e.message, 'error')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex items-center gap-3 border-b border-brand-100 bg-brand-50 px-4 py-2 text-sm text-brand-700 dark:border-brand-700/40 dark:bg-brand-700/20 dark:text-brand-100">
      <ArrowUpCircle className="size-4 shrink-0" aria-hidden />
      <span className="flex-1">
        {done ? t(`update.${done}`) : t('update.available', { version: update.version })}
      </span>
      {!done && (
        <Button className="px-3 py-1 text-xs" loading={busy} onClick={install}>
          {t('update.install')}
        </Button>
      )}
    </div>
  )
}
