import { LoadingIndicator } from '@/components/ui/loading-indicator'
import { useState, type FormEvent } from 'react'
import { Activity, Database, GitBranch, Search, Send, ChevronDown, Check, Clock3 } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { api, dateLabel, type AgentOptions, type Investigation, type InvestigationInput } from '@/lib/api'

const suggestions = [
  { icon: GitBranch, label: 'After a deployment', prompt: 'Errors increased after the latest deployment. Investigate the cause.' },
  { icon: Database, label: 'Database slowdown', prompt: 'Our database queries are taking longer than usual. Help investigate the slowdown.' },
  { icon: Activity, label: 'Unexpected errors', prompt: 'API errors have increased in the last hour. What should we check first?' },
]

export function HomePage({ recent, recentLoading, onSubmit, pending, error }: { recent: Investigation[]; recentLoading: boolean; onSubmit: (input: InvestigationInput) => void; pending: boolean; error: string | null }) {
  const [prompt, setPrompt] = useState('')
  const [datasetId, setDatasetId] = useState('')
  const [serviceChoice, setServiceName] = useState<string | null>(null)
  const [environmentChoice, setEnvironment] = useState<string | null>(null)
  const options = useQuery({ queryKey: ['agent-options'], queryFn: () => api<AgentOptions>('/agent/options') })
  const datasets = options.data?.datasets || []
  const services = [...new Set(datasets.flatMap(dataset => dataset.services.map(scope => scope.service)))].sort()
  const serviceName = serviceChoice === '' ? '' : serviceChoice && services.includes(serviceChoice) ? serviceChoice : services.includes('checkout-api') ? 'checkout-api' : services[0] || ''
  const environments = [...new Set(datasets.flatMap(dataset => dataset.services.filter(scope => scope.service === serviceName).map(scope => scope.environment)))].sort()
  const environment = environmentChoice === '' ? '' : environmentChoice && environments.includes(environmentChoice) ? environmentChoice : environments.includes('production') ? 'production' : environments[0] || ''
  const incidents = serviceName && environment ? datasets.flatMap(dataset => {
    const scope = dataset.services.find(scope => scope.service === serviceName && scope.environment === environment)
    return scope ? [{ ...dataset, scope }] : []
  }).sort((a, b) => Date.parse(b.scope.time_range.end) - Date.parse(a.scope.time_range.end) || a.title.localeCompare(b.title)) : []
  const selected = incidents.find(incident => incident.id === datasetId) || incidents[0]
  const sampleScope = selected?.scope
  const canStart = !!options.data?.available && !!selected && !!sampleScope
  function submit(event: FormEvent) {
    event.preventDefault()
    if (prompt.trim().length < 10 || !canStart || !selected || !sampleScope) return
    onSubmit({ prompt: prompt.trim(), mode: 'agent', scope: { dataset_id: selected.id, ...sampleScope } })
  }
  return <div className="mx-auto flex min-h-[calc(100dvh-9rem)] max-w-3xl flex-col justify-center pb-12">
    <div className="mb-9 text-center">
      <div className="mx-auto mb-7 flex size-12 items-center justify-center rounded-2xl border bg-neutral-50"><Search size={23} strokeWidth={1.5} /></div>
      <p className="mb-4 text-xs font-medium uppercase tracking-[0.2em] text-muted-foreground">Your incident workspace</p>
      <h1 className="text-4xl font-medium leading-tight tracking-[-0.045em] sm:text-5xl">What should we investigate?</h1>
      <p className="mx-auto mt-5 max-w-lg text-base leading-relaxed text-muted-foreground">Choose a service and environment,<br className="hidden sm:block" /> then select the incident you want to investigate.</p>
    </div>
    <section aria-label="Investigation scope" aria-busy={options.isFetching} className="mb-4 space-y-5 rounded-2xl border p-4 sm:p-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="min-w-0 text-sm font-medium"><label htmlFor="incident-service">Service</label>
          <div className="relative mt-2"><select id="incident-service" value={serviceName} disabled={options.isPending || !services.length} onChange={event => { setServiceName(event.target.value); setEnvironment(null); setDatasetId('') }} className="h-11 w-full appearance-none rounded-lg border bg-background pl-3 pr-10 text-sm font-normal focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50">
            <option value="">{options.isPending ? 'Loading services…' : services.length ? 'Select a service' : 'No services available'}</option>
            {services.map(service => <option key={service} value={service}>{service}</option>)}
          </select><ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-3.5 size-4 text-muted-foreground" /></div>
        </div>
        <div className="min-w-0 text-sm font-medium"><label htmlFor="incident-environment">Environment</label>
          <div className="relative mt-2"><select id="incident-environment" value={environment} disabled={!serviceName || !environments.length} onChange={event => { setEnvironment(event.target.value); setDatasetId('') }} className="h-11 w-full appearance-none rounded-lg border bg-background pl-3 pr-10 text-sm font-normal focus-visible:outline-2 focus-visible:outline-ring disabled:opacity-50">
            <option value="">Select an environment</option>
            {environments.map(env => <option key={env} value={env}>{env}</option>)}
          </select><ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-3.5 size-4 text-muted-foreground" /></div>
        </div>
      </div>
      {options.isFetching && <LoadingIndicator label={options.isPending ? "Loading services, environments, and incidents…" : "Refreshing incidents…"} />}
      {!options.isPending && (!serviceName || !environment ? <p className="rounded-lg bg-muted px-4 py-3 text-sm leading-6 text-muted-foreground">{options.data && !services.length ? 'No demo services are available yet.' : 'Select a service and environment to see matching incidents.'}</p> : <fieldset className="min-w-0 border-t pt-4">
        <legend className="px-0 pt-4 text-sm font-medium">Recent demo incidents</legend>
        <p role="status" aria-live="polite" className="mb-3 text-xs leading-6 text-muted-foreground">{incidents.length ? `${incidents.length} matching ${incidents.length === 1 ? 'incident' : 'incidents'} · newest available first` : 'No demo incidents for this service and environment.'}</p>
        <div className="max-h-64 space-y-2 overflow-y-auto p-0.5">{incidents.map(incident => <label key={incident.id} className="relative block cursor-pointer">
          <input type="radio" name="demo-incident" value={incident.id} checked={selected?.id === incident.id} onChange={() => setDatasetId(incident.id)} aria-label={incident.title} className="peer absolute inset-0 z-10 size-full cursor-pointer opacity-0" />
          <span className="flex items-center gap-3 rounded-xl border px-4 py-3 transition-colors hover:bg-muted peer-checked:border-neutral-500 peer-checked:bg-neutral-50 peer-focus-visible:ring-2 peer-focus-visible:ring-ring peer-focus-visible:ring-offset-2">
            <span className={`flex size-5 shrink-0 items-center justify-center rounded-full border ${selected?.id === incident.id ? 'border-foreground bg-foreground text-background' : 'border-neutral-300'}`}>{selected?.id === incident.id && <Check size={12} />}</span>
            <span className="min-w-0"><span className="block text-sm font-medium">{incident.title}</span><span className="mt-1 flex items-start gap-1.5 text-xs leading-5 text-muted-foreground"><Clock3 aria-hidden="true" className="mt-1 size-3 shrink-0" />{dateLabel(incident.scope.time_range.start)} – {dateLabel(incident.scope.time_range.end)}</span></span>
          </span>
        </label>)}</div>
      </fieldset>)}
      {options.error && <div><p role="alert" className="text-sm text-destructive">{options.error.message}</p><Button variant="ghost" size="sm" className="mt-2" onClick={() => options.refetch()}>Retry loading services</Button></div>}
      {options.data && !options.data.available && <p role="status" className="text-sm text-muted-foreground">AI investigation is unavailable. Configure the model on the server, then reconnect.</p>}
    </section>
    <form onSubmit={submit} className="rounded-2xl border bg-white p-3 shadow-[0_4px_24px_-12px_rgba(0,0,0,0.2)] focus-within:border-neutral-400">
      <label htmlFor="incident-prompt" className="sr-only">Describe your incident</label>
      <Textarea id="incident-prompt" placeholder="Describe the incident you’re seeing…" value={prompt} onChange={e => setPrompt(e.target.value)} minLength={10} maxLength={4000} required className="min-h-28 resize-none border-0 p-3 text-base shadow-none focus-visible:ring-0" />
      <div className="mt-2 flex items-center justify-between gap-3 px-2 pb-1">
        <span className="text-xs text-muted-foreground">{selected ? 'AI analysis · Read-only tools' : 'Select an incident to continue'}</span>
        <Button type="submit" disabled={pending || !canStart || prompt.trim().length < 10} className="gap-2 rounded-full px-5">{pending ? <LoadingIndicator compact label="Starting investigation…" className="text-current" /> : <Send size={15} />}Start investigation</Button>
      </div>
    </form>
    {error && <p role="alert" className="mt-4 text-sm text-destructive">{error}</p>}
    <div className="mt-6 grid gap-3 sm:grid-cols-3">
      {suggestions.map(({ icon: Icon, label, prompt: suggested }) => <button key={label} type="button" onClick={() => setPrompt(suggested)} className="flex items-center gap-2.5 rounded-xl border px-4 py-3.5 text-left text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2"><Icon size={16} strokeWidth={1.6} />{label}</button>)}
    </div>
    <p className="mx-auto mt-9 max-w-lg text-center text-xs leading-relaxed text-muted-foreground">AI reports use the selected demo data. Review evidence and approve any simulated rollback. No infrastructure is changed.</p>
    {recentLoading && <LoadingIndicator label="Loading recent investigations…" className="mt-9" />}
    {!!recent.length && <section className="mt-9 border-t pt-5" aria-label="Recent investigations"><div className="mb-3 flex justify-between text-sm"><h2 className="font-medium">Pick up where you left off</h2><a href="/?view=history" className="text-muted-foreground hover:underline">View all</a></div><div className="divide-y">{recent.slice(0, 3).map(record => <a key={record.id} href={`/?investigation=${record.id}`} className="flex items-center justify-between gap-4 py-3"><span className="truncate text-sm">{record.prompt}</span><span className="shrink-0 text-xs text-muted-foreground">{record.status.replaceAll('_', ' ')}</span></a>)}</div></section>}
  </div>
}
