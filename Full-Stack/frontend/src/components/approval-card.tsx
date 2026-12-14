import { ShieldCheck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Textarea } from '@/components/ui/textarea'
import type { Approval } from '@/lib/api'
import { Citations } from '@/components/evidence-panel'

export function ApprovalCard({ approval, pending, note, onNote, onDecide, onEvidence }: { approval: Approval; pending: boolean; note: string; onNote: (note: string) => void; onDecide: (decision: 'approve' | 'reject') => void; onEvidence: (ref: string) => void }) {
  return <section aria-label="Recovery approval" className="rounded-2xl border border-neutral-300 bg-neutral-50 p-5 sm:p-6">
    <div className="flex flex-wrap items-center gap-2"><ShieldCheck size={19} /><h2 className="font-medium">Review simulated rollback</h2><Badge variant="outline" className="ml-auto">Simulation only</Badge></div>
    <p className="mt-3 text-sm leading-6 text-muted-foreground">{approval.description}</p>
    <dl className="my-5 grid grid-cols-2 gap-4 rounded-xl border bg-white p-4 text-sm"><div><dt className="text-muted-foreground">Service</dt><dd className="mt-1 break-words font-medium">{approval.parameters.service}</dd></div><div><dt className="text-muted-foreground">Environment</dt><dd className="mt-1 font-medium">{approval.parameters.environment}</dd></div><div><dt className="text-muted-foreground">From version</dt><dd className="mt-1 break-all font-medium">{approval.parameters.from_version}</dd></div><div><dt className="text-muted-foreground">Roll back to</dt><dd className="mt-1 break-all font-medium">{approval.parameters.target_version}</dd></div></dl>
    <p className="text-sm leading-6">Approval applies to this saved proposal. The demo records a simulated rollback and generated recovery checks. No infrastructure is changed.</p>
    <Citations references={approval.evidence_refs} onSelect={onEvidence} />
    {approval.status === 'pending' ? <><label htmlFor="approval-note" className="mt-5 mb-2 block text-sm">Decision note <span className="text-muted-foreground">(optional)</span></label><Textarea id="approval-note" value={note} onChange={event => onNote(event.target.value)} maxLength={1000} placeholder="Add context for this decision…" /><div className="mt-4 flex flex-wrap gap-3"><Button disabled={pending} onClick={() => onDecide('approve')}>Approve simulation</Button><Button variant="outline" disabled={pending} onClick={() => onDecide('reject')}>Reject proposal</Button></div></> : <p role="status" className="mt-5 text-sm capitalize">Proposal {approval.status}{approval.decision_note ? ` · ${approval.decision_note}` : ''}</p>}
  </section>
}
