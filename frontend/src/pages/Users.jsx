import { useCallback, useEffect, useState } from 'react'
import { Check, Copy, UserPlus } from 'lucide-react'
import { api } from '../api'
import { Button, cx, ErrorText, Field, formatDate, Input, inputClass, Modal, Page, PageHeader, Spinner, useToast } from '../components/ui'

function LinkModal({ result, onClose }) {
  const [copied, setCopied] = useState(false)
  return (
    <Modal title={result.email_sent ? 'Invitation envoyée' : 'Lien d’accès'} onClose={onClose}>
      <p className="text-sm text-zinc-600">
        {result.email_sent
          ? `Un e-mail a été envoyé à ${result.user.email}. Vous pouvez aussi lui transmettre ce lien :`
          : `Transmettez ce lien à ${result.user.name || result.user.email} pour qu’il ou elle choisisse son mot de passe. Il est valable 3 jours et ne sert qu’une fois.`}
      </p>
      <div className="mt-3 flex gap-2">
        <input readOnly value={result.link} className={cx(inputClass, 'font-mono text-xs')} onFocus={(e) => e.target.select()} aria-label="Lien" />
        <Button
          variant="secondary"
          onClick={() => {
            navigator.clipboard.writeText(result.link)
            setCopied(true)
          }}
        >
          {copied ? <Check className="size-4" /> : <Copy className="size-4" />}
          {copied ? 'Copié' : 'Copier'}
        </Button>
      </div>
      <div className="mt-5 flex justify-end">
        <Button onClick={onClose}>Terminé</Button>
      </div>
    </Modal>
  )
}

function InviteModal({ onClose, onDone }) {
  const [form, setForm] = useState({ name: '', email: '', role: 'user' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  return (
    <Modal title="Inviter un utilisateur" onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault()
          setLoading(true)
          setError('')
          try {
            onDone(await api.post('/api/users', form))
          } catch (err) {
            setError(err.message)
          } finally {
            setLoading(false)
          }
        }}
      >
        <Field label="Nom">
          <Input value={form.name} onChange={set('name')} autoFocus />
        </Field>
        <Field label="E-mail professionnel">
          <Input type="email" value={form.email} onChange={set('email')} required />
        </Field>
        <Field label="Rôle">
          <select value={form.role} onChange={set('role')} className={inputClass}>
            <option value="user">Utilisateur — pose des questions</option>
            <option value="admin">Administrateur — gère documents et accès</option>
          </select>
        </Field>
        <ErrorText>{error}</ErrorText>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" type="button" onClick={onClose}>Annuler</Button>
          <Button type="submit" loading={loading}>Inviter</Button>
        </div>
      </form>
    </Modal>
  )
}

export default function UsersPage({ me }) {
  const [users, setUsers] = useState(null)
  const [inviting, setInviting] = useState(false)
  const [linkResult, setLinkResult] = useState(null)
  const toast = useToast()

  const load = useCallback(() => api.get('/api/users').then((r) => setUsers(r.users)), [])
  useEffect(() => {
    load()
  }, [load])

  const act = async (fn) => {
    try {
      await fn()
      load()
    } catch (e) {
      toast(e.message, 'error')
    }
  }

  if (!users) {
    return (
      <Page>
        <Spinner />
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader title="Utilisateurs" subtitle={`${users.filter((u) => u.active).length} compte(s) actif(s)`}>
        <Button onClick={() => setInviting(true)}>
          <UserPlus className="size-4" /> Inviter
        </Button>
      </PageHeader>

      <ul className="divide-y divide-zinc-100 rounded-xl border border-zinc-200">
        {users.map((u) => (
          <li key={u.id} className={cx('flex flex-wrap items-center gap-3 px-4 py-3', !u.active && 'opacity-60')}>
            <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-sm font-medium text-zinc-600" aria-hidden>
              {(u.name || u.email)[0].toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <span className="truncate text-sm font-medium">{u.name || u.email}</span>
                {u.role === 'admin' && <span className="rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-700">Administrateur</span>}
                {u.invited && <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-700">Invitation en attente</span>}
                {!u.active && <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-600">Désactivé</span>}
                {u.mfa_enabled && <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">MFA</span>}
              </div>
              <div className="truncate text-xs text-zinc-500">
                {u.email} · dernière connexion : {u.last_login ? formatDate(u.last_login) : 'jamais'}
              </div>
            </div>
            {u.id !== me.id && (
              <div className="flex flex-wrap gap-1.5">
                <select
                  aria-label={`Rôle de ${u.email}`}
                  value={u.role}
                  onChange={(e) => act(() => api.patch(`/api/users/${u.id}`, { role: e.target.value }))}
                  className="rounded-lg border border-zinc-200 bg-white px-2 py-1.5 text-xs"
                >
                  <option value="user">Utilisateur</option>
                  <option value="admin">Administrateur</option>
                </select>
                <Button variant="secondary" className="px-2.5 py-1.5 text-xs" onClick={() => act(async () => setLinkResult(await api.post(`/api/users/${u.id}/link`)))}>
                  {u.invited ? 'Lien d’invitation' : 'Lien mot de passe'}
                </Button>
                <Button variant="secondary" className="px-2.5 py-1.5 text-xs" onClick={() => act(() => api.patch(`/api/users/${u.id}`, { active: !u.active }))}>
                  {u.active ? 'Désactiver' : 'Réactiver'}
                </Button>
                <Button
                  variant="danger"
                  className="px-2.5 py-1.5 text-xs"
                  onClick={() => confirm(`Supprimer définitivement le compte de ${u.email} et son historique ?`) && act(() => api.del(`/api/users/${u.id}`))}
                >
                  Supprimer
                </Button>
              </div>
            )}
          </li>
        ))}
      </ul>

      {inviting && (
        <InviteModal
          onClose={() => setInviting(false)}
          onDone={(r) => {
            setInviting(false)
            setLinkResult(r)
            load()
          }}
        />
      )}
      {linkResult && <LinkModal result={linkResult} onClose={() => setLinkResult(null)} />}
    </Page>
  )
}
