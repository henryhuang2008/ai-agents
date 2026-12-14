import { LoadingIndicator } from '@/components/ui/loading-indicator'
import { Search } from 'lucide-react'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { dateLabel, type Investigation } from '@/lib/api'

export function InvestigationsPage({ records, loading, error, page, onPage }: { records: Investigation[]; loading: boolean; error: Error | null; page: number; onPage: (page: number) => void }) {
  return <div className="mx-auto max-w-3xl pt-12"><p className="mb-3 text-xs uppercase tracking-widest text-muted-foreground">Your workspace</p><h1 className="text-3xl font-medium tracking-tight">Investigations</h1><p className="mt-3 text-muted-foreground">Pick up where you left off.</p>
    {loading && <LoadingIndicator label="Loading investigations…" className="mt-10" />}
    {error && <p role="alert" className="mt-8 text-destructive">{error.message}</p>}
    {!loading && !error && !records.length && <div className="mt-10 rounded-2xl border border-dashed p-10 text-center"><Search className="mx-auto mb-4 text-muted-foreground" size={25} /><p className="text-muted-foreground">{page ? 'No more investigations.' : 'Your first investigation starts with a question.'}</p><Button asChild className="mt-5"><a href="/">New investigation</a></Button></div>}
    <div className="mt-10 divide-y">{records.map(record => <a className="flex items-center justify-between gap-5 py-6 hover:bg-muted/50" key={record.id} href={`/?investigation=${record.id}`}><div className="min-w-0"><p className="truncate font-medium">{record.prompt}</p><p className="mt-2 text-xs text-muted-foreground">{dateLabel(record.created_at)}</p></div><Badge variant="secondary" className="capitalize">{record.status}</Badge></a>)}</div>
    <div className="mt-6 flex justify-between"><Button variant="ghost" disabled={page === 0 || loading} onClick={() => onPage(page - 1)}>Previous</Button><Button variant="ghost" disabled={records.length < 20 || loading} onClick={() => onPage(page + 1)}>Next</Button></div>
  </div>
}
