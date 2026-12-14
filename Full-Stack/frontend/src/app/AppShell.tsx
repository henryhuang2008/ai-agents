import { LoadingIndicator } from '@/components/ui/loading-indicator'
import type { ReactNode } from 'react'
import { Activity, BookOpen, CircleHelp, History, LogOut, Plus, PanelLeftClose } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from '@/components/ui/sheet'
import type { Investigation, User } from '@/lib/api'

export function Brand({ compact = false }: { compact?: boolean }) {
  return <a href="/" className="flex items-center gap-2.5 font-semibold tracking-tight" aria-label="Incident Assistant home">
    <span className="flex size-8 items-center justify-center rounded-lg bg-foreground text-background"><Activity size={18} strokeWidth={1.8} /></span>
    {!compact && <span>Incident<span className="font-normal text-muted-foreground"> Assistant</span></span>}
  </a>
}

type Props = { children: ReactNode; user: User; recent: Investigation[]; recentLoading: boolean; onLogout: () => void; loggingOut: boolean }

function Navigation({ user, recent, recentLoading, onLogout, loggingOut }: Omit<Props, 'children'>) {
  return <div className="flex h-full flex-col px-3 py-5">
    <div className="px-3 pb-8"><Brand /></div>
    <nav aria-label="Main navigation" className="space-y-1">
      <Button asChild variant="outline" className="mb-3 w-full justify-start gap-3 rounded-xl bg-white shadow-none"><a href="/"><Plus size={17} />New investigation</a></Button>
      <Button asChild variant="ghost" className="w-full justify-start gap-3 text-muted-foreground"><a href="/?view=history"><History size={17} />Investigations</a></Button>
    </nav>
    <div className="mt-8 min-h-0 flex-1 overflow-auto">
      <p className="mb-3 px-3 text-xs font-medium uppercase tracking-widest text-muted-foreground">Recent</p>
      {recentLoading ? <LoadingIndicator label="Loading recent investigations…" className="px-3" /> : recent.length ? recent.slice(0, 8).map(item => <a key={item.id} href={`/?investigation=${item.id}`} className="block truncate rounded-lg px-3 py-2.5 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-foreground">{item.prompt}</a>) : <p className="px-3 text-sm leading-relaxed text-muted-foreground">Your investigations will<br />appear here.</p>}
    </div>
    <div className="rounded-xl border bg-white p-3.5 text-sm">
      <div className="mb-2 flex items-center gap-2 font-medium"><BookOpen size={15} />Demo workspace</div>
      <p className="text-xs leading-relaxed text-muted-foreground">Investigate demo signals and review simulated recovery. Every rollback needs your approval.</p>
    </div>
    <Separator className="my-4" />
    <div className="flex items-center gap-2 px-2">
      <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-neutral-200 text-xs font-medium">{user.email.slice(0, 2).toUpperCase()}</div>
      <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">{user.email}</span>
      <Button variant="ghost" size="icon" aria-label="Sign out" onClick={onLogout} disabled={loggingOut}>{loggingOut ? <LoadingIndicator compact label="Signing out…" className="text-current" /> : <LogOut size={15} />}</Button>
    </div>
  </div>
}

export function AppShell({ children, ...props }: Props) {
  return <div className="min-h-dvh">
    <a href="#main" className="sr-only z-50 rounded bg-primary p-3 text-primary-foreground focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>
    <aside className="fixed inset-y-0 left-0 hidden w-64 border-r bg-[#f8f8f8] md:block"><Navigation {...props} /></aside>
    <div className="md:ml-64">
      <header className="flex h-20 items-center justify-between px-5 md:px-10">
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <Sheet>
            <SheetTrigger asChild><Button size="icon" variant="ghost" className="md:hidden" aria-label="Open navigation"><PanelLeftClose size={19} /></Button></SheetTrigger>
            <SheetContent side="left" className="w-72 bg-[#f8f8f8] p-0"><SheetTitle className="sr-only">Navigation</SheetTitle><SheetDescription className="sr-only">Open an investigation, view history, or manage your session.</SheetDescription><Navigation {...props} /></SheetContent>
          </Sheet>
          <span className="hidden sm:inline">Workspace</span><span className="mx-1 hidden text-neutral-300 sm:inline">/</span><span className="text-foreground">Investigations</span>
        </div>
        <span className="flex shrink-0 items-center gap-2 whitespace-nowrap rounded-full border px-3 py-1.5 text-xs text-muted-foreground"><CircleHelp size={13} />Demo workspace</span>
      </header>
      <main id="main" className="mx-auto max-w-6xl px-5 pb-10 md:px-10">{children}</main>
    </div>
  </div>
}
