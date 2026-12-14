import { LoadingIndicator } from '@/components/ui/loading-indicator'
import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, AlertTriangle, Check, FileText, Loader2, Search, Square, WifiOff } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { ApprovalCard } from '@/components/approval-card'
import { Citations, EvidencePanel } from '@/components/evidence-panel'
import { useInvestigationStream } from '@/lib/use-investigation-stream'
import { api, dateLabel, terminal, type Controls, type Evidence, type Investigation, type Message } from '@/lib/api'

const toolNames: Record<string, string> = { list_deployments: 'Deployments', search_logs: 'Logs', get_service_health: 'Service health', search_runbooks: 'Runbooks' }

export function InvestigationPage({ id, csrfToken }: { id: string; csrfToken: string }) {
  const client = useQueryClient()
  const stream = useInvestigationStream(id)
  const [tab, setTab] = useState<'report' | 'activity' | 'evidence'>('report')
  const [selected, setSelected] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [followUp, setFollowUp] = useState('')
  const [escalationReason, setEscalationReason] = useState('')
  const [evidencePage, setEvidencePage] = useState(0)
  const fallback = stream.connection === 'reconnecting' ? 5000 : false
  const investigation = useQuery({ queryKey: ['investigation', id], queryFn: () => api<Investigation>(`/investigations/${id}`), refetchInterval: fallback })
  const messages = useQuery({ queryKey: ['messages', id], queryFn: () => api<Message[]>(`/investigations/${id}/messages`), refetchInterval: fallback })
  const controls = useQuery({ queryKey: ['controls', id], queryFn: () => api<Controls>(`/investigations/${id}/controls`), refetchInterval: fallback })
  const evidence = useQuery({ queryKey: ['evidence', id, evidencePage], queryFn: () => api<Evidence[]>(`/investigations/${id}/evidence?limit=20&offset=${evidencePage * 20}`) })
  const refresh = () => {
    for (const name of ['investigation', 'controls', 'messages']) void client.invalidateQueries({ queryKey: [name, id] })
    stream.reconnect()
  }
  const action = useMutation({ mutationFn: ({ path, body }: { path: string; body?: unknown }) => api<unknown>(`/investigations/${id}${path}`, { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) }, csrfToken), onSuccess: refresh })
  const related = useMutation({ mutationFn: ({ path, body }: { path: string; body?: unknown }) => api<Investigation>(`/investigations/${id}${path}`, { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) }, csrfToken), onSuccess: record => window.location.assign(`/?investigation=${record.id}`) })
  if (investigation.isPending) return <div className="flex justify-center py-20"><LoadingIndicator label="Loading investigation…" /></div>
  if (investigation.error) return <div className="py-20 text-center"><p role="alert">{investigation.error.message}</p><Button variant="outline" className="mt-5" onClick={() => investigation.refetch()}>Try again</Button></div>
  const record = investigation.data
  if (record.mode === 'foundation') return <section className="mx-auto max-w-xl py-16"><h1 className="text-2xl font-medium">Developer diagnostic</h1><p className="mt-4 leading-7 text-muted-foreground">This saved record belongs to the developer smoke test. Start an investigation to analyze incident evidence.</p><Button asChild className="mt-6"><a href="/">New investigation</a></Button></section>
  const finished = terminal(record.status)
  const report = record.report
  const draft = messages.data?.find(message => message.role === 'assistant')
  const approvals = controls.data?.approvals || []
  const currentApproval = approvals.filter(approval => !['superseded', 'cancelled'].includes(approval.status)).at(-1)
  const error = action.error || related.error
  const activity = stream.events.filter(event => !event.type.startsWith('message.'))
  const toolStatus = Object.keys(toolNames).map(name => ({ name, event: [...activity].reverse().find(event => event.payload.tool === name) }))
  function submitFollowUp(event: FormEvent) {
    event.preventDefault()
    if (finished && followUp.trim().length >= 10) related.mutate({ path: '/messages', body: { content: followUp.trim() } })
  }
  return <div className="mx-auto max-w-6xl pt-6">
    <header className="mb-7 flex flex-wrap items-start justify-between gap-4 border-b pb-6">
      <div><p className="mb-2 text-xs uppercase tracking-widest text-muted-foreground">Investigation</p><h1 className="text-2xl font-medium tracking-tight">From question to clarity</h1><p className="mt-2 text-sm text-muted-foreground">Evidence, decisions, and the next step.</p>{record.parent_id && <a href={`/?investigation=${record.parent_id}`} className="mt-2 inline-block text-sm underline underline-offset-4">View previous investigation</a>}</div>
      <div className="flex flex-wrap items-center gap-2"><Badge variant={record.status === 'failed' ? 'destructive' : 'secondary'} className="gap-2 px-3 py-1.5 capitalize">{finished ? <Check size={13} /> : record.status === 'awaiting_approval' ? <Square size={12} /> : <Loader2 size={13} className="animate-spin" />}{record.status.replaceAll('_', ' ')}</Badge>{!finished && <Button size="sm" variant="outline" onClick={() => action.mutate({ path: '/cancel' })} disabled={action.isPending}>Cancel investigation</Button>}</div>
    </header>
    <div role="status" aria-live="polite" className="mb-5 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">{stream.connection === 'reconnecting' ? <><WifiOff size={14} />Connection interrupted. Reconnecting; saved work continues.<Button size="sm" variant="ghost" onClick={stream.reconnect}>Reconnect now</Button></> : <>{stream.connection === 'live' ? <Activity size={14} /> : <Check size={14} />}{stream.connection === 'live' ? 'Live updates · progress is saved' : stream.connection === 'connecting' ? 'Connecting to saved activity…' : 'Saved · all activity is up to date'}</>}</div>
    {action.isPending && <LoadingIndicator label="Saving your decision…" className="mb-5" />}
    {related.isPending && <LoadingIndicator label="Starting the linked investigation…" className="mb-5" />}
    {error && <p role="alert" className="mb-5 rounded-xl border border-destructive/30 bg-red-50 p-4 text-sm text-destructive">{error.message}</p>}
    {record.status === 'failed' && <div role="alert" className="mb-6 rounded-xl border border-destructive/30 p-5"><p className="flex items-center gap-2 font-medium"><AlertTriangle size={17} />Investigation stopped</p><p className="mt-2 text-sm leading-6">{record.result}</p><Button variant="outline" className="mt-4" disabled={related.isPending} onClick={() => related.mutate({ path: '/retry' })}>Retry as new investigation</Button></div>}
    {record.status === 'cancelled' && <p role="status" className="mb-6 rounded-xl border p-5 text-sm leading-6">{record.result}</p>}
    <div className="mb-6 flex gap-2 border-b pb-3 lg:hidden" aria-label="Investigation panels">{(['report', 'activity', 'evidence'] as const).map(value => <Button key={value} size="sm" variant={tab === value ? 'secondary' : 'ghost'} aria-pressed={tab === value} onClick={() => setTab(value)} className="capitalize">{value[0].toUpperCase() + value.slice(1)}</Button>)}</div>
    <div className="grid min-w-0 gap-10 lg:grid-cols-[minmax(0,1fr)_300px]">
      <section aria-label="Conversation" className={`${tab === 'report' ? '' : 'hidden lg:block'} min-w-0 space-y-7`}>
        <article className="ml-5 rounded-2xl bg-muted p-5"><p className="mb-2 text-xs text-muted-foreground">You · {dateLabel(record.created_at)}</p><p className="whitespace-pre-wrap text-base leading-7 [overflow-wrap:anywhere]">{record.prompt}</p></article>
        <article className="min-w-0"><div className="mb-5 flex items-center gap-2.5 font-medium"><span className="flex size-8 items-center justify-center rounded-lg border"><Search size={16} /></span>Incident Assistant<Badge variant="outline" className="ml-auto">AI investigation</Badge></div>
          {report ? <div className="space-y-7">
            <div><p className="text-base leading-8 [overflow-wrap:anywhere]">{report.diagnosis}</p><p className="mt-4 text-sm text-muted-foreground">Confidence: <span className="font-medium text-foreground">{report.confidence}</span></p></div>
            <section aria-label="Findings"><h2 className="mb-4 text-lg font-medium">What the evidence shows</h2><div className="space-y-4">{report.findings.map((finding, index) => <article key={index} className="rounded-xl border p-4"><p className="text-base leading-7">{finding.summary}</p><Citations references={finding.evidence_refs} onSelect={setSelected} /></article>)}</div></section>
            {!!report.uncertainties.length && <section className="rounded-xl bg-muted p-5"><h2 className="mb-3 font-medium">What remains uncertain</h2><ul className="list-disc space-y-2 pl-5 text-sm leading-6 text-muted-foreground">{report.uncertainties.map((text, index) => <li key={index}>{text}</li>)}</ul></section>}
            <section><h2 className="mb-3 text-lg font-medium">Recommended next step</h2><p className="text-base leading-7">{report.recommendation.description}</p><Citations references={report.recommendation.evidence_refs} onSelect={setSelected} /></section>
          </div> : draft?.content ? <div><Badge variant="secondary" className="mb-4">{draft.status === 'streaming' ? 'Draft · validating evidence' : draft.status === 'interrupted' ? 'Interrupted draft · not validated' : 'Saved response'}</Badge><p className="whitespace-pre-wrap text-base leading-8 [overflow-wrap:anywhere]">{draft.content}</p></div> : record.result ? <p className="whitespace-pre-wrap text-base leading-8">{record.result}</p> : <LoadingIndicator label="Gathering signals from the selected incident. Activity and results are saved as they arrive." className="py-4 leading-7" />}
        </article>
        {currentApproval && <ApprovalCard approval={currentApproval} pending={action.isPending} note={note} onNote={setNote} onEvidence={setSelected} onDecide={value => action.mutate({ path: `/approvals/${currentApproval.id}`, body: { decision: value, proposal_hash: currentApproval.proposal_hash, note } })} />}
        {controls.data?.actions.map(execution => <section key={execution.id} aria-label="Simulation result" className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-5"><Badge variant="outline">Simulation only</Badge><h2 className="mt-3 font-medium">Simulated recovery</h2><p className="mt-2 text-sm leading-6">{execution.result.message}</p>{execution.verification && <><p className="mt-2 text-sm leading-6">{execution.verification.message}</p><dl className="mt-4 grid gap-3">{Object.entries(execution.verification.measurements).map(([name, metric]) => <div key={name} className="flex flex-wrap justify-between gap-2 text-sm"><dt>{name.replaceAll('_', ' ')}</dt><dd className="font-medium">{metric.value} {metric.unit}</dd></div>)}</dl></>}</section>)}
        {controls.data?.escalations.map(escalation => <section key={escalation.id} aria-label="Escalation summary" className="rounded-2xl border p-5"><Badge variant="secondary">Escalation saved</Badge><h2 className="mt-3 font-medium">Suggested team: {escalation.suggested_team}</h2><p className="mt-2 text-sm leading-6">{escalation.reason}</p><Citations references={escalation.evidence_refs.slice(0, 8)} onSelect={setSelected} /><p className="mt-4 text-sm text-muted-foreground">Saved in this workspace. No external notification was sent.</p></section>)}
        {controls.isPending && <LoadingIndicator label="Loading recovery controls…" />}
        {controls.error && <p role="alert" className="text-sm text-destructive">Unable to load recovery controls. <button className="underline" onClick={() => controls.refetch()}>Try again</button></p>}
        {finished && !controls.data?.escalations.length && <details className="rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Escalate to the service owner</summary><label htmlFor="escalation-reason" className="mt-4 mb-2 block text-sm">Reason for escalation</label><Textarea id="escalation-reason" value={escalationReason} onChange={event => setEscalationReason(event.target.value)} maxLength={2000} /><Button variant="outline" className="mt-3" disabled={action.isPending || escalationReason.trim().length < 10} onClick={() => action.mutate({ path: '/escalate', body: { reason: escalationReason.trim() } })}>Save escalation</Button></details>}
        <form onSubmit={submitFollowUp} className="rounded-2xl border p-4"><label htmlFor="follow-up" className="mb-2 block text-sm font-medium">Ask a follow-up</label><Textarea id="follow-up" value={followUp} onChange={event => setFollowUp(event.target.value)} disabled={!finished} minLength={10} maxLength={2000} placeholder={finished ? 'What else should we investigate?' : 'Follow-ups are available when this investigation finishes.'} /><div className="mt-3 flex flex-wrap items-center justify-between gap-3"><p className="text-xs text-muted-foreground">Starts a new, linked investigation with the same scope.</p><Button disabled={!finished || followUp.trim().length < 10 || related.isPending}>Investigate follow-up</Button></div></form>
      </section>
      <aside className="min-w-0 space-y-6">
        <section aria-label="Activity timeline" className={`${tab === 'activity' ? '' : 'hidden lg:block'} rounded-2xl border p-5`}><h2 className="mb-4 flex items-center gap-2 font-medium"><Activity size={16} />Activity</h2>
          {record.mode === 'agent' && <div className="mb-6 grid grid-cols-2 gap-2">{toolStatus.map(({ name, event }) => <div key={name} className="rounded-lg bg-muted px-3 py-2"><p className="text-xs font-medium">{toolNames[name]}</p><p className="mt-1 text-xs text-muted-foreground">{event?.type === 'tool.completed' ? 'Retrieved' : event?.type === 'tool.failed' ? 'Unavailable' : event ? 'Reading…' : 'Waiting'}</p></div>)}</div>}
          {!activity.length && <p className="text-sm text-muted-foreground">Waiting for saved activity…</p>}
          <ol tabIndex={0} aria-label="Saved activity" className="max-h-[40rem] space-y-5 overflow-y-auto pr-1">{activity.map(event => <li key={event.sequence} data-event-sequence={event.sequence} className="flex gap-3"><span className="mt-1 size-2 shrink-0 rounded-full bg-neutral-300" /><div className="min-w-0"><p className="text-sm leading-6 [overflow-wrap:anywhere]">{event.payload.message || event.type.replaceAll('.', ' ')}</p><p className="mt-1 text-xs text-muted-foreground">{dateLabel(event.created_at)}</p></div></li>)}</ol>
        </section>
        <section aria-label="Evidence browser" className={`${tab === 'evidence' ? '' : 'hidden lg:block'} rounded-2xl border p-5`}><h2 className="mb-4 flex items-center gap-2 font-medium"><FileText size={16} />Sources</h2><p className="mb-4 text-sm leading-6 text-muted-foreground">Inspect saved signals and runbook excerpts.</p>{evidence.isPending && <LoadingIndicator label="Loading sources…" />}{evidence.error && <p role="alert" className="text-sm">{evidence.error.message}</p>}{evidence.data && !evidence.data.length && <p className="text-sm text-muted-foreground">No sources on this page yet.</p>}<div tabIndex={0} role="region" aria-label="Saved sources" className="max-h-[28rem] space-y-2 overflow-y-auto pr-1">{evidence.data?.map(item => <button key={item.id} onClick={() => setSelected(item.evidence_ref)} className="block w-full rounded-lg border p-3 text-left transition-colors hover:bg-muted"><span className="block text-xs capitalize text-muted-foreground">{item.source_type.replaceAll('_', ' ')}</span><span className="mt-1 block truncate text-sm">{String(item.snapshot.title || item.snapshot.metric_name || item.snapshot.message || item.snapshot.version || item.snapshot.tool || item.evidence_ref.split('/').at(-1))}</span></button>)}</div><div className="mt-4 flex justify-between gap-2"><Button size="sm" variant="ghost" disabled={!evidencePage} onClick={() => setEvidencePage(value => value - 1)}>Previous</Button><Button size="sm" variant="ghost" disabled={(evidence.data?.length || 0) < 20} onClick={() => setEvidencePage(value => value + 1)}>Next</Button></div></section>
      </aside>
    </div>
    <EvidencePanel id={id} reference={selected} onClose={() => setSelected(null)} />
  </div>
}
