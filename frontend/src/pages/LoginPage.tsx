import { useState, type FormEvent } from 'react'
import { auth } from '../api/auth'
import { ErrorAlert, Field } from '../components/ui'
import { useAuth } from '../state/useAuth'

/** Shown in place of the app while logged out; the URL is kept, so the user lands where they were going. */
export function LoginPage() {
  const { setUser } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const registering = mode === 'register'

  async function submit(e: FormEvent) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      setUser(await (registering ? auth.register : auth.login)(email, password))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong. Try again.')
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-screen place-items-center px-4">
      <form onSubmit={submit} className="card w-full max-w-sm space-y-4">
        <div className="flex items-center gap-2.5">
          <img src="/mascot.png" alt="" width={30} height={30} />
          <h1 className="text-xl font-[650]">{registering ? 'Create your account' : 'Log in to MyCareerAI'}</h1>
        </div>
        <Field label="Email">
          <input className="input" type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} />
        </Field>
        <Field label="Password" hint={registering && <span className="text-muted">(at least 8 characters)</span>}>
          <input
            className="input" type="password" required minLength={8} maxLength={128}
            autoComplete={registering ? 'new-password' : 'current-password'}
            value={password} onChange={e => setPassword(e.target.value)}
          />
        </Field>
        {error && <ErrorAlert>{error}</ErrorAlert>}
        <button type="submit" className="btn btn-primary w-full" disabled={busy}>
          {busy ? 'Please wait…' : registering ? 'Create account' : 'Log in'}
        </button>
        <p className="text-center text-sm text-muted">
          {registering ? 'Already have an account?' : 'New here?'}{' '}
          <button type="button" className="font-medium text-primary underline" onClick={() => { setMode(registering ? 'login' : 'register'); setError('') }}>
            {registering ? 'Log in' : 'Create an account'}
          </button>
        </p>
      </form>
    </main>
  )
}
