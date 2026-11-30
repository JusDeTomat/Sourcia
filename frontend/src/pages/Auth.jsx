import { useState } from 'react'
import { ShieldCheck } from 'lucide-react'
import { api } from '../api'
import { Button, ErrorText, Field, Input, Logo } from '../components/ui'

function Card({ title, subtitle, children }) {
  return (
    <div className="flex min-h-full items-center justify-center bg-zinc-50 px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex justify-center">
          <Logo />
        </div>
        <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm">
          <h1 className="text-lg font-semibold tracking-tight">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-zinc-500">{subtitle}</p>}
          <div className="mt-5">{children}</div>
        </div>
        <p className="mt-6 text-center text-xs text-zinc-400">Vos documents restent hébergés en Europe.</p>
      </div>
    </div>
  )
}

function useSubmit(fn) {
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await fn()
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }
  return { error, loading, submit }
}

function MfaStep({ ticket, onLogin }) {
  const [code, setCode] = useState('')
  const { error, loading, submit } = useSubmit(async () => {
    const r = await api.post('/api/auth/mfa', { ticket, code })
    onLogin(r.user)
  })
  return (
    <Card title="Double authentification" subtitle="Saisissez le code à 6 chiffres de votre application d'authentification.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Code">
          <Input
            autoFocus
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9 ]*"
            maxLength={7}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="text-center text-lg tracking-[0.3em]"
            required
          />
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" loading={loading} className="w-full">
          <ShieldCheck className="size-4" /> Valider
        </Button>
      </form>
    </Card>
  )
}

function Login({ onLogin, onMfa }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [forgot, setForgot] = useState(false)
  const [sent, setSent] = useState(false)

  const login = useSubmit(async () => {
    const r = await api.post('/api/auth/login', { email, password })
    if (r.mfa_required) onMfa(r.ticket)
    else onLogin(r.user)
  })
  const reset = useSubmit(async () => {
    await api.post('/api/auth/forgot', { email })
    setSent(true)
  })

  if (forgot) {
    return (
      <Card title="Mot de passe oublié" subtitle="Nous vous envoyons un lien pour en choisir un nouveau.">
        {sent ? (
          <p className="text-sm text-zinc-600">
            Si un compte existe pour <strong>{email}</strong>, un e-mail vient d'être envoyé. Sans nouvelles, demandez un lien à votre administrateur.
          </p>
        ) : (
          <form onSubmit={reset.submit} className="space-y-4">
            <Field label="E-mail professionnel">
              <Input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
            </Field>
            <ErrorText>{reset.error}</ErrorText>
            <Button type="submit" loading={reset.loading} className="w-full">Envoyer le lien</Button>
          </form>
        )}
        <button className="mt-4 text-sm text-brand-600 hover:underline" onClick={() => { setForgot(false); setSent(false) }}>
          Retour à la connexion
        </button>
      </Card>
    )
  }

  return (
    <Card title="Connexion" subtitle="Accédez à l'assistant documentaire de votre entreprise.">
      <form onSubmit={login.submit} className="space-y-4">
        <Field label="E-mail professionnel">
          <Input type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </Field>
        <Field label="Mot de passe">
          <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </Field>
        <ErrorText>{login.error}</ErrorText>
        <Button type="submit" loading={login.loading} className="w-full">Se connecter</Button>
      </form>
      <button className="mt-4 text-sm text-brand-600 hover:underline" onClick={() => setForgot(true)}>
        Mot de passe oublié ?
      </button>
    </Card>
  )
}

function Setup({ config, onLogin }) {
  const [form, setForm] = useState({ name: '', email: '', password: '' })
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const { error, loading, submit } = useSubmit(async () => onLogin(await api.post('/api/setup', form)))
  return (
    <Card title="Bienvenue sur DocPME" subtitle={`Créez le compte administrateur de ${config.company_name}.`}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Votre nom">
          <Input value={form.name} onChange={set('name')} autoComplete="name" required autoFocus />
        </Field>
        <Field label="E-mail professionnel">
          <Input type="email" value={form.email} onChange={set('email')} autoComplete="email" required />
        </Field>
        <Field label="Mot de passe" hint="10 caractères minimum.">
          <Input type="password" value={form.password} onChange={set('password')} autoComplete="new-password" minLength={10} required />
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" loading={loading} className="w-full">Créer le compte</Button>
      </form>
    </Card>
  )
}

function Reset({ token, onLogin, onMfa }) {
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const { error, loading, submit } = useSubmit(async () => {
    if (password !== confirm) throw new Error('Les deux mots de passe ne correspondent pas.')
    const r = await api.post('/api/auth/reset', { token, password })
    if (r.mfa_required) onMfa(r.ticket)
    else onLogin(r.user)
  })
  return (
    <Card title="Choisissez votre mot de passe" subtitle="Il vous servira à vous connecter à l'assistant.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Nouveau mot de passe" hint="10 caractères minimum.">
          <Input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" minLength={10} required autoFocus />
        </Field>
        <Field label="Confirmation">
          <Input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required />
        </Field>
        <ErrorText>{error}</ErrorText>
        <Button type="submit" loading={loading} className="w-full">Valider</Button>
      </form>
    </Card>
  )
}

export default function AuthPage({ config, resetToken, onLogin }) {
  const [ticket, setTicket] = useState(null)
  if (ticket) return <MfaStep ticket={ticket} onLogin={onLogin} />
  if (resetToken) return <Reset token={resetToken} onLogin={onLogin} onMfa={setTicket} />
  if (config.needs_setup) return <Setup config={config} onLogin={onLogin} />
  return <Login onLogin={onLogin} onMfa={setTicket} />
}
