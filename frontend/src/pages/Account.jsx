import { useState } from 'react'
import QRCode from 'qrcode'
import { ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { Button, ErrorText, Field, Input, Page, PageHeader, useToast } from '../components/ui'

function Section({ title, description, children }) {
  return (
    <section className="rounded-xl border border-zinc-200 p-5">
      <h2 className="text-sm font-semibold">{title}</h2>
      {description && <p className="mt-1 text-sm text-zinc-500">{description}</p>}
      <div className="mt-4">{children}</div>
    </section>
  )
}

function PasswordForm() {
  const [form, setForm] = useState({ current: '', new: '' })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const toast = useToast()
  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        setLoading(true)
        setError('')
        try {
          await api.post('/api/auth/password', form)
          setForm({ current: '', new: '' })
          toast('Mot de passe modifié.')
        } catch (err) {
          setError(err.message)
        } finally {
          setLoading(false)
        }
      }}
    >
      <Field label="Mot de passe actuel">
        <Input type="password" autoComplete="current-password" value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} required />
      </Field>
      <Field label="Nouveau mot de passe" hint="10 caractères minimum.">
        <Input type="password" autoComplete="new-password" minLength={10} value={form.new} onChange={(e) => setForm({ ...form, new: e.target.value })} required />
      </Field>
      <ErrorText>{error}</ErrorText>
      <Button type="submit" loading={loading}>Modifier</Button>
    </form>
  )
}

function Mfa({ user, onChange }) {
  const [setup, setSetup] = useState(null)
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const toast = useToast()

  if (user.mfa_enabled) {
    return (
      <form
        className="space-y-4"
        onSubmit={async (e) => {
          e.preventDefault()
          setError('')
          try {
            onChange(await api.post('/api/auth/mfa/disable', { password }))
            toast('Double authentification désactivée.')
          } catch (err) {
            setError(err.message)
          }
        }}
      >
        <p className="flex items-center gap-2 text-sm text-emerald-700">
          <ShieldCheck className="size-4" /> Activée sur votre compte.
        </p>
        <Field label="Mot de passe (pour désactiver)">
          <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button variant="danger" type="submit">Désactiver</Button>
      </form>
    )
  }

  if (!setup) {
    return (
      <Button
        variant="secondary"
        onClick={async () => {
          const r = await api.post('/api/auth/mfa/setup')
          setSetup({ ...r, qr: await QRCode.toDataURL(r.uri, { margin: 1, width: 180 }) })
        }}
      >
        <ShieldCheck className="size-4" /> Activer
      </Button>
    )
  }

  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault()
        setError('')
        try {
          onChange(await api.post('/api/auth/mfa/enable', { code }))
          toast('Double authentification activée.')
        } catch (err) {
          setError(err.message)
        }
      }}
    >
      <ol className="list-decimal space-y-1 pl-5 text-sm text-zinc-600">
        <li>Scannez ce QR code avec une application d’authentification (Google Authenticator, Microsoft Authenticator, FreeOTP…).</li>
        <li>Saisissez le code à 6 chiffres affiché.</li>
      </ol>
      <div className="flex flex-wrap items-center gap-4">
        <img src={setup.qr} alt="QR code de configuration" className="size-44 rounded-lg border border-zinc-200" />
        <p className="text-xs text-zinc-500">
          Ou saisissez la clé :<br />
          <code className="mt-1 inline-block break-all rounded bg-zinc-100 px-1.5 py-0.5 font-mono">{setup.secret}</code>
        </p>
      </div>
      <Field label="Code de vérification">
        <Input inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} className="max-w-40" required />
      </Field>
      <ErrorText>{error}</ErrorText>
      <Button type="submit">Confirmer</Button>
    </form>
  )
}

export default function AccountPage({ user, onChange }) {
  return (
    <Page narrow>
      <PageHeader title="Mon compte" subtitle={`${user.name} · ${user.email}`} />
      <div className="space-y-4">
        <Section title="Mot de passe">
          <PasswordForm />
        </Section>
        <Section title="Double authentification" description="Un code temporaire vous sera demandé à chaque connexion.">
          <Mfa user={user} onChange={onChange} />
        </Section>
      </div>
    </Page>
  )
}
