import { LoadingIndicator } from '@/components/ui/loading-indicator'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AppShell } from '@/app/AppShell'
import { Button } from '@/components/ui/button'
import { LoginPage } from '@/pages/LoginPage'
import { HomePage } from '@/pages/HomePage'
import { InvestigationPage } from '@/pages/InvestigationPage'
import { InvestigationsPage } from '@/pages/InvestigationsPage'
import { api, ApiError, type User, type Investigation, type InvestigationInput } from '@/lib/api'

export default function App() {
  const client = useQueryClient()
  const [page, setPage] = useState(0)
  const user = useQuery({ queryKey: ['me'], queryFn: () => api<User>('/auth/me'), refetchInterval: 60000 })
  const records = useQuery({ queryKey: ['investigations', page], queryFn: () => api<Investigation[]>(`/investigations?mode=agent&limit=20&offset=${page * 20}`), enabled: !!user.data, refetchInterval: user.data ? 5000 : false })
  const logout = useMutation({ mutationFn: () => api<void>('/auth/logout', { method: 'POST' }, user.data?.csrf_token), onSuccess: () => { client.clear(); window.location.assign('/') } })
  const create = useMutation({ mutationFn: (input: InvestigationInput) => api<Investigation>('/investigations', { method: 'POST', body: JSON.stringify(input) }, user.data?.csrf_token), onSuccess: record => window.location.assign(`/?investigation=${record.id}`) })
  if (user.isPending) return <main className="flex min-h-dvh items-center justify-center"><LoadingIndicator label="Opening your workspace…" /></main>
  if (user.error instanceof ApiError && user.error.status === 401) return <LoginPage onLogin={record => { client.removeQueries({ queryKey: ['investigations'] }); client.setQueryData(['me'], record) }} />
  if (!user.data) return <main className="mx-auto max-w-lg p-10"><h1 className="text-xl font-medium">Unable to open the workspace</h1><p role="alert" className="my-4 text-muted-foreground">{user.error?.message || 'Please try again.'}</p><Button onClick={() => user.refetch()}>Reconnect</Button></main>
  const params = new URLSearchParams(window.location.search)
  const id = params.get('investigation')
  return <AppShell user={user.data} recent={records.data || []} recentLoading={records.isPending} onLogout={() => logout.mutate()} loggingOut={logout.isPending}>
    {logout.error && <p role="alert" className="rounded-lg border p-3 text-sm text-destructive">{logout.error.message}</p>}
    {id ? <InvestigationPage id={id} csrfToken={user.data.csrf_token} /> : params.get('view') === 'history' ? <InvestigationsPage records={records.data || []} loading={records.isPending} error={records.error} page={page} onPage={setPage} /> : <HomePage recent={records.data || []} recentLoading={records.isPending} onSubmit={input => create.mutate(input)} pending={create.isPending} error={create.error?.message || null} />}
  </AppShell>
}
