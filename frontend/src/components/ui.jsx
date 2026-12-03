import { createContext, useCallback, useContext, useState } from 'react'
import { Loader2, X } from 'lucide-react'
import { locale, t } from '../i18n'

export function cx(...classes) {
  return classes.filter(Boolean).join(' ')
}

const variants = {
  primary: 'bg-brand-700 text-white hover:bg-brand-600 disabled:bg-zinc-300 dark:disabled:bg-zinc-800 dark:disabled:text-zinc-500',
  secondary: 'bg-white text-zinc-800 border border-zinc-200 hover:bg-zinc-50 disabled:text-zinc-400 dark:bg-zinc-950 dark:text-zinc-200 dark:border-zinc-800 dark:hover:bg-zinc-900',
  ghost: 'text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-100',
  danger: 'bg-white text-red-700 border border-red-200 hover:bg-red-50 dark:bg-zinc-950',
}

export function Button({ variant = 'primary', loading, className, children, ...props }) {
  return (
    <button
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed',
        variants[variant],
        className,
      )}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function IconButton({ label, className, children, ...props }) {
  return (
    <button
      aria-label={label}
      title={label}
      className={cx('inline-flex size-8 items-center justify-center rounded-lg text-zinc-500 hover:bg-zinc-100 hover:text-zinc-900 dark:hover:bg-zinc-800 dark:hover:text-zinc-100', className)}
      {...props}
    >
      {children}
    </button>
  )
}

export function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-sm font-medium text-zinc-700 dark:text-zinc-300">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-zinc-500">{hint}</span>}
    </label>
  )
}

export const inputClass =
  'w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none focus:ring-2 focus:ring-zinc-200 dark:border-zinc-700 dark:bg-zinc-950 dark:focus:border-zinc-500 dark:focus:ring-zinc-800'

export function Input(props) {
  return <input {...props} className={cx(inputClass, props.className)} />
}

export function ErrorText({ children }) {
  if (!children) return null
  return (
    <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950">
      {children}
    </p>
  )
}

export function Spinner({ className }) {
  return <Loader2 className={cx('size-5 animate-spin text-zinc-400', className)} aria-label={t('ui.loading')} />
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-zinc-500">{subtitle}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </div>
  )
}

export function Logo({ company }) {
  return (
    <div className="flex items-center gap-2.5">
      <img src="/favicon.svg" alt="" className="size-7" />
      <div className="leading-tight">
        <div className="text-sm font-semibold">Sourcia</div>
        {company && <div className="max-w-40 truncate text-xs text-zinc-500">{company}</div>}
      </div>
    </div>
  )
}

/* --- Notifications ------------------------------------------------------------ */

const ToastContext = createContext(() => {})

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const push = useCallback((message, tone = 'default') => {
    const id = Math.random()
    setToasts((list) => [...list, { id, message, tone }])
    setTimeout(() => setToasts((list) => list.filter((x) => x.id !== id)), 4500)
  }, [])
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex flex-col items-center gap-2 px-4">
        {toasts.map((toast) => (
          <div
            key={toast.id}
            className={cx(
              'pointer-events-auto flex max-w-md items-center gap-3 rounded-lg px-4 py-2.5 text-sm shadow-lg',
              toast.tone === 'error' ? 'bg-red-700 text-white' : 'bg-zinc-900 text-white',
            )}
          >
            {toast.message}
            <button aria-label={t('ui.close')} onClick={() => setToasts((all) => all.filter((x) => x.id !== toast.id))}>
              <X className="size-4 opacity-70" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export const useToast = () => useContext(ToastContext)

/* --- Confirmation dialog ---------------------------------------------------------- */

export function Modal({ title, children, onClose }) {
  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center bg-zinc-900/30 p-4" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-full max-w-md rounded-xl bg-white p-5 shadow-xl dark:bg-zinc-950"
        onMouseDown={(e) => e.stopPropagation()}
        onKeyDown={(e) => e.key === 'Escape' && onClose()}
      >
        <h2 className="mb-3 text-base font-semibold">{title}</h2>
        {children}
      </div>
    </div>
  )
}

export function formatDate(value, withTime = false) {
  if (!value) return '—'
  const d = new Date(String(value).endsWith('Z') || String(value).includes('+') ? value : value + 'Z')
  return d.toLocaleString(locale(), withTime ? { dateStyle: 'short', timeStyle: 'short' } : { day: 'numeric', month: 'short', year: 'numeric' })
}

export function formatSize(bytes) {
  const n = (v, digits = 0) => v.toLocaleString(locale(), { maximumFractionDigits: digits })
  if (bytes < 1024) return t('ui.bytes', { n: n(bytes) })
  if (bytes < 1024 * 1024) return t('ui.kb', { n: n(bytes / 1024) })
  return t('ui.mb', { n: n(bytes / 1024 / 1024, 1) })
}

export function Page({ children, narrow }) {
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className={cx('mx-auto px-4 py-8 sm:px-8 sm:py-10', narrow ? 'max-w-2xl' : 'max-w-5xl')}>{children}</div>
    </div>
  )
}
