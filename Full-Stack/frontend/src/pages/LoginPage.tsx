import { LoadingIndicator } from '@/components/ui/loading-indicator'
import { useState, type FormEvent } from 'react'
import { LockKeyhole, ScanLine, Workflow } from 'lucide-react'
import { Brand } from '@/app/AppShell'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api, type User } from '@/lib/api'

export function LoginPage({ onLogin }: { onLogin: (user: User) => void }) {
  const [email, setEmail] = useState('demo@example.com')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  async function submit(event: FormEvent) {
    event.preventDefault()
    setLoading(true)
    setError('')
    try { onLogin(await api<User>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) })) }
    catch (err) { setError(err instanceof Error ? err.message : 'Sign-in failed.') }
    finally { setLoading(false) }
  }
  return <div className="flex min-h-dvh flex-col">
    <header className="flex items-center justify-between px-6 py-7 md:px-12"><Brand /><span className="text-xs text-muted-foreground">Development workspace</span></header>
    <main className="mx-auto grid w-full max-w-6xl flex-1 items-center gap-16 px-6 py-12 md:grid-cols-2 md:px-12">
      <section>
        <p className="mb-6 text-xs font-medium uppercase tracking-[0.2em] text-muted-foreground">Clarity when it matters</p>
        <h1 className="max-w-lg text-5xl font-medium leading-[1.12] tracking-[-0.045em] lg:text-6xl">A clearer path<br />to resolution.</h1>
        <p className="mt-7 max-w-md text-lg leading-relaxed text-muted-foreground">One workspace to investigate incidents, follow the evidence, and decide what happens next.</p>
        <div className="mt-10 flex flex-wrap gap-5 text-sm text-muted-foreground"><span className="flex items-center gap-2"><ScanLine size={16} />Evidence in view</span><span className="flex items-center gap-2"><Workflow size={16} />Every step visible</span></div>
      </section>
      <section className="mx-auto w-full max-w-sm rounded-2xl border p-7 md:p-8">
        <div className="mb-7 flex size-10 items-center justify-center rounded-xl bg-muted"><LockKeyhole size={19} /></div>
        <h2 className="text-2xl font-medium tracking-tight">Welcome back</h2>
        <p className="mb-7 mt-2 text-sm text-muted-foreground">Sign in to your investigation workspace.</p>
        <form onSubmit={submit} className="space-y-5">
          <div className="space-y-2"><label className="text-sm font-medium" htmlFor="email">Email</label><Input id="email" autoComplete="username" type="email" value={email} onChange={e => setEmail(e.target.value)} required /></div>
          <div className="space-y-2"><label className="text-sm font-medium" htmlFor="password">Password</label><Input id="password" autoComplete="current-password" type="password" value={password} onChange={e => setPassword(e.target.value)} required maxLength={256} /></div>
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <Button type="submit" disabled={loading} className="w-full">{loading && <LoadingIndicator compact label="Signing in…" className="text-current" />}Sign in</Button>
        </form>
        <p className="mt-6 text-xs leading-relaxed text-muted-foreground">Local demo credentials are configured in your <code>.env</code> file. No LLM API key is needed for this preview.</p>
      </section>
    </main>
    <footer className="px-6 py-6 text-center text-xs text-muted-foreground">Incident Assistant · Demo workspace</footer>
  </div>
}
