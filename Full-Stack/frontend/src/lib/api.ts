export type User = { id: string; email: string; csrf_token: string }
export type Investigation = {
  id: string
  prompt: string
  status: 'queued' | 'running' | 'awaiting_approval' | 'completed' | 'escalated' | 'failed' | 'cancelled'
  result: string | null
  created_at: string
  updated_at: string
  mode: 'foundation' | 'agent'
  error_code: string | null
  report: AgentReport | null
  parent_id: string | null
  environment: string | null
}
export type InvestigationScope = { dataset_id: string; service: string; environment: string; time_range: { start: string; end: string } }
export type InvestigationInput = { prompt: string; mode: 'agent'; scope: InvestigationScope }
export type AgentOptions = { available: boolean; setup_message: string | null; datasets: Array<{ id: string; title: string; services: Array<Omit<InvestigationScope, 'dataset_id'>> }> }
export type InvestigationEvent = {
  id: string
  sequence: number
  type: string
  schema_version: number
  payload: { message?: string; mode?: string; tool?: string; text?: string; offset?: number; message_id?: string }
  created_at: string
}

export type AgentReport = { diagnosis: string; confidence: string; outcome: string; findings: Array<{ summary: string; evidence_refs: string[] }>; uncertainties: string[]; recommendation: { action: string; description: string; evidence_refs: string[] } }
export type Message = { id: string; role: 'user' | 'assistant'; content: string; status: 'streaming' | 'complete' | 'interrupted' }
export type Evidence = { id: string; evidence_ref: string; source_type: string; snapshot: Record<string, unknown> }
export type Approval = { id: string; proposal_hash: string; action: string; parameters: { service: string; environment: string; from_version: string; target_version: string; deployment_id: string; simulation: boolean }; evidence_refs: string[]; description: string; status: string; decision_note: string | null }
export type Controls = { approvals: Approval[]; actions: Array<{ id: string; parameters: Approval['parameters']; result: { message: string }; verification: { message: string; measurements: Record<string, { value: number; unit: string }> } | null }>; escalations: Array<{ id: string; reason: string; suggested_team: string; evidence_refs: string[] }> }
export const terminal = (status?: string) => ['completed', 'escalated', 'failed', 'cancelled'].includes(status || '')

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

export async function api<T>(path: string, options: RequestInit = {}, csrfToken?: string): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    credentials: 'same-origin',
    headers: {
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
      ...options.headers,
    },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new ApiError(response.status, body?.error?.message || 'Unable to connect. Please try again.')
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export function dateLabel(value: string) {
  // PostgreSQL returns timezone-aware dates. Explicitly handle the UTC fixture case too.
  const date = new Date(/Z$|[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`)
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(date)
}
