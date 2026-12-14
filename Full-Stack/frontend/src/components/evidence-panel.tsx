import { LoadingIndicator } from '@/components/ui/loading-indicator'
import { useQuery } from '@tanstack/react-query'
import { useRef } from 'react'
import { FileText } from 'lucide-react'
import { api, type Evidence } from '@/lib/api'
import { Badge } from '@/components/ui/badge'
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet'

export function EvidencePanel({ id, reference, onClose }: { id: string; reference: string | null; onClose: () => void }) {
  const returnFocus = useRef<HTMLElement | null>(null)
  const query = useQuery({ queryKey: ['evidence-detail', id, reference], queryFn: () => api<Evidence[]>(`/investigations/${id}/evidence?reference=${encodeURIComponent(reference || '')}`), enabled: !!reference })
  const item = query.data?.[0]
  const snapshot = item?.snapshot
  const excerpt = snapshot && ['content', 'excerpt', 'message', 'change_summary'].map(key => snapshot[key]).find(value => typeof value === 'string')
  return <Sheet open={!!reference} onOpenChange={open => { if (!open) onClose() }}>
    <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-xl" onOpenAutoFocus={() => { returnFocus.current = document.activeElement as HTMLElement }} onCloseAutoFocus={event => { event.preventDefault(); returnFocus.current?.focus() }}>
      <SheetHeader className="border-b p-6 pr-12"><SheetTitle className="flex items-center gap-2"><FileText size={18} />Evidence source</SheetTitle><SheetDescription>Saved evidence from this investigation. Runbook excerpts are read-only.</SheetDescription></SheetHeader>
      <div className="space-y-6 p-6">
        {query.isPending && <LoadingIndicator label="Loading evidence…" />}
        {query.error && <p role="alert">{query.error.message}</p>}
        {query.data && !item && <p role="status">This reference was not found in the saved evidence.</p>}
        {item && <><Badge variant="secondary">{item.source_type.replaceAll('_', ' ')}</Badge><p className="break-all font-mono text-xs text-muted-foreground">{item.evidence_ref}</p>
          {typeof excerpt === 'string' && <div className="whitespace-pre-wrap text-base leading-7 [overflow-wrap:anywhere]">{excerpt}</div>}
          {snapshot && <dl className="space-y-3">{Object.entries(snapshot).filter(([key, value]) => ['string', 'number', 'boolean'].includes(typeof value) && !['evidence_ref', 'source_type', 'content', 'excerpt', 'message', 'change_summary'].includes(key)).map(([key, value]) => <div className="border-t pt-3" key={key}><dt className="text-sm text-muted-foreground">{key.replaceAll('_', ' ')}</dt><dd className="mt-1 break-words text-base">{String(value)}</dd></div>)}</dl>}
          <details className="rounded-xl border p-4"><summary className="cursor-pointer text-sm font-medium">Full saved snapshot</summary><pre className="mt-4 whitespace-pre-wrap break-all text-sm leading-6">{JSON.stringify(snapshot, null, 2)}</pre></details>
        </>}
      </div>
    </SheetContent>
  </Sheet>
}

export function Citations({ references, onSelect }: { references: string[]; onSelect: (ref: string) => void }) {
  return <div className="mt-3 flex flex-wrap gap-2">{references.map((ref, index) => <button key={ref} onClick={() => onSelect(ref)} className="rounded-md border bg-white px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2" title={ref} aria-label={`View evidence ${index + 1}: ${ref}`}><FileText className="mr-1 inline size-3" />{ref.startsWith('runbook:') ? 'Runbook' : ref.includes('/log:') ? 'Log' : ref.includes('/metric:') ? 'Metric' : ref.includes('/deployment:') ? 'Deployment' : 'Search'} {index + 1}</button>)}</div>
}
